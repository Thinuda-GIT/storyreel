from __future__ import annotations

import pytest

from storyreel import motion
from storyreel.config import MOTIONS


def test_eased_expression() -> None:
    assert motion.eased(1) == "0"
    assert motion.eased(31) == "(1-cos(PI*min(in/30,1)))/2"


@pytest.mark.parametrize("name", MOTIONS)
def test_every_motion_builds_a_perspective(name: str) -> None:
    f = motion.perspective(name, 90)
    assert f.startswith("perspective=x0='")
    assert f.endswith(":interpolation=cubic:sense=source:eval=frame")


def test_zoom_in_window_starts_at_the_full_picture() -> None:
    z, x, y = motion.window("zoom_in", 60)
    assert z == f"(1+{motion.ZOOM}*{motion.eased(60)})"
    assert x == f"(W-W/{z})/2" and y == f"(H-H/{z})/2"


def test_pans_move_across_the_picture() -> None:
    _, x, _ = motion.window("pan_left", 60)
    assert x.startswith("(W-W/1.12)*(1-")
    _, _, y = motion.window("pan_down", 60)
    assert y.startswith("(H-H/1.12)*(")
    _, x, y = motion.window("pan_up", 60)
    assert x == "(W-W/1.12)/2" and "*(1-" in y
    _, x, _ = motion.window("pan_right", 60)
    assert x == f"(W-W/1.12)*{motion.eased(60)}"


def test_unknown_motion() -> None:
    with pytest.raises(ValueError, match="spin"):
        motion.window("spin", 10)


def test_scene_filter() -> None:
    f = motion.scene_filter("zoom_out", 30, 360, 640, "linear")
    assert f.startswith("scale=360:640:force_original_aspect_ratio=increase")
    assert "crop=360:640" in f and "format=yuv420p,perspective=" in f and "interpolation=linear" in f


def test_still_scene_has_no_move() -> None:
    assert "perspective" not in motion.scene_filter("none", 30, 360, 640)


def test_backdrop_is_blurred_and_darker() -> None:
    f = motion.backdrop_filter(1080, 1920)
    assert "gblur=sigma=27" in f and "brightness=-0.18" in f
