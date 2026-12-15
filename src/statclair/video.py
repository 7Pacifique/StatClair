"""Video preparation with FFmpeg."""

from __future__ import annotations

import os
import re
import tempfile
from dataclasses import replace
from pathlib import Path

from .image import prepare_still_frame
from .presets import StillPreset, VideoPreset
from .probe import probe_video, require_tools, run_tool

_HDR_TRANSFERS = {"smpte2084", "arib-std-b67"}

_BT709_TAGS = [
    "-colorspace", "bt709", "-color_primaries", "bt709",
    "-color_trc", "bt709", "-color_range", "tv",
]


def _input_matrix(info: dict) -> str | None:
    """Colour matrix to assume for a source that does not declare one.

    Screen recordings and edited videos often carry no colour tags. FFmpeg then
    assumes BT.601 and converts to BT.709, which shifts colours and adds noise
    that x264 turns into horizontal streaks on flat dark areas. Players assume
    BT.709 for HD content, so do the same; None keeps FFmpeg's own choice.
    """
    if info.get("color_space") not in (None, "", "unknown", "unspecified"):
        return None
    w, h = info.get("width") or 0, info.get("height") or 0
    return "bt709" if max(w, h) >= 1280 or min(w, h) >= 720 else None


def _scale_expr(short_side: int, allow_upscale: bool, in_matrix: str | None = None) -> str:
    """scale filter: fixed short side, even dimensions, BT.709 limited range output.

    The short side is the width of a vertical video and the height of a
    horizontal one, so 720 gives 720x1280 or 1280x720. WhatsApp leaves both
    untouched under its bitrate threshold, whatever the resolution.
    """
    if allow_upscale:
        side = str(short_side)
    else:
        # never enlarge, keep it even; commas are escaped for the filtergraph
        side = f"trunc(min({short_side}\\,min(iw\\,ih))/2)*2"
    # -2: the other side follows the aspect ratio, rounded to an even number
    w = f"'if(gt(iw\\,ih)\\,-2\\,{side})'"
    h = f"'if(gt(iw\\,ih)\\,{side}\\,-2)'"
    src = f":in_color_matrix={in_matrix}" if in_matrix else ""
    return f"scale=w={w}:h={h}:flags=lanczos{src}:out_color_matrix=bt709:out_range=tv"


def build_video_command(
    src: Path,
    dst: Path,
    preset: VideoPreset,
    info: dict,
    start: float = 0.0,
    length: float | None = None,
    two_pass: tuple[int, str] | None = None,
) -> list[str]:
    """FFmpeg command for one output file (a whole clip or one part of it).

    two_pass: (1 or 2, log file prefix) for an encode that aims at
    preset.target_kbps. Pass 1 only analyses the video and writes nothing else.
    """
    analysis = two_pass is not None and two_pass[0] == 1
    filters = []
    if info["fps"] and info["fps"] > preset.max_fps * 1.01:
        filters.append(f"fps={preset.max_fps}")
    filters.append(_scale_expr(preset.width, preset.allow_upscale, _input_matrix(info)))
    filters.append("format=yuv420p")

    cmd = ["ffmpeg", "-hide_banner", "-loglevel", "error", "-y"]
    if start > 0:
        cmd += ["-ss", f"{start:.3f}"]  # before -i: accurate seek when re-encoding
    cmd += ["-i", str(src)]
    if length is not None:
        cmd += ["-t", f"{length:.3f}"]
    cmd += ["-map", "0:v:0"] if analysis else ["-map", "0:v:0", "-map", "0:a:0?"]
    cmd += [
        "-vf", ",".join(filters),
        "-c:v", "libx264", "-preset", preset.x264_preset,
        "-profile:v", preset.profile, "-level:v", preset.level,
        "-pix_fmt", "yuv420p",
        *(
            ["-b:v", f"{preset.target_kbps}k"]
            if preset.target_kbps
            else ["-crf", str(preset.crf)]
        ),
        "-maxrate", f"{preset.maxrate_kbps}k",
        "-bufsize", f"{preset.maxrate_kbps * 2}k",
    ]
    if two_pass is not None:
        cmd += ["-pass", str(two_pass[0]), "-passlogfile", two_pass[1]]
    if analysis:
        return cmd + ["-f", "null", os.devnull]
    cmd += [
        *_BT709_TAGS,
        "-map_metadata", "-1",
        "-c:a", "aac", "-b:a", f"{preset.audio_kbps}k", "-ar", "44100", "-ac", "2",
        "-movflags", "+faststart",
        str(dst),
    ]
    return cmd


def plan_parts(duration: float, max_seconds: float | None) -> list[tuple[float, float | None]]:
    """Split a duration into equal parts, each at most max_seconds long.

    Returns (start, length) pairs. The last part has length None (until the end),
    so that no frame is lost to rounding. A single part means no split.
    """
    if not max_seconds or duration <= max_seconds:
        return [(0.0, None)]
    count = -(-duration // max_seconds)  # ceiling division
    count = int(count)
    part = duration / count
    return [
        (i * part, part if i < count - 1 else None) for i in range(count)
    ]


def prepare_video(src: Path, out_dir: Path, preset: VideoPreset) -> list[dict]:
    """Transcode src. Returns one report per output file (several if split)."""
    require_tools()
    out_dir.mkdir(parents=True, exist_ok=True)
    info = probe_video(src)
    warnings = []
    if info["color_transfer"] in _HDR_TRANSFERS:
        warnings.append(
            "HDR source detected: no tone mapping is applied, colors may look flat"
        )

    parts = plan_parts(info["duration_s"], preset.segment_seconds)
    stem = f"{src.stem}_{preset.name}"
    _remove_outputs(out_dir, stem)

    reports = _encode_parts(src, out_dir, stem, parts, preset, info, warnings)
    if _is_busy(reports, preset, info):
        # the ceiling limits quality: same bits on fewer pixels look better
        first = max(r["summary"]["video_kbps"] or 0 for r in reports)
        smaller = replace(preset, width=preset.busy_width, busy_width=None)
        reports = _encode_parts(src, out_dir, stem, parts, smaller, info, warnings)
        note = (f"busy footage: {first} kb/s at short side {preset.width} px, "
                f"encoded again at {preset.busy_width} px")
        for r in reports:
            r["note"] = note
    return reports


def _remove_outputs(out_dir: Path, stem: str) -> None:
    """Delete what an earlier run wrote for this clip, whole or in parts.

    Otherwise parts of a split run would stay next to a newer single file (or
    the reverse) and could be published by mistake.
    """
    ours = re.compile(re.escape(stem) + r"(_part\d{3,})?\.mp4")
    for old in list(out_dir.iterdir()):
        if ours.fullmatch(old.name):
            old.unlink()


def _is_busy(reports: list[dict], preset: VideoPreset, info: dict) -> bool:
    """True when the first encode hit the ceiling and a smaller size would change it."""
    if not preset.busy_width or preset.target_kbps:
        return False
    short_in = min(info.get("width") or 0, info.get("height") or 0)
    if short_in and short_in <= preset.busy_width:
        return False  # already that small: a second encode would give the same file
    limit = preset.busy_threshold * preset.maxrate_kbps
    return any((r["summary"]["video_kbps"] or 0) >= limit for r in reports)


def _encode_parts(src, out_dir, stem, parts, preset, info, warnings) -> list[dict]:
    reports = []
    for index, (start, length) in enumerate(parts):
        name = f"{stem}.mp4" if len(parts) == 1 else f"{stem}_part{index:03d}.mp4"
        dst = out_dir / name
        if preset.target_kbps:
            # one pass only approximates a bitrate (far off on short, easy clips, and
            # differently from one machine to another); two passes hit it
            with tempfile.TemporaryDirectory(prefix="statclair-") as tmp:
                log = str(Path(tmp) / "x264")
                for n in (1, 2):
                    run_tool(build_video_command(src, dst, preset, info, start, length,
                                                 two_pass=(n, log)), check=True)
        else:
            run_tool(
                build_video_command(src, dst, preset, info, start, length), check=True
            )
        reports.append({
            "input": str(src),
            "output": str(dst),
            "summary": probe_video(dst),
            "warnings": warnings,
        })
    return reports


def prepare_still(src: Path, out_dir: Path, preset: StillPreset) -> dict:
    """Turn a photo into a short static video."""
    require_tools()
    out_dir.mkdir(parents=True, exist_ok=True)
    dst = out_dir / f"{src.stem}_{preset.name}.mp4"
    with tempfile.TemporaryDirectory() as tmp:
        frame = Path(tmp) / "frame.png"
        prepare_still_frame(src, frame)
        vf = _scale_expr(preset.width, allow_upscale=False) + ",format=yuv420p"
        cmd = [
            "ffmpeg", "-hide_banner", "-loglevel", "error", "-y",
            "-loop", "1", "-framerate", str(preset.fps), "-i", str(frame),
            "-t", str(preset.seconds),
            "-vf", vf,
            "-c:v", "libx264", "-preset", "slow", "-tune", "stillimage",
            "-profile:v", "high", "-level:v", "4.0", "-pix_fmt", "yuv420p",
            "-crf", str(preset.crf), "-r", str(preset.fps),
            *_BT709_TAGS,
            "-map_metadata", "-1", "-an",
            "-movflags", "+faststart", str(dst),
        ]
        run_tool(cmd, check=True)
    return {"input": str(src), "output": str(dst), "summary": probe_video(dst)}
