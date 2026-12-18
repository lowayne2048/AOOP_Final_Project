"""M5-3c to M5-3e (the user): at the bell 10 to 15 of every class go out of
the building to the track, the courts or the tuck shop, by fixed routes, in
groups of one gender (M5-3d), a quarter by a restroom first, a quarter by
one on their way back; the other buildings' pupils walk about in the open
(M5-3e)."""

import math
import os
from collections import Counter

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")

import pygame  # noqa: E402
import pytest  # noqa: E402

import campus_plan as cp  # noqa: E402
import outings as outings_module  # noqa: E402
from class_roster import Whereabouts  # noqa: E402
from floor_walker import FloorWalker  # noqa: E402
from classroom_ways import EAST_LANE, LANE_SPREAD  # noqa: E402
from floor_plan import WALKWAY_WIDTH  # noqa: E402
from map_data import campus_id, hallway_id  # noqa: E402
from outings import (  # noqa: E402
    FAR_EVERY, FILE_PX, FIRST, GATHER_S, GOING_OUT, GROUND, LATER, MEET_CLEAR_PX, NEAR_PX, NEVER, OTHER_FLOOR_EVERY,
    OTHERS_COUNT, OUT_AT_LEAST_S, ROW_PX, SET_OFF_S, Stage,
)
from tests.test_classroom_ways import FRAME, _game, _NoKeys  # noqa: E402


def _outings(seed: int = 7):
    manager = _game(seed, going_out=True)
    return manager, manager.school.outings


def _only(manager, keep) -> None:
    """Of everyone out, only ``keep`` (the restrooms take nobody new; the
    other buildings' stay in)."""
    o = manager.school.outings
    o.outings = list(keep)
    o._by_npc = {outing.npc: outing for outing in keep}
    o.others, o._other_by = [], {}
    for traffic in manager.school.traffic.values():
        traffic.stop_arrivals()


def _lone(o, floor: int = GROUND, plan: str = NEVER, place: str = "操場"):
    """An outing of ``floor`` on its own (its group's others stay in)."""
    outing = next(x for x in o.outings if x.floor == floor and x.leader is None)
    outing.mates = []
    outing.plan, outing.set_off_s = plan, 0.0
    outing.place = next(p for p in cp.OUTINGS if p.name == place)
    outing.door = min(outing.place.doors, key=lambda door: o._how_far(floor, outing.seat, door, outing.place))
    return outing


def _run_until(manager, done, seconds: float, each=None) -> None:
    for _ in range(round(seconds / FRAME)):
        manager.update(FRAME, _NoKeys())
        if each is not None:
            each()
        if done():
            return
    raise AssertionError("not in time")


def test_at_the_bell_ten_to_fifteen_of_every_class_go_out_in_groups_of_one_class_and_gender() -> None:
    manager, o = _outings()
    by_class = Counter((x.floor, x.seat.class_number) for x in o.outings)
    classes = {(floor, n) for floor, ways in manager.school.floor_ways.items() for n in ways.rosters}
    assert set(by_class) == classes
    assert all(GOING_OUT[0] <= count <= GOING_OUT[1] for count in by_class.values())
    assert all(0 <= x.set_off_s <= SET_OFF_S for x in o.outings)
    assert {x.plan for x in o.outings} == {FIRST, LATER, NEVER}
    assert {x.place.name for x in o.outings} == set(cp.OUTING_SHARES)
    sizes = Counter()
    for leader in (x for x in o.outings if x.leader is None):
        group = [leader, *leader.mates]
        sizes[len(group)] += 1
        assert len(group) <= 4 and [m.rank for m in group] == list(range(len(group)))
        assert len({(m.floor, m.seat.class_number, m.npc.gender) for m in group}) == 1
        assert len({(m.plan, m.place, m.door, m.set_off_s, m.back_s) for m in group}) == 1
        assert all(m.leader is leader for m in leader.mates)
    assert set(sizes) == {1, 2, 3, 4}
    # Seats of the player's class: all sat in at the bell (M5-3c).
    ways = manager.school.floor_ways[2]
    assert len(ways.seated) == len(ways.rosters[ways.home].members)


def test_without_groups_each_goes_alone(monkeypatch) -> None:
    monkeypatch.setattr(outings_module, "GROUPS", False)
    _, o = _outings()
    assert all(x.leader is None and not x.mates for x in o.outings)


def test_each_goes_out_by_its_nearest_way() -> None:
    _, o = _outings()
    for x in o.outings:
        assert x.door in x.place.doors
        assert o._how_far(x.floor, (x.leader or x).seat, x.door, x.place) == min(
            o._how_far(x.floor, (x.leader or x).seat, door, x.place) for door in x.place.doors
        )
    shop = Counter(x.door for x in o.outings if x.place.shop)
    assert shop[cp.OUT_SOUTH] and shop[cp.OUT_WEST]  # (the planters' gap: not one queue at the end)


def test_one_walks_out_onto_the_campus_there_and_back_to_its_desk() -> None:
    manager, o = _outings()
    outing = _lone(o)
    _only(manager, [outing])
    ways, seat = manager.school.floor_ways[outing.floor], outing.seat
    stages = []

    def watch():
        if not stages or stages[-1] is not outing.stage:
            stages.append(outing.stage)
        if outing.stage in (Stage.THERE_BOUND, Stage.THERE, Stage.BACK):
            assert outing.npc.location == campus_id()
        elif outing.stage in (Stage.OUT, Stage.IN, Stage.HOME):
            assert outing.npc.location == hallway_id(outing.floor)
            assert not ways.ground.blocks(outing.npc.rect)

    _run_until(manager, lambda: outing.stage is Stage.THERE, 150, watch)
    area = pygame.Rect(cp.to_map_rect(outing.place.area))
    assert area.inflate(40, 40).collidepoint(outing.npc.position)  # (at its near edge)
    outing.back_s = o.elapsed_s  # (back now)
    _run_until(manager, lambda: outing.stage is Stage.DONE, 150, watch)
    # (On the ground floor: in at its door, and home from there at once.)
    assert stages == [Stage.OUT, Stage.THERE_BOUND, Stage.THERE, Stage.BACK, Stage.HOME, Stage.DONE]
    assert o.sat_down == 1 and outing.npc.location is None
    assert ways.rosters[seat.class_number].where(seat) is Whereabouts.BACK


def test_first_by_a_restroom_then_out_if_there_is_time() -> None:
    manager, o = _outings()
    outing = _lone(o, plan=FIRST)
    _only(manager, [outing])
    o._set_off(outing)
    assert outing.stage is Stage.IN_RESTROOM and o.handed_to_restroom == 1
    trip = next(t for traffic in manager.school.traffic.values() for t in traffic.trips if t.npc is outing.npc)
    here = (outing.npc.position.x, outing.npc.position.y)
    assert o.after_restroom(trip, outing.seat, [here])
    assert outing.stage is Stage.OUT and isinstance(outing.walker, FloorWalker)
    assert outing.walker.waypoints[-1] == o._door(outing) and o.back_from_restroom == 1
    # Too late to go out: back to class with the restroom's traffic.
    outing.stage, outing.back_s = Stage.IN_RESTROOM, o.elapsed_s + OUT_AT_LEAST_S - 1
    assert not o.after_restroom(trip, outing.seat, [here]) and outing.stage is Stage.DONE


def test_later_back_by_its_restroom() -> None:
    manager, o = _outings()
    outing = _lone(o, plan=LATER)
    _only(manager, [outing])
    o._set_off(outing)
    outing.stage = Stage.IN
    o._on_its_floor(outing)
    trip = next(t for traffic in manager.school.traffic.values() for t in traffic.trips if t.npc is outing.npc)
    assert outing.stage is Stage.DONE and o.handed_to_restroom == 1
    assert trip.waypoints and trip.npc.location == hallway_id(outing.floor)


def _group(o, plan: str, floor: int = GROUND, size: int = 2):
    leader = next(x for x in o.outings if x.floor == floor and x.leader is None and len(x.mates) + 1 >= size)
    group = [leader, *leader.mates]
    for member in group:
        member.plan, member.set_off_s = plan, 0.0
    return leader, group


def test_a_group_meets_walks_together_out_and_back_and_parts_on_its_floor() -> None:
    manager, o = _outings()
    leader, group = _group(o, NEVER)
    _only(manager, group)
    apart = []

    def watch():
        for mate in leader.mates:
            if mate.stage is Stage.WITH and mate.npc.location == leader.npc.location:
                apart.append(math.dist(mate.npc.position, leader.npc.position))
            if mate.stage is Stage.WITH and mate.npc.location == campus_id():
                assert not o._blocked(mate.npc.rect)

    _run_until(manager, lambda: leader.stage is Stage.THERE, 200, watch)
    assert all(m.stage is Stage.WITH for m in leader.mates) and len(leader.mates) == len(group) - 1
    apart.sort()
    assert apart and apart[int(0.95 * (len(apart) - 1))] <= 3 * FILE_PX + ROW_PX
    for member in group:
        member.back_s = o.elapsed_s
    _run_until(manager, lambda: all(m.stage is Stage.DONE for m in group), 200, watch)
    assert o.sat_down == len(group) and not leader.mates and all(m.leader is None for m in group)


def test_a_group_coming_back_each_goes_in_by_its_own_way_not_behind_the_leader() -> None:
    """M5-4a.1 (a bug since M5-3f: one behind its leader onto the trail
    where it goes in walked on behind it in the building, stuck at the door)."""
    manager, o = _outings()
    leader, group = _group(o, NEVER)
    _only(manager, group)
    _run_until(manager, lambda: leader.stage is Stage.THERE, 200)
    for member in group:
        member.back_s = o.elapsed_s
    inside_behind = []

    def watch():
        inside_behind.extend(m for m in leader.mates if m.stage is Stage.WITH and m.npc.location not in (None, campus_id()))

    _run_until(manager, lambda: all(m.stage is Stage.DONE for m in group), 200, watch)
    assert not inside_behind


def test_a_group_to_a_restroom_parts_at_its_door() -> None:
    manager, o = _outings()
    leader, group = _group(o, FIRST)
    _only(manager, group)
    _run_until(manager, lambda: all(m.stage is Stage.IN_RESTROOM for m in group), 120)
    trips = {t.npc: t for traffic in manager.school.traffic.values() for t in traffic.trips}
    assert all(m.npc in trips for m in group) and len({id(trips[m.npc]) for m in group}) == len(group)
    assert all(m.leader is None for m in group) and not leader.mates and not leader.leading
    assert o.handed_to_restroom == len(group)


def test_down_the_staircase_nearest_its_classroom_and_out_at_its_foot() -> None:
    """M5-3f (the user): both staircases, each for the classrooms nearer it;
    out by the end of the walkway at its foot (round the building's north
    to the courts from the east) or by the planters' gap."""
    _, o = _outings()
    sides = Counter()
    for x in o.outings:
        if x.floor == GROUND:
            continue
        stairs = o._stairs(x)
        middle = stairs[0] + stairs[2] / 2
        assert all(abs(middle - x.seat.spot[0]) <= abs(r[0] + r[2] / 2 - x.seat.spot[0]) for r in o._stairwells)
        assert x.door == cp.OUT_SOUTH or o._stairs_by(cp.DOORS[x.door][0]) is stairs
        sides[stairs[0] < 1000] += 1
    assert min(sides.values()) >= 0.3 * sum(sides.values())
    courts = {x.door for x in o.outings if x.place.name in ("籃球場", "排球場") and x.floor != GROUND}
    assert courts == {cp.OUT_WEST, cp.OUT_EAST}


def test_on_the_ground_floor_out_along_the_walkway_each_on_its_line() -> None:
    """M5-3f: out of a ground floor's classroom across the hallway and along
    the walkway (the restrooms' NPCs keep the hallway's lanes), each on a
    line of its own. M5-3g: off the stairs out at the building's end, on
    the hallway's half of it (not across those coming along the walkway),
    and on the campus straight out on that line first."""
    _, o = _outings()
    ways = o._ways[GROUND]
    walkway = (ways.hallway_bottom, ways.hallway_bottom + WALKWAY_WIDTH)
    hallway = (ways.hallway_top, ways.hallway_bottom)
    lines = {"walkway": set(), "hallway": set()}
    for x in o.outings:
        if x.door == cp.OUT_SOUTH or x.leader is not None:
            continue
        route = o._way_out(x, x.floor, x.seat.spot, from_seat=True)
        assert route is not None and route[-1] == o._door(x)
        if x.floor == GROUND:
            out = next(i for i, point in enumerate(route) if ways.room_at(point) is None)
            on, (low, high), kind = route[out + 1:], walkway, "walkway"
        else:
            on, (low, high), kind = route[-2:], hallway, "hallway"  # (off the stairs: over, and out)
        assert all(low + 12 <= y <= high - 12 for _, y in on), (x.floor, route)
        lines[kind].add(round(on[-1][1]))
        campus = o._route(x)
        assert campus[1][1] == campus[0][1]
    assert len(lines["walkway"]) >= 10 and len(lines["hallway"]) >= 10


def test_a_group_side_by_side_in_the_hallway_each_by_its_own_way_one_behind_another_at_the_stairs() -> None:
    """M5-3f (the user): in the building each of a group walks its own way
    (round others, as everyone: not one of a group to anyone else), from
    a meeting spot on the hallway's lane (not by the parapet), side by side
    in the hallway, one behind another at the staircase and on it."""
    manager, o = _outings()
    leader, group = _group(o, NEVER, floor=2)
    _only(manager, group)
    ways = o._ways[2]
    beside, in_file = [], []

    def watch():
        if leader.meet is not None:
            assert leader.meet[1] <= ways.hallway_top + EAST_LANE + LANE_SPREAD
        for mate in leader.mates:
            if mate.stage is Stage.OUT and leader.stage is Stage.OUT:
                assert isinstance(mate.walker, FloorWalker)
                assert mate.npc not in o.mates_of()
                if mate.npc.location != leader.npc.location or mate.npc.location != hallway_id(2):
                    continue
                heading = leader.walker.velocity
                if heading.length_squared() < 1.0:
                    continue
                heading = heading.normalize()
                gap = mate.npc.position - leader.npc.position
                side_by_side = abs(gap.dot(heading)) < 15 and abs(gap.cross(heading)) >= 20
                zone = o._in_single_file(2, leader.npc.position) and o._in_single_file(2, mate.npc.position)
                (in_file if zone else beside).append(side_by_side)

    _run_until(manager, lambda: leader.stage is Stage.THERE_BOUND, 120, watch)
    assert beside and in_file
    assert sum(beside) >= 0.6 * len(beside)
    assert sum(in_file) <= 0.2 * len(in_file)


def test_a_group_meets_clear_of_every_doorway_and_without_its_leader_goes_on() -> None:
    """M5-3g (the user saw a group meeting in front of a door, its leader
    unable to get out to them): where a group meets, each is clear of
    every door, a restroom's and a staircase's foot too; one there whose
    leader has not come in GATHER_S goes on alone."""
    _, o = _outings()
    leaders = [x for x in o.outings if x.leader is None and x.mates]
    assert leaders
    for leader in leaders:
        for member in (leader, *leader.mates):
            assert o._way_to_meet(member) is not None
            doors = o._doorways_on(member.floor)
            assert all(abs(member.meet[0] - door) >= MEET_CLEAR_PX for door in doors), (member.npc.npc_id, member.meet)
    leader = leaders[0]
    mate = leader.mates[0]
    leader.stage, mate.stage = Stage.GATHERING, Stage.MET
    mate.walker = o._floor_walker(mate, mate.floor)
    mate.npc.place(hallway_id(mate.floor), mate.meet)
    mate.met_s = o.elapsed_s
    o.elapsed_s += GATHER_S - 0.1
    o._advance(mate, FRAME, None)
    assert mate.stage is Stage.MET
    o.elapsed_s += 0.2
    o._advance(mate, FRAME, None)
    assert mate.leader is None and mate not in leader.mates and mate.stage in (Stage.OUT, Stage.IN_RESTROOM)


def test_far_from_the_player_they_walk_less_often() -> None:
    _, o = _outings()
    outing = o.outings[0]
    outing.npc.place(hallway_id(2), (1000, 550))
    o._near_player = (2, (1000 + NEAR_PX - 1, 550))
    assert o._every(outing) == 1
    o._near_player = (2, (1000 + NEAR_PX + 1, 550))
    assert o._every(outing) == FAR_EVERY
    o._near_player = (1, (1000, 550))
    assert o._every(outing) == OTHER_FLOOR_EVERY


def test_the_other_buildings_pupils_walk_about_in_the_open_and_go_in_unseen() -> None:
    manager, o = _outings()
    o._sight = None  # (M5-4a: all of the campus worked out, as if seen)
    others = list(o.others)
    assert len(others) == OTHERS_COUNT
    _only(manager, [])
    o.others, o._other_by = others, {other.npc: other for other in others}
    out_at_the_bell = [other for other in others if other.come_s == 0]
    assert 0 < len(out_at_the_bell) < len(others)
    assert all(other.npc.npc_id.split("-")[0] in ("1", "2", "3") for other in others)
    manager.update(FRAME, _NoKeys())
    assert len(o.others_out()) > 0
    for _ in range(round(61 / FRAME)):
        manager.update(FRAME, _NoKeys())
        for other in others:
            if other.npc.location is not None:
                assert other.npc.location == campus_id()
                assert other.area.inflate(2, 2).collidepoint(other.npc.position)
    assert len(o.others_out()) == OTHERS_COUNT
    o._sees = lambda floor, point: False
    for other in others:
        other.go_s = o.elapsed_s
    manager.update(FRAME, _NoKeys())
    assert not o.others_out() and all(other.gone for other in others)


def test_without_the_other_buildings_nobody_else_is_out(monkeypatch) -> None:
    monkeypatch.setattr(outings_module, "OTHERS", False)
    _, o = _outings()
    assert not o.others


@pytest.mark.parametrize("seed", [3])
def test_nobody_out_is_in_a_wall_or_twice(seed) -> None:
    manager, o = _outings(seed)
    for _ in range(round(30 / FRAME)):
        manager.update(FRAME, _NoKeys())
        npcs = o.npcs()
        assert len(npcs) == len(set(npcs))
        trips = {t.npc for traffic in manager.school.traffic.values() for t in traffic.trips if t.npc.location}
        assert not trips & set(npcs)
        for npc in npcs:
            if npc.location == campus_id():
                continue
            floor = int(npc.location[-2]) if npc.location.endswith("F") else 2
            assert not manager.school.floor_ways[floor].ground.blocks(npc.rect), npc.npc_id
