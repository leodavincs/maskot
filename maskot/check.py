"""`maskot check`: one PNG with the marks drawn on every pose, plus the six mouth shapes on one pose."""

from __future__ import annotations

from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

from .lipsync import SHAPES
from .mascot import Mascot, MascotError
from .mouth import draw_mouth

TILE = (260, 300)
LABEL_H = 24
PAPER = (246, 242, 234)
HEAD = (30, 110, 220)
MOUTH = (230, 30, 30)
COLS = 5


def _font(size=15):
    try:
        return ImageFont.load_default(size=size)
    except TypeError:  # Pillow < 10.1
        return ImageFont.load_default()


def _fit(im: Image.Image, box) -> tuple[Image.Image, float]:
    k = min(box[0] / im.width, box[1] / im.height)
    return im.resize((max(1, round(im.width * k)), max(1, round(im.height * k))), Image.LANCZOS), k


def _tile(mascot: Mascot, name: str, font) -> Image.Image:
    tile = Image.new("RGB", (TILE[0], TILE[1] + LABEL_H), PAPER)
    d = ImageDraw.Draw(tile)
    try:
        pose = mascot.pose(name)
        problem = None
    except MascotError as e:
        pose, problem = None, str(e)
    path = mascot.pose_file(name)
    if path.is_file():
        with Image.open(path) as src:
            im = src.convert("RGBA")
        small, k = _fit(im, (TILE[0] - 10, TILE[1] - 10))
        ox, oy = (TILE[0] - small.width) // 2, (TILE[1] - small.height) // 2
        tile.paste(small, (ox, oy), small)
        if pose is not None:
            x, y, w, h = pose.head_box
            d.rectangle((ox + x * k, oy + y * k, ox + (x + w) * k, oy + (y + h) * k), outline=HEAD, width=2)
            cx, cy = pose.mouth
            hw = pose.mouth_half_width
            bx, by, bw, bh = pose.mouth_box
            d.rectangle((ox + bx * k, oy + by * k, ox + (bx + bw) * k, oy + (by + bh) * k), outline=MOUTH, width=1)
            for px in (cx - hw, cx + hw):
                d.ellipse((ox + px * k - 3, oy + cy * k - 3, ox + px * k + 3, oy + cy * k + 3), fill=MOUTH)
    label = name + ("" if pose is not None else "  !")
    d.text((6, TILE[1] + 4), label, fill=(20, 20, 20) if pose is not None else MOUTH, font=font)
    if problem:
        d.text((6, 6), problem[:60], fill=MOUTH, font=_font(11))
    return tile


def _shapes_row(mascot: Mascot, name: str, font) -> Image.Image:
    pose = mascot.pose(name)
    imgs = mascot.mouth_images() if mascot.mouth_mode == "images" else None
    x, y, w, h = pose.head_box
    pad = 0.08 * w
    crop = (round(x - pad), round(y - pad), round(x + w + pad), round(y + h + pad))
    row = Image.new("RGB", (TILE[0] * 6, TILE[1] + LABEL_H), PAPER)
    d = ImageDraw.Draw(row)
    for i, sname in enumerate(["rest", "A", "I", "O", "U", "M"]):
        shape = SHAPES[sname]
        if sname in ("A", "I", "O", "U"):   # what the renderer reaches on a loud vowel
            shape = shape._replace(height=shape.height * 0.62 * 1.15)
        im = draw_mouth(pose, shape, mascot.style, mascot.mouth_mode, imgs).crop(crop)
        small, _ = _fit(im, (TILE[0] - 10, TILE[1] - 10))
        row.paste(small, (i * TILE[0] + (TILE[0] - small.width) // 2, (TILE[1] - small.height) // 2), small)
        d.text((i * TILE[0] + 6, TILE[1] + 4), f"{name}: {sname}", fill=(20, 20, 20), font=font)
    return row


def contact_sheet(mascot: Mascot) -> Image.Image:
    names = mascot.pose_names()
    if not names:
        raise MascotError(f"no poses in {mascot.dir}")
    font = _font()
    tiles = [_tile(mascot, n, font) for n in names]
    ready = [n for n in names if mascot.is_complete(n) and mascot.pose_file(n).is_file()]
    row = _shapes_row(mascot, ready[0], font) if ready else None
    cols = min(COLS, len(tiles))
    rows = (len(tiles) + cols - 1) // cols
    th = TILE[1] + LABEL_H
    width = max(cols * TILE[0], row.width if row else 0)
    sheet = Image.new("RGB", (width, rows * th + (th + 10 if row else 0)), PAPER)
    for i, t in enumerate(tiles):
        sheet.paste(t, ((i % cols) * TILE[0], (i // cols) * th))
    if row:
        ImageDraw.Draw(sheet).line((0, rows * th + 4, width, rows * th + 4), fill=(200, 190, 175), width=2)
        sheet.paste(row, (0, rows * th + 10))
    return sheet


def write_check(mascot_dir, out=None) -> Path:
    m = Mascot.load(mascot_dir)
    out = Path(out) if out else Path(mascot_dir) / "check.png"
    out.parent.mkdir(parents=True, exist_ok=True)
    contact_sheet(m).save(out)
    return out
