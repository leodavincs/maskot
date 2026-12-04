import math

import numpy as np
import pytest

from maskot import lipsync, rules
from maskot.lipsync import SHAPES, MouthState, Shape, envelope, letter_schedule


def shapes_of(schedule):
    return [(s, m) for _, _, s, m in schedule]


def test_pinned_shapes():
    assert SHAPES["A"] == Shape(1.00, 0.95, 0.0, 0.5)
    assert SHAPES["I"] == Shape(1.12, 0.40, 0.0, 1.0)
    assert SHAPES["O"] == Shape(0.60, 0.88, 1.0, 0.0)
    assert SHAPES["U"] == Shape(0.40, 0.46, 1.0, 0.0)
    assert SHAPES["M"] == Shape(0.85, 0.0, 0.0, 0.0)
    assert SHAPES["rest"] == Shape(1.0, 0.0, 0.0, 0.0)


def test_agiz_shapes_and_timing():
    sched = letter_schedule([("ağız", 1.0, 1.52)], "tr")
    assert shapes_of(sched) == [("A", 1.0), ("A", 1.0), ("I", 1.0), ("I", 0.5)]
    # vowels weigh 1.6, consonants 1.0: total 5.2 over 0.52 s
    durs = [b - a for a, b, _, _ in sched]
    assert durs == pytest.approx([0.16, 0.10, 0.16, 0.10])
    assert sched[0][0] == pytest.approx(1.0)
    assert sched[-1][1] == pytest.approx(1.52)


def test_baba_closes_on_b():
    sched = letter_schedule([("baba", 0.0, 1.0)], "tr")
    assert [s for _, _, s, _ in sched] == ["M", "A", "M", "A"]
    st = MouthState(sched, fps=30)
    for f in range(3):
        st.step((f + 0.5) / 30, 1.0)
    assert st.target == "M"
    assert st.target_shape.height == 0


def test_consonant_neighbour_rules():
    # k takes next vowel at 0.75; s takes next vowel at 0.5; word-final consonant takes previous vowel
    sched = letter_schedule([("kos", 0.0, 1.0)], "tr")
    assert shapes_of(sched) == [("O", 0.75), ("O", 1.0), ("O", 0.5)]
    sched = letter_schedule([("ün", 0.0, 1.0)], "tr")
    assert shapes_of(sched) == [("U", 1.0), ("U", 0.5)]


def test_turkish_dotted_capitals():
    assert [s for _, _, s, _ in letter_schedule([("IŞIK", 0, 1)], "tr")] == ["I", "I", "I", "I"]
    sched = letter_schedule([("İNEK", 0, 1)], "tr")
    assert shapes_of(sched) == [("I", 1.0), ("A", 0.5), ("A", 1.0), ("A", 0.75)]


def test_word_without_letters_does_not_crash():
    sched = letter_schedule([("...", 0.0, 0.3), ("", 0.3, 0.4), ("42", 0.4, 0.6)], "tr")
    assert all(a <= b for a, b, _, _ in sched)


def test_zero_length_word_is_skipped():
    assert letter_schedule([("ana", 1.0, 1.0)], "tr") == []


def test_unknown_language_is_loudness_only():
    assert rules.get("xx") is None
    assert letter_schedule([("hello", 0, 1)], "xx") is None
    st = MouthState(None, fps=30)
    for f in range(10):
        st.step(f / 30, 0.9)
    assert st.current.height > 0.2
    assert st.is_open


def test_silence_rests():
    sched = letter_schedule([("aaaa", 0.0, 2.0)], "tr")
    st = MouthState(sched, fps=30)
    for f in range(30):
        st.step(f / 30, 0.05)
    assert st.target == "rest"
    assert st.current.height < 1e-6
    st2 = MouthState(None, fps=30)
    for f in range(30):
        st2.step(f / 30, 0.09)
    assert st2.current.height < 1e-6


def test_smoothing_constant_and_height_rule():
    sched = letter_schedule([("a", 0.0, 1.0)], "tr")
    st = MouthState(sched, fps=30)
    out = st.step(0.5, 1.0)
    target_h = 0.95 * 0.62 * (0.6 + 0.55 * 1.0)
    assert out.height == pytest.approx(0.34 * target_h)
    assert st.target_shape.height == pytest.approx(target_h)
    # loudness above 1 is capped at 1 for the vowel opening
    st = MouthState(sched, fps=30)
    st.step(0.5, 1.2)
    assert st.target_shape.height == pytest.approx(target_h)


def test_smoothing_is_frame_rate_independent():
    sched = letter_schedule([("a", 0.0, 2.0)], "tr")
    a, b = MouthState(sched, fps=30), MouthState(sched, fps=60)
    for f in range(30):
        a.step(0.5, 1.0)
    for f in range(60):
        b.step(0.5, 1.0)
    assert a.current.height == pytest.approx(b.current.height, rel=1e-6)


def test_mouth_leads_audio():
    sched = letter_schedule([("a", 1.0, 2.0)], "tr")
    st = MouthState(sched, fps=30)
    st.step(0.98, 1.0)  # 0.98 + 0.03 lead is inside the word
    assert st.target == "A"


def test_head_bob():
    st = MouthState(None, fps=30)
    st.step(0.0, 1.0)
    assert st.bob == pytest.approx(0.25)


def test_envelope_normalised_and_clipped():
    sr, fps = 16000, 30
    t = np.arange(sr * 2) / sr
    amp = np.where(t < 1.0, 0.5, 0.1)
    x = (amp * np.sin(2 * math.pi * 220 * t)).astype(np.float32)
    env = envelope(x, sr, fps)
    assert len(env) == 60
    assert env.max() <= 1.2 + 1e-9
    assert env[:30].mean() > env[30:].mean() * 3


def test_envelope_of_silence_is_silent():
    env = envelope(np.zeros(16000, np.float32), 16000, 30)
    assert env.max() < 0.10


def test_envelope_has_no_drift():
    # 600 s at 30 fps must give exactly 18000 frames (533.33 samples per frame)
    env = envelope(np.ones(16000 * 600, np.float32) * 0.1, 16000, 30)
    assert len(env) == 18000


def test_circumflex_vowels():
    sched = letter_schedule([("kâr", 0.0, 1.0)], "tr")
    assert shapes_of(sched) == [("A", 0.75), ("A", 1.0), ("A", 0.5)]
    assert [s for _, _, s, _ in letter_schedule([("îû", 0.0, 1.0)], "tr")] == ["I", "U"]
    assert [s for _, _, s, _ in letter_schedule([("KÂR", 0.0, 1.0)], "tr")] == ["A", "A", "A"]
