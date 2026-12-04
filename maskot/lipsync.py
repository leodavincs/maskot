"""Lip sync: word timings + loudness -> a smoothed mouth shape per frame.

Defaults are the numbers pinned by the prototype (see docs/SPEC.md).
"""

from __future__ import annotations

import bisect
from typing import Iterable, NamedTuple, Sequence

import numpy as np

from . import rules


class Shape(NamedTuple):
    width: float     # multiplier of the mouth half-width
    height: float    # opening; 0 = closed line
    round: float     # 0 = flat upper lip, 1 = rounded
    teeth: float     # upper teeth visibility


SHAPES: dict[str, Shape] = {
    "A": Shape(1.00, 0.95, 0.0, 0.5),
    "I": Shape(1.12, 0.40, 0.0, 1.0),
    "O": Shape(0.60, 0.88, 1.0, 0.0),
    "U": Shape(0.40, 0.46, 1.0, 0.0),
    "M": Shape(0.85, 0.00, 0.0, 0.0),
    "rest": Shape(1.00, 0.00, 0.0, 0.0),
}
VOWEL_SHAPES = ("A", "I", "O", "U")

HEIGHT = 0.62            # overall opening multiplier
VOWEL_BASE = 0.6         # vowel opening = base + gain * loudness
VOWEL_GAIN = 0.55
SILENCE = 0.10           # below this loudness the mouth rests
LEAD = 0.03              # mouth leads the audio by this many seconds
SMOOTH = 0.34            # per frame at 30 fps
BOB_SMOOTH = 0.25        # per frame at 30 fps
LOUDNESS_CLIP = 1.2
REF_FPS = 30.0

Entry = tuple  # (t0, t1, shape name, height multiplier)


def _word_tuple(w) -> tuple[str, float, float]:
    if isinstance(w, dict):
        return str(w.get("word", w.get("text", ""))), float(w["start"]), float(w["end"])
    text, start, end = w[0], w[1], w[2]
    return str(text), float(start), float(end)


def letter_schedule(words: Iterable, lang: str | None) -> list[Entry] | None:
    """Split every word's time over its letters. Returns None when the language has no rules
    (the mouth then follows loudness only). Words are (text, start, end) tuples or dicts."""
    lang_rules = rules.get(lang)
    if lang_rules is None:
        return None
    out: list[Entry] = []
    for w in words:
        text, a, b = _word_tuple(w)
        if not b > a:
            continue
        parts = lang_rules.word_shapes(text.strip())
        total = sum(p[0] for p in parts)
        if not parts or total <= 0:
            continue
        t = a
        for i, (weight, shape, mult) in enumerate(parts):
            t1 = b if i == len(parts) - 1 else t + (b - a) * weight / total
            out.append((t, t1, shape, mult))
            t = t1
    out.sort(key=lambda e: e[0])
    return out


def envelope(samples: np.ndarray, sr: int, fps: float) -> np.ndarray:
    """Per-frame loudness: RMS over each frame's samples / 95th percentile, clipped to 1.2.
    Frame boundaries are exact (no drift on long audio). Digital silence stays at 0."""
    x = np.asarray(samples, dtype=np.float32).reshape(-1)
    n_frames = int(len(x) * fps // sr)
    if n_frames <= 0:
        return np.zeros(0, np.float32)
    bounds = np.round(np.arange(n_frames + 1) * sr / fps).astype(np.int64)
    bounds[-1] = min(bounds[-1], len(x))
    sq = np.concatenate([[0.0], np.cumsum(x.astype(np.float64) ** 2)])
    counts = np.maximum(bounds[1:] - bounds[:-1], 1)
    rms = np.sqrt((sq[bounds[1:]] - sq[bounds[:-1]]) / counts)
    ref = max(float(np.percentile(rms, 95)), 1e-3)  # floor: near-silent audio must not be blown up to full loudness
    return np.clip(rms / ref, 0.0, LOUDNESS_CLIP).astype(np.float32)


def _per_frame(rate: float, fps: float) -> float:
    """Convert a per-frame smoothing rate defined at 30 fps to the given fps."""
    return 1.0 - (1.0 - rate) ** (REF_FPS / fps)


class MouthState:
    """Smoothed mouth. Call ``step(t, loudness)`` once per frame in time order.

    ``schedule`` is the output of ``letter_schedule``; None means loudness only (no word timings or no
    rules for the language), in which case the mouth opens to a gentle A whenever there is sound.
    """

    def __init__(self, schedule: Sequence[Entry] | None, fps: float = 30, lead: float = LEAD,
                 smooth: float = SMOOTH, bob_smooth: float = BOB_SMOOTH):
        self.schedule = list(schedule) if schedule is not None else None
        self._starts = [e[0] for e in self.schedule] if self.schedule is not None else []
        self.fps = float(fps)
        self.lead = lead
        self.alpha = _per_frame(smooth, self.fps)
        self.bob_alpha = _per_frame(bob_smooth, self.fps)
        self._cur = np.array(SHAPES["rest"], dtype=np.float64)
        self.bob = 0.0
        self.target = "rest"
        self.target_shape = SHAPES["rest"]

    def _lookup(self, t: float) -> tuple[str, float]:
        if self.schedule is None:
            return "A", 1.0
        i = bisect.bisect_right(self._starts, t) - 1
        if i >= 0:
            t0, t1, shape, mult = self.schedule[i]
            if t0 <= t < t1:
                return shape, mult
        return "rest", 1.0

    def step(self, t: float, loudness: float) -> Shape:
        loud = float(loudness)
        name, mult = self._lookup(t + self.lead)
        if loud < SILENCE:
            name, mult = "rest", 1.0
        target = np.array(SHAPES[name], dtype=np.float64)
        target[1] *= mult * HEIGHT
        if name in VOWEL_SHAPES:
            target[1] *= VOWEL_BASE + VOWEL_GAIN * min(loud, 1.0)
        self.target, self.target_shape = name, Shape(*target)
        self._cur += (target - self._cur) * self.alpha
        self.bob += (loud - self.bob) * self.bob_alpha
        return self.current

    @property
    def current(self) -> Shape:
        return Shape(*(float(v) for v in self._cur))

    @property
    def is_open(self) -> bool:
        """True when a mouth must be drawn (open, or pressed shut on b/p/m)."""
        return self._cur[1] > 0.05 or self.target == "M"
