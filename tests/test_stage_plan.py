import json

import numpy as np
import pytest
from PIL import Image, ImageDraw

from maskot import stage
from maskot.plan import PlanError, load_plan, parse_plan


def red_dot_image(head=(120, 80)):
    im = Image.new("RGBA", (200, 160), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    d.rectangle((0, 0, 199, 159), fill=(40, 40, 200, 255))
    d.ellipse((head[0] - 6, head[1] - 6, head[0] + 6, head[1] + 6), fill=(255, 0, 0, 255))
    return im


def red_centroid(frame):
    a = np.asarray(frame).astype(int)
    red = (a[..., 0] > 200) & (a[..., 1] < 80) & (a[..., 2] < 80)
    ys, xs = np.nonzero(red)
    return xs.mean(), ys.mean()


@pytest.mark.parametrize("tilt", [0, 14, 180, -7])
def test_head_centre_lands_on_point(tilt):
    frame = Image.new("RGBA", (1000, 600), (0, 0, 0, 0))
    stage.place(frame, red_dot_image(), (120, 80), 430.0, 330.0, 1.5, tilt)
    x, y = red_centroid(frame)
    assert abs(x - 430) < 1.5 and abs(y - 330) < 1.5


def test_place_off_frame_does_not_crash():
    frame = Image.new("RGBA", (100, 100), (0, 0, 0, 0))
    stage.place(frame, red_dot_image(), (120, 80), -5000, -5000, 1.0, 0)
    assert np.asarray(frame)[..., 3].max() == 0


def test_layouts_pinned_and_scaled():
    assert stage.LAYOUTS["left"] == (430, 330, 1.0, 0)
    assert stage.LAYOUTS["corner-right"] == (1650, 700, 0.62, 14)
    assert stage.LAYOUTS["hang-right"] == (1560, 250, 0.6, 180)
    assert len(stage.LAYOUTS) == 13
    assert stage.layout("left", (1920, 1080)) == (430, 330, 1.0, 0)
    x, y, s, t = stage.layout("center", (1280, 720))
    # positions are scaled to the output; scale stays in plan units (pixel_scale applies the frame factor)
    assert (x, y) == pytest.approx((640, 220)) and s == 1.0 and t == 0
    assert stage.resolve([960, 540, 0.5, 3], (960, 540)) == pytest.approx((480, 270, 0.5, 3))


def test_unknown_layout_names_known_ones():
    with pytest.raises(KeyError) as e:
        stage.layout("lefty", (1920, 1080))
    assert "lefty" in str(e.value) and "left" in str(e.value)


def test_pixel_scale_normalises_head_width():
    # a pose whose head is 2x the reference width is drawn at half the pixel scale
    assert stage.pixel_scale(1.0, 766, (1920, 1080)) == pytest.approx(0.5)
    assert stage.pixel_scale(1.0, 383, (960, 540)) == pytest.approx(0.5)


def plan_dict(**over):
    d = {"audio": None, "duration": 4, "mascot": "m",
         "shots": [{"t": 2.0, "mascots": [{"pose": "b", "layout": "right"}]},
                   {"t": 0.0, "mascots": [{"pose": "a", "layout": "left"},
                                          {"pose": "a", "layout": [100, 200, 0.5, 10], "delay": 0.5, "mute": True}]}]}
    d.update(over)
    return d


def test_plan_sorted_and_lookup_at_boundaries(tmp_path):
    p = parse_plan(plan_dict(), tmp_path)
    assert [s.t for s in p.shots] == [0.0, 2.0]
    assert p.shot_at(0.0).t == 0.0
    assert p.shot_at(1.999).t == 0.0
    assert p.shot_at(2.0).t == 2.0
    assert p.shot_at(100).t == 2.0
    assert p.fps == 30 and p.size == (1920, 1080)


def test_before_first_shot_is_empty(tmp_path):
    d = plan_dict()
    d["shots"] = [{"t": 1.0, "mascots": [{"pose": "a", "layout": "left"}]}]
    p = parse_plan(d, tmp_path)
    assert p.shot_at(0.5) is None
    assert p.visible(0.5) == []


def test_delay_hides_copy_until_its_time(tmp_path):
    p = parse_plan(plan_dict(), tmp_path)
    assert len(p.visible(0.2)) == 1
    assert len(p.visible(0.5)) == 2
    second = p.visible(0.6)[1]
    assert second.mute and second.position == [100, 200, 0.5, 10]


def test_zero_shots_and_negative_time(tmp_path):
    p = parse_plan(plan_dict(shots=[]), tmp_path)
    assert p.shot_at(1.0) is None and p.visible(1.0) == []
    p = parse_plan(plan_dict(shots=[{"t": -1, "mascots": [{"pose": "a", "layout": "left"}]}]), tmp_path)
    assert p.shot_at(0.0).t == -1


@pytest.mark.parametrize("bad,needle", [
    ({"shots": [{"t": 0, "mascots": [{"pose": "a", "layout": "lefty"}]}]}, "lefty"),
    ({"shots": [{"t": 0, "mascots": [{"layout": "left"}]}]}, "pose"),
    ({"shots": [{"mascots": []}]}, "shots[0]"),
    ({"shots": [{"t": 0, "mascots": [{"pose": "a", "layout": [1, 2]}]}]}, "layout"),
    ({"shots": [{"t": 0, "mascots": [{"pose": "a", "layout": "left", "delay": -1}]}]}, "delay"),
    ({"fps": 0}, "fps"),
    ({"size": [0, 10]}, "size"),
    ({"audio": None, "duration": None}, "duration"),
])
def test_plan_validation_errors(tmp_path, bad, needle):
    with pytest.raises(PlanError) as e:
        parse_plan(plan_dict(**bad), tmp_path)
    assert needle in str(e.value)


def test_plan_paths_are_relative_to_plan_file(tmp_path):
    d = tmp_path / "with space"
    d.mkdir()
    (d / "plan.json").write_text(json.dumps(plan_dict(audio="voice ş.wav", words="w.json", background="bg.png")), encoding="utf-8")
    p = load_plan(d / "plan.json")
    assert p.audio == d / "voice ş.wav"
    assert p.words == d / "w.json"
    assert p.background == d / "bg.png"
    assert p.entries_mascot_dirs() == {d / "m"}


def test_background_forms(tmp_path):
    assert parse_plan(plan_dict(background="#ff0000"), tmp_path).background == (255, 0, 0)
    assert parse_plan(plan_dict(background=[1, 2, 3]), tmp_path).background == (1, 2, 3)
    assert parse_plan(plan_dict(background="transparent"), tmp_path).background == "transparent"
    assert parse_plan(plan_dict(), tmp_path).background is None


def test_check_against_mascot_reports_unknown_pose(tmp_path, mascot_dir):
    d = plan_dict(mascot=str(mascot_dir), shots=[{"t": 0, "mascots": [{"pose": "dance", "layout": "left"}]}])
    p = parse_plan(d, tmp_path)
    with pytest.raises(PlanError) as e:
        p.check()
    assert "shots[0].mascots[0]" in str(e.value) and "dance" in str(e.value) and "neutral" in str(e.value)


@pytest.mark.parametrize("bad,needle", [
    ({"fps": float("nan")}, "fps"),
    ({"size": [float("inf"), 1080]}, "size"),
    ({"duration": float("inf")}, "duration"),
    ({"shots": [{"t": float("nan"), "mascots": []}]}, "t"),
    ({"shots": [{"t": 0, "mascots": [{"pose": "a", "layout": "left", "delay": float("inf")}]}]}, "delay"),
    ({"shots": [{"t": 0, "mascots": [{"pose": "a", "layout": [float("nan"), 1, 1, 0]}]}]}, "layout"),
])
def test_plan_rejects_nan_and_infinity(tmp_path, bad, needle):
    with pytest.raises(PlanError) as e:
        parse_plan(plan_dict(**bad), tmp_path)
    assert needle in str(e.value) and "finite" in str(e.value)


def test_plan_file_with_nan_literal(tmp_path):
    (tmp_path / "plan.json").write_text('{"duration": NaN, "shots": []}', encoding="utf-8")
    with pytest.raises(PlanError) as e:
        load_plan(tmp_path / "plan.json")
    assert "duration" in str(e.value)
