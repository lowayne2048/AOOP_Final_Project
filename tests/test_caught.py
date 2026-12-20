"""B5 (the user): in the other gender's restroom, seen is over (caught)."""

from __future__ import annotations

from types import SimpleNamespace

import pygame
import pytest

from caught import CAUGHT_AFTER_S, CAUGHT_LINE, Watch, other_kind
from game_session import FailureReason
from npc_trip import TripPhase
from scenes import CAUGHT_S, GameState, SceneManager
from tests.big_map import get_it_out, keys, stand_at

FRAME = 1 / 60
# The 2F women's restroom, just in from its doorway (its aisle).
IN_THE_WOMENS = (3925, 430)
IN_THE_MENS = (321, 430)


def _npc(npc_id: str, at: tuple[int, int], location: str = "womens"):
    return SimpleNamespace(npc_id=npc_id, rect=pygame.Rect(at[0] - 10, at[1] - 6, 20, 12), location=location)


def _trip(npc, phase=TripPhase.TO_STALL, stall=None, queue=None):
    return SimpleNamespace(npc=npc, phase=phase, stall=stall, queue=queue)


def _move(trip, to: tuple[int, int]) -> None:
    trip.npc.rect.center = to


def _nowhere(point) -> bool:
    return False


def test_a_boy_keeps_out_of_the_womens_and_a_girl_out_of_the_mens() -> None:
    assert other_kind("male") == "womens" and other_kind("female") == "mens"


def test_one_facing_the_player_sees_them_one_with_its_back_turned_does_not() -> None:
    player = (500, 300)
    trip = _trip(_npc("a", (400, 300)))
    watch = Watch()
    watch.follow([trip])
    _move(trip, (410, 300))  # walking towards the player
    watch.follow([trip])
    assert watch.watcher("womens", player, [trip], [], _nowhere) is trip.npc
    _move(trip, (400, 300))  # walking away
    watch.follow([trip])
    assert watch.watcher("womens", player, [trip], [], _nowhere) is None
    _move(trip, (400, 340))  # across: the player 60 degrees off its way (within 120 / 2)
    watch.follow([trip])
    _move(trip, (400, 360))
    watch.follow([trip])
    assert watch.watcher("womens", player, [trip], [], _nowhere) is None  # (100 px off, at 90 degrees)


def test_one_never_seen_moving_looks_all_round() -> None:
    trip = _trip(_npc("a", (600, 300)))
    watch = Watch()
    watch.follow([trip])
    assert watch.watcher("womens", (500, 300), [trip], [], _nowhere) is trip.npc


def test_in_line_one_faces_the_stall_door_of_its_line() -> None:
    line = SimpleNamespace(line=SimpleNamespace(direction=(0, 1)))  # the line runs down from the door above
    trip = _trip(_npc("a", (400, 300)), phase=TripPhase.QUEUED, queue=line)
    watch = Watch()
    watch.follow([trip])
    _move(trip, (400, 310))  # backing down into the line, facing up
    watch.follow([trip])
    assert watch.watcher("womens", (400, 200), [trip], [], _nowhere) is trip.npc
    assert watch.watcher("womens", (400, 420), [trip], [], _nowhere) is None


def test_a_wall_or_a_stall_partition_between_hides_the_player() -> None:
    trip = _trip(_npc("a", (400, 300)))
    watch = Watch()
    watch.follow([trip])
    assert watch.watcher("womens", (500, 300), [trip], [pygame.Rect(450, 250, 4, 100)], _nowhere) is None


def test_one_inside_a_stall_or_in_another_room_sees_nobody() -> None:
    inside = _trip(_npc("a", (400, 300)), phase=TripPhase.USING)
    elsewhere = _trip(_npc("b", (450, 300), location="hallway-2F"))
    watch = Watch()
    watch.follow([inside, elsewhere])
    in_a_stall = lambda point: point == (400, 300)  # noqa: E731
    assert watch.watcher("womens", (500, 300), [inside, elsewhere], [], in_a_stall) is None


def test_caught_only_once_seen_a_whole_second_on_end_and_only_in_the_others_restroom() -> None:
    trip = _trip(_npc("a", (600, 300)))
    args = ((500, 300), False, [trip], [], _nowhere)
    watch = Watch()
    for _ in range(round(CAUGHT_AFTER_S / FRAME) - 2):
        assert watch.update(FRAME, "male", "womens", *args) is None
    assert watch.update(FRAME, "male", "womens", (500, 300), True, [trip], [], _nowhere) is None  # hidden: again from 0
    for _ in range(round(CAUGHT_AFTER_S / FRAME) - 1):
        assert watch.update(FRAME, "male", "womens", *args) is None
    assert watch.update(FRAME, "male", "womens", *args) is trip.npc
    assert all(Watch().update(1.0, "female", "womens", *args) is None for _ in range(3))
    assert Watch().update(1.0, "male", None, *args) is None


# --- In the game -------------------------------------------------------------------


def _game(gender: str = "male") -> SceneManager:
    manager = SceneManager(npc_traffic=True, rng_seed=0)
    manager.start_game(gender)
    manager.urgency_frozen = True
    for traffic in manager.school.traffic.values():
        traffic.stop_arrivals()
    manager.school.outings = None
    return manager


def _watcher(manager: SceneManager, room: str, at: tuple[int, int]):
    """One standing still at ``at`` in ``room``, never seen moving (it
    looks all round)."""
    traffic = manager.school.traffic[room]
    trip = traffic.new_trip()
    trip.npc.place(room, at)
    advance = traffic._advance
    traffic._advance = lambda other, dt, reserved: None if other is trip else advance(other, dt, reserved)
    return trip


def _run(manager: SceneManager, seconds: float) -> None:
    for _ in range(round(seconds / FRAME)):
        manager.update(FRAME, keys())


def test_seen_a_second_in_the_womens_a_boy_hears_the_cry_and_it_is_over() -> None:
    manager = _game()
    stand_at(manager, IN_THE_WOMENS)
    _watcher(manager, "womens", (IN_THE_WOMENS[0], IN_THE_WOMENS[1] - 60))
    _run(manager, CAUGHT_AFTER_S - 0.1)
    assert manager.state is GameState.PLAYING
    _run(manager, 0.2)
    assert manager.state is GameState.FAILING and manager.failure_reason is FailureReason.CAUGHT
    assert manager.current_scene.interaction_message == CAUGHT_LINE
    assert manager.ending_left_s == pytest.approx(CAUGHT_S, abs=0.1)
    assert manager.leaderboard.top(1)[0].reason == "caught"
    _run(manager, CAUGHT_S)
    assert manager.state is GameState.GAME_OVER


def test_nobody_minds_a_boy_in_the_mens() -> None:
    manager = _game()
    stand_at(manager, IN_THE_MENS)
    _watcher(manager, "mens", (IN_THE_MENS[0], IN_THE_MENS[1] - 60))
    _run(manager, 2.0)
    assert manager.state is GameState.PLAYING


def test_unseen_in_a_shut_stall_of_the_womens_a_boy_may_use_the_toilet() -> None:
    manager = _game()
    scene = manager.current_scene
    stall = next(
        stall for stall in scene.stall_manager.stalls.values()
        if stall.restroom_id == "womens" and stall.occupant is None and not stall.clogged
    )
    x, y, _, height = stall.toilet_rect
    by_toilet = (x - 14, y + height // 2) if stall.is_inside((x - 14, y + height // 2)) else stall.inside_interaction_point
    assert stall.is_inside(by_toilet)
    stand_at(manager, by_toilet)
    stall.close_door()
    stall.lock_door()
    _watcher(manager, "womens", IN_THE_WOMENS)
    _run(manager, 2.0)
    assert manager.state is GameState.PLAYING
    get_it_out(manager)  # (G4-5a: sitting, then pushing it all out)
    # (G4-5b: done, out of there before it is a success: tests/test_sneak_out.py)
    assert manager.state is GameState.PLAYING and manager.sneak_out_of == "womens"
