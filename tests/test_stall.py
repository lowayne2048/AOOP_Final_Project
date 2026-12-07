from dataclasses import replace

import pytest

from map_data import MENS_RESTROOM_MAP, WOMENS_RESTROOM_MAP
from stall import Availability, DoorState, LockState, ResultCode
from stall_manager import StallManager


@pytest.mark.parametrize(
    ("map_data", "expected_count"),
    [(MENS_RESTROOM_MAP, 3), (WOMENS_RESTROOM_MAP, 4)],
)
def test_restroom_stall_counts_and_ids_are_unique(map_data, expected_count) -> None:
    manager = StallManager.from_map_data(map_data)

    assert len(manager.stalls) == expected_count
    assert len({stall.stall_id for stall in manager.stalls.values()}) == expected_count
    assert all(stall.restroom_id == manager.restroom_id for stall in manager.stalls.values())


def test_occupancy_and_lock_state_are_independent() -> None:
    first, second = list(StallManager.from_map_data(MENS_RESTROOM_MAP).stalls.values())[:2]
    occupant = object()

    first.set_occupant(occupant)
    assert first.occupant is occupant
    assert first.lock_state is LockState.UNLOCKED

    second.lock_door()
    assert second.occupant is None
    assert second.lock_state is LockState.LOCKED


def test_locked_closed_door_cannot_be_pulled() -> None:
    stall = next(iter(StallManager.from_map_data(MENS_RESTROOM_MAP).stalls.values()))
    stall.lock_door()

    result = stall.pull_door()

    assert result.success is False
    assert result.result_code is ResultCode.DOOR_LOCKED
    assert stall.door_state is DoorState.CLOSED


def test_unlocked_closed_door_can_be_pulled() -> None:
    stall = next(iter(StallManager.from_map_data(MENS_RESTROOM_MAP).stalls.values()))

    result = stall.pull_door()

    assert result.success is True
    assert result.result_code is ResultCode.DOOR_OPENED
    assert stall.door_state is DoorState.OPEN


def test_occupied_unlocked_door_can_be_pulled_without_clearing_occupant() -> None:
    stall = next(iter(StallManager.from_map_data(MENS_RESTROOM_MAP).stalls.values()))
    occupant = object()
    stall.set_occupant(occupant)

    result = stall.pull_door()

    assert result.result_code is ResultCode.DOOR_OPENED
    assert stall.occupant is occupant


def test_empty_knock_does_not_change_stall_state_or_open_door() -> None:
    stall = next(iter(StallManager.from_map_data(MENS_RESTROOM_MAP).stalls.values()))
    original_state = (stall.availability, stall.door_state, stall.lock_state, stall.occupant)

    result = stall.knock()

    assert result.result_code is ResultCode.KNOCK_EMPTY
    assert result.state_changed is False
    assert (stall.availability, stall.door_state, stall.lock_state, stall.occupant) == original_state


def test_unavailable_stalls_cannot_be_used() -> None:
    stall = next(iter(StallManager.from_map_data(MENS_RESTROOM_MAP).stalls.values()))

    for availability in (Availability.OUT_OF_ORDER, Availability.CLEANING):
        stall.set_availability(availability)
        assert stall.can_use() is False


def test_empty_available_unlocked_stall_can_be_used() -> None:
    stall = next(iter(StallManager.from_map_data(MENS_RESTROOM_MAP).stalls.values()))

    assert stall.can_use() is True


def test_closing_and_locking_are_separate_operations() -> None:
    stall = next(iter(StallManager.from_map_data(MENS_RESTROOM_MAP).stalls.values()))
    stall.pull_door()
    stall.close_door()

    assert stall.door_state is DoorState.CLOSED
    assert stall.lock_state is LockState.UNLOCKED
    stall.lock_door()
    assert stall.lock_state is LockState.LOCKED


def test_stall_state_changes_do_not_affect_another_stall() -> None:
    first, second = list(StallManager.from_map_data(MENS_RESTROOM_MAP).stalls.values())[:2]

    first.pull_door()
    first.set_availability(Availability.CLEANING)

    assert second.door_state is DoorState.CLOSED
    assert second.availability is Availability.AVAILABLE


def test_interaction_point_uses_world_coordinates_and_radius() -> None:
    stall = next(iter(StallManager.from_map_data(MENS_RESTROOM_MAP).stalls.values()))
    point = stall.interaction_point

    assert stall.is_near_interaction_point(point)
    assert stall.is_near_interaction_point(
        (point[0] + stall.interaction_radius, point[1])
    )
    assert not stall.is_near_interaction_point(
        (point[0] + stall.interaction_radius + 1, point[1])
    )


def test_managers_from_same_map_have_independent_mutable_stalls() -> None:
    first_manager = StallManager.from_map_data(MENS_RESTROOM_MAP)
    second_manager = StallManager.from_map_data(MENS_RESTROOM_MAP)
    stall_id = next(iter(first_manager.stalls))

    first_manager.get_stall(stall_id).set_availability(Availability.CLEANING)

    assert first_manager.get_stall(stall_id) is not second_manager.get_stall(stall_id)
    assert second_manager.get_stall(stall_id).availability is Availability.AVAILABLE


def test_nearby_stalls_are_returned_nearest_first() -> None:
    manager = StallManager.from_map_data(MENS_RESTROOM_MAP)

    nearby = manager.nearby_stalls((430, 142))

    assert nearby
    assert nearby[0].interaction_point == (430, 142)


def test_duplicate_stall_ids_are_rejected() -> None:
    config = MENS_RESTROOM_MAP.stalls[0]

    with pytest.raises(ValueError, match="Duplicate stall ID"):
        StallManager("mens", (config, replace(config, restroom_id="mens")))
