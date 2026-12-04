"""Find head and mouth on a flat pose image (no OpenCV, numpy only).

Ported from the prototype: the largest region of the body colour is the head; inside it, dark tall blobs
are eyes and the widest dark blob below the eyes is the mouth. Tolerant: any part it cannot find comes back
as None so the mark page simply asks the person.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np
from PIL import Image

COLOR_TOL = 46      # max channel distance to the body colour
DARK = 70           # max channel value of line art


@dataclass
class Component:
    x: int
    y: int
    w: int
    h: int
    area: int
    cx: float
    cy: float
    runs: list  # (row, start, end) with end exclusive


def components(mask: np.ndarray) -> list[Component]:
    """8-connected components of a boolean mask, via row runs and union-find."""
    mask = np.asarray(mask, bool)
    H, W = mask.shape
    runs: list[tuple[int, int, int]] = []
    parent: list[int] = []

    def find(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    prev: list[int] = []
    for y in range(H):
        row = mask[y]
        if not row.any():
            prev = []
            continue
        d = np.diff(np.concatenate(([0], row.view(np.int8), [0])))
        starts, ends = np.nonzero(d == 1)[0], np.nonzero(d == -1)[0]
        cur = []
        j = 0
        for s, e in zip(starts.tolist(), ends.tolist()):
            idx = len(runs)
            runs.append((y, s, e))
            parent.append(idx)
            cur.append(idx)
            while j < len(prev) and runs[prev[j]][2] < s:
                j += 1
            k = j
            while k < len(prev) and runs[prev[k]][1] <= e:
                a, b = find(idx), find(prev[k])
                if a != b:
                    parent[max(a, b)] = min(a, b)
                k += 1
        prev = cur

    groups: dict[int, list] = {}
    for i, r in enumerate(runs):
        groups.setdefault(find(i), []).append(r)
    out = []
    for rs in groups.values():
        ys = [r[0] for r in rs]
        x0 = min(r[1] for r in rs)
        x1 = max(r[2] for r in rs)
        area = sum(r[2] - r[1] for r in rs)
        sx = sum((r[1] + r[2] - 1) * (r[2] - r[1]) / 2 for r in rs)
        sy = sum(r[0] * (r[2] - r[1]) for r in rs)
        out.append(Component(x0, min(ys), x1 - x0, max(ys) - min(ys) + 1, area, sx / area, sy / area, rs))
    return out


def _paint(comp: Component, shape) -> np.ndarray:
    m = np.zeros(shape, bool)
    for y, s, e in comp.runs:
        m[y, s:e] = True
    return m


def _skin_like(c) -> bool:
    r, g, b = (int(v) for v in c)
    return r > 95 and g > 40 and b > 20 and r > g > b and r - b > 15


def body_colour(rgb: np.ndarray, opaque: np.ndarray):
    """The main flat colour of the character: the first skin-like colour among the most common ones,
    otherwise the most common one. None when the image is empty."""
    px = rgb[opaque & (rgb.max(axis=2) > DARK)].astype(np.int32)
    if len(px) < 20:
        return None
    q = px >> 4
    keys = (q[:, 0] << 8) | (q[:, 1] << 4) | q[:, 2]
    vals, counts = np.unique(keys, return_counts=True)
    order = np.argsort(-counts, kind="stable")
    cands = []
    for i in order[:3]:
        if counts[i] < 0.05 * len(px):
            break
        cands.append(np.median(px[keys == vals[i]], axis=0))
    if not cands:
        cands = [np.median(px[keys == vals[order[0]]], axis=0)]
    for c in cands:
        if _skin_like(c):
            return c
    return cands[0]


def _eye_pair(cands: list[Component], head_h: int) -> list[Component]:
    """The two candidates most alike in height on the face and in size (a big open mouth is not an eye)."""
    best, best_cost = [], float("inf")
    for i in range(len(cands)):
        for j in range(i + 1, len(cands)):
            a, b = cands[i], cands[j]
            if abs(a.cx - b.cx) < max(a.w, b.w):      # side by side, not stacked
                continue
            cost = abs(a.cy - b.cy) / head_h + abs(math.log(a.area / b.area)) + 0.5 * abs(math.log(a.h / b.h))
            if cost < best_cost:
                best, best_cost = [a, b], cost
    return best


def detect(image: Image.Image) -> dict:
    """Returns {"head", "mouth", "mouth_half_width", "mouth_box", "always_draw", "eyes"}; unknown parts are None."""
    out = {"head": None, "mouth": None, "mouth_half_width": None, "mouth_box": None, "always_draw": False, "eyes": []}
    a = np.asarray(image.convert("RGBA"))
    rgb = a[..., :3].astype(np.float32)
    opaque = a[..., 3] > 128
    colour = body_colour(rgb, opaque)
    if colour is None:
        return out
    skin = (np.abs(rgb - colour).max(axis=2) < COLOR_TOL) & opaque
    comps = components(skin)
    if not comps:
        return out
    head = max(comps, key=lambda c: c.area)
    x, y, w, h = head.x, head.y, head.w, head.h
    out["head"] = [int(x), int(y), int(w), int(h)]

    # head with its holes (eyes, mouth) filled: everything in the box not reachable from the box border
    head_mask = _paint(head, skin.shape)[y:y + h, x:x + w]
    holes = np.zeros_like(head_mask)
    for c in components(~head_mask):
        if c.x > 0 and c.y > 0 and c.x + c.w < w and c.y + c.h < h:
            holes |= _paint(c, head_mask.shape)
    filled = head_mask | holes

    dark = (rgb[y:y + h, x:x + w].max(axis=2) < DARK) & opaque[y:y + h, x:x + w] & filled
    min_area = max(8, 60 * (w / 383) ** 2)
    blobs = [c for c in components(dark) if c.area > min_area]
    eye_cands = sorted([b for b in blobs if b.h > 0.045 * h and b.w < 0.3 * w and b.cy < 0.72 * h],
                       key=lambda b: -b.area)[:8]
    eyes = _eye_pair(eye_cands, h)
    if len(eyes) == 2:
        eyes.sort(key=lambda b: b.cx)
        out["eyes"] = [[round(x + e.cx), round(y + e.cy)] for e in eyes]
        eye_bottom = max(e.y + e.h for e in eyes)
        lo, hi = eyes[0].cx - 0.25 * w, eyes[1].cx + 0.25 * w
        cands = [b for b in blobs if b not in eyes and b.y > eye_bottom - 4 and lo < b.cx < hi and b.w > 0.08 * w]
    else:
        cands = [b for b in blobs if b.cy > 0.45 * h and b.w > b.h and b.w > 0.08 * w]
    if not cands:
        return out
    m = max(cands, key=lambda b: b.w)
    mx, my = x + m.x + m.w / 2, y + m.y + m.h / 2
    out["mouth"] = [round(mx, 1), round(my, 1)]
    out["mouth_half_width"] = round(m.w / 2, 1)
    out["mouth_box"] = [int(x + m.x), int(y + m.y), int(m.w), int(m.h)]
    # open mouth: the blob (with what its outline encloses) is on average taller than 18% of its width
    out["always_draw"] = bool(_solid_area(m) / m.w > 0.18 * m.w)
    return out


def _solid_area(c: Component) -> int:
    """Area of a component with its holes filled (an outlined open mouth counts as its whole shape)."""
    local = Component(0, 0, c.w, c.h, c.area, 0, 0, [(y - c.y, s - c.x, e - c.x) for y, s, e in c.runs])
    m = _paint(local, (c.h, c.w))
    holes = sum(h.area for h in components(~m) if h.x > 0 and h.y > 0 and h.x + h.w < c.w and h.y + h.h < c.h)
    return c.area + holes
