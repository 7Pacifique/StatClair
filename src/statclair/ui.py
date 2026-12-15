"""StatClair local web interface: drop photos and videos, get files ready for the status.

The server listens on 127.0.0.1 only. It reuses the same presets as the command
line: photos become static videos (`still`), videos use the `status` preset.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import threading
import time
import webbrowser
from glob import escape as glob_escape
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, quote, unquote, urlparse

from .compare import IMAGE_EXT, VIDEO_EXT
from .presets import STILL_PRESETS, VIDEO_PRESETS
from .probe import ToolMissing, require_tools
from .video import prepare_still, prepare_video

APP_NAME = "StatClair"
PAGE = Path(__file__).with_name("web") / "index.html"
MAX_UPLOAD = 4 * 1024 ** 3  # 4 GiB
_CHUNK = 1024 * 1024
ALIVE_PING_S = 2.0  # how often an open page is checked


# ---- output folder -----------------------------------------------------------
def config_path() -> Path:
    base = os.environ.get("APPDATA")
    root = Path(base) if base else Path.home() / ".config"
    return root / APP_NAME / "config.json"


def default_out_dir() -> Path:
    """The folder chosen earlier in the page, else Videos/StatClair of this user."""
    try:
        saved = json.loads(config_path().read_text(encoding="utf-8")).get("out_dir")
        if saved:
            return Path(saved)
    except (OSError, ValueError):
        pass
    videos = Path.home() / "Videos"
    return (videos if videos.is_dir() else Path.home()) / APP_NAME


def save_out_dir(path: Path) -> None:
    cfg = config_path()
    cfg.parent.mkdir(parents=True, exist_ok=True)
    cfg.write_text(json.dumps({"out_dir": str(path)}), encoding="utf-8")


def friendly_path(path: Path) -> list[str]:
    """Folder as crumbs, relative to the user's home when it is inside it."""
    names = {"Videos": "Vidéos", "Pictures": "Images", "Documents": "Documents",
             "Desktop": "Bureau", "Downloads": "Téléchargements", "Music": "Musique"}
    try:
        parts = list(path.relative_to(Path.home()).parts)
    except ValueError:
        return list(path.parts)
    if not parts:
        return ["Dossier personnel"]
    parts[0] = names.get(parts[0], parts[0])
    return parts


def choose_folder(initial: Path) -> Path | None:
    """Open the system folder picker on this PC. None when cancelled."""
    import tkinter
    from tkinter import filedialog

    root = tkinter.Tk()
    root.withdraw()
    root.attributes("-topmost", True)
    try:
        chosen = filedialog.askdirectory(
            parent=root, initialdir=str(initial if initial.exists() else Path.home()),
            title=f"{APP_NAME} : dossier des fichiers préparés", mustexist=False,
        )
    finally:
        root.destroy()
    return Path(chosen) if chosen else None


# ---- processing --------------------------------------------------------------
def _safe_name(raw: str) -> str:
    """Keep only the file name, without any folder part."""
    name = Path(raw.replace("\\", "/")).name.strip()
    return name if name not in ("", ".", "..") else "fichier"


def _unused_name(name: str, out_dir: Path) -> str:
    """Rename `video.mp4` to `video-2.mp4` and so on if its outputs already exist.

    Two files with the same name (from different folders, or a phone that
    numbers its files the same way) would otherwise overwrite each other's
    prepared versions without warning.
    """
    stem, ext = Path(name).stem, Path(name).suffix
    video, still = VIDEO_PRESETS["status"].name, STILL_PRESETS["still"].name

    def taken(c: str) -> bool:
        return ((out_dir / f"{c}_{video}.mp4").exists()
                or (out_dir / f"{c}_{still}.mp4").exists()
                or any(out_dir.glob(f"{glob_escape(c)}_{video}_part*.mp4")))

    candidate, n = stem, 1
    while taken(candidate):
        n += 1
        candidate = f"{stem}-{n}"
    return candidate + ext


def _output_entry(report: dict) -> dict:
    s = report["summary"]
    name = Path(report["output"]).name
    return {
        "name": name,
        "url": "/media/" + quote(name),
        "width": s["width"],
        "height": s["height"],
        "duration_s": s["duration_s"],
        "video_kbps": s["video_kbps"],
        "size_bytes": s["size_bytes"],
        "has_audio": s["has_audio"],
    }


def process_file(src: Path, out_dir: Path) -> dict:
    """Prepare one file and describe the result for the page."""
    ext = src.suffix.lower()
    if ext in IMAGE_EXT:
        report = prepare_still(src, out_dir, STILL_PRESETS["still"])
        return {"kind": "photo", "outputs": [_output_entry(report)], "warnings": []}
    if ext in VIDEO_EXT:
        reports = prepare_video(src, out_dir, VIDEO_PRESETS["status"])
        warnings = reports[0]["warnings"] if reports else []
        return {"kind": "video", "outputs": [_output_entry(r) for r in reports],
                "warnings": warnings}
    raise ValueError("Format non pris en charge")


def open_folder(path: Path) -> None:
    path.mkdir(parents=True, exist_ok=True)
    if sys.platform.startswith("win"):
        os.startfile(path)  # noqa: S606 - local folder chosen by the user
    elif sys.platform == "darwin":
        subprocess.Popen(["open", str(path)])
    else:
        subprocess.Popen(["xdg-open", str(path)])


# ---- HTTP --------------------------------------------------------------------
class StatClairServer(ThreadingHTTPServer):
    daemon_threads = True

    def __init__(self, address, out_dir: Path, remember: bool):
        super().__init__(address, Handler)
        self.out_dir = out_dir.resolve()
        self.remember = remember  # save the folder chosen in the page
        self.encode_lock = threading.Lock()  # one encode at a time: ffmpeg uses all cores
        self.dialog_lock = threading.Lock()
        # pages connected to /api/alive, so that the desktop app knows when to stop
        self.pages = 0
        self.pages_lock = threading.Lock()
        self.ever_connected = False
        self.last_page_seen = time.monotonic()
        self.stopping = threading.Event()

    def page_count(self) -> int:
        with self.pages_lock:
            return self.pages


class Handler(BaseHTTPRequestHandler):
    server_version = APP_NAME
    server: StatClairServer

    def log_message(self, fmt, *args):  # keep the terminal quiet
        pass

    def _send_json(self, status: int, data: dict) -> None:
        body = json.dumps(data).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _local_request(self) -> bool:
        """Refuse requests coming from another site open in the browser."""
        host = (self.headers.get("Host") or "").split(":")[0]
        if host not in ("127.0.0.1", "localhost"):
            return False
        origin = self.headers.get("Origin")
        if origin:
            o = urlparse(origin)
            return o.hostname in ("127.0.0.1", "localhost") and o.port == self.server.server_port
        return True

    def _folder_info(self) -> dict:
        out = self.server.out_dir
        return {"out_dir": str(out), "crumbs": friendly_path(out)}

    # ---- routes --------------------------------------------------------------
    def do_GET(self):
        if not self._local_request():
            return self._send_json(403, {"error": "Requête refusée"})
        path = urlparse(self.path).path
        if path == "/":
            body = PAGE.read_bytes()
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)
        elif path == "/api/info":
            try:
                require_tools()
                tools = True
            except ToolMissing:
                tools = False
            self._send_json(200, {**self._folder_info(), "ffmpeg": tools})
        elif path == "/api/alive":
            self._keep_alive()
        elif path.startswith("/media/"):
            self._send_media(unquote(path[len("/media/"):]))
        else:
            self._send_json(404, {"error": "Introuvable"})

    def do_POST(self):
        if not self._local_request():
            return self._send_json(403, {"error": "Requête refusée"})
        url = urlparse(self.path)
        if url.path == "/api/open":
            try:
                open_folder(self.server.out_dir)
            except OSError as exc:
                return self._send_json(500, {"error": f"Impossible d'ouvrir le dossier : {exc}"})
            return self._send_json(200, {"ok": True})
        if url.path == "/api/folder":
            return self._change_folder()
        if url.path == "/api/prepare":
            return self._prepare(url)
        self._send_json(404, {"error": "Introuvable"})

    def _change_folder(self) -> None:
        if not self.server.dialog_lock.acquire(blocking=False):
            return self._send_json(409, {"error": "Le sélecteur de dossier est déjà ouvert."})
        try:
            chosen = choose_folder(self.server.out_dir)
        except Exception:  # tkinter missing or no display
            return self._send_json(501, {"error": "Le sélecteur de dossier n'est pas disponible "
                                                  "sur ce PC. Utilisez l'option -o au lancement."})
        finally:
            self.server.dialog_lock.release()
        if chosen is None:
            return self._send_json(200, {**self._folder_info(), "changed": False})
        try:
            chosen.mkdir(parents=True, exist_ok=True)
        except OSError:
            return self._send_json(400, {"error": "Ce dossier n'est pas accessible en écriture."})
        self.server.out_dir = chosen.resolve()
        if self.server.remember:
            try:
                save_out_dir(self.server.out_dir)
            except OSError:
                pass  # still used for this session
        self._send_json(200, {**self._folder_info(), "changed": True})

    def _prepare(self, url) -> None:
        name = _safe_name(parse_qs(url.query).get("name", ["fichier"])[0])
        ext = Path(name).suffix.lower()
        try:
            length = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            self.close_connection = True  # unknown body size: the request cannot be read
            return self._send_json(400, {"error": "Requête invalide."})
        if ext not in IMAGE_EXT | VIDEO_EXT:
            self._drain(length)
            return self._send_json(415, {"error": "Format non pris en charge. Photos : JPG, "
                                                  "PNG, WebP. Vidéos : MP4, MOV, MKV, WebM, 3GP."})
        if length <= 0 or length > MAX_UPLOAD:
            self._drain(length)
            return self._send_json(413, {"error": "Fichier vide ou trop volumineux (4 Go au plus)."})
        with tempfile.TemporaryDirectory(prefix="statclair-") as tmp:
            src = Path(tmp) / name
            remaining = length
            with src.open("wb") as fh:
                while remaining:
                    chunk = self.rfile.read(min(_CHUNK, remaining))
                    if not chunk:
                        break
                    fh.write(chunk)
                    remaining -= len(chunk)
            if remaining:
                return self._send_json(400, {"error": "Envoi interrompu. Réessayez."})
            try:
                with self.server.encode_lock:
                    # name chosen under the lock: two windows may send the same one at once
                    out_dir = self.server.out_dir
                    src = src.rename(src.with_name(_unused_name(name, out_dir)))
                    result = process_file(src, out_dir)
            except ToolMissing:
                return self._send_json(500, {"error": "FFmpeg est introuvable. Installez-le, "
                                                      "puis relancez StatClair."})
            except subprocess.CalledProcessError:
                return self._send_json(500, {"error": "Ce fichier n'a pas pu être converti. "
                                                      "Il est peut-être endommagé."})
            except (OSError, ValueError) as exc:
                return self._send_json(500, {"error": str(exc)})
        self._send_json(200, result)

    def _keep_alive(self) -> None:
        """Hold a connection open for as long as the page is shown (server-sent events)."""
        srv = self.server
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream")
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        with srv.pages_lock:
            srv.pages += 1
            srv.ever_connected = True
        try:
            while not srv.stopping.is_set():
                self.wfile.write(b": ping\n\n")  # fails once the page is gone
                self.wfile.flush()
                srv.stopping.wait(ALIVE_PING_S)
        except OSError:
            pass
        finally:
            with srv.pages_lock:
                srv.pages -= 1
                srv.last_page_seen = time.monotonic()
            self.close_connection = True

    def _drain(self, length: int) -> None:
        while length > 0:
            chunk = self.rfile.read(min(_CHUNK, length))
            if not chunk:
                break
            length -= len(chunk)

    def _send_media(self, name: str) -> None:
        out_dir = self.server.out_dir
        target = (out_dir / _safe_name(name)).resolve()
        # only the videos this tool produces: never pages or other files of the folder
        if (target.parent != out_dir or target.suffix.lower() != ".mp4"
                or not target.is_file()):
            return self._send_json(404, {"error": "Introuvable"})
        size = target.stat().st_size
        start, end = 0, size - 1
        rng = self.headers.get("Range")
        status = 200
        if rng and rng.startswith("bytes="):
            first, _, last = rng[6:].split(",")[0].partition("-")
            try:
                if first:
                    start = int(first)
                    end = int(last) if last else end
                elif last:
                    start = max(size - int(last), 0)
                end = min(end, size - 1)
                status = 206 if start <= end else 416
            except ValueError:
                status = 416
        if status == 416:
            self.send_response(416)
            self.send_header("Content-Range", f"bytes */{size}")
            self.end_headers()
            return
        self.send_response(status)
        self.send_header("Content-Type", "video/mp4")
        self.send_header("Accept-Ranges", "bytes")
        self.send_header("Content-Length", str(end - start + 1))
        if status == 206:
            self.send_header("Content-Range", f"bytes {start}-{end}/{size}")
        self.end_headers()
        with target.open("rb") as fh:
            fh.seek(start)
            remaining = end - start + 1
            try:
                while remaining:
                    chunk = fh.read(min(_CHUNK, remaining))
                    if not chunk:
                        break
                    self.wfile.write(chunk)
                    remaining -= len(chunk)
            except (BrokenPipeError, ConnectionResetError):
                pass  # the player stopped reading: normal when seeking


def make_server(out_dir: Path, port: int = 8765, remember: bool = False) -> StatClairServer:
    out_dir.mkdir(parents=True, exist_ok=True)
    try:
        return StatClairServer(("127.0.0.1", port), out_dir, remember)
    except OSError:
        return StatClairServer(("127.0.0.1", 0), out_dir, remember)  # port taken: any free one


def serve(out_dir: Path | None = None, port: int = 8765, open_browser: bool = True) -> None:
    # a folder given on the command line is used for this session only
    server = make_server(out_dir or default_out_dir(), port, remember=out_dir is None)
    url = f"http://127.0.0.1:{server.server_port}/"
    print(f"{APP_NAME}  {url}")
    print(f"Fichiers préparés : {server.out_dir}")
    print("Ctrl+C pour arrêter.")
    if open_browser:
        threading.Timer(0.3, webbrowser.open, args=(url,)).start()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
