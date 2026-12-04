"""Language rules for lip sync.

A rules object turns one written word into mouth shapes. It needs a single function:

    word_shapes(word: str) -> list[tuple[float, str, float]]

returning one (weight, shape name, height multiplier) per sounded letter. The word's time is split over
the entries in proportion to their weights. Shape names are keys of ``maskot.lipsync.SHAPES``.

A language without rules returns None from ``get`` and the mouth follows loudness only.
"""

from __future__ import annotations

from types import ModuleType
from typing import Any

from . import tr

_REGISTRY: dict[str, Any] = {"tr": tr}


def get(lang: str | None) -> Any | None:
    """Rules for a language code such as "tr", or None when the language has no rules."""
    if not lang:
        return None
    return _REGISTRY.get(lang.lower().split("-")[0].split("_")[0])


def register(lang: str, rules: ModuleType | Any) -> None:
    """Add or replace the rules for a language code. ``rules`` must provide ``word_shapes``."""
    if not callable(getattr(rules, "word_shapes", None)):
        raise TypeError("rules must provide a word_shapes(word) function")
    _REGISTRY[lang.lower()] = rules


def languages() -> list[str]:
    return sorted(_REGISTRY)
