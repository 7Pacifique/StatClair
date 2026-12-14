import subprocess
from pathlib import Path

import pytest
from PIL import Image


@pytest.fixture
def photo(tmp_path) -> Path:
    """A 1200x1600 gradient JPEG without metadata."""
    im = Image.linear_gradient("L").resize((1200, 1600)).convert("RGB")
    path = tmp_path / "photo.jpg"
    im.save(path, "JPEG", quality=95)
    return path


@pytest.fixture
def clip(tmp_path) -> Path:
    """A 4 s 1280x720 60 fps clip with audio."""
    path = tmp_path / "clip.mp4"
    subprocess.run(
        [
            "ffmpeg", "-hide_banner", "-loglevel", "error", "-y",
            "-f", "lavfi", "-i", "testsrc2=size=1280x720:rate=60:duration=4",
            "-f", "lavfi", "-i", "sine=frequency=440:duration=4",
            "-c:v", "libx264", "-preset", "ultrafast", "-c:a", "aac", "-shortest",
            str(path),
        ],
        check=True,
    )
    return path
