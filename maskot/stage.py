"""Staging: named layouts and placing a pose on the frame by its head centre.

Plan coordinates are always in a 1920x1080 reference frame and are scaled to the output size, so the same
plan renders at any size. Scale 1.0 means the pose's head is drawn REF_HEAD_WIDTH pixels wide (in the
reference frame), whatever the pose image's own resolution. Tilt is in degrees, counter-clockwise.
"""

from __future__ import annotations

import math

from PIL import Image

REF_SIZE = (1920, 1080)
REF_HEAD_WIDTH = 383.0

#            head centre x, y, scale, tilt (deg, counter-clockwise)
LAYOUTS: dict[str, tuple] = {
    "left": (430, 330, 1.0, 0),
    "center": (960, 330, 1.0, 0),
    "right": (1490, 330, 1.0, 0),
    "close-left": (600, 470, 1.6, 0),
    "close-center": (960, 470, 1.6, 0),
    "close-right": (1320, 470, 1.6, 0),
    "corner-right": (1650, 700, 0.62, 14),
    "corner-left": (240, 830, 0.46, 0),
    "hang-right": (1560, 250, 0.6, 180),
    "hang-left": (380, 230, 0.5, 168),
    "trio-1": (400, 520, 0.6, -7),
    "trio-2": (960, 400, 0.85, 0),
    "trio-3": (1520, 520, 0.6, 7),
}


def frame_factor(size) -> tuple[float, float, float]:
    """(x factor, y factor, size factor) from the reference frame to ``size``."""
    sx, sy = size[0] / REF_SIZE[0], size[1] / REF_SIZE[1]
    return sx, sy, min(sx, sy)


def resolve(position, size) -> tuple[float, float, float, float]:
    """A layout name or [x, y, scale, tilt] in reference coordinates -> (x px, y px, scale, tilt)."""
    if isinstance(position, str):
        if position not in LAYOUTS:
            raise KeyError(f"unknown layout {position!r} (known: {', '.join(LAYOUTS)})")
        x, y, s, t = LAYOUTS[position]
    else:
        x, y, s, t = (float(v) for v in position)
    sx, sy, _ = frame_factor(size)
    return (x * sx, y * sy, float(s), float(t))


def layout(name: str, size) -> tuple[float, float, float, float]:
    return resolve(name, size)


def pixel_scale(scale: float, head_width: float, size, ref_head_width: float = REF_HEAD_WIDTH) -> float:
    """Resize factor for a pose image so its head is ``scale`` x the reference head width on this frame."""
    return scale * ref_head_width * frame_factor(size)[2] / max(1e-6, head_width)


def place(frame: Image.Image, img: Image.Image, head, cx: float, cy: float, scale: float, tilt: float) -> None:
    """Draw ``img`` onto ``frame`` (in place) so its point ``head`` lands on (cx, cy).

    The image is first resized with LANCZOS (clean downscale), then rotated and moved with one affine
    transform, computed only over the area it covers."""
    sw, sh = max(1, round(img.width * scale)), max(1, round(img.height * scale))
    small = img if (sw, sh) == img.size else img.resize((sw, sh), Image.LANCZOS)
    bx, by = head[0] * sw / img.width, head[1] * sh / img.height
    r = math.radians(tilt)
    c, s = math.cos(r), math.sin(r)
    # source -> output: X = cx + c*(sx-bx) + s*(sy-by), Y = cy - s*(sx-bx) + c*(sy-by)
    xs, ys = [], []
    for px, py in ((0, 0), (sw, 0), (0, sh), (sw, sh)):
        dx, dy = px - bx, py - by
        xs.append(cx + c * dx + s * dy)
        ys.append(cy - s * dx + c * dy)
    x0, y0 = max(0, math.floor(min(xs)) - 1), max(0, math.floor(min(ys)) - 1)
    x1, y1 = min(frame.width, math.ceil(max(xs)) + 1), min(frame.height, math.ceil(max(ys)) + 1)
    if x1 <= x0 or y1 <= y0:
        return
    ox, oy = cx - x0, cy - y0
    # output -> source (what PIL wants): sx = c*(X-ox) - s*(Y-oy) + bx, sy = s*(X-ox) + c*(Y-oy) + by
    coeffs = (c, -s, bx - c * ox + s * oy, s, c, by - s * ox - c * oy)
    layer = small.transform((x1 - x0, y1 - y0), Image.AFFINE, coeffs, resample=Image.BICUBIC)
    frame.alpha_composite(layer, (x0, y0))
