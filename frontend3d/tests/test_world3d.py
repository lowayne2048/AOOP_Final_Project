"""T1-1: map coordinates in Panda3D's world, checked with Panda3D's own
node math (not only the formulas)."""

import math

import pytest
from panda3d.core import NodePath, PerspectiveLens, Point2, Point3, Vec3

from map_data import FP_FLOOR_HEIGHT
from frontend3d import world3d
from frontend3d.camera3d import place_camera, setup_lens


def _close(a, b, tolerance=1e-4) -> bool:
    return all(abs(p - q) <= tolerance for p, q in zip(a, b))


@pytest.mark.parametrize(
    "yaw, compass",
    [(-90.0, (0, 1, 0)), (0.0, (1, 0, 0)), (90.0, (0, -1, 0)), (180.0, (-1, 0, 0))],
)
def test_a_yaw_looks_the_same_way_on_the_map_and_in_the_world(yaw, compass) -> None:
    # North (-y on the map) is +Y in the world, east +X, south -Y, west -X.
    root = NodePath("root")
    camera = root.attachNewNode("camera")
    place_camera(camera, 100, 200, 80, yaw)
    forward = root.getRelativeVector(camera, Vec3(0, 1, 0))
    assert _close(forward, compass)
    on_map = (math.cos(math.radians(yaw)), math.sin(math.radians(yaw)))
    assert _close(forward, world3d.direction_to_world(*on_map))


def test_looking_up_is_a_positive_pitch_in_both() -> None:
    root = NodePath("root")
    camera = root.attachNewNode("camera")
    place_camera(camera, 0, 0, 80, -90.0, pitch_deg=20.0)
    forward = root.getRelativeVector(camera, Vec3(0, 1, 0))
    assert forward.z == pytest.approx(math.sin(math.radians(20.0)), abs=1e-5)
    assert forward.y > 0  # still north


def test_map_points_and_heights_in_metres() -> None:
    assert world3d.to_world(100, 250, 80) == (2.0, -5.0, 1.6)
    # The floors one over the other, 3.6 m apart.
    assert [world3d.floor_height(floor) for floor in (1, 2, 3, 4)] == [0, 180, 360, 540]
    assert world3d.to_world(0, 0, world3d.floor_height(3))[2] == pytest.approx(2 * FP_FLOOR_HEIGHT / 50)
    root = NodePath("root")
    camera = root.attachNewNode("camera")
    place_camera(camera, 100, 250, 80 + world3d.floor_height(2), -90.0)
    assert _close(camera.getPos(root), (2.0, -5.0, 1.6 + 3.6))


def test_a_rects_box_keeps_its_place_with_y_flipped() -> None:
    low, high = world3d.box_corners((100, 50, 20, 10), 8, 110)
    assert low == (2.0, -1.2, 0.16) and high == (2.4, -1.0, 2.2)


def test_eye_level_is_42_percent_down_the_view_across_80_degrees() -> None:
    lens = PerspectiveLens()
    setup_lens(lens, 16 / 9)
    assert lens.getFov()[0] == pytest.approx(80.0)
    point = Point2()
    assert lens.project(Point3(0, 10, 0), point)  # straight ahead at eye level
    assert (1 - point.y) / 2 == pytest.approx(0.42, abs=1e-6)
    # 40 degrees to the side is the view's edge (as fp_camera's focal).
    assert lens.project(Point3(10 * math.tan(math.radians(40)), 10, 0), point)
    assert point.x == pytest.approx(1.0, abs=1e-5)
