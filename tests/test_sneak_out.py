"""G4-5b (the user): done in the other gender's restroom, out of it unseen
before the bell; not done there by the bell, the class adds more; hidden in
one of its stalls near the bell, everyone else leaves it."""

from __future__ import annotations

import pygame
import pytest

from game_session import FailureReason
from npc_trip import TripPhase
from scenes import CLEAR_OUT_S, DONE_THERE_LINE, GameState, SceneManager
from tests.big_map import get_it_out, keys, restroom_traffic, stand_at

FRAME = 1 / 60
IN_THE_WOMENS = (3925, 430)  # its aisle, just in from the doorway
OUT_OF_THE_WOMENS = (3925, 560)  # the hallway in front of it


def _game(gender: str = "male") -> SceneManager:
    manager = SceneManager(npc_traffic=True, rng_seed=0)
    manager.start_game(gender)
    manager.urgency_frozen = True
    for traffic in manager.school.traffic.values():
        traffic.stop_arrivals()
    manager.school.outings = None
    return manager


def _run(manager: SceneManager, seconds: float) -> None:
    for _ in range(round(seconds / FRAME)):
        manager.update(FRAME, keys())


def _free_stall(manager: SceneManager, room: str, but=None):
    return next(
        stall for stall in manager.current_scene.stall_manager.stalls.values()
        if stall.restroom_id == room and stall.occupant is None and not stall.clogged and stall is not but
    )


def _hide_in(manager: SceneManager, room: str):
    """The player by the toilet of a free stall of ``room``, its door shut."""
    stall = _free_stall(manager, room)
    x, y, _, height = stall.toilet_rect
    by_toilet = (x - 14, y + height // 2) if stall.is_inside((x - 14, y + height // 2)) else stall.inside_interaction_point
    stand_at(manager, by_toilet)
    stall.close_door()
    stall.lock_door()
    return stall


def _watcher(manager: SceneManager, room: str, at: tuple[int, int]):
    """One standing still at ``at`` (never seen moving: it looks all round)."""
    traffic = manager.school.traffic[room]
    trip = traffic.new_trip()
    trip.npc.place(room, at)
    advance = traffic._advance
    traffic._advance = lambda other, dt, reserved: None if other is trip else advance(other, dt, reserved)
    return trip


def _to_the_bell(manager: SceneManager) -> None:
    manager.break_s = manager.break_length_s - 0.05
    _run(manager, 0.1)


# --- Done in there: out unseen before the bell ----------------------------------------


def test_done_in_the_womens_a_boy_has_not_won_until_he_is_out_of_it() -> None:
    manager = _game()
    _hide_in(manager, "womens")
    get_it_out(manager)
    assert manager.state is GameState.PLAYING
    assert manager.sneak_out_of == "womens"
    assert manager.current_scene.interaction_message == DONE_THERE_LINE
    _run(manager, 1.0)  # still in the stall
    assert manager.state is GameState.PLAYING
    stand_at(manager, OUT_OF_THE_WOMENS)
    _run(manager, FRAME)
    assert manager.state is GameState.SUCCESS and manager.sneak_out_of is None


def test_done_in_the_mens_a_boy_has_won_at_once() -> None:
    manager = _game()
    _hide_in(manager, "mens")
    get_it_out(manager)
    assert manager.state is GameState.SUCCESS and manager.sneak_out_of is None


def test_done_in_the_womens_and_seen_on_the_way_out_it_is_over() -> None:
    manager = _game()
    _hide_in(manager, "womens")
    get_it_out(manager)
    _watcher(manager, "womens", (IN_THE_WOMENS[0], IN_THE_WOMENS[1] - 60))
    stand_at(manager, IN_THE_WOMENS)
    _run(manager, 1.2)
    assert manager.state is GameState.FAILING and manager.failure_reason is FailureReason.CAUGHT


def test_done_in_the_womens_and_still_in_there_at_the_bell_it_is_over() -> None:
    manager = _game()
    _hide_in(manager, "womens")
    get_it_out(manager)
    _to_the_bell(manager)
    assert manager.state is GameState.FAILING and manager.failure_reason is FailureReason.LATE
    assert manager.leaderboard.top(1)[0].reason == "late"


def test_the_results_say_why_it_was_late() -> None:
    from frontend3d.menu3d import REASONS

    assert REASONS[FailureReason.LATE.value] == "上課鐘響時還在異性廁所"


# --- Not done in there by the bell ------------------------------------------------------


@pytest.mark.parametrize(("room", "added"), [("womens", 25.0), ("mens", 10.0)])
def test_not_done_in_the_womens_by_the_bell_the_class_adds_more(room: str, added: float) -> None:
    manager = _game()
    manager.urgency_frozen = False
    _hide_in(manager, room)
    before = manager.urgency.base_urgency
    _to_the_bell(manager)
    assert manager.state is GameState.IN_CLASS
    assert manager.urgency.base_urgency - before == pytest.approx(added, abs=0.05)


# --- Cleared out near the bell ----------------------------------------------------------


def _crowded(manager: SceneManager, room: str):
    """Someone in a stall of ``room`` and two in line for it."""
    traffic = manager.school.traffic[room]
    for trip in list(traffic.trips):  # (nobody else: who stays is known)
        if trip.stall is not None:
            traffic.stall_manager.leave_stall(trip.npc, trip.stall)
        traffic.release(trip)
    hidden_in = _hide_in(manager, room)
    stall = _free_stall(manager, room, but=hidden_in)
    inside = traffic.place_in_stall(stall, 60.0)
    line = traffic.place_in_line(stall, 2)
    return traffic, inside, line


def test_hidden_in_a_stall_of_the_womens_near_the_bell_all_but_those_in_stalls_leave() -> None:
    manager = _game()
    traffic, inside, line = _crowded(manager, "womens")
    manager.break_s = manager.break_length_s - CLEAR_OUT_S - 0.5
    _run(manager, 0.25)
    assert not traffic.cleared and all(trip.phase is TripPhase.QUEUED for trip in line)
    _run(manager, 0.5)
    assert traffic.cleared and traffic.arrivals.stopped
    assert inside.phase is TripPhase.USING
    assert all(trip.phase is TripPhase.TO_EXIT and trip.queue is None for trip in line)
    assert len(traffic.queue_for(inside.stall)) == 0
    _run(manager, 12.0)
    assert manager.state is GameState.PLAYING
    assert all(trip.npc.location != "womens" for trip in line)


@pytest.mark.parametrize("where", ["mens", "too_soon"])
def test_nobody_is_cleared_out_of_the_mens_nor_long_before_the_bell(where: str) -> None:
    manager = _game()
    room = "mens" if where == "mens" else "womens"
    traffic, _, line = _crowded(manager, room)
    manager.break_s = manager.break_length_s - CLEAR_OUT_S - (5.0 if where == "too_soon" else -1.0)
    _run(manager, 1.0)
    assert not traffic.cleared
    assert all(trip.phase is TripPhase.QUEUED for trip in line)


def test_cleared_out_one_on_its_way_in_turns_back_at_the_door() -> None:
    manager = _game()
    traffic = manager.school.traffic["womens"]
    trip = traffic.send_in()  # (in the hallway at its door, walking in)
    assert trip is not None and trip.phase is TripPhase.TO_RESTROOM and trip.npc.location != "womens"
    traffic.clear_out()
    look = traffic.routes.way_in()[-1]  # (where the stalls would be seen from)
    went_in = False
    for _ in range(round(10 / FRAME)):
        manager.update(FRAME, keys())
        assert trip.phase not in (TripPhase.QUEUED, TripPhase.TO_STALL)
        went_in = went_in or trip.npc.location == "womens"
        if trip.phase is TripPhase.TO_CLASSROOM:
            break
        assert trip.npc.position.distance_to(look) > 40  # (it turns at the door)
    assert went_in and trip.phase is TripPhase.TO_CLASSROOM


def test_cleared_out_one_at_a_stall_door_lets_it_be_and_goes() -> None:
    traffic = restroom_traffic("womens")
    traffic.stop_arrivals()
    stall = next(iter(traffic.stall_manager.stalls.values()))
    trip = traffic.new_trip()
    trip.npc.place(traffic.restroom_id, stall.interaction_point)
    trip.stall, trip.has_turn = stall, True
    trip.enter(TripPhase.TO_STALL)
    traffic._reach_door(trip, lambda stall: False)
    assert trip.phase is TripPhase.OPENING_DOOR and stall.occupant is trip.npc
    traffic.clear_out()
    assert trip.phase is TripPhase.TO_EXIT and trip.stall is None and stall.occupant is None


def test_cleared_out_one_choosing_a_stall_again_goes_instead() -> None:
    traffic = restroom_traffic("womens")
    traffic.stop_arrivals()
    traffic.clear_out()
    trip = traffic.new_trip()  # (in after it was cleared: out of a clogged stall, say)
    trip.npc.place(traffic.restroom_id, traffic.routes.way_in()[-1])
    traffic._head_for_a_stall(trip, lambda stall: False)
    assert trip.phase is TripPhase.TO_EXIT and trip.stall is None
