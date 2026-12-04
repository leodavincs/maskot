"""plan.json: what is on screen when.

    {
      "audio": "voice.wav",          # optional; relative to the plan file
      "words": "words.json",         # optional word timings (whisper JSON or a list of {word, start, end})
      "lang": "tr",                  # letter rules; any other language: mouth follows loudness only
      "fps": 30, "size": [1920, 1080],
      "background": "#e8d9b8",       # colour, [r, g, b], an image path, or "transparent"
      "duration": 6.0,               # optional; default: the audio's length
      "mascot": "blob",              # default mascot folder
      "shots": [
        {"t": 0.0, "mascots": [{"pose": "neutral", "layout": "left"}]},
        {"t": 2.4, "mascots": [{"pose": "point", "layout": [700, 420, 0.8, -5], "delay": 0.3, "mute": false,
                                 "mascot": "other-mascot"}]},
        {"t": 4.0, "mascots": []}    # nobody on screen
      ]
    }

Cuts are hard: a shot lasts until the next one starts. Before the first shot the frame is empty.
"""

from __future__ import annotations

import bisect
import json
import math
from dataclasses import dataclass, field
from pathlib import Path

from . import stage
from .mascot import Mascot, MascotError, parse_color

DEFAULT_FPS = 30
DEFAULT_SIZE = (1920, 1080)
EPS = 1e-6


class PlanError(ValueError):
    pass


@dataclass
class Entry:
    pose: str
    position: object               # layout name or [x, y, scale, tilt]
    delay: float = 0.0
    mute: bool = False
    mascot: Path | None = None     # resolved mascot folder
    where: str = ""                # "shots[i].mascots[j]" for error messages


@dataclass
class Shot:
    t: float
    mascots: list[Entry] = field(default_factory=list)


@dataclass
class Plan:
    base: Path
    audio: Path | None = None
    words: Path | None = None
    lang: str | None = "tr"
    fps: float = DEFAULT_FPS
    size: tuple = DEFAULT_SIZE
    background: object = None      # None (format default), "transparent", (r, g, b) or Path
    duration: float | None = None
    mascot: Path | None = None
    shots: list[Shot] = field(default_factory=list)
    head_width: float = stage.REF_HEAD_WIDTH

    def __post_init__(self):
        self._starts = [s.t for s in self.shots]

    def shot_at(self, t: float) -> Shot | None:
        i = bisect.bisect_right(self._starts, t + EPS) - 1
        return self.shots[i] if i >= 0 else None

    def visible(self, t: float) -> list[Entry]:
        shot = self.shot_at(t)
        if shot is None:
            return []
        return [e for e in shot.mascots if t + EPS >= shot.t + e.delay]

    def entries_mascot_dirs(self) -> set[Path]:
        return {e.mascot for s in self.shots for e in s.mascots if e.mascot is not None}

    def check(self, mascots: dict | None = None) -> dict[Path, Mascot]:
        """Load every mascot the plan uses and check every pose. Returns {folder: Mascot}."""
        mascots = {} if mascots is None else mascots
        for s in self.shots:
            for e in s.mascots:
                try:
                    if e.mascot not in mascots:
                        mascots[e.mascot] = Mascot.load(e.mascot)
                    mascots[e.mascot].pose(e.pose)
                except MascotError as err:
                    raise PlanError(f"{e.where}: {err}") from None
        return mascots


def _num(v, where: str, what: str, positive=False, minimum=None) -> float:
    try:
        x = float(v)
    except (TypeError, ValueError):
        raise PlanError(f"{where}: {what} must be a number, got {v!r}") from None
    if not math.isfinite(x):
        raise PlanError(f"{where}: {what} must be a finite number, got {v!r}")
    if positive and not x > 0:
        raise PlanError(f"{where}: {what} must be > 0, got {v!r}")
    if minimum is not None and x < minimum:
        raise PlanError(f"{where}: {what} must be >= {minimum}, got {v!r}")
    return x


def _path(v, base: Path) -> Path | None:
    if v in (None, ""):
        return None
    p = Path(str(v))
    return p if p.is_absolute() else base / p


def parse_background(v, base: Path):
    """A colour, [r, g, b], "transparent" or an image path (relative to ``base``)."""
    if v is None:
        return None
    if isinstance(v, str):
        s = v.strip()
        if s.lower() == "transparent":
            return "transparent"
        if s.startswith("#"):
            try:
                return parse_color(s, "background")
            except MascotError as e:
                raise PlanError(str(e)) from None
        return _path(s, base)
    try:
        return parse_color(v, "background")
    except MascotError as e:
        raise PlanError(str(e)) from None


def parse_plan(data: dict, base: Path) -> Plan:
    if not isinstance(data, dict):
        raise PlanError("plan must be a JSON object")
    base = Path(base)
    fps = _num(data.get("fps", DEFAULT_FPS), "plan", "fps", positive=True)
    size = data.get("size", list(DEFAULT_SIZE))
    if not (isinstance(size, (list, tuple)) and len(size) == 2):
        raise PlanError(f"plan: size must be [width, height], got {size!r}")
    w, h = (int(_num(v, "plan", "size", positive=True)) for v in size)
    if w < 2 or h < 2:
        raise PlanError(f"plan: size too small: {size!r}")
    audio = _path(data.get("audio"), base)
    duration = data.get("duration")
    duration = None if duration is None else _num(duration, "plan", "duration", positive=True)
    if audio is None and duration is None:
        raise PlanError("plan: without audio a duration (seconds) is required")
    default_mascot = _path(data.get("mascot"), base)
    head_width = _num(data.get("head_width", stage.REF_HEAD_WIDTH), "plan", "head_width", positive=True)

    shots_raw = data.get("shots", [])
    if not isinstance(shots_raw, list):
        raise PlanError("plan: shots must be a list")
    shots: list[Shot] = []
    for i, s in enumerate(shots_raw):
        where = f"shots[{i}]"
        if not isinstance(s, dict) or "t" not in s:
            raise PlanError(f"{where}: each shot needs a time \"t\" in seconds")
        t = _num(s["t"], where, "t")
        entries = s.get("mascots", [])
        if not isinstance(entries, list):
            raise PlanError(f"{where}: mascots must be a list")
        shot = Shot(t)
        for j, e in enumerate(entries):
            ew = f"{where}.mascots[{j}]"
            if not isinstance(e, dict) or not e.get("pose"):
                raise PlanError(f"{ew}: needs a \"pose\"")
            pos = e.get("layout", "center")
            if isinstance(pos, str):
                if pos not in stage.LAYOUTS:
                    raise PlanError(f"{ew}: unknown layout {pos!r} (known: {', '.join(stage.LAYOUTS)})")
            elif isinstance(pos, (list, tuple)) and len(pos) == 4:
                pos = [_num(v, ew, "layout value") for v in pos]
            else:
                raise PlanError(f"{ew}: layout must be a name or [x, y, scale, tilt], got {pos!r}")
            mdir = _path(e.get("mascot"), base) or default_mascot
            if mdir is None:
                raise PlanError(f"{ew}: no mascot folder (set \"mascot\" in the plan or the entry)")
            shot.mascots.append(Entry(
                pose=str(e["pose"]), position=pos,
                delay=_num(e.get("delay", 0), ew, "delay", minimum=0),
                mute=bool(e.get("mute", False)), mascot=mdir, where=ew))
        shots.append(shot)
    shots.sort(key=lambda s: s.t)  # stable: equal times keep file order

    return Plan(base=base, audio=audio, words=_path(data.get("words"), base), lang=data.get("lang", "tr"),
                fps=fps, size=(w, h), background=parse_background(data.get("background"), base), duration=duration,
                mascot=default_mascot, shots=shots, head_width=head_width)


def load_plan(path) -> Plan:
    p = Path(path)
    try:
        data = json.loads(p.read_text(encoding="utf-8"))
    except FileNotFoundError:
        raise PlanError(f"plan not found: {p}") from None
    except json.JSONDecodeError as e:
        raise PlanError(f"{p.name}: not valid JSON ({e})") from None
    return parse_plan(data, p.parent)
