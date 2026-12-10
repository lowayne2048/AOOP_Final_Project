"""R1a: the first-person camera and the per-column projection."""

from math import hypot, inf

import pytest

from fp_camera import FirstPersonCamera, project
from game_map import GameMap
from map_data import MENS_RESTROOM_MAP, WOMENS_RESTROOM_MAP
from render_geometry import Segment, cast_ray
from stall_manager import StallManager


def test_yaw_minus_90_looks_up_the_map_with_x_to_the_right() -> None:
    camera = FirstPersonCamera((0, 0))

    assert camera.forward == pytest.approx((0, -1))
    assert camera.right == pytest.approx((1, 0))
    camera.yaw_deg = 0
    assert camera.forward == pytest.approx((1, 0))
    assert camera.right == pytest.approx((0, 1))


def test_points_land_left_right_or_nowhere() -> None:
    camera = FirstPersonCamera((400, 300))

    assert camera.screen_x((400, 200)) == pytest.approx(camera.columns / 2)
    assert camera.screen_x((420, 200)) > camera.columns / 2
    assert camera.screen_x((380, 200)) < camera.columns / 2
    assert camera.screen_x((400, 400)) is None
    assert camera.to_camera((430, 250)) == pytest.approx((30, 50))


def test_a_wall_faced_square_on_has_the_same_depth_in_every_column() -> None:
    camera = FirstPersonCamera((400, 300))

    projection = project(camera, (Segment((0, 100), (800, 100), "wall"),))

    assert projection.depth == pytest.approx([200.0] * camera.columns)
    assert projection.segment == [0] * camera.columns
    # Where each column meets the wall, measured from its left end.
    middle = camera.columns // 2
    assert projection.along[middle] == pytest.approx(400 + 200 * 0.5 / camera.focal)


def test_a_face_running_behind_the_camera_is_cut_at_the_near_plane() -> None:
    camera = FirstPersonCamera((400, 300))
    # 20 px to the right, from 1300 px ahead to 100 px behind.
    projection = project(camera, (Segment((420, -1000), (420, 400), "wall"),))

    half = camera.columns // 2
    assert all(depth == inf for depth in projection.depth[:half])
    for column in range(half, camera.columns):
        ratio = (column + 0.5 - camera.columns / 2) / camera.focal
        expected = 20 / ratio if 20 / ratio <= 1300 else inf
        assert projection.depth[column] == pytest.approx(expected)


def _restroom(data) -> GameMap:
    return GameMap(data, StallManager.from_map_data(data))


@pytest.mark.parametrize("data", (MENS_RESTROOM_MAP, WOMENS_RESTROOM_MAP))
@pytest.mark.parametrize("door_angle", (0.0, 35.0, 90.0))
def test_projection_matches_a_ray_through_every_column(data, door_angle) -> None:
    game_map = _restroom(data)
    for stall in game_map.stall_manager.stalls.values():
        stall.door._angle_deg = min(door_angle, stall.door.max_open_angle_deg)
    segments = game_map.render_segments()
    places = ((416, 470), (300, 300), (420, 200), (404, 120), (600, 150))
    for position in places:
        for yaw in (-90, 0, 45, 180, -135, 97.5):
            camera = FirstPersonCamera(position, yaw)
            projection = project(camera, segments)
            for column in range(camera.columns):
                direction = camera.column_direction(column)
                hit = cast_ray(position, direction, segments)
                assert hit is not None, (position, yaw, column)
                expected = hit.distance / hypot(*direction)
                assert projection.depth[column] == pytest.approx(expected, abs=1e-6), (
                    position, yaw, column
                )
                if projection.segment[column] == hit.index:
                    assert projection.along[column] == pytest.approx(hit.along, abs=1e-6)
