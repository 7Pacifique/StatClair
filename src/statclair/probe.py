"""ffprobe / ffmpeg helpers."""

from __future__ import annotations

import json
import shutil
import subprocess
import sys
from pathlib import Path


class ToolMissing(RuntimeError):
    pass


def run_tool(cmd: list[str], **kwargs) -> subprocess.CompletedProcess:
    """subprocess.run for ffmpeg and ffprobe.

    Started from the desktop shortcut, StatClair runs without a console
    (pythonw): Windows would then open a console window for every ffmpeg call.
    In a terminal, ffmpeg keeps the terminal so its error messages stay visible.
    """
    if sys.platform == "win32" and sys.stdout is None:
        kwargs.setdefault("creationflags", subprocess.CREATE_NO_WINDOW)
    return subprocess.run(cmd, **kwargs)


def require_tools() -> None:
    for tool in ("ffmpeg", "ffprobe"):
        if shutil.which(tool) is None:
            raise ToolMissing(f"{tool} not found in PATH. Install FFmpeg first.")


def _fraction(text: str | None) -> float:
    if not text or "/" not in text:
        return 0.0
    num, den = text.split("/", 1)
    try:
        return float(num) / float(den) if float(den) else 0.0
    except ValueError:
        return 0.0


def probe_video(path: Path) -> dict:
    """Return a flat summary of the first video stream and the first audio stream."""
    require_tools()
    out = run_tool(
        [
            "ffprobe", "-v", "error", "-show_format", "-show_streams",
            "-of", "json", str(path),
        ],
        capture_output=True, text=True, check=True,
    ).stdout
    data = json.loads(out)
    streams = data.get("streams", [])
    video = next((s for s in streams if s.get("codec_type") == "video"), None)
    audio = next((s for s in streams if s.get("codec_type") == "audio"), None)
    fmt = data.get("format", {})
    if video is None:
        raise ValueError(f"No video stream in {path}")

    def num(value, cast=float, default=0):
        try:
            return cast(value)
        except (TypeError, ValueError):
            return default

    return {
        "container": fmt.get("format_name"),
        "duration_s": round(num(fmt.get("duration")), 3),
        "size_bytes": num(fmt.get("size"), int),
        "total_kbps": round(num(fmt.get("bit_rate")) / 1000, 1),
        "video_codec": video.get("codec_name"),
        "profile": video.get("profile"),
        "level": video.get("level"),
        "width": video.get("width"),
        "height": video.get("height"),
        "pix_fmt": video.get("pix_fmt"),
        "fps": round(_fraction(video.get("avg_frame_rate")), 3),
        "video_kbps": round(num(video.get("bit_rate")) / 1000, 1),
        "frames": num(video.get("nb_frames"), int),
        "color_space": video.get("color_space"),
        "color_transfer": video.get("color_transfer"),
        "color_range": video.get("color_range"),
        "audio_codec": audio.get("codec_name") if audio else None,
        "audio_kbps": round(num(audio.get("bit_rate")) / 1000, 1) if audio else None,
        "has_audio": audio is not None,
    }


def video_stream_md5(path: Path) -> str:
    """MD5 of the video packets, independent of container and metadata."""
    require_tools()
    out = run_tool(
        ["ffmpeg", "-v", "error", "-i", str(path), "-map", "0:v:0",
         "-c", "copy", "-f", "md5", "-"],
        capture_output=True, text=True, check=True,
    ).stdout.strip()
    return out.removeprefix("MD5=")
