"""G3.1: the failing camera sinks a little, never through the floor."""

from __future__ import annotations

import pytest
from panda3d.core import NodePath

from frontend3d import failing3d
from frontend3d.camera3d import place_camera
from frontend3d.world3d import PX_PER_M, floor_height
from map_data import FP_EYE_HEIGHT


def test_the_view_sinks_a_little_and_stays_over_the_floor() -> None:
    camera = NodePath("camera")
    floor = floor_height(2) / PX_PER_M
    place_camera(camera, 400, 300, floor_height(2) + FP_EYE_HEIGHT, 0.0)
    eye = camera.getZ()

    failing3d.falter(camera, 1.0, 3.0)  # the end of the failure

    assert eye - camera.getZ() == pytest.approx(failing3d.SINK_PX / PX_PER_M)
    assert camera.getZ() > floor + 0.5  # still well over 2F's floor
