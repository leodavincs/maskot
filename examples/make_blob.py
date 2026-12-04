#!/usr/bin/env python3
"""Generate the example mascot "blob": a round character drawn entirely by code.

Writes into examples/blob/ (or --out DIR):
  poses/{neutral,point,think,shrug,cheer}.png   transparent PNGs
  mouths/{rest,a,i,o,u,m}.png                   mouth images for mouth_mode "images"
  mascot.json                                   marks taken from the drawing geometry
  audio.wav                                     6 s synthetic "speech": tone syllables
  words.json                                    word timings matching the audio (made-up words)

Deterministic: running it twice gives the same files.
"""

from __future__ import annotations

import argparse
import json
import math
import wave
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

SS = 3                              # supersampling for smooth edges
W, H = 600, 720
BODY = (252, 186, 108)
INK = (36, 28, 44)
CHEEK = (246, 140, 120)
WHITE = (255, 255, 255)
LINE = 8

HEAD = (90, 130, 420, 400)          # body ellipse bbox: x, y, w, h (the whole blob is the "head")
EYES = ((240, 280), (360, 280))
EYE_RX, EYE_RY = 14, 27
MOUTH = (300, 380)                  # smile centre
MOUTH_HALF = 50

# made-up words so the example is language neutral; the Turkish letter rules read them phonetically
WORDS = [("bamo", 0.30, 0.80), ("liki", 0.90, 1.35), ("popa", 1.55, 2.05), ("duru", 2.15, 2.60),
         ("mimo", 2.95, 3.40), ("sela", 3.50, 3.90), ("boba", 4.00, 4.50), ("nunu", 4.95, 5.40), ("ka", 5.45, 5.70)]
DURATION = 6.0
SR = 16000


def S(v):
    return v * SS


def limb(d: ImageDraw.ImageDraw, a, b, hand=True):
    """An outlined arm from a to b with a round hand."""
    d.line([S(a[0]), S(a[1]), S(b[0]), S(b[1])], fill=INK, width=S(30))
    d.line([S(a[0]), S(a[1]), S(b[0]), S(b[1])], fill=BODY, width=S(30 - 2 * LINE))
    if hand:
        r = 22
        d.ellipse([S(b[0] - r), S(b[1] - r), S(b[0] + r), S(b[1] + r)], fill=BODY, outline=INK, width=S(LINE))


def body(d: ImageDraw.ImageDraw):
    x, y, w, h = HEAD
    for fx in (x + 120, x + w - 120):                       # feet
        d.ellipse([S(fx - 55), S(y + h - 40), S(fx + 55), S(y + h + 40)], fill=BODY, outline=INK, width=S(LINE))
    d.ellipse([S(x), S(y), S(x + w), S(y + h)], fill=BODY, outline=INK, width=S(LINE))


def eyes(d: ImageDraw.ImageDraw, look=(0, 0)):
    for ex, ey in EYES:
        ex, ey = ex + look[0], ey + look[1]
        d.ellipse([S(ex - EYE_RX), S(ey - EYE_RY), S(ex + EYE_RX), S(ey + EYE_RY)], fill=INK)
        d.ellipse([S(ex - 5), S(ey - 17), S(ex + 4), S(ey - 8)], fill=WHITE)
    for cx in (EYES[0][0] - 45, EYES[1][0] + 45):            # cheeks
        d.ellipse([S(cx - 20), S(335), S(cx + 20), S(360)], fill=CHEEK)


def smile(d: ImageDraw.ImageDraw, cx=MOUTH[0], cy=MOUTH[1], half=MOUTH_HALF, sag=14):
    pts = [(S(cx - half + 2 * half * i / 30), S(cy - sag / 2 + sag * math.sin(math.pi * i / 30))) for i in range(31)]
    d.line(pts, fill=INK, width=S(7), joint="curve")


def open_mouth(d: ImageDraw.ImageDraw, cx=MOUTH[0], cy=MOUTH[1], half=MOUTH_HALF):
    top, depth = cy - 14, 46
    pts = [(cx - half, top), (cx + half, top)]
    pts += [(cx + half * math.cos(math.pi * i / 30), top + depth * math.sin(math.pi * i / 30)) for i in range(31)]
    poly = [(S(px), S(py)) for px, py in pts]
    d.polygon(poly, fill=(70, 22, 30))
    d.ellipse([S(cx - 26), S(top + 24), S(cx + 26), S(top + 44)], fill=(226, 104, 110))   # tongue, inside the mouth
    d.polygon(poly, outline=INK, width=S(6))


def brows(d: ImageDraw.ImageDraw, lift=0):
    for ex, ey in EYES:
        d.arc([S(ex - 24), S(ey - 62 - lift), S(ex + 24), S(ey - 30 - lift)], 200, 340, fill=INK, width=S(6))


def pose(name: str) -> tuple[Image.Image, dict]:
    im = Image.new("RGBA", (S(W), S(H)), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    mouth = {"mouth": list(MOUTH), "mouth_half_width": MOUTH_HALF,
             "mouth_box": [MOUTH[0] - MOUTH_HALF - 4, MOUTH[1] - 11, 2 * MOUTH_HALF + 8, 22], "always_draw": False}
    if name == "neutral":
        limb(d, (125, 420), (80, 520))
        limb(d, (475, 420), (520, 520))
        body(d)
        eyes(d)
        smile(d)
    elif name == "point":
        limb(d, (125, 420), (80, 520))
        limb(d, (470, 360), (575, 285))
        body(d)
        eyes(d, look=(10, -2))
        smile(d)
    elif name == "think":
        limb(d, (125, 420), (80, 520))
        limb(d, (475, 430), (540, 380))
        body(d)
        eyes(d, look=(8, -10))
        brows(d, lift=4)
        smile(d, cx=MOUTH[0] + 10, half=34, sag=4)
        mouth.update({"mouth": [MOUTH[0] + 10, MOUTH[1]], "mouth_half_width": 34,
                      "mouth_box": [MOUTH[0] + 10 - 38, MOUTH[1] - 8, 76, 16]})
    elif name == "shrug":
        limb(d, (125, 400), (45, 330))
        limb(d, (475, 400), (555, 330))
        body(d)
        eyes(d)
        brows(d, lift=10)
        smile(d, sag=-10)
    elif name == "cheer":
        limb(d, (140, 330), (70, 170))
        limb(d, (460, 330), (530, 170))
        body(d)
        eyes(d, look=(0, -4))
        open_mouth(d)
        mouth.update({"mouth_box": [MOUTH[0] - MOUTH_HALF - 4, MOUTH[1] - 18, 2 * MOUTH_HALF + 8, 54], "always_draw": True})
    else:
        raise ValueError(name)
    return im.resize((W, H), Image.LANCZOS), mouth


def mouth_image(name: str) -> Image.Image:
    w, h = 200, 120
    im = Image.new("RGBA", (S(w), S(h)), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    cx, cy = w / 2, h / 2
    if name in ("rest", "m"):
        half, sag = (95, 12) if name == "rest" else (80, 2)
        pts = [(S(cx - half + 2 * half * i / 30), S(cy + sag * math.sin(math.pi * i / 30))) for i in range(31)]
        d.line(pts, fill=INK, width=S(10 if name == "m" else 8), joint="curve")
    else:
        rx, ry = {"a": (90, 46), "i": (96, 22), "o": (54, 48), "u": (36, 28)}[name]
        d.ellipse([S(cx - rx), S(cy - ry), S(cx + rx), S(cy + ry)], fill=(70, 22, 30), outline=INK, width=S(7))
        if name in ("a", "o"):
            d.ellipse([S(cx - rx * .55), S(cy + ry * .15), S(cx + rx * .55), S(cy + ry * .95)], fill=(226, 104, 110))
        if name in ("a", "i"):
            d.chord([S(cx - rx + 8), S(cy - ry + 4), S(cx + rx - 8), S(cy + ry * .2)], 180, 360, fill=WHITE)
    return im.resize((w, h), Image.LANCZOS)


def audio() -> np.ndarray:
    """Tone syllables: louder on vowels, near silent on b/p/m, nothing between words."""
    vowels = "aeıioöuü"
    n = int(DURATION * SR)
    env = np.zeros(n)
    pitch = np.full(n, 170.0)
    for k, (word, a, b) in enumerate(WORDS):
        weights = [1.6 if c in vowels else 1.0 for c in word]
        t = a
        for c, wgt in zip(word, weights):
            t1 = t + (b - a) * wgt / sum(weights)
            level = 1.0 if c in vowels else (0.04 if c in "bpm" else 0.35)
            env[int(t * SR):int(t1 * SR)] = level
            t = t1
        i0, i1 = int(a * SR), int(b * SR)
        pitch[i0:i1] = 150 + 20 * (k % 4) + np.linspace(15, -15, i1 - i0)
    ramp = int(0.012 * SR)                                     # 12 ms smoothing of the level steps
    env = np.convolve(env, np.ones(ramp) / ramp, mode="same")
    phase = 2 * math.pi * np.cumsum(pitch) / SR
    voice = np.sin(phase) + 0.5 * np.sin(2 * phase) + 0.25 * np.sin(3 * phase) + 0.12 * np.sin(5 * phase)
    return 0.32 * env * voice / 1.87


def write_wav(path: Path, x: np.ndarray):
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes((np.clip(x, -1, 1) * 32767).round().astype("<i2").tobytes())


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--out", default=str(Path(__file__).resolve().parent / "blob"))
    out = Path(ap.parse_args(argv).out)
    (out / "poses").mkdir(parents=True, exist_ok=True)
    (out / "mouths").mkdir(parents=True, exist_ok=True)
    poses = {}
    for name in ("neutral", "point", "think", "shrug", "cheer"):
        im, mouth = pose(name)
        im.save(out / "poses" / f"{name}.png", optimize=True)
        poses[name] = {"file": f"poses/{name}.png", "head": list(HEAD), **mouth, "skin": list(BODY)}
    for name in ("rest", "a", "i", "o", "u", "m"):
        mouth_image(name).save(out / "mouths" / f"{name}.png", optimize=True)
    mascot = {"version": 1, "mouth_mode": "draw",
              "style": {"line_color": list(INK), "line_width": 0.12, "inside_color": [70, 22, 30],
                        "tongue_color": [226, 104, 110], "teeth_color": [255, 255, 255], "size": 1.0},
              "poses": poses}
    (out / "mascot.json").write_text(json.dumps(mascot, indent=2) + "\n", encoding="utf-8")
    write_wav(out / "audio.wav", audio())
    words = {"segments": [{"start": WORDS[0][1], "end": WORDS[-1][2], "text": " ".join(w for w, _, _ in WORDS),
                           "words": [{"word": w, "start": a, "end": b} for w, a, b in WORDS]}]}
    (out / "words.json").write_text(json.dumps(words, indent=1) + "\n", encoding="utf-8")
    print(f"wrote {out.name}/: 5 poses, 6 mouths, mascot.json, audio.wav, words.json")


if __name__ == "__main__":
    main()
