import json
import subprocess
import sys

import numpy as np
import pytest
from PIL import Image

from maskot.detect import detect
from maskot.mascot import Mascot
from maskot.plan import load_plan
from maskot.render import Renderer
from tests.conftest import EXAMPLE, ROOT, needs_ffmpeg

POSES = ["neutral", "point", "think", "shrug", "cheer"]


def test_example_mascot_is_complete():
    m = Mascot.load(EXAMPLE)
    assert m.pose_names() == POSES
    for n in POSES:
        p = m.pose(n)
        assert p.image.mode == "RGBA" and p.image.getpixel((0, 0))[3] == 0
    assert m.pose("cheer").always_draw


@pytest.mark.parametrize("name", POSES)
def test_detection_on_example_poses_finds_mouth_inside_head(name):
    r = detect(Image.open(EXAMPLE / "poses" / f"{name}.png"))
    hx, hy, hw, hh = r["head"]
    assert r["mouth"] is not None, r
    mx, my = r["mouth"]
    assert hx < mx < hx + hw and hy < my < hy + hh
    truth = json.loads((EXAMPLE / "mascot.json").read_text(encoding="utf-8"))["poses"][name]
    assert abs(mx - truth["mouth"][0]) < 6 and abs(my - truth["mouth"][1]) < 12
    assert r["always_draw"] == truth["always_draw"]


def test_make_blob_is_deterministic(tmp_path):
    subprocess.run([sys.executable, str(ROOT / "examples" / "make_blob.py"), "--out", str(tmp_path)], check=True,
                   capture_output=True)
    for rel in ["mascot.json", "words.json", "audio.wav"]:
        assert (tmp_path / rel).read_bytes() == (EXAMPLE / rel).read_bytes(), rel
    for png in sorted((EXAMPLE / "poses").glob("*.png")) + sorted((EXAMPLE / "mouths").glob("*.png")):
        a = np.asarray(Image.open(png))
        b = np.asarray(Image.open(tmp_path / png.parent.name / png.name))
        assert np.array_equal(a, b), png.name


def test_example_plan_is_valid_and_uses_the_layout_families():
    plan = load_plan(EXAMPLE / "plan.json")
    plan.check()
    used = {e.position for s in plan.shots for e in s.mascots if isinstance(e.position, str)}
    assert {"left"} <= used
    assert any(u.startswith("close") for u in used)
    assert any(u.startswith("corner") for u in used)
    assert any(u.startswith("trio") for u in used)
    assert any(not s.mascots for s in plan.shots)   # some time off screen


@needs_ffmpeg
def test_example_frames_change(tmp_path):
    r = Renderer(load_plan(EXAMPLE / "plan.json"))
    assert r.duration == pytest.approx(6.0, abs=0.01)
    frames = [np.asarray(f) for i, f in enumerate(r.frames(0, 2.0)) if i % 5 == 0]
    assert len({f.tobytes() for f in frames}) > len(frames) // 2


@needs_ffmpeg
def test_example_renders_in_images_mouth_mode(tmp_path):
    import shutil
    d = tmp_path / "blob copy"
    shutil.copytree(EXAMPLE, d)
    data = json.loads((d / "mascot.json").read_text(encoding="utf-8"))
    data["mouth_mode"] = "images"
    (d / "mascot.json").write_text(json.dumps(data), encoding="utf-8")
    r = Renderer(load_plan(d / "plan.json"))
    frames = [np.asarray(f) for f in r.frames(0.3, 0.8)]
    assert len({f.tobytes() for f in frames}) > 5
