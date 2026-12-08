from dataclasses import replace

import pytest

from behavior import EatingBehavior, SmokingBehavior
from map_data import MENS_RESTROOM_MAP, WOMENS_RESTROOM_MAP
from npc import MaleDelinquentStudent, MaleLonerStudent, MaleNPC
from stall import (
    Availability,
    DoorState,
    EventCode,
    LockState,
    NPCReactionCode,
    ResultCode,
)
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
    manager = StallManager.from_map_data(MENS_RESTROOM_MAP)
    first, second = list(manager.stalls.values())[:2]
    occupant = MaleNPC("npc-first", "First occupant")

    first.set_occupant(occupant)
    assert first.occupant is occupant
    assert occupant.current_stall is first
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
    assert stall.door_state is DoorState.OPENING


def test_occupied_unlocked_door_can_be_pulled_without_clearing_occupant() -> None:
    manager = StallManager.from_map_data(MENS_RESTROOM_MAP)
    stall = next(iter(manager.stalls.values()))
    occupant = MaleNPC("npc-door", "Door occupant")
    manager.enter_stall(occupant, stall)

    result = stall.pull_door()

    assert result.result_code is ResultCode.DOOR_OPENED
    assert stall.occupant is occupant
    assert result.npc_reaction is not None
    assert result.npc_reaction.result_code is NPCReactionCode.DISTURBED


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
    # Probe toward the aisle: the stall side has its own inside point now.
    assert stall.is_near_interaction_point(
        (point[0] - stall.interaction_radius, point[1])
    )
    assert not stall.is_near_interaction_point(
        (point[0] - stall.interaction_radius - 1, point[1])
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


def test_occupied_stall_cannot_overwrite_its_npc() -> None:
    stall = next(iter(StallManager.from_map_data(MENS_RESTROOM_MAP).stalls.values()))
    original = MaleNPC("npc-original", "Original")
    replacement = MaleNPC("npc-replacement", "Replacement")
    stall.set_occupant(original)

    result = stall.set_occupant(replacement)

    assert result.success is False
    assert result.result_code is ResultCode.STALL_OCCUPIED
    assert stall.occupant is original
    assert original.current_stall is stall
    assert replacement.current_stall is None


def test_none_cannot_be_assigned_as_an_occupant() -> None:
    stall = next(iter(StallManager.from_map_data(MENS_RESTROOM_MAP).stalls.values()))

    result = stall.set_occupant(None)

    assert result.success is False
    assert result.result_code is ResultCode.OCCUPANT_REQUIRED
    assert stall.occupant is None


def test_npc_cannot_enter_two_stalls_at_once() -> None:
    manager = StallManager.from_map_data(MENS_RESTROOM_MAP)
    first, second = list(manager.stalls.values())[:2]
    npc = MaleNPC("npc-one-stall", "One-stall NPC")

    assert manager.enter_stall(npc, first).success
    result = manager.enter_stall(npc, second)

    assert result.success is False
    assert result.result_code is ResultCode.NPC_ALREADY_IN_STALL
    assert npc.current_stall is first
    assert first.occupant is npc
    assert second.occupant is None


def test_manager_entry_keeps_npc_and_stall_relationships_consistent() -> None:
    manager = StallManager.from_map_data(MENS_RESTROOM_MAP)
    stall = next(iter(manager.stalls.values()))
    npc = MaleNPC("npc-managed", "Managed NPC")

    result = manager.enter_stall(npc, stall)

    assert result.success
    assert result.result_code is ResultCode.OCCUPANT_SET
    assert stall.occupant is npc
    assert npc.current_stall is stall


@pytest.mark.parametrize(
    "availability",
    [Availability.OUT_OF_ORDER, Availability.CLEANING],
)
def test_unavailable_stalls_reject_npc_entry_without_mutating_either_side(
    availability: Availability,
) -> None:
    manager = StallManager.from_map_data(MENS_RESTROOM_MAP)
    stall = next(iter(manager.stalls.values()))
    npc = MaleNPC("npc-rejected", "Rejected")
    stall.set_availability(availability)

    result = manager.enter_stall(npc, stall)

    assert result.success is False
    assert result.result_code is ResultCode.STALL_UNAVAILABLE
    assert stall.occupant is None
    assert npc.current_stall is None


def test_locked_door_does_not_prevent_occupancy() -> None:
    manager = StallManager.from_map_data(MENS_RESTROOM_MAP)
    stall = next(iter(manager.stalls.values()))
    npc = MaleNPC("npc-locked", "Locked-door occupant")
    stall.lock_door()

    result = manager.enter_stall(npc, stall)

    assert result.success
    assert stall.occupant is npc
    assert npc.current_stall is stall
    assert stall.lock_state is LockState.LOCKED


def test_manager_leave_clears_both_sides_of_the_relationship() -> None:
    manager = StallManager.from_map_data(MENS_RESTROOM_MAP)
    stall = next(iter(manager.stalls.values()))
    npc = MaleNPC("npc-leaving", "Leaving NPC")
    manager.enter_stall(npc, stall)

    result = manager.leave_stall(npc, stall)

    assert result.success
    assert result.result_code is ResultCode.OCCUPANT_CLEARED
    assert stall.occupant is None
    assert npc.current_stall is None


def test_failed_entry_does_not_leave_relationships_inconsistent() -> None:
    manager = StallManager.from_map_data(MENS_RESTROOM_MAP)
    first, second = list(manager.stalls.values())[:2]
    existing_npc = MaleNPC("npc-existing", "Existing")
    rejected_npc = MaleNPC("npc-rejected", "Rejected")
    manager.enter_stall(existing_npc, first)

    result = manager.enter_stall(rejected_npc, first)

    assert result.success is False
    assert result.result_code is ResultCode.STALL_OCCUPIED
    assert first.occupant is existing_npc
    assert existing_npc.current_stall is first
    assert rejected_npc.current_stall is None
    assert second.occupant is None


def test_npc_behaviors_produce_distinct_knock_reactions_and_event_codes() -> None:
    manager = StallManager.from_map_data(MENS_RESTROOM_MAP)
    first, second = list(manager.stalls.values())[:2]
    delinquent = MaleDelinquentStudent(
        "npc-delinquent",
        "Delinquent",
        behavior=SmokingBehavior(),
        behavior_context={"smoking_allowed": True},
    )
    loner = MaleLonerStudent(
        "npc-loner",
        "Loner",
        behavior=EatingBehavior(),
        behavior_context={"eating_allowed": True},
    )
    manager.enter_stall(delinquent, first)
    manager.enter_stall(loner, second)

    first_response = first.knock()
    second_response = second.knock()

    assert first_response.result_code is ResultCode.KNOCK_OCCUPIED
    assert second_response.result_code is ResultCode.KNOCK_OCCUPIED
    assert first_response.npc_reaction is not None
    assert second_response.npc_reaction is not None
    assert first_response.npc_reaction.result_code is NPCReactionCode.STARTLED
    assert first_response.npc_reaction.event_codes == (EventCode.SMOKE,)
    assert second_response.npc_reaction.event_codes == (EventCode.EATING,)
    assert first_response.message != second_response.message
    assert first.door_state is DoorState.CLOSED


def test_opening_occupied_unlocked_stall_notifies_npc_and_keeps_occupant() -> None:
    manager = StallManager.from_map_data(MENS_RESTROOM_MAP)
    stall = next(iter(manager.stalls.values()))
    npc = MaleDelinquentStudent(
        "npc-smoking",
        "Smoking NPC",
        behavior=SmokingBehavior(),
        behavior_context={"smoking_allowed": True},
    )
    manager.enter_stall(npc, stall)

    result = stall.pull_door()

    assert result.success
    assert result.result_code is ResultCode.DOOR_OPENED
    assert result.npc_reaction is not None
    assert result.npc_reaction.result_code is NPCReactionCode.DISTURBED
    assert result.npc_reaction.event_codes == (EventCode.SMOKE,)
    assert stall.occupant is npc
    assert npc.current_stall is stall


# --- Task 04D-1.2: cleaning doors and inside interaction -----------------


def test_cleaning_snaps_door_fully_open_and_keeps_it_open() -> None:
    stall = StallManager.from_map_data(WOMENS_RESTROOM_MAP).get_stall("womens-3")

    stall.set_availability(Availability.CLEANING)
    assert stall.door.is_fully_open
    assert stall.door_state is DoorState.OPEN

    for _ in range(600):
        stall.update_door(1 / 60)
    stall.update_door(5.0, blocked=True)
    stall.update_door(5.0)

    assert stall.door.is_fully_open
    assert stall.door_state is DoorState.OPEN
    assert not stall.can_use()


def test_cleaning_door_cannot_be_closed() -> None:
    stall = StallManager.from_map_data(WOMENS_RESTROOM_MAP).get_stall("womens-3")
    stall.set_availability(Availability.CLEANING)

    result = stall.close_door()
    stall.update_door(3.0)

    assert result.success is False
    assert result.result_code is ResultCode.STALL_UNAVAILABLE
    assert stall.door.is_fully_open


def test_cleaning_stall_starts_with_its_door_open() -> None:
    from stall import Stall

    stall = Stall(WOMENS_RESTROOM_MAP.stalls[0], availability=Availability.CLEANING)
    stall.update_door(5.0)

    assert stall.door.is_fully_open


def test_door_returns_to_normal_auto_close_after_cleaning_ends() -> None:
    stall = StallManager.from_map_data(WOMENS_RESTROOM_MAP).get_stall("womens-3")
    stall.set_availability(Availability.CLEANING)
    stall.update_door(10.0)

    stall.set_availability(Availability.AVAILABLE)
    stall.update_door(3.0)

    assert stall.door.is_fully_closed
    assert stall.door_state is DoorState.CLOSED
    assert stall.can_use()


@pytest.mark.parametrize("map_data", [MENS_RESTROOM_MAP, WOMENS_RESTROOM_MAP])
def test_is_inside_separates_aisle_own_stall_and_neighbours(map_data) -> None:
    stalls = list(StallManager.from_map_data(map_data).stalls.values())

    for stall in stalls:
        inside_point = stall.inside_interaction_point
        assert inside_point is not None
        assert stall.is_inside(inside_point)
        assert not stall.is_inside(stall.interaction_point)
        assert [other for other in stalls if other.is_inside(inside_point)] == [stall]


@pytest.mark.parametrize("map_data", [MENS_RESTROOM_MAP, WOMENS_RESTROOM_MAP])
def test_each_stall_is_reachable_from_its_inside_point(map_data) -> None:
    manager = StallManager.from_map_data(map_data)

    for stall in manager.stalls.values():
        assert manager.nearest_stall(stall.inside_interaction_point) is stall


def test_inside_point_of_a_neighbour_is_not_reachable_through_the_wall() -> None:
    manager = StallManager.from_map_data(WOMENS_RESTROOM_MAP)
    first = manager.get_stall("womens-1")
    second = manager.get_stall("womens-2")
    # Just below the partition, inside womens-2, but within plain distance
    # range of womens-1's inside interaction point.
    position = (first.inside_interaction_point[0], second.interior_rect[1] + 2)
    distance_to_first = (
        (position[0] - first.inside_interaction_point[0]) ** 2
        + (position[1] - first.inside_interaction_point[1]) ** 2
    ) ** 0.5
    assert distance_to_first <= first.interaction_radius

    assert second.is_inside(position)
    assert not first.is_near_interaction_point(position)
    assert manager.nearby_stalls(position) == [second]
