"""07B-1: the NPC trip as a state machine."""

from random import Random

import pytest

from npc import MaleNormalStudent
from npc_trip import TRANSITIONS, InvalidTransition, NPCTrip, TripPhase
from map_data import MENS_RESTROOM_MAP
from restroom_traffic import RestroomTraffic
from stall_manager import StallManager


def _trip() -> NPCTrip:
    return NPCTrip(MaleNormalStudent("t", "Test", walk_speed=150), 1)


def test_trip_starts_on_its_way_to_the_restroom() -> None:
    assert _trip().phase is TripPhase.TO_RESTROOM


def test_trip_takes_the_steps_of_a_normal_visit_in_order() -> None:
    trip = _trip()
    for phase in (
        TripPhase.TO_STALL,
        TripPhase.OPENING_DOOR,
        TripPhase.ENTERING,
        TripPhase.USING,
        TripPhase.OPENING_TO_LEAVE,
        TripPhase.STEPPING_OUT,
        TripPhase.TO_EXIT,
        TripPhase.TO_CLASSROOM,
    ):
        trip.enter(phase)
        assert trip.phase is phase


def test_trip_refuses_a_step_it_cannot_take() -> None:
    trip = _trip()
    with pytest.raises(InvalidTransition):
        trip.enter(TripPhase.STEPPING_OUT)
    assert trip.phase is TripPhase.TO_RESTROOM


def test_every_phase_can_be_reached_and_every_trip_can_end() -> None:
    reached = {TripPhase.TO_RESTROOM}
    frontier = [TripPhase.TO_RESTROOM]
    while frontier:
        for following in TRANSITIONS[frontier.pop()]:
            if following not in reached:
                reached.add(following)
                frontier.append(following)
    assert reached == set(TripPhase)
    for phase in TripPhase:
        # From anywhere, a way back to the classroom.
        seen, todo = {phase}, [phase]
        while todo:
            for following in TRANSITIONS[todo.pop()]:
                if following not in seen:
                    seen.add(following)
                    todo.append(following)
        assert TripPhase.TO_CLASSROOM in seen


def test_traffic_has_a_step_for_every_phase() -> None:
    traffic = RestroomTraffic(StallManager.from_map_data(MENS_RESTROOM_MAP), Random(0))
    assert set(traffic._steps) == set(TripPhase)
