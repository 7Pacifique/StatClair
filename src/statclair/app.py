"""StatClair as a desktop app: its own window, and a shortcut to start it.

The window is Edge or Chrome in app mode (no tabs, no address bar) showing the
local interface, with its own browser profile. The local server stops once no
page of the interface is open any more.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import threading
import time
import urllib.request
import webbrowser
from pathlib import Path

from .ui import APP_NAME, config_path, default_out_dir, make_server

WINDOW_SIZE = "1180,820"


# ---- browser -----------------------------------------------------------------
def find_app_browser() -> str | None:
    """Path of a browser that has an app mode (Edge, Chrome, Chromium), if any."""
    candidates: list[str] = []
    if sys.platform == "win32":
        for env in ("ProgramFiles(x86)", "ProgramFiles", "LocalAppData"):
            root = os.environ.get(env)
            if root:
                candidates += [
                    os.path.join(root, "Microsoft", "Edge", "Application", "msedge.exe"),
                    os.path.join(root, "Google", "Chrome", "Application", "chrome.exe"),
                ]
    elif sys.platform == "darwin":
        candidates += [
            "/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge",
            "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
            "/Applications/Chromium.app/Contents/MacOS/Chromium",
        ]
    for path in candidates:
        if os.path.isfile(path):
            return path
    for name in ("microsoft-edge", "google-chrome", "chromium", "chromium-browser",
                 "msedge", "chrome"):
        found = shutil.which(name)
        if found:
            return found
    return None


def open_window(browser: str, url: str) -> subprocess.Popen:
    profile = config_path().parent / "app-profile"
    return subprocess.Popen([
        browser, f"--app={url}", f"--user-data-dir={profile}",
        f"--window-size={WINDOW_SIZE}", "--no-first-run", "--no-default-browser-check",
    ])


def running_url(port: int) -> str | None:
    """URL of a StatClair already serving on this port, else None."""
    url = f"http://127.0.0.1:{port}/"
    try:
        with urllib.request.urlopen(url + "api/info", timeout=1) as res:
            if "out_dir" in json.load(res):
                return url
    except (OSError, ValueError):
        pass
    return None


# ---- app ---------------------------------------------------------------------
NO_PAGE_GRACE_S = 6.0  # a page reload reconnects well within this
FIRST_PAGE_TIMEOUT_S = 90.0  # the window never showed up: give up


def _show(browser: str | None, url: str) -> None:
    if browser:
        open_window(browser, url)
    else:  # no app mode available: a normal browser tab
        webbrowser.open(url)


def wait_for_pages(server, poll: float = 0.5) -> None:
    """Return once no page has been connected for a moment, and nothing is encoding.

    The browser process cannot tell when the window closes: Edge may hand the
    window to a process already running, or stay in the background after it
    closes. The page itself holds a connection open (/api/alive) instead.
    """
    started = time.monotonic()
    while True:
        time.sleep(poll)
        if server.encode_lock.locked() or server.page_count():
            continue
        now = time.monotonic()
        if not server.ever_connected:
            if now - started > FIRST_PAGE_TIMEOUT_S:
                return
        elif now - server.last_page_seen > NO_PAGE_GRACE_S:
            return


def run_app(out_dir: Path | None = None, port: int = 8765) -> int:
    browser = find_app_browser()
    already = running_url(port)
    if already:  # one StatClair at a time: show the running one
        _show(browser, already)
        return 0

    server = make_server(out_dir or default_out_dir(), port, remember=out_dir is None)
    url = f"http://127.0.0.1:{server.server_port}/"
    print(f"{APP_NAME}  {url}  (s'arrête quand la fenêtre est fermée)")
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        _show(browser, url)
        wait_for_pages(server)
    except KeyboardInterrupt:
        pass
    finally:
        server.stopping.set()  # ends the open /api/alive connections
        server.shutdown()
        server.server_close()
    return 0


# ---- icon --------------------------------------------------------------------
def make_icon(folder: Path) -> tuple[Path, Path]:
    """Draw the StatClair ring; returns (.ico for Windows, .png for Linux)."""
    from PIL import Image, ImageDraw

    size, scale = 256, 4  # drawn large then reduced, for smooth edges
    big = size * scale
    img = Image.new("RGBA", (big, big), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    draw.rounded_rectangle((0, 0, big - 1, big - 1), radius=big // 5, fill=(14, 14, 14, 255))
    margin, width = big * 0.2, int(big * 0.085)
    box = (margin, margin, big - margin, big - margin)
    for start in range(-90, 270, 90):  # four segments, like the ring of the page
        draw.arc(box, start + 3, start + 87, fill=(37, 211, 102, 255), width=width)
    img = img.resize((size, size), Image.LANCZOS)

    folder.mkdir(parents=True, exist_ok=True)
    ico, png = folder / "statclair.ico", folder / "statclair.png"
    img.save(ico, sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128),
                         (256, 256)])
    img.save(png)
    return ico, png


# ---- shortcut ----------------------------------------------------------------
def _gui_python() -> str:
    """The interpreter to start the app with: pythonw on Windows (no console)."""
    exe = Path(sys.executable)
    if sys.platform == "win32":
        pythonw = exe.with_name("pythonw.exe")
        if pythonw.is_file():
            return str(pythonw)
    return str(exe)


_PS_SHORTCUT = r"""
$shell = New-Object -ComObject WScript.Shell
foreach ($folder in @([Environment]::GetFolderPath('Desktop'),
                      [Environment]::GetFolderPath('Programs'))) {
  $link = $shell.CreateShortcut((Join-Path $folder 'StatClair.lnk'))
  $link.TargetPath = $env:SC_TARGET
  $link.Arguments = '-m statclair app'
  $link.WorkingDirectory = $env:USERPROFILE
  $link.IconLocation = "$($env:SC_ICON),0"
  $link.Description = 'StatClair'
  $link.Save()
  Write-Output (Join-Path $folder 'StatClair.lnk')
}
"""


def create_shortcut() -> list[Path]:
    """Desktop and start-menu shortcut on Windows, launcher entry on Linux."""
    ico, png = make_icon(config_path().parent)
    if sys.platform == "win32":
        env = {**os.environ, "SC_TARGET": _gui_python(), "SC_ICON": str(ico)}
        out = subprocess.run(
            ["powershell", "-NoProfile", "-NonInteractive", "-Command", _PS_SHORTCUT],
            env=env, capture_output=True, text=True, check=True,
        ).stdout
        return [Path(line) for line in out.splitlines() if line.strip()]
    if sys.platform.startswith("linux"):
        entry = (
            "[Desktop Entry]\nType=Application\nName=StatClair\n"
            "Comment=Photos et vidéos nettes dans le statut WhatsApp\n"
            f'Exec="{_gui_python()}" -m statclair app\nIcon={png}\nTerminal=false\n'
            "Categories=AudioVideo;Video;\n"
        )
        written = []
        apps = Path.home() / ".local" / "share" / "applications"
        for folder in (apps, Path.home() / "Desktop"):
            if folder == apps or folder.is_dir():
                folder.mkdir(parents=True, exist_ok=True)
                path = folder / "statclair.desktop"
                path.write_text(entry, encoding="utf-8")
                path.chmod(0o755)
                written.append(path)
        return written
    raise OSError("Raccourci non pris en charge sur ce système : lancez `statclair app`.")
