"""Command line interface: statclair photo | video | still | variants | compare | probe."""

from __future__ import annotations

import argparse
import json
import shutil
import sys
from dataclasses import replace
from pathlib import Path

from . import __version__
from .compare import IMAGE_EXT, VIDEO_EXT, compare_files, kind_of
from .image import optimize_photo
from .presets import PHOTO_PRESETS, STILL_PRESETS, VIDEO_PRESETS
from .probe import ToolMissing, probe_video
from .quality import describe, measure_quality
from .video import prepare_still, prepare_video


def _collect(paths: list[str], extensions: set[str]) -> list[Path]:
    files: list[Path] = []
    for raw in paths:
        p = Path(raw)
        if p.is_dir():
            files += sorted(f for f in p.iterdir() if f.suffix.lower() in extensions)
        elif p.is_file():
            files.append(p)
        else:
            print(f"! not found: {raw}", file=sys.stderr)
    return files


def _kb(n: int) -> str:
    return f"{n / 1024:.0f} KB"


def _photo_preset(args):
    preset = PHOTO_PRESETS[args.preset]
    changes = {}
    if args.quality is not None:
        changes["jpeg_quality"] = args.quality
    if args.max_side is not None:
        changes["max_side"] = args.max_side or None
    if args.upscale is not None:
        changes["upscale"] = args.upscale
    return replace(preset, **changes) if changes else preset


def _video_preset(args):
    preset = VIDEO_PRESETS[args.preset]
    changes = {}
    if args.crf is not None:
        changes["crf"] = args.crf
    if args.maxrate is not None:
        changes["maxrate_kbps"] = args.maxrate
    if args.width is not None:
        changes["width"] = args.width
        changes["busy_width"] = None  # an explicit size is kept as asked
    if args.segment is not None:
        changes["segment_seconds"] = args.segment or None
    return replace(preset, **changes) if changes else preset


def _print_photo_report(r: dict) -> None:
    (wi, hi), (wo, ho) = r["size_in"], r["size_out"]
    print(
        f"OK  {Path(r['input']).name} -> {Path(r['output']).name}  "
        f"{wi}x{hi} -> {wo}x{ho}  {_kb(r['bytes_in'])} -> {_kb(r['bytes_out'])}"
    )
    if r["warning"]:
        print(f"!   {r['warning']}")


def _print_video_report(r: dict) -> None:
    s = r["summary"]
    audio = f"{s['audio_codec']}" if s["has_audio"] else "no audio"
    print(
        f"OK  {Path(r['output']).name}  {s['width']}x{s['height']}  {s['fps']} fps  "
        f"{s['duration_s']} s  {s['video_kbps']} kb/s video  {audio}  "
        f"{_kb(s['size_bytes'])}"
    )
    if r.get("note"):
        print(f"    {r['note']}")
    for w in r.get("warnings", []):
        print(f"!   {w}")


def cmd_photo(args) -> int:
    files = _collect(args.inputs, IMAGE_EXT)
    if not files:
        print("! no input image", file=sys.stderr)
        return 1
    preset = _photo_preset(args)
    for src in files:
        dst = Path(args.out) / f"{src.stem}_{preset.name}.jpg"
        _print_photo_report(optimize_photo(src, dst, preset))
    return 0


def cmd_video(args) -> int:
    files = _collect(args.inputs, VIDEO_EXT)
    if not files:
        print("! no input video", file=sys.stderr)
        return 1
    preset = _video_preset(args)
    for src in files:
        for report in prepare_video(src, Path(args.out), preset):
            _print_video_report(report)
    return 0


def cmd_still(args) -> int:
    files = _collect(args.inputs, IMAGE_EXT)
    if not files:
        print("! no input image", file=sys.stderr)
        return 1
    preset = STILL_PRESETS["still"]
    changes = {}
    if args.width is not None:
        changes["width"] = args.width
    if args.crf is not None:
        changes["crf"] = args.crf
        changes["name"] = f"{preset.name}-crf{args.crf}"  # keeps versions apart on disk
    if args.seconds is not None:
        changes["seconds"] = args.seconds
    if changes:
        preset = replace(preset, **changes)
    for src in files:
        report = prepare_still(src, Path(args.out), preset)
        _print_video_report(report)
        if report["summary"]["video_kbps"] > 900:
            print("!   bitrate above 0.9 Mb/s: WhatsApp may re-encode it "
                  "(try a larger --crf or a smaller --width)")
    return 0


def cmd_variants(args) -> int:
    """Write the three variants used by the benchmark protocol."""
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    for src in _collect(args.inputs, IMAGE_EXT | VIDEO_EXT):
        stem = src.stem
        if kind_of(src) == "image":
            for label, name in (("V1", "status"), ("V2", "light")):
                dst = out / f"{stem}_{label}_{name}.jpg"
                _print_photo_report(optimize_photo(src, dst, PHOTO_PRESETS[name]))
        else:
            for label, name in (("V1", "app-like"), ("V2", "status"), ("V3", "status-hq")):
                for report in prepare_video(src, out, VIDEO_PRESETS[name]):
                    produced = Path(report["output"])
                    new = produced.with_name(
                        produced.name.replace(f"{stem}_", f"{stem}_{label}_", 1)
                    )
                    produced.replace(new)
                    report["output"] = str(new)
                    _print_video_report(report)
        original_label = "V3" if kind_of(src) == "image" else "V4"
        original = out / f"{stem}_{original_label}_original{src.suffix.lower()}"
        shutil.copyfile(src, original)
        print(f"OK  {original.name}  (untouched copy of the source)")
    print(
        "\nNext: publish each file as a status, retrieve the copies from a second "
        "WhatsApp account,\nthen run: statclair compare <file sent> <copy received>"
    )
    return 0


def cmd_ladder(args) -> int:
    """Encode the same video aiming at several bitrates, to find what WhatsApp keeps."""
    files = _collect(args.inputs, VIDEO_EXT)
    if not files:
        print("! no input video", file=sys.stderr)
        return 1
    base = VIDEO_PRESETS["status"]
    for src in files:
        for rate in args.rates:
            name = f"L{rate}k-{args.width}w"
            changes = {"maxrate_kbps": rate, "width": args.width, "target_kbps": rate,
                       "busy_width": None}
            if args.crf is not None:  # quality mode: CRF with the rate as a ceiling
                name += f"-crf{args.crf}"
                changes.update(crf=args.crf, target_kbps=None)
            preset = replace(base, name=name, **changes)
            for report in prepare_video(src, Path(args.out), preset):
                _print_video_report(report)
                actual = report["summary"]["video_kbps"]
                if args.crf is None and actual and abs(actual - rate) > rate * 0.05:
                    print(f"!   video bitrate {actual} kb/s is more than 5% away from "
                          f"{rate}: this file does not test {rate} kb/s")
    print(
        "\nNext: publish each file as a status (same method every time), retrieve the "
        "copies,\nthen run: statclair compare <file sent> <copy received>"
    )
    return 0


def cmd_compare(args) -> int:
    result = compare_files(Path(args.sent), Path(args.received))
    labels = {
        "IDENTICAL_FILE": "IDENTICAL file: WhatsApp did not touch it",
        "IDENTICAL_STREAM": "IDENTICAL video stream: only the container was rewritten",
        "DIFFERENT": "DIFFERENT: WhatsApp modified the file",
    }
    print(labels[result["verdict"]])
    for key, (a, b) in result["differences"].items():
        print(f"  {key}: {a} -> {b}")
    if args.json:
        print(json.dumps(result, indent=2, default=str))
    return 0


def cmd_quality(args) -> int:
    result = measure_quality(Path(args.reference), Path(args.processed))
    ssim, psnr = result["ssim"], result["psnr_db"]
    print(
        f"SSIM {ssim:.4f}  PSNR {psnr:.1f} dB  (compared at {result['compared_at']})"
    )
    print(f"Reading: {describe(ssim)}")
    if result.get("frame_shift"):
        print(
            f"Note: the processed file was shifted by {result['frame_shift']} frame(s) "
            "against the reference; the numbers above are measured after correcting it."
        )
    if "warning" in result:
        print(f"! {result['warning']}")
    return 0


def cmd_probe(args) -> int:
    for src in _collect(args.inputs, VIDEO_EXT):
        print(src.name)
        print(json.dumps(probe_video(src), indent=2))
    return 0


def cmd_ui(args) -> int:
    from .ui import serve

    serve(Path(args.out) if args.out else None, args.port, open_browser=not args.no_browser)
    return 0


def cmd_app(args) -> int:
    from .app import run_app

    return run_app(Path(args.out) if args.out else None, args.port)


def cmd_shortcut(_args) -> int:
    from .app import create_shortcut

    for path in create_shortcut():
        print(f"OK  {path}")
    return 0


def cmd_presets(_args) -> int:
    for group, presets in (
        ("photo", PHOTO_PRESETS), ("video", VIDEO_PRESETS), ("still", STILL_PRESETS)
    ):
        for p in presets.values():
            print(f"{group:5} {p.name:10} {p.description}")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="statclair",
        description="Prepare photos and videos so WhatsApp status recompresses them less.",
    )
    parser.add_argument("--version", action="version", version=__version__)
    sub = parser.add_subparsers(dest="command")

    def add_io(p):
        p.add_argument("inputs", nargs="+", help="files or folders")
        p.add_argument("-o", "--out", default="out", help="output folder (default: out)")

    p = sub.add_parser("photo", help="optimize photos")
    add_io(p)
    p.add_argument("-p", "--preset", choices=PHOTO_PRESETS, default="status")
    p.add_argument("--quality", type=int, help="JPEG quality 1-100")
    p.add_argument("--max-side", type=int, help="long side in px (0 = keep size)")
    p.add_argument("--upscale", action=argparse.BooleanOptionalAction, default=None)
    p.set_defaults(func=cmd_photo)

    p = sub.add_parser("video", help="optimize videos (split over the status limit)")
    add_io(p)
    p.add_argument("-p", "--preset", choices=VIDEO_PRESETS, default="status")
    p.add_argument("--crf", type=int)
    p.add_argument("--maxrate", type=int, help="bitrate ceiling in kb/s")
    p.add_argument("--width", type=int,
                   help="short side in px: width of a vertical video, height of a "
                        "horizontal one (default 720)")
    p.add_argument("--segment", type=float, help="segment length in s (0 = no split)")
    p.set_defaults(func=cmd_video)

    p = sub.add_parser("still", help="turn photos into 5 s static videos")
    add_io(p)
    p.add_argument("--width", type=int, help="short side in px (default 1080)")
    p.add_argument("--crf", type=int, help="quality, higher = smaller (default 22)")
    p.add_argument("--seconds", type=float, help="duration in s (default 5)")
    p.set_defaults(func=cmd_still)

    p = sub.add_parser("variants", help="write the benchmark variants of a media file")
    add_io(p)
    p.set_defaults(func=cmd_variants)

    p = sub.add_parser("ladder", help="encode a video at several bitrate ceilings")
    add_io(p)
    p.add_argument("--rates", type=int, nargs="+", default=[600, 1000, 1500, 2000],
                   help="bitrate ceilings in kb/s (default: 600 1000 1500 2000)")
    p.add_argument("--width", type=int, default=720, help="short side in px (default: 720)")
    p.add_argument("--crf", type=int,
                   help="use quality mode (CRF) with each rate as a ceiling, instead of "
                        "aiming at the rate itself")
    p.set_defaults(func=cmd_ladder)

    p = sub.add_parser("compare", help="compare a sent file with its status copy")
    p.add_argument("sent")
    p.add_argument("received")
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=cmd_compare)

    p = sub.add_parser("quality", help="measure the quality loss against a reference")
    p.add_argument("reference", help="the original file")
    p.add_argument("processed", help="the processed or received file")
    p.set_defaults(func=cmd_quality)

    p = sub.add_parser("probe", help="show technical details of videos")
    p.add_argument("inputs", nargs="+")
    p.set_defaults(func=cmd_probe)

    p = sub.add_parser("ui", help="open the StatClair web interface")
    p.add_argument("-o", "--out", help="output folder for this session (default: the one "
                                       "chosen in the page, else Videos/StatClair)")
    p.add_argument("--port", type=int, default=8765)
    p.add_argument("--no-browser", action="store_true", help="do not open the browser")
    p.set_defaults(func=cmd_ui)

    p = sub.add_parser("app", help="open StatClair in its own window, like a desktop app")
    p.add_argument("-o", "--out", help="output folder for this session (default: the one "
                                       "chosen in the page, else Videos/StatClair)")
    p.add_argument("--port", type=int, default=8765)
    p.set_defaults(func=cmd_app)

    p = sub.add_parser("shortcut", help="create a desktop shortcut that opens the app")
    p.set_defaults(func=cmd_shortcut)

    p = sub.add_parser("presets", help="list the presets")
    p.set_defaults(func=cmd_presets)
    return parser


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    if not argv:  # `statclair` alone opens the interface
        argv = ["ui"]
    args = build_parser().parse_args(argv)
    try:
        return args.func(args)
    except ToolMissing as exc:
        print(f"! {exc}", file=sys.stderr)
        return 2
    except (OSError, ValueError) as exc:
        print(f"! {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
