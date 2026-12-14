"""Objective quality measure: how much does a file differ from its reference?"""

from __future__ import annotations

import re
import subprocess
from pathlib import Path

from .compare import kind_of
from .probe import probe_video, require_tools, run_tool

_SCAN_SHIFTS = (-2, -1, 0, 1, 2)
_SCAN_FRAMES = 90

# ffprobe color_space tag -> swscale in_color_matrix name
_MATRICES = {
    "bt709": "bt709", "smpte170m": "smpte170m", "bt470bg": "bt601",
    "bt2020nc": "bt2020", "bt2020c": "bt2020", "fcc": "fcc", "smpte240m": "smpte240m",
}


def _matrices(dist_info: dict, ref_info: dict) -> tuple[str, str]:
    """Color matrix used to turn each video into RGB.

    A tagged file keeps its own matrix. An untagged one takes the other file's
    matrix, or BT.601 on both sides when neither is tagged: left to itself, ffmpeg
    guesses from the frame size, so a 720p reference and its 360p re-encode would
    be converted differently and identical pixels would score about 26 dB.
    """
    dist = _MATRICES.get(dist_info.get("color_space") or "")
    ref = _MATRICES.get(ref_info.get("color_space") or "")
    return (dist or ref or "bt601"), (ref or dist or "bt601")


def _run_filter(dist: Path, ref: Path, graph_tail: str, width: int, height: int,
                decimate_to: int | None, index_fps: float | None,
                shift: int = 0, limit: int | None = None,
                matrices: tuple[str, str] | None = None) -> str:
    """Run an ffmpeg metric filter and return its log output.

    The reference is brought to the size of the distorted file. Frames are paired
    by their order, not by their timestamps: a re-encode can move frames onto a
    regular time grid, and pairing by timestamp would then compare a frame with its
    neighbour (the score collapses). When the encode lowered the frame rate (for
    example 60 to 30 fps), the reference is decimated the same way first.
    `shift` moves the pairing by whole frames: dist frame i is compared with
    reference frame i + shift. `limit` stops after that many frames.
    `matrices` (dist, ref) fixes the YUV to RGB matrix of each side.
    Both sides are converted to RGB with their own color tags, so a legitimate
    change of color matrix (for example BT.601 to BT.709) does not count as damage.
    """
    ref_fps = f"fps={decimate_to}," if decimate_to else ""
    stamp = f"setpts=N/({index_fps})/TB," if index_fps else ""
    skip_dist = f"trim=start_frame={-shift}," if shift < 0 else ""
    skip_ref = f"trim=start_frame={shift}," if shift > 0 else ""
    to_rgb_d = to_rgb_r = "format=gbrp"
    if matrices:
        to_rgb_d = f"scale=in_color_matrix={matrices[0]},format=gbrp"
        to_rgb_r = f"scale=in_color_matrix={matrices[1]},format=gbrp"
    graph = (
        f"[0:v]{skip_dist}{stamp}{to_rgb_d}[d];"
        f"[1:v]{ref_fps}{skip_ref}scale={width}:{height}:flags=lanczos,"
        f"{stamp}{to_rgb_r}[r];"
        f"[d][r]{graph_tail}"
    )
    cmd = ["ffmpeg", "-hide_banner", "-i", str(dist), "-i", str(ref),
           "-lavfi", graph, "-an"]
    if limit:
        cmd += ["-frames:v", str(limit)]
    cmd += ["-f", "null", "-"]
    return run_tool(cmd, capture_output=True, text=True, check=True).stderr


def _last_float(pattern: str, text: str) -> float | None:
    matches = re.findall(pattern, text)
    if not matches:
        return None
    value = matches[-1]
    return float("inf") if value == "inf" else float(value)


def _psnr(log: str) -> float | None:
    return _last_float(r"average:([\d.]+|inf)", log)


def find_frame_shift(dist: Path, ref: Path, width: int, height: int,
                     decimate_to: int | None, index_fps: float | None,
                     matrices: tuple[str, str] | None = None) -> tuple[int, float]:
    """Find the whole-frame shift that best aligns dist with ref.

    Returns (shift, gain_db): the shift with the best PSNR over the first frames and
    how much it improves on the unshifted pairing. A re-encode can start one frame
    late or early, which makes every pair compare neighbouring frames and drags the
    score down whatever the bitrate.
    """
    scores: dict[int, float] = {}
    for shift in _SCAN_SHIFTS:
        try:
            log = _run_filter(dist, ref, "psnr", width, height, decimate_to,
                              index_fps, shift=shift, limit=_SCAN_FRAMES,
                              matrices=matrices)
        except subprocess.CalledProcessError:
            continue
        value = _psnr(log)
        if value is not None:
            scores[shift] = 100.0 if value == float("inf") else value
    if 0 not in scores:
        return 0, 0.0
    best = max(scores, key=scores.get)
    return best, scores[best] - scores[0]


def measure_quality(ref: Path, dist: Path) -> dict:
    """Return SSIM (1.0 = identical) and PSNR in dB of dist against ref."""
    require_tools()
    kinds = (kind_of(ref), kind_of(dist))
    still_check = kinds == ("image", "video")  # a photo against its static video
    if kinds[0] != kinds[1] and not still_check:
        raise ValueError("Both files must be of the same kind (image or video)")

    decimate_to: int | None = None
    index_fps: float | None = None
    shift = 0
    matrices: tuple[str, str] | None = None
    if still_check:
        info = probe_video(dist)
        width, height = info["width"], info["height"]
    elif kind_of(dist) == "video":
        info = probe_video(dist)
        ref_info = probe_video(ref)
        width, height = info["width"], info["height"]
        index_fps = info["fps"] or 30.0
        if ref_info["fps"] and info["fps"] and ref_info["fps"] > info["fps"] * 1.02:
            decimate_to = round(info["fps"])
        matrices = _matrices(info, ref_info)
        shift, gain = find_frame_shift(dist, ref, width, height, decimate_to, index_fps,
                                       matrices)
        if gain < 1.0:  # not worth moving the pairing for a small gain
            shift = 0
    else:
        out = run_tool(
            ["ffprobe", "-v", "error", "-select_streams", "v:0",
             "-show_entries", "stream=width,height", "-of", "csv=p=0", str(dist)],
            capture_output=True, text=True, check=True,
        ).stdout.strip()
        width, height = (int(x) for x in out.split(",")[:2])

    limit = 1 if still_check else None  # the photo is one frame: compare the first one
    ssim_log = _run_filter(dist, ref, "ssim", width, height, decimate_to, index_fps,
                           shift=shift, limit=limit, matrices=matrices)
    psnr_log = _run_filter(dist, ref, "psnr", width, height, decimate_to, index_fps,
                           shift=shift, limit=limit, matrices=matrices)
    result = {
        "ssim": _last_float(r"All:([\d.]+|inf)", ssim_log),
        "psnr_db": _psnr(psnr_log),
        "compared_at": f"{width}x{height}",
        "frame_shift": shift,
    }
    if kind_of(dist) == "video" and not still_check:
        expected = ref_info["frames"]
        if expected and decimate_to and ref_info["fps"]:
            expected = expected * info["fps"] / ref_info["fps"]
        if expected and info["frames"]:
            gap = max(abs(info["frames"] - expected) - abs(shift), 0) / info["frames"]
            if gap > 0.01:
                result["warning"] = (
                    f"Frame counts differ (reference about {expected:.0f}, processed "
                    f"{info['frames']}): frames are probably not paired correctly, so "
                    "these numbers can be too low."
                )
    return result


def describe(ssim: float | None) -> str:
    """Plain-language reading of an SSIM value (rough guide, not a standard)."""
    if ssim is None:
        return "unknown"
    if ssim >= 0.995:
        return "visually identical"
    if ssim >= 0.98:
        return "very good"
    if ssim >= 0.95:
        return "good, small losses visible when zooming"
    if ssim >= 0.90:
        return "visible degradation"
    return "strong degradation"
