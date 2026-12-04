"""Command line interface."""

from __future__ import annotations

import argparse
import sys

from . import __version__


def _not_implemented(args: argparse.Namespace) -> int:
    print(f"maskot {args.command}: not implemented", file=sys.stderr)
    return 1


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="maskot", description="Make a flat 2D mascot talk and move from pose PNGs.")
    p.add_argument("--version", action="version", version=f"maskot {__version__}")
    sub = p.add_subparsers(dest="command", metavar="command")

    s = sub.add_parser("mark", help="mark head box and mouth on every pose in a local page")
    s.add_argument("mascot_dir")
    s.set_defaults(func=_not_implemented)

    s = sub.add_parser("check", help="write a contact sheet with the marks drawn on every pose")
    s.add_argument("mascot_dir")
    s.set_defaults(func=_not_implemented)

    s = sub.add_parser("say", help="one pose talking over an audio file")
    s.add_argument("mascot_dir")
    s.add_argument("audio")
    s.set_defaults(func=_not_implemented)

    s = sub.add_parser("words", help="word timings from audio (needs faster-whisper or mlx-whisper)")
    s.add_argument("audio")
    s.set_defaults(func=_not_implemented)

    s = sub.add_parser("render", help="render a plan.json to mp4, mov or webm")
    s.add_argument("plan")
    s.set_defaults(func=_not_implemented)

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
    return int(args.func(args) or 0)


if __name__ == "__main__":
    sys.exit(main())
