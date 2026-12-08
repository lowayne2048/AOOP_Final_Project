from math import cos, radians, sin

import pytest

from map_data import MENS_RESTROOM_MAP, WOMENS_RESTROOM_MAP
from npc import MaleNormalStudent
from stall import DoorState, LockState, ResultCode
from stall_door import (
    DEFAULT_STALL_DOOR_SETTINGS,
    DoorMotionState,
    StallDoor,
)
from stall_manager import StallManager


def _simulate_open_door(fps: int, duration: float) -> StallDoor:
    door = StallDoor((450, 100, 14, 48))
    door.request_open()
    for _ in range(round(fps * duration)):
        door.update(1 / fps)
    return door


def test_door_motion_is_consistent_across_frame_rates() -> None:
    doors = [_simulate_open_door(fps, 0.8) for fps in (30, 60, 120)]

    assert [door.angle_deg for door in doors] == pytest.approx(
        [doors[0].angle_deg] * 3,
        abs=1e-8,
    )
    assert [door.angular_velocity_deg_s for door in doors] == pytest.approx(
        [doors[0].angular_velocity_deg_s] * 3,
        abs=1e-8,
    )


def test_all_seven_stalls_share_settings_but_not_door_motion() -> None:
    stalls = [
        *StallManager.from_map_data(MENS_RESTROOM_MAP).stalls.values(),
        *StallManager.from_map_data(WOMENS_RESTROOM_MAP).stalls.values(),
    ]

    assert len(stalls) == 7
    assert all(stall.door.settings is DEFAULT_STALL_DOOR_SETTINGS for stall in stalls)

    first, second = stalls[:2]
    first.pull_door()
    first.update_door(0.1)

    assert first.door.angle_deg > 0
    assert second.door.angle_deg == 0


def test_open_door_automatically_returns_to_closed_without_input() -> None:
    door = StallDoor((450, 100, 14, 48))
    door.request_open()

    for _ in range(360):
        door.update(1 / 120)

    assert door.angle_deg == 0
    assert door.angular_velocity_deg_s == 0
    assert door.motion_state is DoorMotionState.CLOSED


def test_closing_acceleration_and_speed_are_limited_and_angle_is_bounded() -> None:
    door = StallDoor((450, 100, 14, 48))
    door.request_open()
    door.update(0.375, blocked=True)
    assert door.angle_deg == 90

    previous_velocity = door.angular_velocity_deg_s
    for _ in range(120):
        door.update(1 / 120)
        assert 0 <= door.angle_deg <= door.max_open_angle_deg
        assert abs(door.angular_velocity_deg_s) <= door.max_close_speed_deg_s
        assert abs(door.angular_velocity_deg_s - previous_velocity) <= (
            door.angular_acceleration_deg_s2 / 120 + 1e-8
        )
        previous_velocity = door.angular_velocity_deg_s


@pytest.mark.parametrize(
    "map_data",
    [MENS_RESTROOM_MAP, WOMENS_RESTROOM_MAP],
)
def test_all_doors_hinge_at_the_top_and_swing_right_into_the_stall(map_data) -> None:
    manager = StallManager.from_map_data(map_data)

    for stall in manager.stalls.values():
        door = stall.door
        x, y, width, height = stall.door_rect
        assert door.hinge_side == "start"
        assert door.hinge == pytest.approx((x + width / 2, y))

        door.request_open()
        door.update(0.125)
        opening_far_end = (
            (door.corners[1][0] + door.corners[2][0]) / 2,
            (door.corners[1][1] + door.corners[2][1]) / 2,
        )
        assert opening_far_end[0] > door.hinge[0]
        assert opening_far_end[1] < door.hinge[1] + height

        door.update(0.25, blocked=True)
        fully_open_far_end = (
            (door.corners[1][0] + door.corners[2][0]) / 2,
            (door.corners[1][1] + door.corners[2][1]) / 2,
        )
        assert fully_open_far_end == pytest.approx(
            (door.hinge[0] + height, door.hinge[1])
        )
        assert door.hinge == pytest.approx((x + width / 2, y))


def test_explicit_hinge_position_overrides_default_side() -> None:
    door = StallDoor(
        (450, 100, 14, 48),
        hinge_position=(457, 148),
        hinge_side="start",
    )

    assert door.hinge_side == "end"
    door.request_open()
    door.update(0.375, blocked=True)
    assert min(x for x, _ in door.corners) >= door.hinge[0] - 1e-8


@pytest.mark.parametrize("map_data", [MENS_RESTROOM_MAP, WOMENS_RESTROOM_MAP])
def test_automatic_close_reverses_the_opening_geometry(map_data) -> None:
    manager = StallManager.from_map_data(map_data)

    for stall in manager.stalls.values():
        door = stall.door
        hinge = door.hinge
        door.request_open()

        while door.motion_state is not DoorMotionState.OPEN:
            door.update(1 / 120)

        assert door.motion_state is DoorMotionState.OPEN
        assert door.angle_deg == door.max_open_angle_deg == 90
        assert door.hinge == hinge

        seen_closing = False
        for _ in range(600):
            previous_angle = door.angle_deg
            door.update(1 / 120)
            assert door.hinge == hinge
            if door.motion_state is DoorMotionState.CLOSING:
                seen_closing = True
                assert door.angle_deg <= previous_angle
                # The moving end follows the same hinge-centered arc on return.
                far_end = (
                    (door.corners[1][0] + door.corners[2][0]) / 2,
                    (door.corners[1][1] + door.corners[2][1]) / 2,
                )
                expected_x = hinge[0] + door.length * sin(radians(door.angle_deg))
                expected_y = hinge[1] + door.length * cos(radians(door.angle_deg))
                assert far_end == pytest.approx((expected_x, expected_y))
            if door.motion_state is DoorMotionState.CLOSED:
                break

        assert seen_closing
        assert door.motion_state is DoorMotionState.CLOSED
        assert door.angle_deg == 0
        assert door.hinge == hinge


def test_door_leaf_dimensions_match_closed_and_open_geometry() -> None:
    door = StallDoor((450, 100, 14, 48))

    xs = [x for x, _ in door.corners]
    ys = [y for _, y in door.corners]
    assert (min(xs), max(xs), min(ys), max(ys)) == pytest.approx(
        (450, 464, 100, 148)
    )

    door.request_open()
    door.update(0.375, blocked=True)
    xs = [x for x, _ in door.corners]
    ys = [y for _, y in door.corners]
    assert (min(xs), max(xs), min(ys), max(ys)) == pytest.approx(
        (457, 505, 93, 107)
    )


def test_door_state_is_closed_or_open_only_at_the_physical_endpoints() -> None:
    stall = next(iter(StallManager.from_map_data(MENS_RESTROOM_MAP).stalls.values()))
    stall.pull_door()
    stall.update_door(0.125)

    assert stall.door_angle_deg == pytest.approx(30)
    assert stall.door_state is DoorState.OPENING

    stall.update_door(0.25, blocked=True)
    assert stall.door_angle_deg == 90
    assert stall.door_state is DoorState.OPEN


def test_locked_door_rejects_open_and_auto_close_does_not_lock() -> None:
    stall = next(iter(StallManager.from_map_data(MENS_RESTROOM_MAP).stalls.values()))
    stall.lock_door()

    result = stall.pull_door()

    assert result.result_code is ResultCode.DOOR_LOCKED
    assert stall.door_angle_deg == 0

    stall.unlock_door()
    stall.pull_door()
    for _ in range(360):
        stall.update_door(1 / 120)

    assert stall.door_state is DoorState.CLOSED
    assert stall.lock_state is LockState.UNLOCKED


def test_occupied_open_request_notifies_npc_once_for_the_animation() -> None:
    class CountingStudent(MaleNormalStudent):
        def __init__(self) -> None:
            super().__init__("npc-door-count", "Counting student")
            self.open_count = 0

        def on_door_opened(self):
            self.open_count += 1
            return super().on_door_opened()

    stall = next(iter(StallManager.from_map_data(MENS_RESTROOM_MAP).stalls.values()))
    npc = CountingStudent()
    stall.set_occupant(npc)

    result = stall.pull_door()
    for _ in range(360):
        stall.update_door(1 / 120)

    assert result.npc_reaction is not None
    assert npc.open_count == 1
    assert stall.occupant is npc
    assert npc.current_stall is stall


# --- Task 04D-1.2: hold_open and snap_open -------------------------------


def _fully_open_door() -> StallDoor:
    door = StallDoor((450, 100, 14, 64))
    door.request_open()
    door.update(1.0, hold_open=True)
    return door


def test_hold_open_finishes_opening_instead_of_stopping_part_way() -> None:
    door = StallDoor((450, 100, 14, 64))
    door.request_open()

    door.update(0.1, hold_open=True)
    assert 0 < door.angle_deg < door.max_open_angle_deg
    assert door.motion_state is DoorMotionState.OPENING

    door.update(0.5, hold_open=True)
    assert door.is_fully_open
    assert door.motion_state is DoorMotionState.OPEN


def test_hold_open_keeps_door_fully_open_indefinitely() -> None:
    door = _fully_open_door()

    for _ in range(600):
        door.update(1 / 60, hold_open=True)

    assert door.is_fully_open
    assert door.motion_state is DoorMotionState.OPEN


def test_released_hold_restarts_the_full_close_delay() -> None:
    door = _fully_open_door()
    hold = DEFAULT_STALL_DOOR_SETTINGS.open_hold_s

    door.update(hold * 0.9)
    assert door.is_fully_open
    door.update(1.0, hold_open=True)
    door.update(hold * 0.9)
    assert door.is_fully_open
    assert door.motion_state is DoorMotionState.OPEN

    door.update(hold * 0.2 + 2.0)
    assert door.is_fully_closed
    assert door.motion_state is DoorMotionState.CLOSED


def test_hold_open_never_opens_a_closed_door() -> None:
    door = StallDoor((450, 100, 14, 64))

    door.update(1.0, hold_open=True)

    assert door.is_fully_closed
    assert door.motion_state is DoorMotionState.CLOSED


def test_blocked_open_door_returns_to_held_open_when_still_near() -> None:
    door = _fully_open_door()
    door.update(0.1, blocked=True, hold_open=True)
    assert door.motion_state is DoorMotionState.BLOCKED

    door.update(0.1, hold_open=True)

    assert door.is_fully_open
    assert door.motion_state is DoorMotionState.OPEN


def test_snap_open_puts_door_fully_open_at_rest() -> None:
    door = StallDoor((450, 100, 14, 64))

    door.snap_open()

    assert door.is_fully_open
    assert door.angular_velocity_deg_s == 0
    assert door.motion_state is DoorMotionState.OPEN


# --- Task 04D-2: rotating panel collision -------------------------------

from stall_door import polygon_overlaps_rect


def test_overlap_uses_real_panel_shape_not_its_bounding_box() -> None:
    door = StallDoor((450, 100, 14, 64))
    door.update(0)  # closed
    angled = 45.0
    xs = [x for x, _ in door.corners_at(angled)]
    ys = [y for _, y in door.corners_at(angled)]
    # Bottom-left corner of the panel's bounding box: inside the AABB,
    # but well clear of the diagonal panel itself.
    corner_probe = (min(xs), max(ys) - 8, 8, 8)

    assert min(xs) < corner_probe[0] + 8 and max(ys) > corner_probe[1]
    assert not door.intersects_rect(corner_probe, angle_deg=angled)
    # A probe straddling the panel centre line does overlap.
    hinge_x, hinge_y = door.hinge
    mid = (hinge_x + 32 * sin(radians(45)), hinge_y + 32 * cos(radians(45)))
    assert door.intersects_rect((mid[0] - 4, mid[1] - 4, 8, 8), angle_deg=angled)


def test_touching_edges_do_not_count_as_overlap() -> None:
    square = ((0.0, 0.0), (10.0, 0.0), (10.0, 10.0), (0.0, 10.0))

    assert not polygon_overlaps_rect(square, (10, 0, 5, 5))
    assert polygon_overlaps_rect(square, (9, 0, 5, 5))


def test_closed_panel_fills_exactly_the_door_rect() -> None:
    door = StallDoor((450, 100, 14, 64))
    xs = sorted({round(x, 6) for x, _ in door.corners})
    ys = sorted({round(y, 6) for _, y in door.corners})

    assert (xs[0], ys[0], xs[-1] - xs[0], ys[-1] - ys[0]) == (450, 100, 14, 64)


def _closing_door_with_obstacle_in_path() -> tuple[StallDoor, tuple[float, ...]]:
    door = _fully_open_door()
    door.update(DEFAULT_STALL_DOOR_SETTINGS.open_hold_s + 0.05)
    assert door.motion_state is DoorMotionState.CLOSING
    # A body inside the stall, in the sweep between the panel and the wall.
    hinge_x, hinge_y = door.hinge
    obstacle = (hinge_x + 10, hinge_y + 30, 24, 24)
    assert not door.intersects_rect(obstacle)
    return door, obstacle


def test_closing_door_stops_before_touching_an_obstacle_and_never_overlaps() -> None:
    door, obstacle = _closing_door_with_obstacle_in_path()

    for _ in range(240):
        door.update(1 / 60, obstacles=(obstacle,))
        assert not door.intersects_rect(obstacle)

    assert door.motion_state is DoorMotionState.BLOCKED
    assert 0 < door.angle_deg < door.max_open_angle_deg
    assert door.angular_velocity_deg_s == 0


def test_blocked_door_resumes_closing_when_obstacle_leaves() -> None:
    door, obstacle = _closing_door_with_obstacle_in_path()
    door.update(2.0, obstacles=(obstacle,))
    stopped_at = door.angle_deg

    # The closer keeps pressing, so the panel may creep a hair closer, but it
    # stays stopped part-way and never enters the obstacle.
    door.update(0.5, obstacles=(obstacle,))
    assert abs(door.angle_deg - stopped_at) < 1.0
    assert door.angle_deg > 0
    assert not door.intersects_rect(obstacle)

    door.update(3.0)
    assert door.is_fully_closed
    assert door.motion_state is DoorMotionState.CLOSED


def test_obstacles_never_stop_a_door_from_opening() -> None:
    door = StallDoor((450, 100, 14, 64))
    hinge_x, hinge_y = door.hinge
    person_inside = (hinge_x + 10, hinge_y + 20, 24, 24)
    door.request_open()

    door.update(0.5, obstacles=(person_inside,))

    assert door.is_fully_open
