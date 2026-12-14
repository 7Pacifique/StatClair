import subprocess
from pathlib import Path

from statclair.cli import main
from statclair.quality import describe, measure_quality


def test_identical_files_score_perfect(photo):
    r = measure_quality(photo, photo)
    assert r["ssim"] == 1.0
    assert r["psnr_db"] > 90


def test_lower_quality_scores_lower(photo, tmp_path):
    from PIL import Image

    worse = tmp_path / "worse.jpg"
    Image.open(photo).save(worse, "JPEG", quality=20)
    r = measure_quality(photo, worse)
    assert 0.5 < r["ssim"] < 1.0


def test_video_quality_with_different_fps_and_size(clip, tmp_path):
    out = tmp_path / "small.mp4"
    subprocess.run(
        ["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-i", str(clip),
         "-vf", "fps=30,scale=640:360", "-c:v", "libx264", "-crf", "18", "-an",
         str(out)],
        check=True,
    )
    r = measure_quality(clip, out)
    assert r["compared_at"] == "640x360"
    assert r["ssim"] > 0.9


def test_describe_scale():
    assert describe(0.999) == "visually identical"
    assert describe(0.85) == "strong degradation"


def test_cli_quality(photo, capsys):
    assert main(["quality", str(photo), str(photo)]) == 0
    assert "SSIM 1.0000" in capsys.readouterr().out


def test_cli_variants_video_ladder(clip, tmp_path):
    out = tmp_path / "v"
    assert main(["variants", str(clip), "-o", str(out)]) == 0
    names = sorted(p.name for p in out.iterdir())
    assert names == [
        "clip_V1_app-like.mp4", "clip_V2_status.mp4",
        "clip_V3_status-hq.mp4", "clip_V4_original.mp4",
    ]



def test_one_frame_shift_is_detected_and_corrected(clip, tmp_path):
    shifted = tmp_path / "shifted.mp4"
    subprocess.run(
        ["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-i", str(clip),
         "-vf", "trim=start_frame=1,setpts=PTS-STARTPTS", "-an",
         "-c:v", "libx264", "-crf", "12", "-preset", "veryfast", str(shifted)],
        check=True,
    )
    r = measure_quality(clip, shifted)
    assert r["frame_shift"] == 1
    assert r["psnr_db"] > 35  # about 20 dB if the shift were not corrected
    assert "warning" not in r


def test_unshifted_video_keeps_zero_shift(clip, tmp_path):
    same = tmp_path / "same.mp4"
    subprocess.run(
        ["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-i", str(clip),
         "-an", "-c:v", "libx264", "-crf", "12", "-preset", "veryfast", str(same)],
        check=True,
    )
    assert measure_quality(clip, same)["frame_shift"] == 0


def test_photo_against_its_static_video(photo, tmp_path):
    from statclair.presets import STILL_PRESETS
    from statclair.video import prepare_still

    report = prepare_still(photo, tmp_path / "out", STILL_PRESETS["still"])
    r = measure_quality(photo, Path(report["output"]))
    assert r["ssim"] > 0.95
    assert "warning" not in r
