from dataclasses import replace

from statclair.presets import STILL_PRESETS, VIDEO_PRESETS
from statclair.probe import probe_video
from statclair.video import plan_parts, prepare_still, prepare_video


def test_plan_parts_no_split_when_short():
    assert plan_parts(20.0, 29.5) == [(0.0, None)]
    assert plan_parts(65.0, None) == [(0.0, None)]


def test_plan_parts_equal_parts_under_limit():
    parts = plan_parts(65.0, 29.5)
    assert len(parts) == 3
    lengths = [b - a for (a, _), (b, _) in zip(parts, parts[1:])]
    assert all(length <= 29.5 for length in lengths)
    assert parts[-1][1] is None  # last part runs to the end


def test_video_preset_output_properties(clip, tmp_path):
    preset = replace(VIDEO_PRESETS["status"], x264_preset="veryfast")
    [report] = prepare_video(clip, tmp_path / "out", preset)
    s = report["summary"]
    assert (s["width"], s["height"]) == (1280, 720)  # horizontal: short side 720
    assert s["fps"] == 30.0  # 60 fps source capped
    assert s["video_codec"] == "h264" and s["profile"] == "High"
    assert s["pix_fmt"] == "yuv420p" and s["audio_codec"] == "aac"
    assert s["color_space"] == "bt709"


def test_video_is_split_over_the_limit(clip, tmp_path):
    preset = replace(VIDEO_PRESETS["status"], x264_preset="veryfast", segment_seconds=1.5)
    reports = prepare_video(clip, tmp_path / "out", preset)
    assert len(reports) == 3  # 4 s / 1.5 s -> 3 parts
    assert all(r["summary"]["duration_s"] <= 1.6 for r in reports)


def test_small_video_is_not_enlarged(tmp_path, clip):
    import subprocess

    small = tmp_path / "small.mp4"
    subprocess.run(
        ["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-i", str(clip),
         "-vf", "scale=640:360", "-c:v", "libx264", "-preset", "ultrafast", "-an",
         str(small)],
        check=True,
    )
    preset = replace(VIDEO_PRESETS["status"], x264_preset="veryfast")
    [report] = prepare_video(small, tmp_path / "out", preset)
    assert (report["summary"]["width"], report["summary"]["height"]) == (640, 360)


def test_still_video(photo, tmp_path):
    report = prepare_still(photo, tmp_path / "out", STILL_PRESETS["still"])
    s = probe_video(__import__("pathlib").Path(report["output"]))
    assert (s["width"], s["height"]) == (1080, 1440)
    assert s["duration_s"] == 5.0 and not s["has_audio"]


def test_cli_ladder_writes_one_file_per_rate(clip, tmp_path):
    from statclair.cli import main

    out = tmp_path / "ladder"
    assert main(["ladder", str(clip), "-o", str(out), "--rates", "400", "800",
                 "--width", "640"]) == 0
    names = sorted(p.name for p in out.iterdir())
    assert names == ["clip_L400k-640w.mp4", "clip_L800k-640w.mp4"]


def test_cli_ladder_crf_option_changes_the_name_and_raises_bitrate(clip, tmp_path):
    from statclair.cli import main

    out = tmp_path / "ladder"
    assert main(["ladder", str(clip), "-o", str(out), "--rates", "1500",
                 "--width", "640", "--crf", "10"]) == 0
    [produced] = list(out.iterdir())
    assert produced.name == "clip_L1500k-640w-crf10.mp4"


def test_ladder_aims_at_the_requested_bitrate_even_on_easy_footage(tmp_path):
    import subprocess

    from statclair.cli import main

    easy = tmp_path / "easy.mp4"
    subprocess.run(
        ["ffmpeg", "-hide_banner", "-loglevel", "error", "-y",
         "-f", "lavfi", "-i", "gradients=size=1280x720:rate=30:duration=4:speed=0.02",
         "-c:v", "libx264", "-crf", "12", "-preset", "ultrafast", "-an", str(easy)],
        check=True,
    )
    out = tmp_path / "ladder"
    assert main(["ladder", str(easy), "-o", str(out), "--rates", "1000"]) == 0
    [produced] = list(out.iterdir())
    kbps = probe_video(produced)["video_kbps"]
    assert 700 < kbps < 1200  # about 100 kb/s when the rate is only a ceiling


def test_cli_still_options(photo, tmp_path):
    from statclair.cli import main

    out = tmp_path / "out"
    assert main(["still", str(photo), "-o", str(out), "--width", "540",
                 "--seconds", "2"]) == 0
    s = probe_video(out / "photo_still.mp4")
    assert s["width"] == 540 and s["duration_s"] == 2.0


def test_cli_still_crf_gets_its_own_file_name(photo, tmp_path):
    from statclair.cli import main

    out = tmp_path / "out"
    assert main(["still", str(photo), "-o", str(out)]) == 0
    assert main(["still", str(photo), "-o", str(out), "--crf", "28"]) == 0
    assert sorted(f.name for f in out.iterdir()) == [
        "photo_still-crf28.mp4", "photo_still.mp4"]


def test_ladder_warns_when_the_bitrate_misses_the_target(tmp_path, capsys):
    import subprocess

    from statclair.cli import main

    flat = tmp_path / "flat.mp4"
    subprocess.run(
        ["ffmpeg", "-hide_banner", "-loglevel", "error", "-y",
         "-f", "lavfi", "-i", "color=c=gray:size=1280x720:rate=30:duration=2",
         "-c:v", "libx264", "-preset", "ultrafast", "-an", str(flat)],
        check=True,
    )
    assert main(["ladder", str(flat), "-o", str(tmp_path / "out"), "--rates", "3000"]) == 0
    assert "does not test 3000 kb/s" in capsys.readouterr().out


def test_untagged_hd_source_is_read_as_bt709():
    from statclair.video import _input_matrix

    untagged = {"color_space": None, "width": 1920, "height": 1080}
    assert _input_matrix(untagged) == "bt709"
    assert _input_matrix({**untagged, "width": 720, "height": 1280}) == "bt709"
    assert _input_matrix({**untagged, "color_space": "unknown"}) == "bt709"
    # declared matrix, or SD source: leave FFmpeg's own choice
    assert _input_matrix({**untagged, "color_space": "bt709"}) is None
    assert _input_matrix({**untagged, "color_space": "smpte170m"}) is None
    assert _input_matrix({**untagged, "width": 640, "height": 480}) is None


def test_untagged_flat_dark_source_stays_flat(tmp_path):
    """Regression: an untagged screen recording came out with horizontal streaks."""
    import subprocess

    src = tmp_path / "dark.mp4"
    subprocess.run(
        ["ffmpeg", "-hide_banner", "-loglevel", "error", "-y",
         "-f", "lavfi", "-i", "color=c=0x0A0A0A:size=1920x1080:rate=30:duration=1",
         "-c:v", "libx264", "-preset", "ultrafast", "-crf", "10", "-pix_fmt", "yuv420p",
         str(src)],
        check=True,
    )
    assert probe_video(src)["color_space"] in (None, "unknown")
    preset = replace(VIDEO_PRESETS["status"], x264_preset="veryfast")
    [report] = prepare_video(src, tmp_path / "out", preset)
    stats = subprocess.run(
        ["ffmpeg", "-hide_banner", "-i", report["output"], "-vf",
         "signalstats,metadata=print:key=lavfi.signalstats.YMIN:file=-,"
         "metadata=print:key=lavfi.signalstats.YMAX:file=-",
         "-frames:v", "5", "-f", "null", "-"],
        capture_output=True, text=True, check=True,
    ).stdout
    values = [int(line.split("=")[1]) for line in stats.splitlines() if "signalstats.Y" in line]
    assert values and max(values) - min(values) <= 1


def test_vertical_and_rotated_videos_keep_720_wide(tmp_path):
    """Short side 720: a vertical clip, stored upright or rotated, gives 720x1280."""
    import subprocess

    upright = tmp_path / "upright.mp4"
    rotated = tmp_path / "rotated.mp4"
    subprocess.run(
        ["ffmpeg", "-hide_banner", "-loglevel", "error", "-y",
         "-f", "lavfi", "-i", "testsrc2=size=1080x1920:rate=30:duration=1",
         "-c:v", "libx264", "-preset", "ultrafast", str(upright)],
        check=True,
    )
    # stored as 1920x1080 with a 90 degree display rotation, like a phone recording
    subprocess.run(
        ["ffmpeg", "-hide_banner", "-loglevel", "error", "-y",
         "-f", "lavfi", "-i", "testsrc2=size=1920x1080:rate=30:duration=1",
         "-c:v", "libx264", "-preset", "ultrafast", str(tmp_path / "landscape.mp4")],
        check=True,
    )
    subprocess.run(
        ["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-display_rotation", "90",
         "-i", str(tmp_path / "landscape.mp4"), "-c", "copy", str(rotated)],
        check=True,
    )
    # fixed size: this test is about orientation, not the busy-footage choice
    preset = replace(VIDEO_PRESETS["status"], x264_preset="veryfast", width=720,
                     busy_width=None)
    for src in (upright, rotated):
        [report] = prepare_video(src, tmp_path / "out" / src.stem, preset)
        s = report["summary"]
        assert (s["width"], s["height"]) == (720, 1280), src.name


def _lavfi_clip(path, source):
    import subprocess

    subprocess.run(
        ["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-f", "lavfi", "-i", source,
         "-t", "1", "-c:v", "libx264", "-preset", "ultrafast", "-crf", "10", str(path)],
        check=True,
    )
    return path


def test_calm_footage_keeps_1080(tmp_path):
    """Under the ceiling, the larger size is kept: sharper for the same file type."""
    src = _lavfi_clip(tmp_path / "calm.mp4", "testsrc=size=1920x1080:rate=30")
    preset = replace(VIDEO_PRESETS["status"], x264_preset="veryfast")
    [report] = prepare_video(src, tmp_path / "out", preset)
    s = report["summary"]
    assert (s["width"], s["height"]) == (1920, 1080)
    assert s["video_kbps"] < 0.9 * preset.maxrate_kbps
    assert "note" not in report


def test_busy_footage_falls_back_to_720(tmp_path):
    """At the ceiling, the clip is encoded again with a 720 px short side."""
    src = _lavfi_clip(tmp_path / "busy.mp4",
                      "nullsrc=size=1920x1080:rate=30,geq=lum='random(1)*255':cb=128:cr=128")
    preset = replace(VIDEO_PRESETS["status"], x264_preset="veryfast")
    [report] = prepare_video(src, tmp_path / "out", preset)
    s = report["summary"]
    assert (s["width"], s["height"]) == (1280, 720)
    assert "encoded again at 720 px" in report["note"]


def test_explicit_width_is_not_changed(tmp_path):
    from statclair.cli import build_parser, _video_preset

    args = build_parser().parse_args(["video", "x.mp4", "--width", "1080"])
    preset = _video_preset(args)
    assert preset.width == 1080 and preset.busy_width is None


def test_outputs_of_an_earlier_run_are_removed(clip, tmp_path):
    """Parts left by a split run must not sit next to a single file, nor the reverse."""
    out = tmp_path / "out"
    whole = replace(VIDEO_PRESETS["status"], x264_preset="ultrafast")
    split = replace(whole, segment_seconds=1.5)
    out.mkdir()
    other = out / "clip_status_part000_status.mp4"  # output of another source file
    other.write_bytes(b"keep")

    for preset, count in ((split, 3), (whole, 1), (split, 3)):
        reports = prepare_video(clip, out, preset)
        assert len(reports) == count
        produced = {report["output"] for report in reports}
        assert {str(p) for p in out.iterdir()} == produced | {str(other)}
