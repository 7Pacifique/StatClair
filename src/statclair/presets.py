"""Presets for WhatsApp status preparation.

Presets are plain data. The values marked "observed" come from files produced
by PureStatus and delivered unchanged by the WhatsApp status pipeline (see
benchmarks/OBSERVATIONS.md). Everything else is a starting point to be
calibrated with the benchmark protocol.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class PhotoPreset:
    name: str
    description: str
    max_side: int | None  # target length of the long side in px, None = keep size
    upscale: bool  # enlarge images smaller than max_side
    jpeg_quality: int
    progressive: bool = True
    subsampling: str = "4:2:0"
    to_srgb: bool = True  # convert embedded ICC profile to sRGB
    strip_metadata: bool = True  # drop EXIF and ICC after conversion


@dataclass(frozen=True)
class VideoPreset:
    name: str
    description: str
    width: int  # short side in px: width of a vertical video, height of a horizontal one
    allow_upscale: bool
    max_fps: float
    crf: int
    maxrate_kbps: int
    audio_kbps: int = 128
    x264_preset: str = "medium"
    profile: str = "high"
    level: str = "4.0"
    segment_seconds: float | None = 29.5  # max length of one part, None = no split
    target_kbps: int | None = None  # average bitrate mode; None = quality mode (CRF)
    # Busy footage: if an encode at `width` reaches busy_threshold x maxrate_kbps,
    # the bitrate ceiling is what limits quality, so the clip is encoded again with
    # this smaller short side, which spends the same bits on fewer pixels.
    busy_width: int | None = None
    busy_threshold: float = 0.9


@dataclass(frozen=True)
class StillPreset:
    """A photo turned into a short static video."""

    name: str
    description: str
    width: int  # short side in px, as for VideoPreset
    seconds: float
    fps: int
    crf: int


PHOTO_PRESETS: dict[str, PhotoPreset] = {
    "status": PhotoPreset(
        name="status",
        description=(
            "Replica of the PureStatus photo output (observed): long side 3840 px, "
            "JPEG quality 80, progressive, no metadata. Upscales small images."
        ),
        max_side=3840,
        upscale=True,
        jpeg_quality=80,
    ),
    "light": PhotoPreset(
        name="light",
        description=(
            "Lighter candidate (to calibrate): long side 1440 px, JPEG quality 90, "
            "no upscaling."
        ),
        max_side=1440,
        upscale=False,
        jpeg_quality=90,
    ),
}

VIDEO_PRESETS: dict[str, VideoPreset] = {
    "app-like": VideoPreset(
        name="app-like",
        description=(
            "Close to the PureStatus video output (observed): short side 1080 px, about "
            "0.5 Mb/s. Very low bitrate: visibly degrades real motion footage, "
            "kept only as a benchmark reference."
        ),
        width=1080,
        allow_upscale=False,
        max_fps=30.0,
        crf=23,
        maxrate_kbps=700,
    ),
    "status": VideoPreset(
        name="status",
        description=(
            "Default: H.264 High, short side 1080 px, or 720 px when the clip is busy "
            "enough to reach the ceiling, at most 750 kb/s, AAC 128 kb/s, clips cut "
            "under 30 s. WhatsApp once kept 1023 kb/s unchanged, but later re-encoded a "
            "clip at about 890 kb/s to 360x640 while one at 834 kb/s went through: 750 "
            "leaves a safety margin. Resolution does not matter: 1280x720 and 1920x1080 "
            "at about 0.5 Mb/s were kept unchanged."
        ),
        width=1080,
        busy_width=720,
        allow_upscale=False,
        max_fps=30.0,
        crf=20,
        maxrate_kbps=750,
    ),
    "status-hq": VideoPreset(
        name="status-hq",
        description=(
            "Higher quality (short side 1080 px, 6 Mb/s ceiling). WhatsApp is expected to re-encode "
            "it to its own standard version; kept as a benchmark reference."
        ),
        width=1080,
        allow_upscale=False,
        max_fps=30.0,
        crf=18,
        maxrate_kbps=6000,
    ),
}

STILL_PRESETS: dict[str, StillPreset] = {
    "still": StillPreset(
        name="still",
        description=(
            "Photo as a 5 s static video, short side 1080 px, 25 fps, CRF 22: about 0.35 to "
            "0.6 Mb/s. The status pipeline kept the stream unchanged in two tests."
        ),
        width=1080,
        seconds=5.0,
        fps=25,
        crf=22,
    ),
}
