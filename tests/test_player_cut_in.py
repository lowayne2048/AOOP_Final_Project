"""P2-5 (the user): the player never cuts in. At a door with NPCs lined up
for it, or one of them on its way in, an unseen wall keeps the player out
of the doorway, open door or not; the one with the place says so. Between
the door and the line the player may walk, across the aisle too, but
standing there ahead of the line a second or two, they are shoved aside (by
a rough one farther, at a cost). First in line, at the door first, or with
nobody lined up, the way is open."""

from __future__ import annotations

import math

import pygame
import pytest

import no_cutting
from no_cutting import CUT_IN_S
from npc_trip import TripPhase
from scenes import SceneManager
from stall_lines import StallLines
from stall_queue import PLAYER
from tests.big_map import go_into, keys, stand_at

FRAME = 1 / 60
STALL = "mens-3"


@pytest.fixture(autouse=True)
def initialize_pygame_font() -> None:
    pygame.font.init()


def _game():
    """2F's men's, nobody in it but whom a test puts there."""
    manager = SceneManager(npc_traffic=True, rng_seed=0)
    manager.start_game("male")
    manager.urgency_frozen = True
    for traffic in manager.school.traffic.values():
        traffic.stop_arrivals()
    manager.school.outings = None
    go_into(manager, "mens")
    traffic = manager.school.traffic["mens"]
    for trip in list(traffic.trips):
        if trip.stall is not None:
            traffic.stall_manager.leave_stall(trip.npc, trip.stall)
        traffic.release(trip)
    stall = manager.current_scene.stall_manager.get_stall(STALL)
    return manager, traffic, stall


class _Walk:
    """What happened on a walk (_walk_toward)."""

    def __init__(self) -> None:
        self.pushed = False  # the stall's door
        self.shoved = 0  # times shoved aside
        self.lines: list[str] = []


def _walk_toward(manager: SceneManager, point, seconds: float, stall=None) -> _Walk:
    """WASD (along the map) toward ``point``."""
    walk, shoving = _Walk(), False
    for _ in range(round(seconds / FRAME)):
        x, y = manager.player.middle
        held = []
        if abs(point[0] - x) > 2:
            held.append(pygame.K_d if point[0] > x else pygame.K_a)
        if abs(point[1] - y) > 2:
            held.append(pygame.K_s if point[1] > y else pygame.K_w)
        manager.update(FRAME, keys(*held))
        walk.pushed |= any(pushed is stall for pushed, _ in manager.player.door_contacts)
        if manager.player.shove_s > 0 and not shoving:
            walk.shoved += 1
        shoving = manager.player.shove_s > 0
        message = manager.current_scene.interaction_message
        if message is not None and message not in walk.lines:
            walk.lines.append(message)
    return walk


def _guard(traffic, stall, position=None):
    return next((guard for guard in traffic.guards(position) if guard.stall is stall), None)


def _beside(stall):
    """Beside the head of ``stall``'s line, a little toward the door."""
    row = stall.queue_line
    return row.point(row.along(row.head) - row.spacing / 2, row.across(row.head) + row.half_width + 20)


def test_with_npcs_lined_up_the_player_cannot_get_to_the_door() -> None:
    manager, traffic, stall = _game()
    traffic.place_in_stall(stall, 300)
    head, _ = traffic.place_in_line(stall, 2)
    guard = _guard(traffic, stall)
    assert guard is not None and guard.speaker is head.npc
    stand_at(manager, _beside(stall))

    walk = _walk_toward(manager, stall.queue_line.front, 1.0, stall)

    assert not walk.pushed
    assert manager.player.rect.colliderect(guard.rect)  # up to the unseen wall
    assert not manager.player.rect.colliderect(guard.wall)
    assert walk.lines == [head.npc.NO_CUTTING_LINE]
    assert walk.shoved == 0  # not yet


def test_standing_ahead_of_the_line_the_player_is_soon_shoved_aside() -> None:
    manager, traffic, stall = _game()
    traffic.place_in_stall(stall, 300)
    (head,) = traffic.place_in_line(stall, 1)
    guard = _guard(traffic, stall)
    stand_at(manager, guard.rect.center)

    assert CUT_IN_S - 0.05 < _shoved_after(manager) < CUT_IN_S + 0.1
    assert manager.current_scene.interaction_message == head.npc.NO_CUTTING_LINE
    manager.update(no_cutting.SHOVE_S + FRAME, keys())

    assert not manager.player.rect.colliderect(guard.rect)
    row = stall.queue_line
    assert abs(row.along(manager.player.middle) - row.along(guard.rect.center)) < 3  # aside, not back


def test_across_the_aisle_in_front_of_the_doors_the_player_goes_freely() -> None:
    manager, traffic, stall = _game()
    sm = manager.current_scene.stall_manager
    middle = sm.get_stall("mens-2")
    for lined in (sm.get_stall("mens-1"), middle, stall):
        traffic.place_in_stall(lined, 300)
        traffic.place_in_line(lined, 1)
    row = middle.queue_line
    aisle = row.along(_guard(traffic, middle).rect.center)
    stand_at(manager, sm.get_stall("mens-1").queue_line.point(aisle, row.across(row.head) - 60))
    other_side = row.point(aisle, row.across(row.head) + 60)

    walk = _walk_toward(manager, other_side, 1.5)

    assert math.dist(manager.player.middle, other_side) < 3
    assert walk.shoved == 0 and walk.lines == []


def test_nobody_lined_up_the_door_is_open_to_the_player() -> None:
    manager, traffic, stall = _game()
    traffic.place_in_stall(stall, 300)

    assert _guard(traffic, stall) is None
    stand_at(manager, stall.queue_line.place(1))
    assert _walk_toward(manager, stall.queue_line.front, 1.0, stall).pushed


def test_first_in_line_the_player_may_go_up_to_the_door() -> None:
    manager, traffic, stall = _game()
    traffic.place_in_stall(stall, 300)
    stand_at(manager, traffic.queue_for(stall).spot(0))
    manager.update(FRAME, keys())
    assert traffic.queue_for(stall).head is PLAYER
    traffic.place_in_line(stall, 1)  # one behind

    assert _guard(traffic, stall) is None
    assert _walk_toward(manager, stall.queue_line.front, 1.0, stall).pushed


def test_one_on_its_way_in_keeps_the_player_from_the_door() -> None:
    manager, traffic, stall = _game()
    inside = traffic.place_in_stall(stall, 0.2)
    (head,) = traffic.place_in_line(stall, 1)
    for _ in range(600):
        manager.update(FRAME, keys())
        if head.phase is TripPhase.TO_STALL:
            break
    assert head.has_turn and len(traffic.queue_for(stall)) == 0
    guard = _guard(traffic, stall)
    assert guard is not None and guard.speaker is head.npc
    assert inside.phase is not TripPhase.USING
    stand_at(manager, _beside(stall))

    walk = _walk_toward(manager, stall.queue_line.front, 0.5, stall)

    assert not walk.pushed


def _in_front_of_the_door(manager: SceneManager, stall) -> None:
    """Across into the door's way (allowed)."""
    row = stall.queue_line
    stand_at(manager, _beside(stall))
    _walk_toward(manager, row.point(row.along(_beside(stall)), row.across(row.head)), 0.3, stall)


def _shoved_after(manager: SceneManager, *held: int) -> float:
    """Seconds till shoved aside (2 s at most), ``held`` down."""
    waited = 0.0
    while manager.player.shove_s == 0 and waited < 2.0:
        manager.update(FRAME, keys(*held))
        waited += FRAME
    return waited


def test_the_door_open_the_player_still_cannot_slip_in() -> None:
    manager, traffic, stall = _game()
    traffic.place_in_line(stall, 1)
    stall.door.snap_open()
    row = stall.queue_line
    stand_at(manager, row.point(row.along(row.front) + 12, row.across(row.front)))
    assert _guard(traffic, stall) is not None

    walk = _walk_toward(manager, stall.npc_use_point, 0.3, stall)

    assert not stall.is_inside(manager.player.rect.center)
    assert not manager.player.rect.colliderect(_guard(traffic, stall).wall)
    assert walk.lines


def test_in_front_of_the_door_the_player_traps_nobody_coming_out() -> None:
    manager, traffic, stall = _game()
    inside = traffic.place_in_stall(stall, 0.8)
    (head,) = traffic.place_in_line(stall, 1)
    _in_front_of_the_door(manager, stall)

    for _ in range(600):
        manager.update(FRAME, keys())
        if head.phase is TripPhase.USING:
            break

    assert head.phase is TripPhase.USING
    assert inside.phase is not TripPhase.USING


def test_the_player_inside_the_stall_is_not_kept_in() -> None:
    manager, traffic, stall = _game()
    stand_at(manager, stall.npc_use_point)
    manager.update(FRAME, keys())
    traffic.place_in_line(stall, 1)
    manager.update(FRAME, keys())

    assert _guard(traffic, stall, stall.npc_use_point) is None
    # stepping out in front of the door: still theirs, till they leave it
    row = stall.queue_line
    stand_at(manager, row.point(row.along(row.front) + 15, row.across(row.front)))
    manager.update(FRAME, keys())
    assert _guard(traffic, stall) is None
    stand_at(manager, row.point(row.along(row.head), row.across(row.head) + 3 * row.half_width))
    manager.update(FRAME, keys())
    assert _guard(traffic, stall) is not None


def test_at_the_door_before_anyone_lined_up_the_player_keeps_it() -> None:
    manager, traffic, stall = _game()
    traffic.place_in_stall(stall, 300)
    row = stall.queue_line
    stand_at(manager, row.point(row.along(row.front) + 25, row.across(row.front)))
    manager.update(FRAME, keys())
    traffic.place_in_line(stall, 1)
    manager.update(FRAME, keys())

    assert _guard(traffic, stall) is None
    assert _walk_toward(manager, row.front, 0.5, stall).pushed


def _shoved_by(manager: SceneManager, traffic, stall, *, hard: bool) -> tuple[float, float]:
    """Shoved aside by a (rough) head of the line: how far, and the
    temporary urgency it cost."""
    traffic.place_in_stall(stall, 300)
    (head,) = traffic.place_in_line(stall, 1)
    head.npc.SHOVES_HARD = hard
    guard = _guard(traffic, stall)
    stand_at(manager, guard.rect.center)
    before = manager.urgency.temporary_urgency
    start = manager.player.middle
    _shoved_after(manager)
    cost = manager.urgency.temporary_urgency - before
    manager.update(no_cutting.SHOVE_S + FRAME, keys())
    return math.dist(start, manager.player.middle), cost


def test_a_rough_one_shoves_farther_and_it_costs_urgency() -> None:
    gentle, gentle_cost = _shoved_by(*_game(), hard=False)
    rough, rough_cost = _shoved_by(*_game(), hard=True)

    assert gentle_cost == 0
    assert rough_cost > 0
    assert rough > gentle + 10


def test_the_shove_goes_to_the_free_side_or_else_back() -> None:
    manager, traffic, stall = _game()
    traffic.place_in_stall(stall, 300)
    traffic.place_in_line(stall, 1)
    guard = _guard(traffic, stall)
    game_map = manager.current_scene.game_map
    rect = manager.player.rect.copy()
    rect.center = guard.rect.center
    way, distance = no_cutting.shove_way(guard, rect, game_map)
    assert way.dot(pygame.Vector2(guard.away)) == 0 and not rect.move(way * distance).colliderect(guard.rect)
    # someone on both sides: back, away from the door
    sides = [rect.move(pygame.Vector2(guard.across) * sign * 40) for sign in (1, -1)]
    way, distance = no_cutting.shove_way(guard, rect, game_map, sides)
    assert way == pygame.Vector2(guard.away)
    assert not rect.move(way * distance).colliderect(guard.rect)


@pytest.mark.parametrize(
    ("kind", "line", "hard"),
    [
        ("MaleNormalStudent", "排隊啦，後面排。", False),
        ("MaleDelinquentStudent", "插什麼隊啊！", True),
        ("MaleLonerStudent", "……我先來的。", False),
    ],
)
def test_who_is_ahead_says_it_in_their_own_way(kind: str, line: str, hard: bool) -> None:
    import npc

    assert getattr(npc, kind).NO_CUTTING_LINE == line
    assert getattr(npc, kind).SHOVES_HARD is hard


def test_without_the_guards_the_player_gets_to_the_door(monkeypatch) -> None:
    """(The guards are what keeps them out.)"""
    monkeypatch.setattr(StallLines, "guards", lambda self, position: [])
    manager, traffic, stall = _game()
    traffic.place_in_stall(stall, 300)
    traffic.place_in_line(stall, 2)
    stand_at(manager, _beside(stall))

    assert _walk_toward(manager, stall.queue_line.front, 1.5, stall).pushed

