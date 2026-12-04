import json
import shutil
from pathlib import Path

import pytest
from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parents[1]
EXAMPLE = ROOT / "examples" / "blob"
HAS_FFMPEG = shutil.which("ffmpeg") is not None and shutil.which("ffprobe") is not None
needs_ffmpeg = pytest.mark.skipif(not HAS_FFMPEG, reason="ffmpeg/ffprobe not on PATH")

SKIN = (250, 200, 120)


def draw_face(size=(200, 240), mouth=(100, 150), half=30, open_mouth=False):
    """A tiny flat test face: skin disc, two eyes, a mouth line."""
    im = Image.new("RGBA", size, (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    w, h = size
    d.ellipse((10, 10, w - 10, w - 10), fill=SKIN + (255,), outline=(20, 20, 20, 255), width=4)
    cx = w // 2
    d.ellipse((cx - 40, 60, cx - 24, 100), fill=(10, 10, 10, 255))
    d.ellipse((cx + 24, 60, cx + 40, 100), fill=(10, 10, 10, 255))
    mx, my = mouth
    if open_mouth:
        d.ellipse((mx - half, my - 12, mx + half, my + 14), fill=(30, 10, 10, 255))
    else:
        d.line((mx - half, my, mx + half, my), fill=(10, 10, 10, 255), width=5)
    return im


@pytest.fixture
def mascot_dir(tmp_path):
    """A complete little mascot folder with two poses, in a path with a space and a non-ASCII pose name."""
    d = tmp_path / "my mascot"
    (d / "poses").mkdir(parents=True)
    draw_face().save(d / "poses" / "neutral.png")
    draw_face(mouth=(100, 150)).save(d / "poses" / "şapka göz.png")
    data = {
        "version": 1,
        "mouth_mode": "draw",
        "style": {},
        "poses": {
            name: {
                "file": f"poses/{name}.png",
                "head": [10, 10, 180, 180],
                "mouth": [100, 150],
                "mouth_half_width": 30,
                "mouth_box": [70, 147, 60, 6],
                "always_draw": False,
            }
            for name in ("neutral", "şapka göz")
        },
    }
    (d / "mascot.json").write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    return d
