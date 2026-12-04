import numpy as np
from PIL import Image

from maskot.lipsync import SHAPES, Shape
from maskot.mascot import Mascot, Pose, Style
from maskot.mouth import draw_mouth, nearest_mouth_image, patch_box
from tests.conftest import SKIN, draw_face


def make_pose(image, mouth=(100, 150), half=30, box=None):
    p = Pose("t", None, (10, 10, 180, 180), mouth, half, box or (mouth[0] - half, mouth[1] - 3, 2 * half, 6), SKIN)
    p._image = image
    return p


OPEN = Shape(1.0, 0.55, 0.0, 0.5)


def test_output_size_equals_pose_size():
    pose = make_pose(draw_face())
    out = draw_mouth(pose, OPEN, Style())
    assert out.size == pose.image.size and out.mode == "RGBA"


def test_pixels_outside_patch_unchanged():
    pose = make_pose(draw_face())
    out = np.asarray(draw_mouth(pose, OPEN, Style()))
    src = np.asarray(pose.image)
    x0, y0, x1, y1 = patch_box(pose, OPEN, Style())
    mask = np.ones(src.shape[:2], bool)
    mask[max(0, y0):y1, max(0, x0):x1] = False
    assert np.array_equal(out[mask], src[mask])
    assert not np.array_equal(out, src)


def test_nothing_drawn_where_pose_is_transparent():
    im = draw_face()
    a = np.asarray(im).copy()
    a[150:, :, 3] = 0           # the lower half of the mouth area is outside the character
    pose = make_pose(Image.fromarray(a))
    out = np.asarray(draw_mouth(pose, OPEN, Style()))
    assert (out[150:, :, 3] == 0).all()


def test_closed_and_open_differ():
    pose = make_pose(draw_face())
    closed = np.asarray(draw_mouth(pose, SHAPES["rest"], Style()))
    opened = np.asarray(draw_mouth(pose, OPEN, Style()))
    assert not np.array_equal(closed, opened)
    # the open mouth shows the inside colour, the closed one does not
    inside = np.array(Style().inside_color)
    def has_inside(a):
        return (np.abs(a[..., :3].astype(int) - inside).max(axis=2) < 12).sum()
    assert has_inside(opened) > 30 and has_inside(closed) == 0


def test_cover_hides_the_drawn_mouth():
    pose = make_pose(draw_face())
    out = np.asarray(draw_mouth(pose, SHAPES["rest"], Style(line_color=SKIN)))
    # with a skin-coloured line the old dark mouth line must be gone entirely
    region = out[144:157, 70:131, :3].astype(int)
    assert region.max(axis=2).min() > 70


def test_mouth_near_edge_and_tiny_pose_do_not_crash():
    small = Image.new("RGBA", (20, 16), SKIN + (255,))
    pose = make_pose(small, mouth=(18, 14), half=30, box=(0, 10, 20, 6))
    out = draw_mouth(pose, OPEN, Style())
    assert out.size == (20, 16)
    pose = make_pose(draw_face(), mouth=(2, 238), half=40)
    assert draw_mouth(pose, OPEN, Style(size=1.5)).size == (200, 240)


def test_style_colour_is_used():
    pose = make_pose(draw_face())
    out = np.asarray(draw_mouth(pose, SHAPES["M"], Style(line_color=(0, 200, 0))))
    green = (out[..., 1] > 150) & (out[..., 0] < 60) & (out[..., 2] < 60)
    assert green.sum() > 20


def test_images_mode_picks_m_for_m(mascot_dir):
    mouths = mascot_dir / "mouths"
    mouths.mkdir()
    colours = {"rest": (255, 0, 0), "a": (0, 255, 0), "i": (255, 255, 0), "o": (0, 255, 255), "u": (255, 0, 255), "m": (0, 0, 255)}
    for name, c in colours.items():
        Image.new("RGBA", (60, 20), c + (255,)).save(mouths / f"{name}.png")
    m = Mascot.load(mascot_dir)
    m.data["mouth_mode"] = "images"
    imgs = m.mouth_images()
    assert nearest_mouth_image(SHAPES["M"], imgs) == "m"
    assert nearest_mouth_image(SHAPES["O"], imgs) == "o"
    pose = m.pose("neutral")
    out = np.asarray(draw_mouth(pose, SHAPES["M"], m.style, mode="images", mouth_images=imgs))
    assert tuple(out[150, 100, :3]) == (0, 0, 255)


def test_images_mode_with_partial_set_falls_back_to_nearest_available():
    imgs = {"a": Image.new("RGBA", (10, 10)), "rest": Image.new("RGBA", (10, 10))}
    assert nearest_mouth_image(SHAPES["O"], imgs) == "a"
    assert nearest_mouth_image(SHAPES["M"], imgs) == "rest"


def test_cover_edge_leaves_no_halo():
    # on a flat skin area the cover patch must be invisible: no ringing at its border
    flat = Image.new("RGBA", (200, 200), SKIN + (255,))
    pose = make_pose(flat, mouth=(100, 100), half=40, box=(60, 97, 80, 6))
    out = np.asarray(draw_mouth(pose, Shape(0.4, 0.3, 1.0, 0.0), Style())).astype(int)
    far = np.ones((200, 200), bool)
    far[70:135, 75:126] = False      # the drawn mouth itself
    assert np.abs(out[far][:, :3] - np.array(SKIN)).max() <= 1
