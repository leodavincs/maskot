"""mascot.json: per pose head box, mouth point, mouth width, skin colour, always_draw; plus mouth style.

Example::

    {
      "version": 1,
      "mouth_mode": "draw",              # or "images" (uses mouths/*.png)
      "style": {"line_color": "#080808", "size": 1.0},
      "poses": {
        "neutral": {
          "file": "poses/neutral.png",
          "head": [x, y, w, h],          # head box in pose pixels
          "mouth": [x, y],               # mouth centre
          "mouth_half_width": 52,        # half the corner-to-corner width
          "mouth_box": [x, y, w, h],     # optional: area covered before drawing (the pose's own mouth)
          "skin": [r, g, b],             # optional: sampled around the mouth when missing
          "always_draw": false           # true for poses drawn with an open mouth
        }
      }
    }
"""

from __future__ import annotations

import json
import os
import tempfile
from dataclasses import dataclass, field, fields
from pathlib import Path

import numpy as np
from PIL import Image

VERSION = 1
MOUTH_MODES = ("draw", "images")
MOUTH_IMAGE_NAMES = ("rest", "a", "i", "o", "u", "m")
REQUIRED = ("head", "mouth", "mouth_half_width")


class MascotError(ValueError):
    pass


def parse_color(value, what: str = "colour") -> tuple[int, int, int]:
    if isinstance(value, str):
        s = value.strip().lstrip("#")
        if len(s) == 3:
            s = "".join(c * 2 for c in s)
        if len(s) != 6:
            raise MascotError(f"bad {what}: {value!r} (use #rrggbb or [r, g, b])")
        try:
            return tuple(int(s[i:i + 2], 16) for i in (0, 2, 4))  # type: ignore[return-value]
        except ValueError:
            raise MascotError(f"bad {what}: {value!r} (use #rrggbb or [r, g, b])") from None
    if isinstance(value, (list, tuple)) and len(value) >= 3:
        return tuple(int(max(0, min(255, round(float(v))))) for v in value[:3])  # type: ignore[return-value]
    raise MascotError(f"bad {what}: {value!r} (use #rrggbb or [r, g, b])")


@dataclass
class Style:
    """Mouth look. ``line_width`` is a fraction of the mouth half-width (0.096 = 5 px on a 52 px half-width)."""

    line_color: tuple = (8, 8, 8)
    line_width: float = 0.096
    inside_color: tuple = (58, 20, 22)
    tongue_color: tuple = (214, 96, 96)
    teeth_color: tuple = (250, 246, 236)
    size: float = 1.0

    @classmethod
    def from_dict(cls, d: dict | None) -> "Style":
        s = cls()
        for f in fields(cls):
            if d and f.name in d and d[f.name] is not None:
                v = d[f.name]
                setattr(s, f.name, parse_color(v, f"style.{f.name}") if f.name.endswith("_color") else float(v))
        return s

    def to_dict(self) -> dict:
        return {f.name: (list(getattr(self, f.name)) if f.name.endswith("_color") else getattr(self, f.name))
                for f in fields(self)}


def sample_skin(image: Image.Image, mouth_box, half_width: float) -> tuple[int, int, int] | None:
    """Most common flat colour in a ring around the mouth box (opaque, not dark line art)."""
    a = np.asarray(image.convert("RGBA"))
    x, y, w, h = (int(round(v)) for v in mouth_box)
    pad = max(4, int(round(0.6 * half_width)))
    x0, y0 = max(0, x - pad), max(0, y - pad)
    x1, y1 = min(a.shape[1], x + w + pad), min(a.shape[0], y + h + pad)
    if x1 <= x0 or y1 <= y0:
        return None
    region = a[y0:y1, x0:x1]
    keep = region[..., 3] > 200
    inner = np.zeros_like(keep)
    ix0, iy0 = max(0, x - 2 - x0), max(0, y - 2 - y0)
    inner[iy0:max(iy0, y + h + 2 - y0), ix0:max(ix0, x + w + 2 - x0)] = True
    rgb = region[..., :3].astype(np.int32)
    keep &= ~inner & (rgb.max(axis=2) > 70)
    px = rgb[keep]
    if len(px) < 20:
        return None
    q = (px >> 3)
    keys = (q[:, 0] << 10) | (q[:, 1] << 5) | q[:, 2]
    vals, counts = np.unique(keys, return_counts=True)
    best = vals[np.argmax(counts)]
    sel = px[keys == best]
    return tuple(int(v) for v in np.median(sel, axis=0))  # type: ignore[return-value]


@dataclass
class Pose:
    name: str
    path: Path
    head_box: tuple
    mouth: tuple
    mouth_half_width: float
    mouth_box: tuple
    skin: tuple
    always_draw: bool = False
    _image: Image.Image | None = field(default=None, repr=False)

    @property
    def image(self) -> Image.Image:
        if self._image is None:
            try:
                with Image.open(self.path) as im:
                    self._image = im.convert("RGBA")
            except (OSError, ValueError) as e:
                raise MascotError(f"pose '{self.name}': cannot read {Path(self.path).name} ({e})") from None
        return self._image

    @property
    def head_center(self) -> tuple[float, float]:
        x, y, w, h = self.head_box
        return (x + w / 2, y + h / 2)

    @property
    def head_width(self) -> float:
        return self.head_box[2]


def default_mouth_box(mouth, half_width) -> list:
    cx, cy = mouth
    hh = max(2.0, 0.35 * half_width)
    return [round(cx - half_width, 1), round(cy - hh, 1), round(2 * half_width, 1), round(2 * hh, 1)]


class Mascot:
    def __init__(self, directory: Path, data: dict):
        self.dir = Path(directory)
        self.data = data
        self.data.setdefault("version", VERSION)
        self.data.setdefault("mouth_mode", "draw")
        self.data.setdefault("style", {})
        self.data.setdefault("poses", {})
        if self.data["mouth_mode"] not in MOUTH_MODES:
            raise MascotError(f"mouth_mode must be one of {', '.join(MOUTH_MODES)}, got {self.data['mouth_mode']!r}")
        self.style = Style.from_dict(self.data["style"])
        self._poses: dict[str, Pose] = {}
        self._mouth_images: dict[str, Image.Image] | None = None

    # loading and saving -------------------------------------------------
    @property
    def json_path(self) -> Path:
        return self.dir / "mascot.json"

    @classmethod
    def load(cls, directory) -> "Mascot":
        d = Path(directory)
        p = d / "mascot.json"
        if not p.is_file():
            raise MascotError(f"no mascot.json in {d}: mark the poses first with `maskot mark {d}`")
        try:
            data = json.loads(p.read_text(encoding="utf-8"))
        except json.JSONDecodeError as e:
            raise MascotError(f"{p}: not valid JSON ({e})") from None
        if not isinstance(data, dict):
            raise MascotError(f"{p}: expected a JSON object")
        if int(data.get("version", VERSION)) > VERSION:
            raise MascotError(f"{p}: version {data['version']} is newer than this maskot understands ({VERSION})")
        return cls(d, data)

    @classmethod
    def load_or_new(cls, directory) -> "Mascot":
        """Load mascot.json if present and add an empty entry for every poses/*.png not in it yet."""
        d = Path(directory)
        m = cls.load(d) if (d / "mascot.json").is_file() else cls(d, {"version": VERSION})
        for png in sorted((d / "poses").glob("*.png")):
            m.data["poses"].setdefault(png.stem, {"file": f"poses/{png.name}"})
        return m

    def save(self) -> None:
        self.data["version"] = VERSION
        text = json.dumps(self.data, ensure_ascii=False, indent=2) + "\n"
        self.dir.mkdir(parents=True, exist_ok=True)
        fd, tmp = tempfile.mkstemp(dir=self.dir, prefix=".mascot-", suffix=".json")
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                f.write(text)
            os.replace(tmp, self.json_path)
        except BaseException:
            Path(tmp).unlink(missing_ok=True)
            raise
        self._poses.clear()

    # poses --------------------------------------------------------------
    @property
    def mouth_mode(self) -> str:
        return self.data["mouth_mode"]

    def pose_names(self) -> list[str]:
        return list(self.data["poses"])

    def pose_file(self, name: str) -> Path:
        entry = self.data["poses"][name]
        return self.dir / entry.get("file", f"poses/{name}.png")

    def is_complete(self, name: str) -> bool:
        entry = self.data["poses"].get(name, {})
        return all(entry.get(k) is not None for k in REQUIRED)

    def pose(self, name: str) -> Pose:
        if name in self._poses:
            return self._poses[name]
        poses = self.data["poses"]
        if name not in poses:
            known = ", ".join(poses) or "none"
            raise MascotError(f"unknown pose {name!r} in {self.dir.name} (known: {known})")
        entry = poses[name]
        for key in REQUIRED:
            if entry.get(key) is None:
                raise MascotError(f"pose {name!r}: missing {key!r} in mascot.json (mark it with `maskot mark`)")
        path = self.pose_file(name)
        if not path.is_file():
            raise MascotError(f"pose {name!r}: file not found: {entry.get('file', path.name)}")
        try:
            head = tuple(float(v) for v in entry["head"])
            mouth = tuple(float(v) for v in entry["mouth"][:2])
            half = float(entry["mouth_half_width"])
            if len(head) != 4 or head[2] <= 0 or head[3] <= 0:
                raise ValueError("head must be [x, y, w, h] with positive size")
            if half <= 0:
                raise ValueError("mouth_half_width must be positive")
            box = tuple(float(v) for v in (entry.get("mouth_box") or default_mouth_box(mouth, half)))
            if len(box) != 4:
                raise ValueError("mouth_box must be [x, y, w, h]")
        except (TypeError, ValueError, IndexError) as e:
            raise MascotError(f"pose {name!r}: {e}") from None
        pose = Pose(name, path, head, mouth, half, box, (0, 0, 0), bool(entry.get("always_draw", False)))
        if entry.get("skin") is not None:
            pose.skin = parse_color(entry["skin"], f"pose {name!r} skin")
        else:
            pose.skin = sample_skin(pose.image, box, half) or (255, 255, 255)
        self._poses[name] = pose
        return pose

    def mouth_images(self) -> dict[str, Image.Image]:
        """mouths/<name>.png for mouth mode "images" (names: rest a i o u m; missing ones are skipped)."""
        if self._mouth_images is None:
            self._mouth_images = {}
            for n in MOUTH_IMAGE_NAMES:
                p = self.dir / "mouths" / f"{n}.png"
                if p.is_file():
                    with Image.open(p) as im:
                        self._mouth_images[n] = im.convert("RGBA")
            if self.mouth_mode == "images" and not self._mouth_images:
                raise MascotError(f"mouth_mode is \"images\" but {self.dir.name}/mouths/ has none of "
                                  f"{', '.join(n + '.png' for n in MOUTH_IMAGE_NAMES)}")
        return self._mouth_images
