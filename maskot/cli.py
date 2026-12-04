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


def _not_implemented(args: argparse.Namespace) -> int:
    print(f"maskot {args.command}: not implemented", file=sys.stderr)
    return 1


def cmd_mark(args: argparse.Namespace) -> int:
    from .mark import serve
    serve(args.mascot_dir, port=args.port, auto=args.auto, open_browser=not args.no_open)
    return 0


def cmd_check(args: argparse.Namespace) -> int:
    from .check import write_check
    print(write_check(args.mascot_dir, args.output))
    return 0


def cmd_render(args: argparse.Namespace) -> int:
    from .plan import load_plan
    from .render import render
    plan = load_plan(args.plan)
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

    s = sub.add_parser("say", help="one pose talking over an audio file")
    s.add_argument("mascot_dir")
    s.add_argument("audio")
    s.set_defaults(func=_not_implemented)

    s = sub.add_parser("words", help="word timings from audio (needs faster-whisper or mlx-whisper)")
    s.add_argument("audio")
    s.set_defaults(func=_not_implemented)

    s = sub.add_parser("render", help="render a plan.json to mp4, mov (ProRes 4444, alpha) or webm (VP9, alpha)")
    s.add_argument("plan", help="plan.json")
    s.add_argument("-o", "--output", help="output file (.mp4, .mov or .webm); default: next to the plan, .mp4")
    s.add_argument("--from", dest="start", type=float, help="start time in seconds")
    s.add_argument("--to", dest="end", type=float, help="end time in seconds")
    s.add_argument("--no-audio", action="store_true", help="leave the audio out of the video")
    s.add_argument("-q", "--quiet", action="store_true", help="no progress line")
    s.set_defaults(func=cmd_render)

    s = sub.add_parser("layouts", help="print the named layouts")
    s.set_defaults(func=_not_implemented)

    s = sub.add_parser("doctor", help="check ffmpeg and optional extras")
    s.set_defaults(func=_not_implemented)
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
