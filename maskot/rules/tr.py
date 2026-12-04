"""Turkish letter rules (ported from the prototype).

Vowels pick the shape: a e -> A, i -> I, o -> O, u -> U (each with its dotted/undotted pair).
b p m close the lips (M). Other consonants do not get a shape of their own: they borrow the
neighbouring vowel's shape at a reduced height, so the mouth moves syllable to syllable instead of
flapping on every letter.
"""

from __future__ import annotations

VOWELS = "aeıioöuüâîû"   # circumflex vowels (kâr, hâlâ) read as their plain vowel
VOWEL_SHAPE = {**{c: "A" for c in "aeâ"}, **{c: "I" for c in "ıiî"}, **{c: "O" for c in "oö"}, **{c: "U" for c in "uüû"}}
LIPS = "bpm"
DENTAL = "fvszdtnlrşçcj"   # neighbour vowel at 0.5 height
BACK = "kghy"              # neighbour vowel at 0.75 height
SOFT_G = "ğ"               # holds the previous vowel at full height

VOWEL_WEIGHT = 1.6
CONSONANT_WEIGHT = 1.0


def lower(word: str) -> str:
    """Turkish lowercasing: I -> ı and İ -> i (plain str.lower gets both wrong)."""
    return word.replace("I", "ı").replace("İ", "i").lower()


def letters(word: str) -> list[str]:
    return [c for c in lower(word) if c.isalpha()]


def word_shapes(word: str) -> list[tuple[float, str, float]]:
    hs = letters(word) or ["a"]   # a token with no letters (a number, a symbol) still sounds: open gently
    out = []
    for i, h in enumerate(hs):
        weight = VOWEL_WEIGHT if h in VOWELS else CONSONANT_WEIGHT
        if h in VOWELS:
            out.append((weight, VOWEL_SHAPE[h], 1.0))
            continue
        if h in LIPS:
            out.append((weight, "M", 1.0))
            continue
        before = next((x for x in reversed(hs[:i]) if x in VOWELS), None)
        after = next((x for x in hs[i + 1:] if x in VOWELS), None)
        if h == SOFT_G:
            neighbour, mult = (before or after or "e"), 1.0
        elif h in BACK:
            neighbour, mult = (after or before or "e"), 0.75
        else:  # dental and any letter we do not know
            neighbour, mult = (after or before or "e"), 0.5
        out.append((weight, VOWEL_SHAPE[neighbour], mult))
    return out
