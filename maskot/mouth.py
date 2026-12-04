"""Draw a talking mouth onto a pose image.

Mode "draw" (ported from the prototype): the pose's own mouth is covered with the skin colour, then a new
mouth is drawn at 3x and scaled down: a slightly curved line when closed, otherwise a dark opening with a
tongue and upper teeth. Mode "images": the person's own mouth images (rest a i o u m) are placed instead.
Either way nothing is drawn where the pose is transparent, and only a small patch around the mouth changes.

All sizes scale with the marked mouth half-width; the prototype's numbers were tuned for a 52 px half-width,
so ``u = half_width / 52`` is the unit below.
"""

from __future__ import annotations

import math

import numpy as np
from PIL import Image, ImageDraw

from .lipsync import SHAPES, Shape
from .mascot import Pose, Style

REF_HALF_WIDTH = 52.0
SUPERSAMPLE = 3
IMAGE_FOR_SHAPE = {"rest": "rest", "A": "a", "I": "i", "O": "o", "U": "u", "M": "m"}


def _unit(pose: Pose) -> float:
    return pose.mouth_half_width / REF_HALF_WIDTH


def _cover_rect(pose: Pose) -> tuple[float, float, float, float]:
    u = _unit(pose)
    x, y, w, h = pose.mouth_box
    pad = 9 * u
    return (x - pad, y - pad, x + w + pad, y + h + pad)


def patch_box(pose: Pose, shape: Shape, style: Style) -> tuple[int, int, int, int]:
    """Integer (x0, y0, x1, y1) of the area that may change, in pose pixels (may extend past the image)."""
    u = _unit(pose)
    cx, cy = pose.mouth
    lw = max(1.0, style.line_width * pose.mouth_half_width)
    w = pose.mouth_half_width * style.size * max(shape.width, 1.12)
    h = (62 / 52) * pose.mouth_half_width * style.size * max(shape.height, 0.0)
    c = _cover_rect(pose)
    x0 = min(c[0], cx - w - 2 * lw)
    x1 = max(c[2], cx + w + 2 * lw)
    y0 = min(c[1], cy - h - 2 * lw - 6 * u)
    y1 = max(c[3], cy + h + 2 * lw + 6 * u)
    return (math.floor(x0) - 1, math.floor(y0) - 1, math.ceil(x1) + 1, math.ceil(y1) + 1)


def _composite(pose: Pose, patch: Image.Image, x0: int, y0: int) -> Image.Image:
    """Composite ``patch`` onto a copy of the pose at (x0, y0): clipped to the image, masked by pose alpha."""
    base = pose.image
    out = base.copy()
    W, H = base.size
    cx0, cy0 = max(0, x0), max(0, y0)
    cx1, cy1 = min(W, x0 + patch.width), min(H, y0 + patch.height)
    if cx1 <= cx0 or cy1 <= cy0:
        return out
    part = patch.crop((cx0 - x0, cy0 - y0, cx1 - x0, cy1 - y0))
    region_alpha = np.asarray(base.crop((cx0, cy0, cx1, cy1)))[..., 3] > 0
    pa = np.asarray(part).copy()
    pa[..., 3] = pa[..., 3] * region_alpha
    region = out.crop((cx0, cy0, cx1, cy1))
    region.alpha_composite(Image.fromarray(pa, "RGBA"))
    out.paste(region, (cx0, cy0))
    return out


def _draw_cover(d: ImageDraw.ImageDraw, pose: Pose, ox: int, oy: int, k: int) -> None:
    u = _unit(pose)
    c = _cover_rect(pose)
    d.rounded_rectangle(((c[0] - ox) * k, (c[1] - oy) * k, (c[2] - ox) * k, (c[3] - oy) * k),
                        radius=max(1, 14 * u * k), fill=tuple(pose.skin) + (255,))


def _draw_mode(pose: Pose, shape: Shape, style: Style) -> Image.Image:
    k = SUPERSAMPLE
    u = _unit(pose)
    x0, y0, x1, y1 = patch_box(pose, shape, style)
    bw, bh = (x1 - x0) * k, (y1 - y0) * k
    patch = Image.new("RGBA", (bw, bh), (0, 0, 0, 0))
    d = ImageDraw.Draw(patch)
    _draw_cover(d, pose, x0, y0, k)
    ox, oy = (pose.mouth[0] - x0) * k, (pose.mouth[1] - y0) * k
    hw = pose.mouth_half_width * style.size
    w = hw * shape.width * k
    h = (62 / 52) * hw * max(shape.height, 0.0) * k
    lw = max(2, round(style.line_width * pose.mouth_half_width * k))
    ink = tuple(style.line_color) + (255,)
    if h < 3 * u * k:
        pts = [(ox - w + 2 * w * i / 24, oy + 6 * u * k * math.sin(math.pi * i / 24)) for i in range(25)]
        d.line(pts, fill=ink, width=lw, joint="curve")
    else:
        top = 0.18 + 0.82 * shape.round
        pts = [(ox - w * math.cos(math.pi * i / 40), oy - h * top * math.sin(math.pi * i / 40) * 0.5) for i in range(41)]
        pts += [(ox + w * math.cos(math.pi * i / 40), oy + h * math.sin(math.pi * i / 40)) for i in range(41)]
        mask = Image.new("L", (bw, bh), 0)
        ImageDraw.Draw(mask).polygon(pts, fill=255)
        inside = Image.new("RGBA", (bw, bh), tuple(style.inside_color) + (255,))
        di = ImageDraw.Draw(inside)
        di.ellipse((ox - w * .62, oy + h * .52, ox + w * .62, oy + h * 1.5), fill=tuple(style.tongue_color) + (255,))
        if shape.teeth > 0:
            di.rectangle((ox - w, oy - h, ox + w, oy - h * top * .5 + h * .16 * shape.teeth + 4 * u * k),
                         fill=tuple(style.teeth_color) + (255,))
        patch.paste(inside, (0, 0), mask)
        d.line(pts + [pts[0]], fill=ink, width=lw, joint="curve")
    patch = patch.resize((x1 - x0, y1 - y0), Image.BOX)   # exact 3x average: no ringing halo at the cover edge
    return _composite(pose, patch, x0, y0)


def nearest_mouth_image(shape: Shape, images: dict) -> str:
    """Name of the available mouth image whose shape is closest to ``shape``."""
    best, best_d = None, float("inf")
    for sname, iname in IMAGE_FOR_SHAPE.items():
        if iname not in images:
            continue
        ref = SHAPES[sname]
        dist = ((shape.width - ref.width) ** 2 + 4 * (shape.height - ref.height) ** 2
                + (shape.round - ref.round) ** 2 + 0.25 * (shape.teeth - ref.teeth) ** 2)
        if dist < best_d:
            best, best_d = iname, dist
    if best is None:
        raise ValueError("no mouth images available")
    return best


def _images_mode(pose: Pose, shape: Shape, style: Style, images: dict) -> Image.Image:
    img = images[nearest_mouth_image(shape, images)]
    scale = 2 * pose.mouth_half_width * style.size / max(1, img.width)
    mw, mh = max(1, round(img.width * scale)), max(1, round(img.height * scale))
    mouth_img = img.resize((mw, mh), Image.LANCZOS)
    c = _cover_rect(pose)
    mx0, my0 = round(pose.mouth[0] - mw / 2), round(pose.mouth[1] - mh / 2)
    x0, y0 = min(math.floor(c[0]), mx0), min(math.floor(c[1]), my0)
    x1, y1 = max(math.ceil(c[2]), mx0 + mw), max(math.ceil(c[3]), my0 + mh)
    k = SUPERSAMPLE
    cover = Image.new("RGBA", ((x1 - x0) * k, (y1 - y0) * k), (0, 0, 0, 0))
    _draw_cover(ImageDraw.Draw(cover), pose, x0, y0, k)
    patch = cover.resize((x1 - x0, y1 - y0), Image.BOX)
    patch.alpha_composite(mouth_img, (mx0 - x0, my0 - y0))
    return _composite(pose, patch, x0, y0)


def draw_mouth(pose: Pose, shape: Shape, style: Style, mode: str = "draw", mouth_images: dict | None = None) -> Image.Image:
    """A copy of the pose image with a mouth for ``shape``. The pose image itself is never modified."""
    if mode == "images":
        if not mouth_images:
            raise ValueError("mouth mode \"images\" needs mouth images")
        return _images_mode(pose, shape, style, mouth_images)
    return _draw_mode(pose, shape, style)
