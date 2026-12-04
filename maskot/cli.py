"""Command line interface."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from . import __version__


class UserError(Exception):
    """A problem the person can fix; printed without a traceback, exit code 2."""


def _user_errors():
    from .mascot import MascotError
    from .media import MediaError
    from .plan import PlanError
    from .render import RenderError
    from .words import WordsError
    return (UserError, MascotError, MediaError, PlanError, RenderError, WordsError)


def cmd_mark(args: argparse.Namespace) -> int:
    from .mark import serve
    serve(args.mascot_dir, port=args.port, auto=args.auto, open_browser=not args.no_open)
    return 0


def cmd_check(args: argparse.Namespace) -> int:
    from .check import write_check
    print(write_check(args.mascot_dir, args.output))
    return 0


def _size(text: str) -> tuple[int, int]:
    try:
        w, h = (int(v) for v in text.lower().split("x"))
        return w, h
    except ValueError:
        raise argparse.ArgumentTypeError(f"size must look like 1920x1080, got {text!r}") from None


def cmd_say(args: argparse.Namespace) -> int:
    from .mascot import Mascot
    from .plan import parse_plan
    from .render import render
    mdir = Path(args.mascot_dir).resolve()
    audio = Path(args.audio).resolve()
    m = Mascot.load(mdir)
    pose = args.pose
    if pose is None:
        ready = [n for n in m.pose_names() if m.is_complete(n)]
        if not ready:
            raise UserError(f"no marked poses in {mdir.name}: run `maskot mark {args.mascot_dir}` first")
        pose = ready[0]
    plan = {"audio": str(audio), "mascot": str(mdir), "lang": args.lang, "size": list(args.size), "fps": args.fps,
            "shots": [{"t": 0, "mascots": [{"pose": pose, "layout": args.layout}]}]}
    if args.words:
        plan["words"] = str(Path(args.words).resolve())
    if args.background:
        plan["background"] = args.background
    out = Path(args.output) if args.output else audio.with_name(audio.stem + "-say.mp4")
    render(parse_plan(plan, Path.cwd()), out, progress=not args.quiet)
    print(out)
    return 0


def cmd_words(args: argparse.Namespace) -> int:
    import json
    from .words import WordsError, parse_words, transcribe
    try:
        data = transcribe(args.audio, lang=args.lang, model=args.model)
    except WordsError as e:
        print(f"maskot words: {e}", file=sys.stderr)
        return 2
    out = Path(args.output) if args.output else Path(args.audio).with_suffix(".words.json")
    out.write_text(json.dumps(data, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(f"{out}  ({len(parse_words(data))} words)")
    return 0


def cmd_layouts(args: argparse.Namespace) -> int:
    from .stage import LAYOUTS, REF_HEAD_WIDTH, REF_SIZE
    print(f"Named layouts for {REF_SIZE[0]}x{REF_SIZE[1]} (scaled to other sizes). Head centre x, y; scale 1 = head "
          f"{REF_HEAD_WIDTH:g} px wide; tilt in degrees, counter-clockwise.")
    print(f"{'name':<14}{'x':>6}{'y':>6}{'scale':>7}{'tilt':>6}")
    for name, (x, y, s, t) in LAYOUTS.items():
        print(f"{name:<14}{x:>6}{y:>6}{s:>7g}{t:>6}")
    return 0


def cmd_doctor(args: argparse.Namespace) -> int:
    import platform
    from . import media
    from .words import available_backends
    print(f"maskot {__version__} on Python {platform.python_version()} ({platform.system()})")
    ok = True
    if media.have_ffmpeg():
        print(f"ffmpeg: found ({media.ffmpeg_version()})")
        enc = media.encoders()
        for name, use in (("libx264", "mp4"), ("prores_ks", "mov with alpha"), ("libvpx-vp9", "webm with alpha"),
                          ("aac", "mp4 audio"), ("libopus", "webm audio")):
            print(f"  {name:<11} {'yes' if name in enc else 'MISSING'}  ({use})")
            ok &= name in enc or name in ("libvpx-vp9", "libopus")
    else:
        print("ffmpeg: not found")
        print("  " + media.INSTALL_HINT)
        ok = False
    print("ffprobe: " + ("found" if media.ffprobe_path() else "not found (only needed for tests)"))
    backends = available_backends()
    if backends:
        print("word timings: " + ", ".join(b.replace("_", "-") for b in backends))
    else:
        print("word timings: none (optional: pip install faster-whisper, or mlx-whisper on Apple Silicon)")
    print("ok" if ok else "not ready: fix the lines above")
    return 0 if ok else 1


def cmd_render(args: argparse.Namespace) -> int:
    from .plan import load_plan, parse_background
    from .render import render
    plan = load_plan(args.plan)
    if args.background:
        plan.background = parse_background(args.background, Path.cwd())
    out = Path(args.output) if args.output else Path(args.plan).with_suffix(".mp4")
    render(plan, out, start=args.start, end=args.end, audio=not args.no_audio, progress=not args.quiet)
    print(out)
    return 0


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="maskot", description="Make a flat 2D mascot talk and move from pose PNGs.")
    p.add_argument("--version", action="version", version=f"maskot {__version__}")
    sub = p.add_subparsers(dest="command", metavar="command")

    s = sub.add_parser("mark", help="mark head box and mouth on every pose in a local page")
    s.add_argument("mascot_dir", help="folder with poses/*.png")
    s.add_argument("--auto", action="store_true", help="detect head and mouth first; the page then only asks to confirm")
    s.add_argument("--port", type=int, default=0, help="port on 127.0.0.1 (default: a free one)")
    s.add_argument("--no-open", action="store_true", help="print the URL but do not open a browser")
    s.set_defaults(func=cmd_mark)

    s = sub.add_parser("check", help="write a contact sheet with the marks drawn on every pose")
    s.add_argument("mascot_dir")
    s.add_argument("-o", "--output", help="PNG to write (default: <mascot_dir>/check.png)")
    s.set_defaults(func=cmd_check)

    s = sub.add_parser("say", help="one pose talking over an audio file (the 10-second first result)")
    s.add_argument("mascot_dir")
    s.add_argument("audio")
    s.add_argument("--pose", help="pose name (default: the first marked pose)")
    s.add_argument("--words", help="word timings JSON (default: none, the mouth follows loudness)")
    s.add_argument("--lang", default="tr", help="language of the letter rules (default: tr)")
    s.add_argument("--layout", default="center", help="named layout (default: center)")
    s.add_argument("--size", type=_size, default=(1920, 1080), help="WxH (default: 1920x1080)")
    s.add_argument("--fps", type=float, default=30)
    s.add_argument("--background", help="#rrggbb, an image path, or transparent (mov/webm)")
    s.add_argument("-o", "--output", help="output .mp4/.mov/.webm (default: next to the audio)")
    s.add_argument("-q", "--quiet", action="store_true")
    s.set_defaults(func=cmd_say)

    s = sub.add_parser("words", help="word timings from audio (needs faster-whisper or mlx-whisper)")
    s.add_argument("audio")
    s.add_argument("-o", "--output", help="words JSON to write (default: <audio>.words.json)")
    s.add_argument("--lang", default=None, help="spoken language, e.g. tr (default: detect)")
    s.add_argument("--model", default="small", help="whisper model size (default: small)")
    s.set_defaults(func=cmd_words)

    s = sub.add_parser("render", help="render a plan.json to mp4, mov (ProRes 4444, alpha) or webm (VP9, alpha)")
    s.add_argument("plan", help="plan.json")
    s.add_argument("-o", "--output", help="output file (.mp4, .mov or .webm); default: next to the plan, .mp4")
    s.add_argument("--from", dest="start", type=float, help="start time in seconds")
    s.add_argument("--to", dest="end", type=float, help="end time in seconds")
    s.add_argument("--no-audio", action="store_true", help="leave the audio out of the video")
    s.add_argument("--background", help="override the plan: #rrggbb, an image path, or transparent (mov/webm)")
    s.add_argument("-q", "--quiet", action="store_true", help="no progress line")
    s.set_defaults(func=cmd_render)

    s = sub.add_parser("layouts", help="print the named layouts")
    s.set_defaults(func=cmd_layouts)

    s = sub.add_parser("doctor", help="check ffmpeg and optional extras")
    s.set_defaults(func=cmd_doctor)
    return p


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if not getattr(args, "func", None):
        parser.print_help()
        return 0
    try:
        return int(args.func(args) or 0)
    except _user_errors() as e:
        print(f"maskot: error: {e}", file=sys.stderr)
        return 2
    except KeyboardInterrupt:
        print("\nmaskot: stopped", file=sys.stderr)
        return 130


if __name__ == "__main__":
    sys.exit(main())
