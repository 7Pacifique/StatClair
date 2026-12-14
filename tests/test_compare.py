import shutil
import subprocess

from statclair.cli import main
from statclair.compare import compare_files


def test_identical_file(photo, tmp_path):
    copy = tmp_path / "copy.jpg"
    shutil.copyfile(photo, copy)
    assert compare_files(photo, copy)["verdict"] == "IDENTICAL_FILE"


def test_different_image(photo, tmp_path):
    from PIL import Image

    other = tmp_path / "other.jpg"
    Image.open(photo).save(other, "JPEG", quality=40)
    result = compare_files(photo, other)
    assert result["verdict"] == "DIFFERENT"
    assert "jpeg_quality" in result["differences"]


def test_identical_stream_after_remux(clip, tmp_path):
    remux = tmp_path / "remux.mp4"
    subprocess.run(
        ["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-i", str(clip),
         "-map", "0:v:0", "-c", "copy", "-map_metadata", "-1", str(remux)],
        check=True,
    )
    assert compare_files(clip, remux)["verdict"] in ("IDENTICAL_STREAM", "IDENTICAL_FILE")


def test_cli_variants_writes_three_files(photo, tmp_path, capsys):
    out = tmp_path / "v"
    assert main(["variants", str(photo), "-o", str(out)]) == 0
    names = sorted(p.name for p in out.iterdir())
    assert names == ["photo_V1_status.jpg", "photo_V2_light.jpg", "photo_V3_original.jpg"]
