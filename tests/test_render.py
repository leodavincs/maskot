import json
import math
import subprocess
import wave

import numpy as np
import pytest

from maskot import media
from maskot.plan import PlanError, parse_plan
from maskot.render import RenderError, Renderer, render
from tests.conftest import needs_ffmpeg


def write_wav(path, seconds=1.0, sr=16000, bursts=((0.1, 0.4), (0.5, 0.9))):
    t = np.arange(int(sr * seconds)) / sr
    x = np.zeros_like(t)
    for a, b in bursts:
        m = (t >= a) & (t < b)
        x[m] = 0.4 * np.sin(2 * math.pi * 200 * t[m])
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(sr)
        w.writeframes((x * 32767).astype("<i2").tobytes())
    return path


def make_plan(tmp_path, mascot_dir, **over):
    d = {"audio": str(write_wav(tmp_path / "voice.wav")), "mascot": str(mascot_dir), "fps": 30, "size": [320, 180],
         "lang": "tr", "shots": [{"t": 0, "mascots": [{"pose": "neutral", "layout": "left"}]},
                                 {"t": 0.5, "mascots": [{"pose": "şapka göz", "layout": "close-right"}]}]}
    d.update(over)
    return parse_plan(d, tmp_path)


def test_frames_without_ffmpeg_pipe(tmp_path, mascot_dir):
    plan = make_plan(tmp_path, mascot_dir, audio=None, duration=0.5, background="#102030")
    frames = list(Renderer(plan).frames())
    assert len(frames) == 15
    a = np.asarray(frames[0])
    assert tuple(a[0, 0]) == (16, 32, 48, 255)
    assert (np.abs(a[..., :3].astype(int) - (16, 32, 48)).max(axis=2) > 10).any()  # something drawn


def test_render_is_deterministic(tmp_path, mascot_dir):
    plan = make_plan(tmp_path, mascot_dir, background="#000000")
    if not media.have_ffmpeg():
        pytest.skip("ffmpeg needed for audio")
    a = [np.asarray(f) for f in Renderer(plan).frames()]
    b = [np.asarray(f) for f in Renderer(plan).frames()]
    assert all(np.array_equal(x, y) for x, y in zip(a, b))
    # the mouth moves: talking frames differ from each other within the same shot
    assert not all(np.array_equal(a[1], f) for f in a[2:14])


def test_zero_shots_renders_background(tmp_path, mascot_dir):
    plan = make_plan(tmp_path, mascot_dir, audio=None, duration=0.2, shots=[], background="#ffffff")
    frames = list(Renderer(plan).frames())
    assert len(frames) == 6
    assert np.asarray(frames[3])[..., :3].min() == 255


def test_transparent_mp4_is_an_error(tmp_path, mascot_dir):
    plan = make_plan(tmp_path, mascot_dir, audio=None, duration=0.2, background="transparent")
    with pytest.raises(RenderError) as e:
        render(plan, tmp_path / "x.mp4", progress=False)
    assert "transparen" in str(e.value)


def test_unknown_format(tmp_path, mascot_dir):
    plan = make_plan(tmp_path, mascot_dir, audio=None, duration=0.2)
    with pytest.raises(RenderError):
        render(plan, tmp_path / "x.gif", progress=False)


def test_missing_audio_file(tmp_path, mascot_dir):
    plan = make_plan(tmp_path, mascot_dir, audio="nope.wav")
    with pytest.raises((RenderError, PlanError)) as e:
        list(Renderer(plan).frames())
    assert "nope.wav" in str(e.value)


@needs_ffmpeg
def test_mp4_duration_fps_size(tmp_path, mascot_dir):
    plan = make_plan(tmp_path, mascot_dir)
    out = render(plan, tmp_path / "out dir" / "ş out.mp4", progress=False)
    info = media.probe(out)
    v = info["video"]
    assert (v["width"], v["height"]) == (320, 180)
    assert v["fps"] == pytest.approx(30)
    assert info["duration"] == pytest.approx(1.0, abs=0.07)
    assert info["audio"] is not None


@needs_ffmpeg
def test_mov_has_alpha_and_transparent_corner(tmp_path, mascot_dir):
    plan = make_plan(tmp_path, mascot_dir)
    out = render(plan, tmp_path / "out.mov", progress=False)
    info = media.probe(out)
    assert "a" in info["video"]["pix_fmt"].replace("yuv", "")  # yuva444p10le etc.
    rgba = media.read_frame(out, 0.5, (320, 180))
    assert rgba[0, 0, 3] == 0 and rgba[-1, -1, 3] == 0
    assert rgba[..., 3].max() == 255


@needs_ffmpeg
def test_webm_has_alpha(tmp_path, mascot_dir):
    plan = make_plan(tmp_path, mascot_dir, audio=None, duration=0.3)
    out = render(plan, tmp_path / "out.webm", progress=False)
    rgba = media.read_frame(out, 0.1, (320, 180))
    assert rgba[0, 0, 3] == 0 and rgba[..., 3].max() > 200


@needs_ffmpeg
def test_no_audio_flag_and_range(tmp_path, mascot_dir):
    plan = make_plan(tmp_path, mascot_dir)
    out = render(plan, tmp_path / "part.mp4", start=0.4, end=0.8, audio=False, progress=False)
    info = media.probe(out)
    assert info["audio"] is None
    assert info["duration"] == pytest.approx(0.4, abs=0.07)


@needs_ffmpeg
def test_odd_size_rounded_down(tmp_path, mascot_dir, capsys):
    plan = make_plan(tmp_path, mascot_dir, size=[321, 181], audio=None, duration=0.2)
    out = render(plan, tmp_path / "odd.mp4", progress=False)
    v = media.probe(out)["video"]
    assert (v["width"], v["height"]) == (320, 180)
    assert "even" in capsys.readouterr().err


@needs_ffmpeg
def test_audio_shorter_and_longer_than_shots(tmp_path, mascot_dir):
    # last shot after the end of a 1 s audio: video stops with the audio, with a warning
    plan = make_plan(tmp_path, mascot_dir, shots=[{"t": 0, "mascots": [{"pose": "neutral", "layout": "left"}]},
                                                  {"t": 5, "mascots": [{"pose": "neutral", "layout": "right"}]}])
    r = Renderer(plan)
    assert r.duration == pytest.approx(1.0, abs=0.01)
    assert any("never shown" in w for w in r.warnings)
    # explicit duration longer than the audio: the rest is silent, the last shot holds
    plan = make_plan(tmp_path, mascot_dir, duration=1.5)
    out = render(plan, tmp_path / "long.mp4", progress=False)
    assert media.probe(out)["duration"] == pytest.approx(1.5, abs=0.07)


@needs_ffmpeg
def test_shot_before_audio_start(tmp_path, mascot_dir):
    plan = make_plan(tmp_path, mascot_dir, shots=[{"t": -2, "mascots": [{"pose": "neutral", "layout": "left"}]}])
    frames = list(Renderer(plan).frames())
    assert len(frames) == 30


@needs_ffmpeg
def test_cli_render(tmp_path, mascot_dir):
    import sys
    plan = {"audio": str(write_wav(tmp_path / "v.wav")), "mascot": str(mascot_dir), "size": [320, 180],
            "shots": [{"t": 0, "mascots": [{"pose": "neutral", "layout": "center"}]}]}
    (tmp_path / "plan.json").write_text(json.dumps(plan), encoding="utf-8")
    r = subprocess.run([sys.executable, "-m", "maskot", "render", str(tmp_path / "plan.json"), "-o", str(tmp_path / "c.mp4"),
                        "--to", "0.5", "--quiet"], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    assert media.probe(tmp_path / "c.mp4")["duration"] == pytest.approx(0.5, abs=0.07)
    bad = subprocess.run([sys.executable, "-m", "maskot", "render", str(tmp_path / "missing.json")], capture_output=True, text=True)
    assert bad.returncode == 2 and "not found" in bad.stderr


@needs_ffmpeg
def test_words_file_drives_shapes(tmp_path, mascot_dir):
    words = tmp_path / "w.json"
    words.write_text(json.dumps({"segments": [{"words": [{"word": "mama", "start": 0.1, "end": 0.4}]},
                                              {"text": "no words here", "start": 0.5, "end": 0.9}]}), encoding="utf-8")
    plan = make_plan(tmp_path, mascot_dir, words=str(words))
    r = Renderer(plan)
    assert r.schedule and r.schedule[0][2] == "M"
    assert len(list(r.frames())) == 30


@needs_ffmpeg
def test_cli_background_override_makes_mov_transparent(tmp_path, mascot_dir):
    import sys
    plan = {"audio": None, "duration": 0.3, "mascot": str(mascot_dir), "size": [320, 180], "background": "#ff0000",
            "shots": [{"t": 0, "mascots": [{"pose": "neutral", "layout": "center"}]}]}
    (tmp_path / "plan.json").write_text(json.dumps(plan), encoding="utf-8")
    out = tmp_path / "t.mov"
    r = subprocess.run([sys.executable, "-m", "maskot", "render", str(tmp_path / "plan.json"), "-o", str(out),
                        "--background", "transparent", "-q"], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    assert media.read_frame(out, 0.1, (320, 180))[0, 0, 3] == 0
    out2 = tmp_path / "blue.mp4"
    r = subprocess.run([sys.executable, "-m", "maskot", "render", str(tmp_path / "plan.json"), "-o", str(out2),
                        "--background", "#0000ff", "-q"], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    px = media.read_frame(out2, 0.1, (320, 180))[0, 0]
    assert px[2] > 200 and px[0] < 40


@needs_ffmpeg
@pytest.mark.parametrize("content", ['{"words": []}', '[{"word": "ana", "start": "0:01", "end": "0:02"}]',
                                     '{"segments": [{"words": []}, {}]}'])
def test_unusable_words_file_falls_back_to_loudness(tmp_path, mascot_dir, content):
    words = tmp_path / "empty words.json"
    words.write_text(content, encoding="utf-8")
    plan = make_plan(tmp_path, mascot_dir, words=str(words))
    r = Renderer(plan)
    assert r.schedule is None
    assert sum("empty words.json" in w for w in r.warnings) == 1
    frames = [np.asarray(f) for f in r.frames(0.1, 0.4)]
    assert len({f.tobytes() for f in frames}) > 2      # the mouth moves with loudness


def test_dead_ffmpeg_oserror_reports_stderr(tmp_path, mascot_dir, monkeypatch, capsys):
    """On Windows writing to a dead ffmpeg raises OSError(EINVAL) rather than BrokenPipeError."""
    import errno
    from maskot import cli
    from maskot import render as render_mod

    class FakeStdin:
        def write(self, data):
            raise OSError(errno.EINVAL, "Invalid argument")

        def close(self):
            raise OSError(errno.EINVAL, "Invalid argument")

    class FakeProc:
        def __init__(self, cmd, stdin=None, stderr=None):
            stderr.write(b"Unknown encoder 'nope'")
            self.stdin = FakeStdin()

        def wait(self):
            return 1

        def kill(self):
            pass

    monkeypatch.setattr(render_mod.subprocess, "Popen", FakeProc)
    monkeypatch.setattr(render_mod.media, "need_ffmpeg", lambda: "ffmpeg")
    monkeypatch.setattr(render_mod.media, "writer_command", lambda *a, **k: ["ffmpeg"])
    plan = {"audio": None, "duration": 0.2, "mascot": str(mascot_dir), "size": [160, 90],
            "shots": [{"t": 0, "mascots": [{"pose": "neutral", "layout": "left"}]}]}
    (tmp_path / "plan.json").write_text(json.dumps(plan), encoding="utf-8")
    code = cli.main(["render", str(tmp_path / "plan.json"), "-o", str(tmp_path / "x.mp4"), "-q"])
    assert code == 2
    assert "Unknown encoder 'nope'" in capsys.readouterr().err


def test_ffmpeg_failure_with_exit_zero_after_write_error_still_fails(tmp_path, mascot_dir, monkeypatch):
    from maskot import render as render_mod

    class FakeStdin:
        def write(self, data):
            raise BrokenPipeError()

        def close(self):
            pass

    class FakeProc:
        def __init__(self, cmd, stdin=None, stderr=None):
            self.stdin = FakeStdin()

        def wait(self):
            return 0

        def kill(self):
            pass

    monkeypatch.setattr(render_mod.subprocess, "Popen", FakeProc)
    monkeypatch.setattr(render_mod.media, "need_ffmpeg", lambda: "ffmpeg")
    monkeypatch.setattr(render_mod.media, "writer_command", lambda *a, **k: ["ffmpeg"])
    plan = make_plan(tmp_path, mascot_dir, audio=None, duration=0.2, size=[160, 90])
    with pytest.raises(RenderError):
        render(plan, tmp_path / "x.mp4", progress=False)
