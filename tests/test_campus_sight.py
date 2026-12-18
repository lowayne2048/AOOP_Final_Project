"""M5-4a (the user): the campus worked out only as closely as it is seen.
Out of the player's sight a while, nobody on the campus runs into anyone
(but the player) and those walking about stand; the other buildings'
pupils are there only near the player's view."""

import os

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")

import pygame  # noqa: E402

from campus_sight import CELL_PX, EVERY_S, LINGER_S, SIGHT_PX, CampusSight  # noqa: E402
from floor_plan import MAP_FLOORS, floor_plan  # noqa: E402
from map_data import campus_id  # noqa: E402
from outings import Stage  # noqa: E402
from tests.test_classroom_ways import FRAME, _NoKeys  # noqa: E402
from tests.test_outings import _only, _outings  # noqa: E402

WALLS = {floor: floor_plan(floor).map.walls for floor in MAP_FLOORS}


def _sight(floor=1, eye=(1200, 700), yaw=90.0) -> CampusSight:
    sight = CampusSight(lambda: (floor, eye, yaw), WALLS)
    sight.update(FRAME)
    return sight


class _Seen:
    """A CampusSight as a test wants it: ``near`` and ``now`` by point."""

    def __init__(self, near=lambda point: False, now=lambda point: False) -> None:
        self.near, self.now = near, now

    def update(self, dt) -> None:
        pass

    def near_view(self, point) -> bool:
        return self.near(point)

    def in_view(self, point) -> bool:
        return self.now(point)


def test_what_of_the_campus_is_seen_and_what_within_a_turn_of_the_head() -> None:
    # On the walkway looking south.
    sight = _sight()
    ahead = (1200, 700 + 20 * 50)
    assert sight.in_view(ahead) and sight.near_view(ahead)
    aside = (1200 + 20 * 50, 700 + 7 * 50)  # (about 70 degrees off: beside the view)
    assert not sight.in_view(aside) and sight.near_view(aside)
    behind = (1200, 700 - 20 * 50)  # (through the building: north)
    assert not sight.in_view(behind) and not sight.near_view(behind)
    beyond = (1200, 700 + SIGHT_PX + 2 * CELL_PX)
    assert not sight.in_view(beyond) and not sight.near_view(beyond)
    # From a classroom on 2F, through its windows, not through its walls.
    upstairs = _sight(2, (1200, 300), -90.0)
    assert upstairs.near_view((1200, -20 * 50))
    assert not _sight(2, (1200, 300), 0.0).near_view((1200 + 40 * 50, 300))  # (east, the classrooms' walls)
    # Nobody to see anything.
    nobody = CampusSight(lambda: None, WALLS)
    nobody.update(FRAME)
    assert not nobody.near_view(ahead) and not nobody.in_view(ahead)


def test_the_cells_are_worked_out_again_now_and_then() -> None:
    eye = {"yaw": 90.0}
    sight = CampusSight(lambda: (1, (1200, 700), eye["yaw"]), WALLS)
    sight.update(FRAME)
    ahead = (1200, 700 + 20 * 50)
    assert sight.near_view(ahead)
    eye["yaw"] = -90.0  # (turned round)
    sight.update(FRAME)
    assert sight.near_view(ahead)  # (as it was a moment ago)
    for _ in range(round(EVERY_S / FRAME)):
        sight.update(FRAME)
    assert not sight.near_view(ahead)


def test_out_of_the_view_one_on_the_campus_runs_into_nobody_but_the_player_at_once() -> None:
    """M5-4a.1 (the user): out of the view (80 degrees and the margin), at
    once; near it or not."""
    manager, o = _outings()
    a, b = (outing.npc for outing in o.outings[:2])
    for npc, x in ((a, 2200), (b, 2215)):
        npc.place(campus_id(), (x, 1500))
    _only(manager, o.outings[:2])
    rect = b.rect.move(-10, 0)
    for near in (False, True):
        o._sight = _Seen(near=lambda point, near=near: near)
        o._ghosts = o._out_of_sight([a, b], FRAME)
        assert o._ghosts == {a, b}
        assert o._in_the_way(b, rect, pygame.Rect(0, 0, 0, 0)) is None
    o._player = a.rect
    assert o._in_the_way(b, rect, pygame.Rect(0, 0, 0, 0)) == "player"
    o._player = None
    # In the view: as before.
    o._sight = _Seen(near=lambda point: True, now=lambda point: True)
    o._ghosts = o._out_of_sight([a, b], FRAME)
    assert not o._ghosts
    o._grid = {}
    for npc in (a, b):
        o._grid.setdefault((int(npc.position.x) // 100, int(npc.position.y) // 100), []).append(npc)
    assert o._in_the_way(b, rect, pygame.Rect(0, 0, 0, 0)) is a


def test_out_of_sight_those_walking_about_stand() -> None:
    manager, o = _outings()
    outing = next(x for x in o.outings if x.leader is None)
    outing.mates = []
    _only(manager, [outing])
    o._sight = _Seen(near=lambda point: True, now=lambda point: True)
    outing.npc.place(campus_id(), (2200, 1500))
    outing.walker = o._campus_walker(outing)
    outing.walker.wander(pygame.Rect(2000, 1300, 600, 600))
    outing.stage, outing.back_s = Stage.THERE, 1e9
    for _ in range(round(10 / FRAME)):
        o.update(FRAME, None)
    assert outing.npc.position != pygame.Vector2(2200, 1500)
    o._sight = _Seen(near=lambda point: True)  # (near the view, out of it)
    o.update(FRAME, None)
    here = pygame.Vector2(outing.npc.position)
    for _ in range(round(10 / FRAME)):
        o.update(FRAME, None)
    assert outing.npc.position == here and outing.npc.location == campus_id()


def test_the_other_buildings_pupils_are_out_only_near_the_view_and_gone_out_of_sight() -> None:
    manager, o = _outings()
    others = list(o.others)
    _only(manager, [])
    o.others, o._other_by = others, {other.npc: other for other in others}
    for other in others:
        other.come_s = 0.0
    o._sight = _Seen()  # (the player looks at nothing out there)
    for _ in range(round(5 / FRAME)):
        manager.update(FRAME, _NoKeys())
    assert not o.others_out()
    # Near the view, but not in it: they come out there; nobody in it.
    near = pygame.Rect(0, 0, 0, 0)
    for other in others:
        near.union_ip(other.area)
    left_half = pygame.Rect(near.left, near.top, near.width // 2, near.height)
    o._sight = _Seen(near=lambda point: True, now=lambda point: left_half.collidepoint(point))
    for _ in range(round(5 / FRAME)):
        manager.update(FRAME, _NoKeys())
    out = o.others_out()
    assert len(out) > 10
    # Out of sight: gone after LINGER_S (not for good: back near the view).
    o._sight = _Seen()
    for _ in range(round((LINGER_S + 0.5) / FRAME)):
        manager.update(FRAME, _NoKeys())
    assert not o.others_out() and not any(other.gone for other in others)
    o._sight = _Seen(near=lambda point: True)
    for _ in range(round(2 / FRAME)):
        manager.update(FRAME, _NoKeys())
    assert len(o.others_out()) > 10


def test_where_the_others_come_out_the_player_does_not_see_them_appear() -> None:
    manager, o = _outings()
    others = list(o.others)
    _only(manager, [])
    o.others, o._other_by = others, {other.npc: other for other in others}
    for other in others:
        other.come_s = 0.0
    seen = pygame.Rect(0, 0, 2400, 99999)  # (the player sees x < 2400)
    o._sight = _Seen(near=lambda point: True, now=lambda point: seen.collidepoint(point))
    appeared = []
    for _ in range(round(3 / FRAME)):
        before = set(o.others_out())
        manager.update(FRAME, _NoKeys())
        appeared += [npc for npc in o.others_out() if npc not in before]
    assert len(appeared) > 10
    assert not any(seen.collidepoint(npc.position) for npc in appeared)
