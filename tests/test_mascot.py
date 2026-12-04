import json

import pytest

from maskot.mascot import Mascot, MascotError, Style, sample_skin
from tests.conftest import SKIN


def test_round_trip(mascot_dir):
    m = Mascot.load(mascot_dir)
    assert set(m.pose_names()) == {"neutral", "şapka göz"}
    p = m.pose("şapka göz")
    assert p.head_center == (100.0, 100.0)
    assert p.head_width == 180
    assert p.mouth == (100.0, 150.0)
    assert p.mouth_half_width == 30
    assert p.image.size == (200, 240)
    m.save()
    again = Mascot.load(mascot_dir)
    assert again.data["poses"]["neutral"]["mouth"] == [100, 150]
    assert json.loads((mascot_dir / "mascot.json").read_text(encoding="utf-8"))["version"] == 1


def test_skin_is_sampled_when_missing(mascot_dir):
    p = Mascot.load(mascot_dir).pose("neutral")
    assert all(abs(a - b) <= 8 for a, b in zip(p.skin, SKIN))


def test_sample_skin_ignores_dark_lines():
    from tests.conftest import draw_face
    im = draw_face()
    assert all(abs(a - b) <= 8 for a, b in zip(sample_skin(im, (70, 147, 60, 6), 30), SKIN))


def test_missing_mouth_names_pose_and_field(mascot_dir):
    data = json.loads((mascot_dir / "mascot.json").read_text(encoding="utf-8"))
    del data["poses"]["neutral"]["mouth"]
    (mascot_dir / "mascot.json").write_text(json.dumps(data), encoding="utf-8")
    m = Mascot.load(mascot_dir)
    with pytest.raises(MascotError) as e:
        m.pose("neutral")
    assert "neutral" in str(e.value) and "mouth" in str(e.value)


def test_missing_pose_file(mascot_dir):
    (mascot_dir / "poses" / "neutral.png").unlink()
    with pytest.raises(MascotError) as e:
        Mascot.load(mascot_dir).pose("neutral")
    assert "neutral" in str(e.value) and "not found" in str(e.value)


def test_unknown_pose_lists_known(mascot_dir):
    with pytest.raises(MascotError) as e:
        Mascot.load(mascot_dir).pose("dance")
    assert "dance" in str(e.value) and "neutral" in str(e.value)


def test_missing_mascot_json(tmp_path):
    with pytest.raises(MascotError) as e:
        Mascot.load(tmp_path)
    assert "mascot.json" in str(e.value)


def test_newer_version_rejected(mascot_dir):
    (mascot_dir / "mascot.json").write_text(json.dumps({"version": 99, "poses": {}}), encoding="utf-8")
    with pytest.raises(MascotError):
        Mascot.load(mascot_dir)


def test_load_or_new_scans_poses(mascot_dir):
    (mascot_dir / "mascot.json").unlink()
    m = Mascot.load_or_new(mascot_dir)
    assert set(m.pose_names()) == {"neutral", "şapka göz"}
    assert not m.is_complete("neutral")


def test_style_defaults_and_colours():
    s = Style.from_dict({"line_color": "#ff0000", "size": 1.2})
    assert s.line_color == (255, 0, 0)
    assert s.size == 1.2
    assert s.inside_color == (58, 20, 22)


def test_mouth_box_defaults_from_mouth(mascot_dir):
    data = json.loads((mascot_dir / "mascot.json").read_text(encoding="utf-8"))
    del data["poses"]["neutral"]["mouth_box"]
    (mascot_dir / "mascot.json").write_text(json.dumps(data), encoding="utf-8")
    p = Mascot.load(mascot_dir).pose("neutral")
    x, y, w, h = p.mouth_box
    assert x <= 70 and x + w >= 130 and y < 150 < y + h
