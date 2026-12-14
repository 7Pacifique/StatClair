"""Photo preparation with Pillow."""

from __future__ import annotations

import io
from pathlib import Path

from PIL import Image, ImageCms, ImageOps

from .presets import PhotoPreset

# Standard IJG luminance quantization table (quality 50), natural order.
_IJG_LUMA = [
    16, 11, 10, 16, 24, 40, 51, 61, 12, 12, 14, 19, 26, 58, 60, 55,
    14, 13, 16, 24, 40, 57, 69, 56, 14, 17, 22, 29, 51, 87, 80, 62,
    18, 22, 37, 56, 68, 109, 103, 77, 24, 35, 55, 64, 81, 104, 113, 92,
    49, 64, 78, 87, 103, 121, 120, 101, 72, 92, 95, 98, 112, 100, 103, 99,
]


def estimate_jpeg_quality(im: Image.Image) -> tuple[int, int] | None:
    """Return (quality, distance) matching the luminance table, or None.

    A distance of 0 means the table is exactly the standard IJG table for that
    quality. A large distance means a non-standard table (the quality is then
    only a rough indication).
    """
    tables = getattr(im, "quantization", None)
    if not tables or 0 not in tables:
        return None
    luma = list(tables[0])
    if len(luma) != 64:
        return None
    best: tuple[int, int] | None = None
    for q in range(1, 101):
        scale = 5000 / q if q < 50 else 200 - 2 * q
        table = [max(1, min(255, int((v * scale + 50) // 100))) for v in _IJG_LUMA]
        dist = sum(abs(a - b) for a, b in zip(table, luma))
        if best is None or dist < best[1]:
            best = (q, dist)
    return best


def _to_srgb(im: Image.Image) -> tuple[Image.Image, str | None]:
    """Convert the image to sRGB. Returns (image, warning or None)."""
    icc = im.info.get("icc_profile")
    if im.mode != "RGB":
        im = im.convert("RGB")
    if not icc:
        return im, None
    try:
        src = ImageCms.ImageCmsProfile(io.BytesIO(icc))
        dst = ImageCms.createProfile("sRGB")
        converted = ImageCms.profileToProfile(
            im,
            src,
            dst,
            renderingIntent=ImageCms.Intent.PERCEPTUAL,
            outputMode="RGB",
        )
        return converted, None
    except (ImageCms.PyCMSError, OSError) as exc:
        return im, f"ICC conversion failed ({exc}); pixels kept as they are"


def _target_size(w: int, h: int, preset: PhotoPreset) -> tuple[int, int]:
    if not preset.max_side:
        return w, h
    scale = preset.max_side / max(w, h)
    if scale > 1 and not preset.upscale:
        return w, h
    return max(1, round(w * scale)), max(1, round(h * scale))


def optimize_photo(src: Path, dst: Path, preset: PhotoPreset) -> dict:
    """Write an optimized JPEG to dst and return a small report."""
    with Image.open(src) as opened:
        im = ImageOps.exif_transpose(opened)
        orig_size = im.size
        warning = None
        if preset.to_srgb:
            im, warning = _to_srgb(im)
        elif im.mode != "RGB":
            im = im.convert("RGB")

        new_size = _target_size(*im.size, preset)
        if new_size != im.size:
            im = im.resize(new_size, Image.LANCZOS)

        dst.parent.mkdir(parents=True, exist_ok=True)
        im.save(
            dst,
            "JPEG",
            quality=preset.jpeg_quality,
            progressive=preset.progressive,
            subsampling=preset.subsampling,
            optimize=True,
        )

    return {
        "input": str(src),
        "output": str(dst),
        "size_in": orig_size,
        "size_out": new_size,
        "bytes_in": src.stat().st_size,
        "bytes_out": dst.stat().st_size,
        "warning": warning,
    }


def prepare_still_frame(src: Path, dst_png: Path) -> None:
    """Write an oriented, sRGB PNG used as the source of a static video."""
    with Image.open(src) as opened:
        im = ImageOps.exif_transpose(opened)
        im, _ = _to_srgb(im)
        im.save(dst_png, "PNG")
