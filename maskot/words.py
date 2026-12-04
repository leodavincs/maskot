"""Word timings: read a words file, or make one from audio with an optional whisper package.

Accepted files:
  - whisper / faster-whisper JSON: {"segments": [{"words": [{"word", "start", "end"}, ...]}, ...]}
  - {"words": [{"word", "start", "end"}, ...]}
  - a plain list of {"word", "start", "end"}
A segment without "words" but with "text", "start" and "end" is spread over its time by letter count.
"""

from __future__ import annotations

import json
from pathlib import Path


class WordsError(ValueError):
    pass


def _word(w) -> tuple[str, float, float] | None:
    if not isinstance(w, dict):
        return None
    text = w.get("word", w.get("text"))
    try:
        start, end = float(w["start"]), float(w["end"])
    except (KeyError, TypeError, ValueError):
        return None
    if text is None or end < start:
        return None
    return (str(text).strip(), start, end)


def _spread(segment) -> list[tuple[str, float, float]]:
    """Words of a segment that has text but no word timings, spread by letter count."""
    try:
        a, b = float(segment["start"]), float(segment["end"])
    except (KeyError, TypeError, ValueError):
        return []
    tokens = str(segment.get("text", "")).split()
    if not tokens or not b > a:
        return []
    weights = [max(1, sum(c.isalpha() for c in t)) for t in tokens]
    total, t, out = sum(weights), a, []
    for tok, wgt in zip(tokens, weights):
        t1 = t + (b - a) * wgt / total
        out.append((tok, t, t1))
        t = t1
    return out


def parse_words(data) -> list[tuple[str, float, float]]:
    if isinstance(data, list):
        items = data
        out = [w for w in map(_word, items) if w]
    elif isinstance(data, dict) and isinstance(data.get("segments"), list):
        out = []
        for seg in data["segments"]:
            if not isinstance(seg, dict):
                continue
            ws = seg.get("words")
            if isinstance(ws, list) and ws:
                out += [w for w in map(_word, ws) if w]
            else:
                out += _spread(seg)
    elif isinstance(data, dict) and isinstance(data.get("words"), list):
        out = [w for w in map(_word, data["words"]) if w]
    else:
        raise WordsError("words file: expected {\"segments\": [...]}, {\"words\": [...]} or a list of words")
    out.sort(key=lambda w: w[1])
    return out


def load_words(path) -> list[tuple[str, float, float]]:
    p = Path(path)
    try:
        return parse_words(json.loads(p.read_text(encoding="utf-8")))
    except FileNotFoundError:
        raise WordsError(f"words file not found: {p}") from None
    except json.JSONDecodeError as e:
        raise WordsError(f"{p.name}: not valid JSON ({e})") from None
