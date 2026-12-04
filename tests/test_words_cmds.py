import json
import os
import subprocess
import sys

import pytest

from maskot import media
from maskot.lipsync import letter_schedule
from maskot.words import load_words, parse_words
from tests.conftest import needs_ffmpeg
from tests.test_render import write_wav

BLOCK_WHISPER = ("import sys; sys.modules['faster_whisper'] = None; sys.modules['mlx_whisper'] = None; "
                 "from maskot.cli import main; sys.exit(main(sys.argv[1:]))")


def maskot(*args, env=None, block_whisper=False):
    cmd = [sys.executable, "-c", BLOCK_WHISPER, *args] if block_whisper else [sys.executable, "-m", "maskot", *args]
    return subprocess.run(cmd, capture_output=True, text=True, env=env)


def test_whisper_segment_without_words_is_spread():
    words = parse_words({"segments": [
        {"start": 0.0, "end": 1.0, "text": " merhaba dünya", "words": []},
        {"start": 1.0, "end": 2.0, "text": "ignored", "words": [{"word": " selam", "start": 1.2, "end": 1.6}]},
        {"start": 2.0, "end": 3.0},                       # no text, no words
        {"text": "no times"},
    ]})
    assert [w[0] for w in words] == ["merhaba", "dünya", "selam"]
    assert words[0][1] == 0.0 and words[1][2] == pytest.approx(1.0)


def test_words_with_equal_start_and_end_do_not_crash():
    words = parse_words([{"word": "a", "start": 1.0, "end": 1.0}, {"word": "bab", "start": 1.0, "end": 1.5},
                         {"word": "x", "start": 2.0, "end": 1.0}, {"word": "y"}])
    assert [w[0] for w in words] == ["a", "bab"]
    sched = letter_schedule(words, "tr")
    assert [s for _, _, s, _ in sched] == ["M", "A", "M"]


def test_words_formats(tmp_path):
    p = tmp_path / "w.json"
    p.write_text(json.dumps({"words": [{"text": "bir", "start": 0, "end": 0.3}]}), encoding="utf-8")
    assert load_words(p) == [("bir", 0.0, 0.3)]
    with pytest.raises(ValueError):
        parse_words({"nothing": 1})


def test_words_without_whisper_exits_2_with_hint(tmp_path):
    audio = write_wav(tmp_path / "a.wav")
    r = maskot("words", str(audio), "-o", str(tmp_path / "w.json"), block_whisper=True)
    assert r.returncode == 2
    assert "pip install faster-whisper" in r.stderr
    assert not (tmp_path / "w.json").exists()


@needs_ffmpeg
def test_say_without_words_uses_loudness(tmp_path, mascot_dir):
    audio = write_wav(tmp_path / "voice.wav")
    out = tmp_path / "say out.mp4"
    r = maskot("say", str(mascot_dir), str(audio), "-o", str(out), "--quiet")
    assert r.returncode == 0, r.stderr
    info = media.probe(out)
    assert info["duration"] == pytest.approx(1.0, abs=0.07)
    assert (info["video"]["width"], info["video"]["height"]) == (1920, 1080)


@needs_ffmpeg
def test_say_with_pose_and_words(tmp_path, mascot_dir):
    audio = write_wav(tmp_path / "voice.wav")
    words = tmp_path / "w.json"
    words.write_text(json.dumps([{"word": "baba", "start": 0.1, "end": 0.9}]), encoding="utf-8")
    out = tmp_path / "s.webm"
    r = maskot("say", str(mascot_dir), str(audio), "--pose", "şapka göz", "--words", str(words), "--size", "640x360",
               "-o", str(out), "--quiet")
    assert r.returncode == 0, r.stderr
    assert media.probe(out)["video"]["width"] == 640


def test_say_unknown_pose(tmp_path, mascot_dir):
    audio = write_wav(tmp_path / "voice.wav")
    r = maskot("say", str(mascot_dir), str(audio), "--pose", "dance", "-o", str(tmp_path / "x.mp4"))
    assert r.returncode == 2 and "dance" in r.stderr


def test_layouts_command():
    r = maskot("layouts")
    assert r.returncode == 0
    assert "corner-right" in r.stdout and "1650" in r.stdout and "hang-left" in r.stdout


def test_doctor_reports_missing_ffmpeg(tmp_path):
    env = dict(os.environ, PATH=str(tmp_path))
    r = maskot("doctor", env=env)
    assert r.returncode == 1
    assert "ffmpeg" in r.stdout and "not found" in r.stdout
    assert "install" in r.stdout.lower()


@needs_ffmpeg
def test_doctor_ok():
    r = maskot("doctor")
    assert r.returncode == 0, r.stdout
    assert "libx264" in r.stdout and "prores_ks" in r.stdout
