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


INSTALL_HINT = ("word timings need a whisper package, none is installed.\n"
                "  pip install faster-whisper      (any computer)\n"
                "  pip install mlx-whisper         (Apple Silicon)\n"
                "Without word timings the mouth simply follows loudness: `maskot say` and `maskot render` work as they are.")


def available_backends() -> list[str]:
    """Installed whisper packages, in order of preference."""
    import importlib.util
    out = []
    for mod in ("faster_whisper", "mlx_whisper"):
        try:
            if importlib.util.find_spec(mod) is not None:
                out.append(mod)
        except (ImportError, ValueError):
            pass
    return out


def _faster_whisper(audio: Path, lang: str | None, model: str) -> dict:
    from faster_whisper import WhisperModel
    m = WhisperModel(model, device="auto", compute_type="int8")
    segments, info = m.transcribe(str(audio), language=lang, word_timestamps=True)
    segs = []
    for s in segments:
        segs.append({"start": s.start, "end": s.end, "text": s.text,
                     "words": [{"word": w.word, "start": w.start, "end": w.end} for w in (s.words or [])]})
    return {"language": info.language, "segments": segs}


def _mlx_whisper(audio: Path, lang: str | None, model: str) -> dict:
    import mlx_whisper
    repo = model if "/" in model else f"mlx-community/whisper-{model}-mlx"
    r = mlx_whisper.transcribe(str(audio), path_or_hf_repo=repo, word_timestamps=True, language=lang)
    segs = [{"start": s.get("start"), "end": s.get("end"), "text": s.get("text", ""),
             "words": [{"word": w.get("word", ""), "start": w.get("start"), "end": w.get("end")} for w in s.get("words", [])]}
            for s in r.get("segments", [])]
    return {"language": r.get("language"), "segments": segs}


def transcribe(audio, lang: str | None = None, model: str = "small") -> dict:
    """Word timings for ``audio`` as whisper-style JSON. The first run downloads the model (the whisper
    package does that, maskot itself makes no network calls). Raises WordsError when no backend is installed."""
    audio = Path(audio)
    if not audio.is_file():
        raise WordsError(f"audio not found: {audio}")
    for backend in available_backends():
        try:
            fn = _faster_whisper if backend == "faster_whisper" else _mlx_whisper
            return fn(audio, lang, model)
        except ImportError:
            continue
    raise WordsError(INSTALL_HINT)
