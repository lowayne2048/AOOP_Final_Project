"""R1a: the faces the first-person view sees come from the same walls,
fixtures and door panels as collision."""

import pytest

from game_map import GameMap
from map_data import MENS_RESTROOM_MAP, RESTROOM_EXIT_SPAN, WOMENS_RESTROOM_MAP
from render_geometry import Segment, cast_ray, rect_segments, static_segments
from stall_manager import StallManager


def _restroom(data=MENS_RESTROOM_MAP) -> GameMap:
    return GameMap(data, StallManager.from_map_data(data))


def _faces(segments) -> set[tuple[tuple[float, float], tuple[float, float]]]:
    return {(segment.a, segment.b) for segment in segments}


@pytest.mark.parametrize("data", (MENS_RESTROOM_MAP, WOMENS_RESTROOM_MAP))
def test_every_wall_and_fixture_has_its_four_faces(data) -> None:
    segments = static_segments(data)
    walls = [segment for segment in segments if segment.kind == "wall"]
    fixtures = [segment for segment in segments if segment.kind == "fixture"]

    assert len(walls) == 4 * len(data.walls)
    assert len(fixtures) == 4 * len(data.fixtures)
    for rect in data.walls:
        x, y, width, height = rect
        assert _faces(rect_segments(rect, "wall")) <= _faces(walls)
        corners = {point for face in _faces(rect_segments(rect, "wall")) for point in face}
        assert corners == {(x, y), (x + width, y), (x + width, y + height), (x, y + height)}
    for fixture in data.fixtures:
        assert _faces(rect_segments(fixture.rect, "fixture")) <= _faces(fixtures)


@pytest.mark.parametrize("data", (MENS_RESTROOM_MAP, WOMENS_RESTROOM_MAP))
def test_the_exit_gap_ends_in_an_exit_face(data) -> None:
    exit_left, exit_right = RESTROOM_EXIT_SPAN
    bottom = data.walkable_bounds[1] + data.walkable_bounds[3]
    exits = [segment for segment in static_segments(data) if segment.kind == "exit"]

    assert _faces(exits) == {((exit_left, bottom), (exit_right, bottom))}
    # Looking out through the gap, the view ends at the way out.
    hit = cast_ray((400, 480), (0, 1), static_segments(data))
    assert hit is not None
    assert static_segments(data)[hit.index].kind == "exit"
    assert hit.distance == pytest.approx(bottom - 480)


def test_door_faces_follow_the_panel() -> None:
    game_map = _restroom()
    stall = next(iter(game_map.stall_manager.stalls.values()))

    def door_faces():
        return [
            segment
            for segment in game_map.render_segments()
            if segment.kind == "door" and segment.stall_id == stall.stall_id
        ]

    corners = stall.door.corners
    assert [face.a for face in door_faces()] == list(corners)
    assert [face.b for face in door_faces()] == [*corners[1:], corners[0]]
    stall.door._angle_deg = 40.0
    assert stall.door.corners != corners
    assert [face.a for face in door_faces()] == list(stall.door.corners)


def test_a_shut_door_stops_a_ray_and_an_open_one_lets_it_into_the_stall() -> None:
    game_map = _restroom()
    stall = next(iter(game_map.stall_manager.stalls.values()))
    door_x, door_y, _, door_height = stall.door_rect
    centre_y = door_y + door_height / 2

    shut = cast_ray((400, centre_y), (1, 0), game_map.render_segments())
    assert shut is not None
    assert game_map.render_segments()[shut.index].kind == "door"
    assert shut.distance == pytest.approx(door_x - 400)

    stall.door._angle_deg = stall.door.max_open_angle_deg
    open_ = cast_ray((400, centre_y), (1, 0), game_map.render_segments())
    assert open_ is not None
    assert game_map.render_segments()[open_.index].kind == "wall"
    assert open_.point[0] > stall.interior_rect[0] + stall.interior_rect[2] - 1


def test_cast_ray_finds_the_nearest_face_and_where_along_it() -> None:
    segments = (
        Segment((100, 0), (100, 200), "wall"),
        Segment((50, -50), (50, 150), "wall"),
        Segment((0, 300), (200, 300), "wall"),
    )

    hit = cast_ray((0, 100), (2, 0), segments)

    assert hit is not None
    assert hit.index == 1
    assert hit.distance == pytest.approx(50)
    assert hit.along == pytest.approx(150)
    assert hit.point == pytest.approx((50, 100))
    assert cast_ray((0, 100), (1, 0), segments, max_distance=40) is None
    assert cast_ray((0, 100), (-1, 0), segments) is None


def test_cast_ray_ignores_parallel_faces_and_the_face_it_starts_on() -> None:
    segments = (Segment((0, 0), (100, 0), "wall"), Segment((50, -10), (50, 10), "wall"))

    hit = cast_ray((50, 0), (1, 0), segments)

    assert hit is None
    with pytest.raises(ValueError):
        cast_ray((0, 0), (0, 0), segments)
