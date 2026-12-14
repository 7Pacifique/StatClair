"""Benchmark helper: did WhatsApp change the file we gave it?

Usage idea: publish a prepared file as a status, retrieve the copy from a second
WhatsApp account, then compare both files here.
"""

from __future__ import annotations

import hashlib
from pathlib import Path

from PIL import Image

from .image import estimate_jpeg_quality
from .probe import probe_video, video_stream_md5

IMAGE_EXT = {".jpg", ".jpeg", ".png", ".webp"}
VIDEO_EXT = {".mp4", ".mov", ".m4v", ".mkv", ".webm", ".3gp"}


def file_md5(path: Path) -> str:
    digest = hashlib.md5()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def kind_of(path: Path) -> str:
    ext = path.suffix.lower()
    if ext in IMAGE_EXT:
        return "image"
    if ext in VIDEO_EXT:
        return "video"
    raise ValueError(f"Unsupported file type: {path.name}")


def _image_facts(path: Path) -> dict:
    with Image.open(path) as im:
        quality = estimate_jpeg_quality(im) if im.format == "JPEG" else None
        return {
            "size": f"{im.width}x{im.height}",
            "format": im.format,
            "jpeg_quality": quality[0] if quality else None,
            "quality_table_distance": quality[1] if quality else None,
            "progressive": bool(im.info.get("progressive", 0)),
            "has_icc": "icc_profile" in im.info,
            "bytes": path.stat().st_size,
        }


def _video_facts(path: Path) -> dict:
    facts = probe_video(path)
    return {k: facts[k] for k in (
        "width", "height", "fps", "duration_s", "video_codec", "profile", "level",
        "pix_fmt", "video_kbps", "audio_codec", "audio_kbps", "size_bytes",
    )}


def compare_files(sent: Path, received: Path) -> dict:
    """Compare the file that was sent with the copy retrieved from the status."""
    kind = kind_of(sent)
    if kind_of(received) != kind:
        raise ValueError("Both files must be of the same kind (image or video)")

    result: dict = {"kind": kind}
    same_file = file_md5(sent) == file_md5(received)
    result["verdict"] = "IDENTICAL_FILE" if same_file else "DIFFERENT"

    if kind == "video":
        same_stream = video_stream_md5(sent) == video_stream_md5(received)
        if same_stream and not same_file:
            result["verdict"] = "IDENTICAL_STREAM"  # container or tags rewritten only
        facts_a, facts_b = _video_facts(sent), _video_facts(received)
    else:
        facts_a, facts_b = _image_facts(sent), _image_facts(received)

    result["sent"] = facts_a
    result["received"] = facts_b
    result["differences"] = {
        k: (facts_a[k], facts_b[k]) for k in facts_a if facts_a[k] != facts_b[k]
    }
    return result
