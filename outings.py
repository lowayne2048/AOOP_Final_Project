"""The home building's pupils who go out at a break (M5-3c, the user).

At the bell every class sits (classmates.CLASSMATES). 10 to 15 of each class
get up in the first ``SET_OFF_S`` and go out by an end of the ground floor's
walkway (campus_plan.DOORS) to the track, the courts or the tuck shop
(campus_plan.OUTINGS), by its fixed route; there they walk about (the shop:
they go in, out of the player's sight, and come out again a while later).
With ``BACK_S`` left (``BACK_FOR_RESTROOM_S`` for those going to a restroom
then) they come back, by the same way. A quarter go to a restroom first
(that restroom's traffic has them meanwhile: floor_journey's ``going_out``
gives them back), a quarter on their way back (handed to their own floor's
restroom, which sees them back to class), the rest to no restroom at all.
Whoever is not back by the bell is passed over (scenes, M5-3b).

In the building an ``Outing`` walks as the restroom NPCs do (a FloorWalker:
around people, the classroom doors one way at a time, up and down the
stairs); out on the campus (``campus_id``) it is a CampusWalker's, which
runs into things. Positions are map px throughout: the ground floor's map
reaches out over the campus.

The random numbers are the outings' own (the game's and every restroom's
are drawn as before); each outing's walker has its own too.

M5-4a (the user: the campus is seldom looked at; the building has the
time): with a ``CampusSight``, anyone on the campus out of the player's
view (M5-4a.1: ``CampusSight.in_view``, at once) runs into nobody but the
player, and stands still where it walks about; the other buildings' pupils
are not there at all: each comes out (at random in its area) only near the
player's view (``near_view``) but out of it, and is gone again once out of
that for ``LINGER_S``.
Without one (tests) all of the campus is worked out as if seen.
"""

from __future__ import annotations

import math
from bisect import bisect_right
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from enum import Enum, auto
from random import Random

import pygame

import campus_plan as cp
from body_shape import Body
from campus_ground import CampusGround, campus_ground
from campus_sight import LINGER_S, CampusSight
from campus_walker import CampusWalker
from class_roster import ClassRoster, Whereabouts
from classmates import GET_UP_S
from classroom_ways import EAST_LANE, LANE_SPREAD, WEST_LANE, FloorWays, Seat, seat_order
from collision import PLAYER, Bodies
from floor_plan import STAIR_WIDTH, WALKWAY_WIDTH
from floor_stairs import stair_way
from floor_walker import FloorWalker
from gender import Gender
from map_data import FLOORS, Point, RectData, campus_id, hallway_id
from npc import NPC
import npc_walker
from npc_trip import NPCTrip
from routing_walker import Router

GROUND = min(FLOORS)  # the ground floor, whose walkway goes out
# How many of a class go out (the user), and within how long of the bell
# they are up and off.
GOING_OUT = (6, 10)  # (G4-11, the user: was 10-15; 4-8 too easy)
SET_OFF_S = 20.0
# Who goes to a restroom: first, on their way back, never (the shares).
FIRST, LATER, NEVER = "first", "later", "never"
PLANS = ((FIRST, 0.25), (LATER, 0.25), (NEVER, 0.5))
# How long before the bell they come back (s), give or take BACK_SPREAD_S.
BACK_S = 40.0
BACK_FOR_RESTROOM_S = 60.0
BACK_SPREAD_S = 5.0
# Done in a restroom with less than this left before coming back anyway,
# a pupil goes back to class instead of out.
OUT_AT_LEAST_S = 25.0
# In the tuck shop for this long.
SHOP_S = (30.0, 60.0)
# Out on the campus each keeps to a line of its own, this far (px) either
# way of the route's (campus_plan's routes leave room for it).
ROUTE_SPREAD = 0.8 * 50
# M5-3f (the user: the ground floor's front is open ground): on the ground
# floor out along its walkway (the hallway's lanes are the restrooms'
# NPCs'), each on a line of its own across it, its ``shift`` across up to
# WALKWAY_EDGE px either way of the walkway's middle, to its door at the
# walkway's end; or along it to the planters' gap. M5-3g: the hallway is
# open at the building's ends too: those off the stairs go out there, on
# lines up to END_EDGE either way of the hallway's middle.
WALKWAY_EDGE = 50
END_EDGE = 50
SOUTH_SPREAD = 1.5  # (out by the planters' gap: across it, ROUTE_SPREAD * this)
# M5-3c: in the building, walking every frame only within NEAR_PX of the
# player on their floor; further off every FAR_EVERY frames, on other floors
# every OTHER_FLOOR_EVERY (the time in between walked at once).
NEAR_PX = 20 * 50
FAR_EVERY = 2
OTHER_FLOOR_EVERY = 3
# Walking about an area: this far in from its edges (px).
AREA_INSET = 15
# M5-3d (the user): those of a class who go out together (one gender), how
# many and how often; two or three side by side, four in two rows of two,
# one behind another where it is narrow. They meet in the hallway outside
# the leader's door (the leader waits GATHER_S at most), walk together to the
# campus and back to their floor, or to a restroom's door, and part there:
# nobody goes on together from a restroom.
GROUPS = True
GROUP_SIZES = ((1, 0.30), (2, 0.35), (3, 0.20), (4, 0.15))
SIDE_PX = 30.0  # between two side by side (middles)
ROW_PX = 45.0  # between two rows
FILE_PX = 40.0  # one behind another
# Someone in the way of one walking beside: one behind another (on the
# leader's way, clear of them) for at least this long (s).
IN_FILE_S = 1.5
CATCH_UP = 1.3  # a follower walks up to this much faster than its pace
SLIDE_PX_S = 60.0  # to and from the side
GATHER_S = 8.0  # (also: how long one waits at the door, or where they meet, for its leader)
MEET_CLEAR_PX = 45.0  # M5-3g: where they meet, at least this far (x) from any door's middle
# M5-3f (the user): in the building each of a group walks its own way, as
# everyone does (round others, waiting in a crowd), those beside the leader
# on lines SIDE_PX apart, towards the hallway's middle. One keeps its place
# by its pace: CATCH_UP when it is behind, HOLD_BACK ahead (PACE_SLACK px
# either way); the leader LEADER_SLOW while one of them is WAIT_FOR_PX
# behind. Within FILE_ZONE_PX of a staircase's foot or a restroom's door,
# and on the stairs, one behind another (FILE_PX apart). Out on the campus
# they walk as before, the others on the leader's trail.
HOLD_BACK = 0.5
PACE_SLACK = 25.0
LEADER_SLOW = 0.7
WAIT_FOR_PX = 150.0
FILE_ZONE_PX = 150.0
TRAIL_STEP_PX = 3.0
# M5-3e (the user): the other buildings' pupils out in the open
# (campus_plan.OPEN_AREAS), walking about at random, about OTHERS_COUNT at a
# time: some out at the bell, the rest coming out in the first OTHERS_COME_S;
# each goes in again OTHERS_GO_S before the bell. Each appears and goes where
# the player does not see it; its grade (its look) at random.
OTHERS = True
OTHERS_COUNT = 60
OTHERS_AT_THE_BELL = 0.5
OTHERS_COME_S = 60.0
OTHERS_GO_S = (15.0, 40.0)


class Stage(Enum):
    WAITING = auto()  # not up yet
    RISING = auto()  # getting up from its chair (seen: the player's class)
    IN_RESTROOM = auto()  # a restroom's traffic has it (FIRST)
    OUT = auto()  # in the building, on its way out
    THERE_BOUND = auto()  # on the campus, on its way there
    THERE = auto()  # walking about there
    AT_SHOP = auto()  # at the shop's door, going in once nobody looks
    IN_SHOP = auto()  # in the shop (nowhere on the map)
    BACK = auto()  # on the campus, on its way back to the door
    IN = auto()  # in the building, to its own floor (then: to class or a restroom)
    HOME = auto()  # in the building, to its seat
    GATHERING = auto()  # M5-3d: to where its group meets, outside the leader's door
    MET = auto()  # there, waiting for the others (the leader: GATHER_S at most)
    WITH = auto()  # walking with its group, behind or beside the leader
    TO_RESTROOM = auto()  # (a group's leader, FIRST) to their restroom's door
    DONE = auto()  # at its desk, or a restroom's (LATER), or passed over


@dataclass(eq=False)
class Outing:
    """One pupil going out."""

    pupil: NPC
    seat: Seat
    floor: int
    plan: str
    place: cp.Outing
    door: str
    set_off_s: float
    back_s: float
    npc: NPC
    stage: Stage = Stage.WAITING
    walker: FloorWalker | CampusWalker | None = None
    rising_s: float = 0.0
    landings: list[tuple[int, float]] = field(default_factory=list)
    off_the_landing: bool = False
    shop_until_s: float = 0.0
    lane: float = 0.0
    shift: tuple[float, float] = (0.0, 0.0)  # its own line beside the campus route (px)
    owed_s: float = 0.0  # (walking in the building less often: time not yet walked)
    # M5-3d: its group (a leader's ``mates``; the others' ``leader``, their
    # ``rank`` 1 to 3), where it meets them, and the leader's trail (location,
    # x, y, how far along) that the others walk.
    leader: Outing | None = None
    mates: list[Outing] = field(default_factory=list)
    rank: int = 0
    meet: Point | None = None
    met_s: float = 0.0
    leading: bool = False
    parted_for: str = ""  # (a leader's: "restroom" or "home", once the group parts)
    trail: list[tuple[str | None, float, float]] = field(default_factory=list)
    trail_s: list[float] = field(default_factory=list)
    trail_at: float = 0.0
    side_now: float = 0.0
    in_file_s: float = 0.0  # (someone was in its way: one behind another)
    # M5-3f: in the building, how many set off together, its line from the
    # leader's (px towards the hallway's middle), which way along the
    # hallway they set off (-1 west on the map, 1 east), and when it came to
    # its door before its leader was out.
    group_size: int = 1
    abreast: float = 0.0
    meet_dir: int = 1
    at_door_s: float = -1.0

    @property
    def waypoints(self) -> list[Point]:
        """(DoorTurns: where it is going next.)"""
        return [] if self.walker is None else self.walker.waypoints


class GroupStep:
    """M5-3d: how one walking with its group walks, as others (Bodies) and
    the view see a walker."""

    def __init__(self) -> None:
        self.velocity = pygame.Vector2()
        self.faces: tuple[float, float] | None = None
        self.waypoints: list[Point] = []
        self.still_s = 0.0
        self.blocked_s = 0.0
        self.blocked_by: object | None = None
        self.since_player_s = math.inf
        self.crowd_wait_s = 0.0
        self.homeward = False
        self.passing_through = False


@dataclass(eq=False)
class Other:
    """M5-3e: a pupil of another building, out for the break."""

    npc: NPC
    area: pygame.Rect  # (map px) where it walks about
    come_s: float
    go_s: float
    walker: CampusWalker | None = None
    gone: bool = False


class Outings:
    """Every pupil of the home building out at this break (and M5-3e those
    of the other buildings out in the open)."""

    def __init__(
        self,
        ways: Mapping[int, FloorWays],
        turns: Mapping[int, object],
        routers: Mapping[int, Router],
        restroom_of: Callable[[Gender, int], object],
        sees: Callable[[int, Point], bool],
        rng: Random,
        bodies: Mapping[str, Body],
        break_length_s: float,
        stairwells: tuple[RectData, ...],
        sight: CampusSight | None = None,
    ) -> None:
        self._ways = ways
        self._sight = sight
        self._unseen_s: dict[NPC, float] = {}  # (M5-4a: out of sight on the campus, for how long)
        self._ghosts: set[NPC] = set()  # (out of the player's view)
        self._long_unseen: set[NPC] = set()  # (not near it for LINGER_S)
        self._stairwells = tuple(stairwells)
        self._turns = turns
        self._routers = routers
        self._restroom_of = restroom_of
        self._sees = sees
        self._rng = rng
        self._others_rng = Random(f"others {rng.random()}")  # M5-3e: their own
        self._bodies = bodies
        self.break_length_s = break_length_s
        self.elapsed_s = 0.0
        self.outings: list[Outing] = []
        self._by_npc: dict[NPC, Outing] = {}
        self.others: list[Other] = []
        self._other_by: dict[NPC, Other] = {}
        self._ground: CampusGround = campus_ground()
        x, y, width, height = self._ways[GROUND].ground.bounds
        self._home = pygame.Rect(x, y, width, height)
        # (Round each door: where a body is both in the building and out; past
        # the building's edge by more than a body, or none would get across;
        # at the ends, the hallway's too, M5-3g.)
        top = self._ways[GROUND].hallway_top - 10
        self._doorways = [
            pygame.Rect(dx - 100, top if door != cp.OUT_SOUTH else 620, 200, self._home.bottom + 40 - (top if door != cp.OUT_SOUTH else 620))
            for door, (dx, _) in cp.DOORS.items()
        ]
        self._player: pygame.Rect | None = None
        self._frame = 0
        self._near_player: tuple[int, tuple[int, int]] | None = None  # (their floor, where)
        self._grid: dict[tuple[int, int], list[NPC]] = {}
        self._mates_by: dict[NPC, frozenset[NPC]] = {}
        self._file_zones: dict[int, list[pygame.Rect]] = {}  # (M5-3f, each floor's)
        ways = self._ways[GROUND]
        self._walkway_middle = ways.hallway_bottom + WALKWAY_WIDTH / 2
        self._end_middle = (ways.hallway_top + ways.hallway_bottom) / 2
        # (The debug view and the tests.)
        self.handed_to_restroom = 0
        self.back_from_restroom = 0
        self.sat_down = 0

    # --- Who goes ---------------------------------------------------------------

    def plan(self, home_class: int | None = None) -> None:
        """Who of each class goes out this break, where, and when."""
        rng = self._rng
        shares = list(cp.OUTING_SHARES.items())
        places = {place.name: place for place in cp.OUTINGS}
        for floor in sorted(self._ways):
            ways = self._ways[floor]
            for number in sorted(ways.rosters):
                roster = ways.rosters[number]
                seats = roster.seats(Whereabouts.AT_DESK)
                count = min(len(seats), rng.randint(*GOING_OUT))
                going = rng.sample(seats, count)
                for gender in (Gender.MALE, Gender.FEMALE):
                    left = [seat for seat in going if roster.members[seat].gender is gender]
                    while left:
                        size = rng.choices([n for n, _ in GROUP_SIZES], [w for _, w in GROUP_SIZES])[0] if GROUPS else 1
                        group, left = left[:size], left[size:]
                        plan = rng.choices([p for p, _ in PLANS], [w for _, w in PLANS])[0]
                        place = places[rng.choices([n for n, _ in shares], [w for _, w in shares])[0]]
                        door = min(place.doors, key=lambda door: self._how_far(floor, group[0], door, place))
                        back = BACK_FOR_RESTROOM_S if plan == LATER else BACK_S
                        back_s = self.break_length_s - back + rng.uniform(-BACK_SPREAD_S, BACK_SPREAD_S)
                        set_off_s = rng.uniform(0.0, SET_OFF_S)
                        outings = [self._add(roster, seat, floor, plan, place, door, set_off_s, back_s) for seat in group]
                        leader = outings[0]
                        for rank, mate in enumerate(outings[1:], 1):
                            mate.leader, mate.rank = leader, rank
                            mate.lane = leader.lane  # (M5-3f: side by side, from the leader's line)
                            mate.abreast = _in_group(rank, len(outings))[0]
                            leader.mates.append(mate)
                        for member in outings:
                            member.group_size = len(outings)

    def plan_others(self) -> None:
        """M5-3e: who of the other buildings comes out this break, where,
        when, and when they go in."""
        if not OTHERS:
            return
        rng = self._others_rng
        pupils = [npc for ways in self._ways.values() for roster in ways.rosters.values() for npc in roster.members.values()]
        names = [name for name, _, _ in cp.OPEN_AREAS]
        weights = [weight for _, _, weight in cp.OPEN_AREAS]
        areas = {name: area for name, area, _ in cp.OPEN_AREAS}
        for number in range(1, OTHERS_COUNT + 1):
            like = rng.choice(pupils)  # (as fast as one of ours, of its gender)
            grade = rng.choice(FLOORS)
            npc = type(like)(f"{grade}-o-{number:02d}", "外棟學生", walk_speed=like.walk_speed)
            npc.set_body(self._bodies[npc.gender])
            area = pygame.Rect(cp.to_map_rect(areas[rng.choices(names, weights)[0]])).inflate(-2 * AREA_INSET, -2 * AREA_INSET)
            come_s = 0.0 if rng.random() < OTHERS_AT_THE_BELL else rng.uniform(0.0, OTHERS_COME_S)
            other = Other(npc, area, come_s, self.break_length_s - rng.uniform(*OTHERS_GO_S))
            self.others.append(other)
            self._other_by[npc] = other

    def _add(self, roster: ClassRoster, seat: Seat, floor: int, plan: str, place: cp.Outing,
             door: str, set_off_s: float, back_s: float) -> Outing:
        pupil = roster.members[seat]
        npc = type(pupil)(f"{pupil.npc_id}-out", pupil.name, walk_speed=pupil.walk_speed)
        npc.set_body(self._bodies[npc.gender])
        npc.looks_like = pupil
        outing = Outing(pupil, seat, floor, plan, place, door, set_off_s, back_s, npc)
        own = seat_order(npc.npc_id, npc.walk_speed)
        outing.lane = own.uniform(-LANE_SPREAD, LANE_SPREAD)
        outing.shift = (own.uniform(-ROUTE_SPREAD, ROUTE_SPREAD), own.uniform(-ROUTE_SPREAD, ROUTE_SPREAD))
        self.outings.append(outing)
        self._by_npc[npc] = outing
        return outing

    # --- What there is to see and run into -----------------------------------------

    def npcs(self) -> list[NPC]:
        """Everyone out (and on the way) this break, but those a restroom's
        traffic has and those in the shop; M5-3e, and the other buildings'
        out in the open."""
        return [
            outing.npc
            for outing in self.outings
            if outing.walker is not None and outing.npc.location is not None
            and outing.stage not in (Stage.IN_RESTROOM, Stage.DONE)
        ] + [other.npc for other in self.others if other.npc.location is not None]

    def walkers(self) -> dict[NPC, FloorWalker | CampusWalker | GroupStep]:
        found: dict[NPC, FloorWalker | CampusWalker | GroupStep] = {}
        for npc in self.npcs():
            outing = self._by_npc.get(npc)
            walker = outing.walker if outing is not None else self._other_by[npc].walker
            found[npc] = walker  # type: ignore[assignment]
        return found

    def others_out(self) -> list[NPC]:
        """M5-3e: the other buildings' pupils out now."""
        return [other.npc for other in self.others if other.npc.location is not None]

    def on_campus(self) -> list[NPC]:
        return [npc for npc in self.npcs() if npc.location == campus_id()]

    def getting_up(self) -> dict[NPC, tuple[Seat, float]]:
        return {o.npc: (o.seat, o.rising_s) for o in self.outings if o.stage is Stage.RISING}

    def mates_of(self) -> dict[NPC, frozenset[NPC]]:
        """M5-3d: who walks together, never in each other's way (Bodies)."""
        return self._mates_by

    def _group_mates(self) -> dict[NPC, frozenset[NPC]]:
        found: dict[NPC, frozenset[NPC]] = {}
        for outing in self.outings:
            if outing.leading:
                together = frozenset([outing.npc, *(m.npc for m in outing.mates if m.stage is Stage.WITH)])
                for npc in together:
                    found[npc] = together
        return found

    def stage_counts(self) -> dict[str, int]:
        counts: dict[str, int] = {}
        for outing in self.outings:
            counts[outing.stage.name] = counts.get(outing.stage.name, 0) + 1
        return counts

    # --- A frame ----------------------------------------------------------------

    def update(self, dt: float, bodies: Bodies | None) -> None:
        if dt <= 0:
            return
        self.elapsed_s += dt
        self._player = None if bodies is None else bodies.player_rect_at(hallway_id(GROUND))
        self._frame += 1
        self._near_player = None
        if bodies is not None:
            for floor in self._ways:
                rect = bodies.player_rect_at(hallway_id(floor))
                if rect is not None:
                    self._near_player = (floor, rect.center)
        if self._sight is not None:
            self._sight.update(dt)
        campus = self.on_campus()
        self._ghosts = self._out_of_sight(campus, dt)
        self._grid = {}
        for npc in campus:
            if npc not in self._ghosts:
                self._grid.setdefault(_cell(npc.position), []).append(npc)
        self._mates_by = self._group_mates()
        for index, outing in enumerate(list(self.outings)):
            self._advance(outing, dt, bodies, index)
        for other in self.others:
            self._walk_about(other, dt)

    def _out_of_sight(self, campus: list[NPC], dt: float) -> set[NPC]:
        """M5-4a: who on the campus is out of the player's view (M5-4a.1:
        at once); and (``_long_unseen``) who has not been near it for
        LINGER_S (newly out there: from the start)."""
        sight = self._sight
        if sight is None:
            self._long_unseen = set()
            return set()
        unseen: dict[NPC, float] = {}
        ghosts: set[NPC] = set()
        for npc in campus:
            here = (npc.position.x, npc.position.y)
            if sight.near_view(here):
                unseen[npc] = 0.0
                if not sight.in_view(here):
                    ghosts.add(npc)
            else:
                unseen[npc] = self._unseen_s.get(npc, LINGER_S) + dt
                ghosts.add(npc)
        self._unseen_s = unseen
        self._long_unseen = {npc for npc, s in unseen.items() if s >= LINGER_S}
        return ghosts

    def _in_sight(self, point: Point) -> bool:
        """Whether the player sees someone standing at ``point`` on the
        campus (M5-4a: from upstairs too)."""
        if self._sight is not None:
            return self._sight.in_view(point)
        return self._sees(GROUND, point)

    def _every(self, outing: Outing) -> int:
        """Every how many frames ``outing`` walks in the building: each
        frame near the player on their floor, less often out of their sight
        (the user: hundreds walk out at once)."""
        near = self._near_player
        if near is None:
            return FAR_EVERY
        floor, (x, y) = near
        if _floor_of(outing.npc.location) != floor:
            return OTHER_FLOOR_EVERY
        position = outing.npc.position
        return 1 if abs(position.x - x) <= NEAR_PX and abs(position.y - y) <= NEAR_PX else FAR_EVERY

    def _advance(self, outing: Outing, dt: float, bodies: Bodies | None, index: int = 0) -> None:
        stage = outing.stage
        if stage is Stage.WAITING:
            if self.elapsed_s >= outing.set_off_s:
                self._set_off(outing)
        elif stage is Stage.RISING:
            outing.rising_s += dt
            assert isinstance(outing.walker, FloorWalker)
            outing.walker.wait()
            if outing.rising_s >= GET_UP_S:
                outing.stage = Stage.GATHERING if outing.meet is not None else Stage.OUT
        elif stage is Stage.MET:
            walker = outing.walker
            assert isinstance(walker, FloorWalker)
            walker.wait()
            walker.record_motion(pygame.Vector2(), dt)
            if outing.mates and (
                all(mate.stage not in (Stage.RISING, Stage.GATHERING) for mate in outing.mates)
                or self.elapsed_s - outing.met_s >= GATHER_S
            ):
                self._lead_off(outing)
            elif (
                outing.leader is not None
                and outing.leader.stage is not Stage.MET
                and self.elapsed_s - outing.met_s >= GATHER_S
            ):
                self._alone(outing)  # (M5-3g: its leader is not coming: on by itself)
                self._go_on(outing)
        elif stage is Stage.WITH:
            self._walk_with(outing, dt, bodies)
        elif stage in (Stage.OUT, Stage.IN, Stage.HOME, Stage.GATHERING, Stage.TO_RESTROOM):
            every = self._every(outing)
            outing.owed_s += dt
            if every > 1 and (self._frame + index) % every:
                return
            walked, outing.owed_s = outing.owed_s, 0.0
            self._walk_in(outing, walked, bodies)
        elif stage in (Stage.THERE_BOUND, Stage.THERE, Stage.BACK):
            self._walk_out(outing, dt)
        elif stage is Stage.AT_SHOP:
            together = [outing, *(m for m in outing.mates if m.stage is Stage.WITH)]
            if self.elapsed_s >= outing.back_s:
                self._back(outing)
            elif not any(self._in_sight(tuple(one.npc.position)) for one in together):
                for one in together:
                    one.npc.location = None  # in
                outing.stage = Stage.IN_SHOP
                outing.shop_until_s = self.elapsed_s + self._rng.uniform(*SHOP_S)
        elif stage is Stage.IN_SHOP:
            spot = cp.to_map(*_shop_door(outing.place))
            if self.elapsed_s >= min(outing.shop_until_s, outing.back_s) and not self._in_sight(spot):
                outing.npc.place(campus_id(), spot)
                self._start_trail(outing)
                for mate in outing.mates:
                    if mate.stage is Stage.WITH:
                        mate.npc.place(campus_id(), spot)
                        mate.trail_at, mate.side_now = 0.0, 0.0
                self._back(outing)

    # --- Off ----------------------------------------------------------------------

    def _set_off(self, outing: Outing) -> None:
        """Up from its desk (FIRST: as a restroom's NPC), unless the player
        would see someone appear at an empty desk: then a moment later."""
        ways = self._ways[outing.floor]
        seat, roster = outing.seat, ways.rosters[outing.seat.class_number]
        if roster.where(seat) is not Whereabouts.AT_DESK:
            outing.stage = Stage.DONE  # (gone already: a restroom's traffic took them)
            return
        mate = ways.seated.get(seat)
        if mate is None and ways.sees(seat.spot):
            return
        grouped = outing.leader is not None or bool(outing.mates)
        if outing.plan == FIRST and not grouped:
            traffic = self._restroom_of(outing.npc.gender, outing.floor)
            trip = traffic.trip_for(outing.npc, seat.class_number)  # type: ignore[attr-defined]
            if traffic.outside.send(trip, seat):  # type: ignore[attr-defined]
                outing.stage = Stage.IN_RESTROOM
                outing.walker = trip.walker
                self.handed_to_restroom += 1
            else:
                traffic.outside.dismiss(trip)  # type: ignore[attr-defined]
            return
        route = self._way_to_meet(outing) if grouped else self._way_out(outing, outing.floor, seat.spot, from_seat=True)
        if route is None:
            return
        outing.npc.place(hallway_id(outing.floor), seat.spot)
        outing.npc.face((0, -1))
        outing.walker = self._floor_walker(outing, outing.floor)
        outing.walker.waypoints = route
        roster.go(seat)
        ways.taken.add(seat)
        if mate is not None:
            del ways.seated[seat]
            outing.stage, outing.rising_s = Stage.RISING, 0.0
        else:
            outing.stage = Stage.GATHERING if grouped else Stage.OUT

    def after_restroom(self, trip: NPCTrip, seat: Seat, via: list[Point]) -> bool:
        """floor_journey's ``going_out``: ``trip`` is done in a restroom; its
        pupil goes out now (True: ours again) if that was the plan and there
        is time enough."""
        outing = self._by_npc.get(trip.npc)
        if outing is None or outing.stage is not Stage.IN_RESTROOM:
            return False
        if self.elapsed_s >= outing.back_s - OUT_AT_LEAST_S:
            outing.stage = Stage.DONE  # (back to class with the restroom's traffic)
            return False
        floor = _floor_of(trip.npc.location)
        here = via[-1]
        rest = self._way_out(outing, floor, here)
        if rest is None:
            return False
        walker = trip.walker
        assert isinstance(walker, FloorWalker)
        walker.other_route = lambda blocker, outing=outing: self._other_route(outing, blocker)
        outing.walker = walker
        walker.waypoints = [*via, *rest]
        outing.stage = Stage.OUT
        self.back_from_restroom += 1
        return True

    def _way_out(self, outing: Outing, floor: int, here: Point, *, from_seat: bool = False) -> list[Point] | None:
        """From ``here`` on ``floor`` (a seat, or the hallway) to its door
        on the ground floor: down the staircase nearest its classroom first,
        from above; there out along the walkway (M5-3f)."""
        ways = self._ways[floor]
        top = ways.hallway_top
        if floor == GROUND:
            if not from_seat:
                return self._ground_way(outing, here)
            route = ways.way_out(here, (self._door(outing)[0], top), outing.lane)
            if route is None:
                return None
            out = next((i for i, point in enumerate(route) if ways.room_at(point) is None), None)
            if out is None:
                return self._ground_way(outing, here)
            return [*route[: out + 1], *self._ground_way(outing, route[out])]
        stairs = self._stairs(outing)
        first, _ = stair_way(stairs, False)
        foot = (first[0][0], top)
        route = ways.way_out(here, foot, outing.lane) if from_seat else self._along(ways, here, foot, outing)
        if route is None:
            return None
        way, landings, out = self._stairs_way(foot, floor, GROUND, outing, stairs)
        outing.landings, outing.off_the_landing = landings, False
        return [*route, *way[1:], *self._ground_way(outing, out)]

    def _along(self, ways: FloorWays, start: Point, end: Point, outing: Outing) -> list[Point]:
        """Along the hallway on its line (M5-3f: one beside its leader on
        its own, towards the hallway's middle)."""
        toward_middle = 1 if end[0] < start[0] else -1  # (the west lane is the nearer the classrooms)
        return ways.along_the_hallway(start, end, outing.lane + toward_middle * outing.abreast)

    def _ground_way(self, outing: Outing, start: Point) -> list[Point]:
        """From ``start`` in the ground floor's hallway across onto its line
        along the walkway, and along it to its door (to the planters' gap:
        then into it). (Slantwise from the stairs, at once spread out,
        jammed more, M5-3f.)"""
        y = self._walk_y(outing)
        door = self._door(outing)
        if outing.door == cp.OUT_SOUTH:
            return [(start[0], y), (door[0], y), door]
        return [(start[0], y), door]

    def _walk_y(self, outing: Outing) -> float:
        """Its line along the ground floor's walkway (one of a group: beside
        its leader's, towards the middle). M5-3g: off the stairs, out at the
        end of the building, the hallway's (both open there): not across
        those coming along the walkway."""
        if outing.floor != GROUND and outing.door != cp.OUT_SOUTH:
            middle, edge = self._end_middle, END_EDGE
        else:
            middle, edge = self._walkway_middle, WALKWAY_EDGE
        leader = outing.leader or outing
        y = middle + leader.shift[1] / ROUTE_SPREAD * edge
        if outing is not leader:
            y += (1 if y <= middle else -1) * outing.abreast
        return max(middle - edge, min(middle + edge, y))

    def _door(self, outing: Outing) -> Point:
        """Its own spot across the walkway's end (on its line), or along the
        planters' gap (its line: ``shift``)."""
        x, y = cp.DOORS[outing.door]
        if outing.door == cp.OUT_SOUTH:
            return (x + outing.shift[0] * SOUTH_SPREAD, y)
        return (x, self._walk_y(outing))

    def _stairs(self, outing: Outing) -> RectData:
        """M5-3f (the user): the staircase nearest its classroom, both ways
        (one staircase for nearly everyone would jam)."""
        return self._stairs_by(outing.seat.spot[0])

    def _stairs_by(self, x: float) -> RectData:
        return min(self._stairwells, key=lambda r: abs(r[0] + r[2] / 2 - x))

    def _how_far(self, floor: int, seat: Seat, door: str, place: cp.Outing) -> float:
        """How far from ``seat`` on ``floor`` to ``place`` by ``door``
        (along the building, then by its route): from above, down the
        staircase nearest the seat, and out by the end of the walkway at
        its foot or by the planters' gap (M5-3f: no other end's door)."""
        x, door_x = seat.spot[0], cp.DOORS[door][0]
        if floor == GROUND:
            inside = abs(door_x - x)
        else:
            stairs = self._stairs_by(x)
            if door != cp.OUT_SOUTH and self._stairs_by(door_x) is not stairs:
                return math.inf
            middle = stairs[0] + stairs[2] / 2
            inside = abs(middle - x) + abs(door_x - middle)
        route = [cp.to_map(*spot) for spot in cp.outing_route(door, place)]
        return inside + sum(math.dist(a, b) for a, b in zip(route, route[1:]))

    def _stairs_way(
        self, here: Point, start: int, end: int, outing: Outing, stairs: RectData
    ) -> tuple[list[Point], list[tuple[int, float]], Point]:
        """As floor_journey's: from ``here`` at the hallway's wall up (or
        down) to ``end``; the way, each floor it comes onto and where, and
        where it comes out into the hallway."""
        ways = self._ways[start]
        step = 1 if end > start else -1
        first, second = stair_way(stairs, end > start)
        foot = (first[0][0], ways.hallway_top)
        out = (second[-1][0], ways.hallway_top)
        way = self._along(ways, here, foot, outing)
        landings: list[tuple[int, float]] = []
        for floor in range(start + step, end + step, step):
            if landings:
                way += self._along(ways, out, foot, outing)[1:]
            way += [*first, *second, out]
            landings.append((floor, first[-1][0]))
        return way, landings, out

    def _floor_walker(self, outing: Outing, floor: int) -> FloorWalker:
        walker = FloorWalker(outing.npc, self._routers[floor], self._ways[floor].ground)
        walker.other_route = lambda blocker, outing=outing: self._other_route(outing, blocker)
        return walker

    def _other_route(self, outing: Outing, blocker: object | None) -> list[Point] | None:
        """Held up by someone standing: another way out of (or into) its
        classroom, if it is in one."""
        npc = outing.npc
        floor = _floor_of(npc.location)
        ways = self._ways[floor]
        here = (npc.position.x, npc.position.y)
        if ways.room_at(here) is None or outing.landings:
            return None
        standing = [] if blocker is None or blocker is outing.npc else [getattr(blocker, "rect", None)]
        standing = [rect for rect in standing if rect is not None]
        if outing.stage is Stage.OUT:
            return self._way_out(outing, floor, here, from_seat=True)
        if outing.stage is Stage.HOME:
            return ways.way_home(here, outing.seat, outing.lane, standing, npc.body)
        if outing.stage is Stage.GATHERING and outing.meet is not None:
            # (M5-3g: off its way round someone, against a desk: out to
            # where they meet from here.)
            route = ways.way_out(here, (outing.meet[0], ways.hallway_top), outing.lane, standing, npc.body)
            out = None if route is None else next((i for i, point in enumerate(route) if ways.room_at(point) is None), None)
            return None if out is None else [*route[: out + 1], outing.meet]
        return None

    # --- In the building ------------------------------------------------------------

    def _walk_in(self, outing: Outing, dt: float, bodies: Bodies | None) -> None:
        walker = outing.walker
        assert isinstance(walker, FloorWalker)
        npc = outing.npc
        self._climb(outing)
        floor = _floor_of(npc.location)
        turns = self._turns.get(floor)
        before = pygame.Vector2(npc.position)
        if turns is not None and not turns.may_walk(outing):  # type: ignore[attr-defined]
            walker.wait()
            walker.record_motion(pygame.Vector2(), dt)
            return
        done = self._walk_at(outing, self._pace(outing), lambda: walker.walk(dt, bodies))
        walker.record_motion((npc.position - before) / dt, dt)
        if outing.leading:
            self._mark(outing)
        if not done:
            return
        if outing.stage is Stage.GATHERING:
            self._met(outing)
        elif outing.stage is Stage.TO_RESTROOM:
            self._part(outing, "restroom")
            self._alone(outing)
            self._to_its_restroom(outing)
        elif outing.stage is Stage.OUT:
            self._out_of_the_door(outing)
        elif outing.stage is Stage.IN:
            self._on_its_floor(outing)
        elif outing.stage is Stage.HOME:
            self._sit(outing)

    def _climb(self, outing: Outing) -> None:
        """As floor_journey's: past the middle of a landing, on the next
        floor."""
        landings = outing.landings
        if not landings:
            return
        floor, middle = landings[0]
        npc = outing.npc
        x, y = npc.position
        stairs = self._stairwells[0]
        if y > stairs[1] + stairs[3] / 2:
            outing.off_the_landing = False
            return
        if abs(x - middle) > STAIR_WIDTH / 2 or outing.off_the_landing:
            return
        started_left = floor > _floor_of(npc.location)
        if (x >= middle) == started_left:
            npc.location = hallway_id(floor)
            walker = outing.walker
            assert isinstance(walker, FloorWalker)
            walker.stand_on(self._ways[floor].ground)
            landings.pop(0)
            if landings:
                outing.off_the_landing = True

    def _out_of_the_door(self, outing: Outing) -> None:
        """At its door: out on the campus, on along the route there, once
        nobody out there stands in its way (till then it waits inside).
        M5-3f: one of a group joins its leader out there (on its trail), or
        waits for it here a while."""
        npc = outing.npc
        rect = npc.rect
        if self._in_the_way(npc, rect, pygame.Rect(0, 0, 0, 0)) not in (None, "player"):
            return
        leader = outing.leader
        if leader is not None:
            if leader.leading and leader.trail and leader.stage in (Stage.THERE_BOUND, Stage.THERE):
                npc.location = campus_id()
                outing.walker = GroupStep()
                outing.stage = Stage.WITH
                outing.trail_at, outing.side_now = 0.0, 0.0
                return
            if outing.at_door_s < 0:
                outing.at_door_s = self.elapsed_s
            if leader.leading and leader.stage is Stage.OUT and self.elapsed_s - outing.at_door_s < GATHER_S:
                return
            self._alone(outing)
        npc.location = campus_id()
        walker = self._campus_walker(outing)
        walker.follow(self._route(outing)[1:])
        outing.walker = walker
        if outing.mates:
            self._start_trail(outing)
        outing.stage = Stage.THERE_BOUND
        if self.elapsed_s >= outing.back_s:
            self._back(outing)

    def _on_its_floor(self, outing: Outing) -> None:
        """Back on its own floor's hallway: to class, or (LATER) to a
        restroom's traffic (M5-3d: its group parts here)."""
        self._part(outing, "home")
        self._alone(outing)
        npc = outing.npc
        here = (npc.position.x, npc.position.y)
        if outing.plan == LATER:
            traffic = self._restroom_of(npc.gender, outing.floor)
            trip = traffic.trip_for(npc, outing.seat.class_number)  # type: ignore[attr-defined]
            walker = trip.walker
            assert isinstance(walker, FloorWalker)
            walker.stand_on(self._ways[outing.floor].ground)
            traffic.outside.take_in(trip, outing.seat)  # type: ignore[attr-defined]
            outing.stage = Stage.DONE
            self.handed_to_restroom += 1
            return
        route = self._ways[outing.floor].way_home(here, outing.seat, outing.lane, [], npc.body)
        if route is None:
            outing.stage = Stage.DONE  # (cannot happen: no one standing counted)
            return
        walker = outing.walker
        assert walker is not None
        walker.waypoints = route
        outing.stage = Stage.HOME

    def _sit(self, outing: Outing) -> None:
        npc = outing.npc
        npc.location = None
        self._ways[outing.floor].sit_down(outing.seat, npc)
        outing.stage = Stage.DONE
        self.sat_down += 1

    # --- Out on the campus ------------------------------------------------------------

    def _campus_walker(self, outing: Outing) -> CampusWalker:
        return CampusWalker(
            outing.npc, Random(f"campus {outing.npc.npc_id} {self.elapsed_s}"), self._blocked, self._in_the_way,
            self._velocity_of, self._heading_of,
        )

    def _heading_of(self, npc: NPC) -> pygame.Vector2:
        outing = self._by_npc.get(npc)
        walker = None if outing is None else outing.walker
        return pygame.Vector2(walker.heading) if isinstance(walker, CampusWalker) else pygame.Vector2()

    def _velocity_of(self, npc: NPC) -> pygame.Vector2:
        outing = self._by_npc.get(npc)
        walker = None if outing is None else outing.walker
        return pygame.Vector2(walker.velocity) if walker is not None else pygame.Vector2()

    def _route(self, outing: Outing) -> list[Point]:
        """Its way from its door to where it goes (map px): campus_plan's,
        on a line of its own beside it (as each keeps to a line in the
        hallway's lane), but for the door itself."""
        dx, dy = outing.shift
        route = [cp.to_map(*spot) for spot in cp.outing_route(outing.door, outing.place)]
        door = self._door(outing)
        way = [(x + dx, y + dy) for x, y in route[1:]]
        if outing.door != cp.OUT_SOUTH:
            way[0] = (way[0][0], door[1])  # (M5-3g: straight out on its line, then along the building)
        return [door, *way]

    def _blocked(self, rect: pygame.Rect) -> bool:
        if self._ground.blocks(rect):
            return True
        return rect.colliderect(self._home) and not any(door.contains(rect) for door in self._doorways)

    def _in_the_way(self, mover: NPC, rect: pygame.Rect, previous: pygame.Rect) -> object | None:
        player = self._player
        if player is not None and rect.colliderect(player) and not previous.colliderect(player):
            return "player"
        if mover in self._ghosts:
            return None  # (M5-4a: out of sight, through anyone but the player)
        cx, cy = _cell(rect.center)
        for column in (cx - 1, cx, cx + 1):
            for row in (cy - 1, cy, cy + 1):
                mates = self._mates_by.get(mover, ())
                for other in self._grid.get((column, row), ()):
                    if other is mover or other.location != campus_id() or other in mates:
                        continue
                    other_rect = other.rect
                    if rect.colliderect(other_rect) and not previous.colliderect(other_rect):
                        return other
        return None

    def _walk_out(self, outing: Outing, dt: float) -> None:
        walker = outing.walker
        assert isinstance(walker, CampusWalker)
        if outing.stage in (Stage.THERE_BOUND, Stage.THERE) and self.elapsed_s >= outing.back_s:
            self._back(outing)
        if walker.wandering and outing.npc in self._ghosts:
            walker.velocity = pygame.Vector2()  # (M5-4a: out of sight, it stands)
            return
        done = self._walk_at(outing, self._pace(outing), lambda: walker.walk(dt))
        if outing.leading:
            self._mark(outing)
        if not done:
            return
        if outing.stage is Stage.THERE_BOUND:
            if outing.place.shop:
                outing.stage = Stage.AT_SHOP
                return
            walker.wander(pygame.Rect(cp.to_map_rect(outing.place.area)).inflate(-2 * AREA_INSET, -2 * AREA_INSET))
            outing.stage = Stage.THERE
        elif outing.stage is Stage.BACK:
            self._in_at_the_door(outing)

    def _back(self, outing: Outing) -> None:
        """Back to its door the way it came: from where it is, onto its
        route (the part walked already, backwards)."""
        walker = outing.walker
        assert isinstance(walker, CampusWalker)
        route = self._route(outing)
        if outing.stage is Stage.THERE_BOUND:
            walked = route[: len(route) - len(walker.waypoints)]
        else:
            walked = route
        walker.follow(list(reversed(walked)))
        outing.stage = Stage.BACK

    def _in_at_the_door(self, outing: Outing) -> None:
        """At its door again: in, and up to its own floor."""
        npc = outing.npc
        npc.location = hallway_id(GROUND)
        walker = self._floor_walker(outing, GROUND)
        walker.homeward = True
        outing.walker = walker
        if outing.leading:
            self._mark(outing)
        self._up_to_its_floor(outing)

    def _up_to_its_floor(self, outing: Outing) -> None:
        """In the building (its walker on the floor it is on): up the stairs
        to its own floor, or there already."""
        npc = outing.npc
        floor = _floor_of(npc.location)
        walker = outing.walker
        assert isinstance(walker, FloorWalker)
        outing.stage = Stage.IN
        if floor == outing.floor:
            walker.waypoints = []
            self._on_its_floor(outing)
            return
        here = (npc.position.x, npc.position.y)
        stairs = self._stairs(outing)
        way, landings, _ = self._stairs_way(here, floor, outing.floor, outing, stairs)
        outing.landings, outing.off_the_landing = landings, False
        walker.waypoints = way[1:]

    # --- The other buildings' (M5-3e) ---------------------------------------------

    def _walk_about(self, other: Other, dt: float) -> None:
        npc = other.npc
        if other.gone:
            return
        if npc.location is None:
            if self.elapsed_s >= other.come_s and self.elapsed_s < other.go_s:
                self._come_out(other)
            return
        if self.elapsed_s >= other.go_s and not self._in_sight(tuple(npc.position)):
            npc.location = None  # in again
            other.gone = True
            return
        if npc in self._long_unseen:
            npc.location = None  # (M5-4a: out of sight a while: not there, till it comes out again)
            other.walker = None
            return
        walker = other.walker
        assert walker is not None
        walker.walk(dt)

    def _come_out(self, other: Other) -> None:
        """Somewhere in its area nobody stands and the player does not see
        (a few tries a frame); M5-4a: and near the player's view (within a
        turn of the head), but out of it."""
        rng, area, npc = self._others_rng, other.area, other.npc
        sight = self._sight
        for _ in range(3):
            spot = (rng.uniform(area.left, area.right), rng.uniform(area.top, area.bottom))
            if sight is not None and not sight.near_view(spot):
                continue
            if self._in_sight(spot):
                continue
            rect = pygame.Rect((0, 0), npc.rect.size)
            rect.center = (round(spot[0]), round(spot[1]))
            if self._blocked(rect) or self._in_the_way(npc, rect, pygame.Rect(0, 0, 0, 0)) is not None:
                continue
            npc.place(campus_id(), spot)
            walker = other.walker = CampusWalker(npc, Random(f"other {npc.npc_id}"), self._blocked, self._in_the_way)
            walker.wander(area)
            self._grid.setdefault(_cell(npc.position), []).append(npc)
            return

    # --- Together (M5-3d) ------------------------------------------------------

    def _way_to_meet(self, outing: Outing) -> list[Point] | None:
        """From its seat to its spot where its group meets: out of the
        classroom by its own way, then along the hallway. M5-3f: on the
        lane they will walk along, each at its place beside (or behind) the
        leader, outside the leader's door."""
        leader = outing.leader or outing
        ways = self._ways[outing.floor]
        top = ways.hallway_top
        if leader.meet is None:
            spot = leader.seat.spot
            route = ways.way_out(spot, (spot[0], top), leader.lane)
            if route is None:
                return None
            door = next(point for point in route if ways.room_at(point) is None)
            leader.meet_dir = -1 if self._first_aim(leader) < door[0] else 1
            lane = WEST_LANE if leader.meet_dir < 0 else EAST_LANE
            leader.meet = (self._meet_x(leader, door[0]), top + lane + leader.lane)
        x, y = leader.meet
        direction = leader.meet_dir
        abreast, back = _in_group(outing.rank, outing.group_size)
        outing.meet = (x - direction * back, y - direction * abreast)  # (towards the hallway's middle)
        route = ways.way_out(outing.seat.spot, (outing.meet[0], top), outing.lane)
        if route is None:
            return None
        out = next(i for i, point in enumerate(route) if ways.room_at(point) is None)
        return [*route[: out + 1], outing.meet]

    def _meet_x(self, leader: Outing, door_x: float) -> float:
        """M5-3g: where along the hallway its group meets: beside its door,
        the way they will go, clear of every doorway there (a classroom's,
        a restroom's, a staircase's foot) with all of them (not in a door's
        way: the user saw a group meeting there that nobody could get out
        of, its leader too)."""
        direction = leader.meet_dir
        backs = [_in_group(rank, leader.group_size)[1] for rank in range(leader.group_size)]
        ways_out = self._doorways_on(leader.floor)
        for step in range(0, 400, 5):
            x = door_x + direction * (MEET_CLEAR_PX + max(backs) + step)
            if all(abs(x - direction * back - door) >= MEET_CLEAR_PX for back in backs for door in ways_out):
                return x
        return door_x + direction * (MEET_CLEAR_PX + max(backs))

    def _doorways_on(self, floor: int) -> list[float]:
        """Where along the hallway every way off it is on ``floor`` (x)."""
        ways = self._ways[floor]
        found = [point[0] for room in ways.classrooms.values() for point in room.outside.values()]
        for gender in (Gender.MALE, Gender.FEMALE):
            found.append(self._restroom_of(gender, floor).outside._restroom.outside_in[0])  # type: ignore[attr-defined]
        for stairs in self._stairwells:
            found += [stair_way(stairs, up)[0][0][0] for up in (True, False)]
        return found

    def _first_aim(self, outing: Outing) -> float:
        """Where along its floor's hallway it is going first (x): its
        restroom's door (FIRST), the staircase's foot, or its door."""
        if outing.plan == FIRST:
            traffic = self._restroom_of(outing.npc.gender, outing.floor)
            return traffic.outside._restroom.outside_in[0]  # type: ignore[attr-defined]
        if outing.floor != GROUND:
            return stair_way(self._stairs(outing), False)[0][0][0]
        return self._door(outing)[0]

    def _met(self, outing: Outing) -> None:
        """At its meeting spot: waiting (the leader, and those with one), or
        on alone if its group left without it."""
        if outing.mates or (outing.leader is not None and outing.leader.stage is Stage.MET):
            outing.stage = Stage.MET
            outing.met_s = self.elapsed_s
            return
        if outing.leader is not None and outing.leader.stage in (Stage.WAITING, Stage.RISING, Stage.GATHERING):
            outing.stage = Stage.MET  # (there first: the leader is on its way)
            outing.met_s = self.elapsed_s
            return
        self._alone(outing)
        self._go_on(outing)

    def _alone(self, outing: Outing) -> None:
        leader = outing.leader
        if leader is not None and outing in leader.mates:
            leader.mates.remove(outing)
        outing.leader = None

    def _go_on(self, outing: Outing) -> None:
        """From the meeting spot by itself: out, or (FIRST) to a restroom."""
        if outing.plan == FIRST:
            self._to_its_restroom(outing)
            return
        npc = outing.npc
        route = self._way_out(outing, outing.floor, (npc.position.x, npc.position.y))
        walker = outing.walker
        assert isinstance(walker, FloorWalker)
        walker.waypoints = route or []
        outing.stage = Stage.OUT

    def _lead_off(self, leader: Outing) -> None:
        """All there (or waited long enough): off together, those not there
        yet on their own. M5-3f: each by its own way, beside the others
        (``_pace``)."""
        for mate in list(leader.mates):
            if mate.stage is not Stage.MET:
                self._alone(mate)
        if not leader.mates:
            self._go_on(leader)
            return
        leader.leading = True
        for member in (leader, *leader.mates):
            npc = member.npc
            here = (npc.position.x, npc.position.y)
            walker = member.walker
            assert isinstance(walker, FloorWalker)
            if member.plan == FIRST:
                traffic = self._restroom_of(npc.gender, member.floor)
                door = traffic.outside._restroom.outside_in  # type: ignore[attr-defined]
                walker.waypoints = self._along(self._ways[member.floor], here, door, member)[1:-1]
                member.stage = Stage.TO_RESTROOM
            else:
                walker.waypoints = self._way_out(member, member.floor, here) or []
                member.stage = Stage.OUT

    def _pace(self, outing: Outing) -> float:
        """M5-3f: how much faster (or slower) than its own pace it walks,
        keeping with its group in the building (its leader, slower while
        one of them is behind; on the campus too)."""
        if outing.leading and outing.mates:
            moving = (Stage.OUT, Stage.IN, Stage.TO_RESTROOM, Stage.THERE_BOUND, Stage.BACK)
            if outing.stage in moving and any(self._behind(mate, outing) for mate in outing.mates):
                return LEADER_SLOW
            return 1.0
        leader = outing.leader
        if leader is None or not leader.leading or outing.stage not in (Stage.OUT, Stage.IN, Stage.TO_RESTROOM):
            return 1.0
        npc, ahead = outing.npc, leader.npc
        if ahead.location != npc.location:
            return CATCH_UP
        _, back = _in_group(outing.rank, outing.group_size)
        floor = _floor_of(npc.location)
        in_file = self._in_single_file(floor, npc.position) or self._in_single_file(floor, ahead.position)
        if in_file:
            back = outing.rank * FILE_PX
        gap = ahead.position - npc.position
        velocity = getattr(leader.walker, "velocity", None)
        if velocity is not None and velocity.length_squared() > 1.0:
            lag = gap.dot(velocity.normalize())
        else:
            lag = gap.length()
        if lag > back + PACE_SLACK:
            return CATCH_UP
        # B4: in single file, held back until fully behind (not left a
        # slack short of it: one faster, come from beside, stayed there).
        if lag < (back if in_file else back - PACE_SLACK):
            return HOLD_BACK
        return 1.0

    def _behind(self, mate: Outing, leader: Outing) -> bool:
        """Whether ``mate`` is WAIT_FOR_PX behind its place by ``leader``."""
        if mate.stage is Stage.WITH:
            if not leader.trail_s:
                return False
            _, back = _slot(mate.rank, len(leader.mates) + 1)
            return leader.trail_s[-1] - mate.trail_at - back > WAIT_FOR_PX
        if mate.stage not in (Stage.OUT, Stage.IN, Stage.TO_RESTROOM):
            return False
        if mate.npc.location != leader.npc.location:
            return True
        _, back = _in_group(mate.rank, mate.group_size)
        return mate.npc.position.distance_to(leader.npc.position) > WAIT_FOR_PX + back

    def _in_single_file(self, floor: int, point: pygame.Vector2) -> bool:
        """M5-3f (the user): at a staircase's foot (or on it) or by a
        restroom's door, nobody walks side by side."""
        zones = self._file_zones.get(floor)
        if zones is None:
            top = self._ways[floor].hallway_top
            zones = [pygame.Rect(x, y, width, top + FILE_ZONE_PX - y) for x, y, width, _ in self._stairwells]
            for gender in (Gender.MALE, Gender.FEMALE):
                traffic = self._restroom_of(gender, floor)
                x, y = traffic.outside._restroom.outside_in  # type: ignore[attr-defined]
                zones.append(pygame.Rect(x - FILE_ZONE_PX, y - FILE_ZONE_PX, 2 * FILE_ZONE_PX, 2 * FILE_ZONE_PX))
            self._file_zones[floor] = zones
        return any(zone.collidepoint(point) for zone in zones)

    @staticmethod
    def _walk_at(outing: Outing, pace: float, walk: Callable[[], bool]) -> bool:
        """``walk`` at ``pace`` times its own speed."""
        if pace == 1.0:
            return walk()
        npc = outing.npc
        speed = npc.walk_speed
        npc._walk_speed = speed * pace  # (its own speed, for this step only)
        try:
            return walk()
        finally:
            npc._walk_speed = speed

    def _start_trail(self, leader: Outing) -> None:
        npc = leader.npc
        leader.trail = [(npc.location, npc.position.x, npc.position.y)]
        leader.trail_s = [0.0]

    def _mark(self, leader: Outing) -> None:
        """The leader's trail, as far as it has walked (from its door out)."""
        if not leader.trail:
            return
        npc = leader.npc
        location, x, y = leader.trail[-1]
        step = math.hypot(npc.position.x - x, npc.position.y - y)
        if step >= TRAIL_STEP_PX or npc.location != location:
            leader.trail.append((npc.location, npc.position.x, npc.position.y))
            leader.trail_s.append(leader.trail_s[-1] + step)

    def _part(self, leader: Outing, why: str) -> None:
        """The group parts here (the others once they are here too)."""
        if leader.leading:
            leader.leading = False
            leader.parted_for = why

    def _to_its_restroom(self, outing: Outing) -> None:
        """To its own floor's restroom (for its gender), from where it
        stands in the hallway: that restroom's traffic has it now."""
        traffic = self._restroom_of(outing.npc.gender, outing.floor)
        trip = traffic.trip_for(outing.npc, outing.seat.class_number)  # type: ignore[attr-defined]
        walker = trip.walker
        assert isinstance(walker, FloorWalker)
        walker.stand_on(self._ways[outing.floor].ground)
        traffic.outside.take_in(trip, outing.seat)  # type: ignore[attr-defined]
        outing.walker = walker
        outing.stage = Stage.IN_RESTROOM
        self.handed_to_restroom += 1

    def _walk_with(self, outing: Outing, dt: float, bodies: Bodies | None) -> None:
        """Along the leader's trail, at its place beside or behind (one
        behind another where it is narrow); never in the player."""
        leader = outing.leader
        assert leader is not None
        npc, step = outing.npc, outing.walker
        assert isinstance(step, GroupStep)
        if leader.stage is Stage.IN_SHOP:
            npc.location = None
            return
        trail, trail_s = leader.trail, leader.trail_s
        side, back = _slot(outing.rank, len(leader.mates) + 1)
        point, location, heading = _on_trail(trail, trail_s, outing.trail_at)
        if location is not None and location != campus_id() and npc.location == campus_id():
            self._in_after(outing, point)  # (M5-3f: in at its door, by its own way)
            return
        right = pygame.Vector2(-heading.y, heading.x)
        outing.in_file_s = max(0.0, outing.in_file_s - dt)
        narrow = side != 0 and (outing.in_file_s > 0 or self._walled(npc, location, point + right * side, heading))
        if narrow:
            side, back = 0.0, outing.rank * FILE_PX
        target = trail_s[-1] - back
        if not leader.leading and outing.trail_at >= target - 1.0:
            self._part_from(outing, leader)
            return
        pace = npc.walk_speed * CATCH_UP * dt
        trail_at = outing.trail_at
        if target > outing.trail_at:
            outing.trail_at = min(target, outing.trail_at + pace)
            point, location, heading = _on_trail(trail, trail_s, outing.trail_at)
            right = pygame.Vector2(-heading.y, heading.x)
        if outing.side_now < side:
            outing.side_now = min(side, outing.side_now + SLIDE_PX_S * dt)
        else:
            outing.side_now = max(side, outing.side_now - SLIDE_PX_S * dt)
        there = point + right * outing.side_now
        if outing.side_now and self._walled(npc, location, there, heading):
            outing.side_now, there = 0.0, point
        before = pygame.Vector2(npc.position)
        offset = there - before
        if offset.length() > pace:
            there = before + offset * (pace / offset.length())
            if self._walled(npc, location, there, heading):
                there = point  # (behind, round a corner: back onto the trail)
        previous = npc.rect
        turn = heading.length_squared() > 0
        if there != before and self._walled(npc, location, there, heading):
            # Turned there it would be in a wall (where the leader's body
            # lay the other way): on without turning, or it waits.
            turn = False
            if self._walled(npc, location, there, pygame.Vector2()):
                outing.trail_at, there = trail_at, before
        if there != before:
            if npc in self._ghosts:  # (M5-4a: out of sight, through anyone but the player)
                who = self._player_in_the_way(npc, there, heading if turn else pygame.Vector2(), previous)
            else:
                who = self._in_the_way_of(outing, leader, there, heading if turn else pygame.Vector2(), previous, bodies)
            if who is not None and step.blocked_s < npc_walker.CROWD_GIVE_UP_S:
                # Someone in the way (a mate too: they do not go round each
                # other, nor walk into each other): it waits where it is,
                # keeping its place on the trail; at last through (not the
                # player).
                outing.trail_at = trail_at
                outing.in_file_s = IN_FILE_S
                if who is not step.blocked_by:
                    step.blocked_s = 0.0
                step.blocked_by = who
                step.blocked_s += dt
                step.passing_through = False
                there = before
            elif who is None or who is PLAYER:
                step.blocked_by, step.blocked_s = None, 0.0
                step.passing_through = False
                if who is PLAYER:
                    outing.trail_at, there = trail_at, before
            else:
                step.passing_through = True
        if location is not None and location != campus_id() and npc.location == campus_id() and there != before:
            # (M5-4a.1, a bug since M5-3f: onto the trail where it goes in,
            # it went on behind the leader in the building, stuck at the door.)
            npc.position.update(there)
            self._in_after(outing, point)
            return
        npc.position.update(there)
        if location is not None and npc.location != location and there != before:
            npc.location = location
        if turn and there != before:
            npc.face((heading.x, heading.y))
        step.velocity = (npc.position - before) / dt
        step.still_s = step.still_s + dt if step.velocity.length() < 1.0 else 0.0

    def _in_the_way_of(
        self,
        outing: Outing,
        leader: Outing,
        there: pygame.Vector2,
        heading: pygame.Vector2,
        previous: pygame.Rect,
        bodies: Bodies | None,
    ) -> object | None:
        """Whom ``outing`` would walk into, stepping to ``there`` (facing
        ``heading``): the player, anyone else, or one of its own group."""
        npc = outing.npc
        size = npc.body_size_facing((heading.x, heading.y)) if heading.length_squared() else npc.rect.size
        rect = pygame.Rect((0, 0), size)
        rect.center = (round(there.x), round(there.y))
        if bodies is not None:
            who = bodies.blocker(npc, rect, previous)
            if who is not None:
                return who
        for other in (leader, *leader.mates):
            body = other.npc
            if body is npc or body.location != npc.location:
                continue
            # (Only those ahead of it in the group: the leader, the lower
            # ranks; never two waiting for each other.)
            if other is not leader and (other.stage is not Stage.WITH or other.rank >= outing.rank):
                continue
            if rect.colliderect(body.rect) and not previous.colliderect(body.rect):
                return body
        return None

    def _player_in_the_way(
        self, npc: NPC, there: pygame.Vector2, heading: pygame.Vector2, previous: pygame.Rect
    ) -> object | None:
        player = self._player
        if player is None or npc.location != campus_id():
            return None
        size = npc.body_size_facing((heading.x, heading.y)) if heading.length_squared() else npc.rect.size
        rect = pygame.Rect((0, 0), size)
        rect.center = (round(there.x), round(there.y))
        return PLAYER if rect.colliderect(player) and not previous.colliderect(player) else None

    def _walled(self, npc: NPC, location: str | None, point: pygame.Vector2, heading: pygame.Vector2) -> bool:
        """Whether ``npc`` at ``point`` (walking along ``heading``) would be
        in a wall there."""
        rect = pygame.Rect((0, 0), npc.body_size_facing((heading.x, heading.y)) if heading.length_squared() else npc.rect.size)
        rect.center = (round(point.x), round(point.y))
        if location == campus_id():
            return self._blocked(rect)
        floor = _floor_of(location)
        return self._ways[floor].ground.blocks(rect)

    def _in_after(self, outing: Outing, point: pygame.Vector2) -> None:
        """M5-3f: at its door behind its leader, in: up to its floor by its
        own way, keeping with the leader (``_pace``)."""
        npc = outing.npc
        npc.location = hallway_id(GROUND)
        ground = self._ways[GROUND].ground
        if ground.blocks(npc.rect):
            npc.position.update(point)  # (beside the trail: onto it)
        walker = outing.walker = self._floor_walker(outing, GROUND)
        walker.homeward = True
        self._up_to_its_floor(outing)

    def _part_from(self, outing: Outing, leader: Outing) -> None:
        """At its place where the group parted: on by itself, as the leader
        went (to its restroom, or to its floor's)."""
        self._alone(outing)
        npc = outing.npc
        if npc.location == campus_id():
            npc.location = hallway_id(GROUND)  # (at its door: the group parted there, on the ground floor)
        floor = _floor_of(npc.location)
        walker = outing.walker = self._floor_walker(outing, floor)
        if leader.parted_for == "restroom":
            self._to_its_restroom(outing)
            return
        walker.homeward = True
        self._up_to_its_floor(outing)


def _in_group(rank: int, size: int) -> tuple[float, float]:
    """M5-3f: where the ``rank``th of a group of ``size`` walks in the
    building, from the leader: (its line towards the hallway's middle,
    behind), px. Four: two rows of two."""
    if size == 4:
        return ((0.0, 0.0), (SIDE_PX, 0.0), (0.0, ROW_PX), (SIDE_PX, ROW_PX))[rank]
    return (rank * SIDE_PX, 0.0)


def _slot(rank: int, size: int) -> tuple[float, float]:
    """Where the ``rank``th of a group of ``size`` walks, from the leader:
    (to its right, behind), px."""
    if size == 4:
        return ((SIDE_PX, 0.0), (0.0, ROW_PX), (SIDE_PX, ROW_PX))[rank - 1]
    return (SIDE_PX, 0.0) if rank == 1 else (-SIDE_PX, 0.0)


def _on_trail(
    trail: list[tuple[str | None, float, float]], trail_s: list[float], at: float
) -> tuple[pygame.Vector2, str | None, pygame.Vector2]:
    """The point ``at`` along a trail, its location there, and the trail's
    heading there."""
    index = max(0, min(len(trail) - 1, bisect_right(trail_s, at) - 1))
    location, x, y = trail[index]
    if index + 1 >= len(trail):
        if index == 0:
            return pygame.Vector2(x, y), location, pygame.Vector2()
        _, px, py = trail[index - 1]
        heading = pygame.Vector2(x - px, y - py)
        return pygame.Vector2(x, y), location, heading.normalize() if heading.length_squared() else heading
    _, nx, ny = trail[index + 1]
    along = pygame.Vector2(nx - x, ny - y)
    length = trail_s[index + 1] - trail_s[index]
    part = 0.0 if length <= 0 else (at - trail_s[index]) / length
    heading = along.normalize() if along.length_squared() else along
    return pygame.Vector2(x, y) + along * min(1.0, max(0.0, part)), location, heading


def _shop_door(place: cp.Outing) -> Point:
    x0, y0, x1, _ = place.area
    return ((x0 + x1) / 2, y0)


def _cell(point) -> tuple[int, int]:
    return int(point[0]) // 100, int(point[1]) // 100


def _floor_of(location: str | None) -> int:
    from floor_journey import floor_of_hallway

    return floor_of_hallway(location)


__all__ = ["FIRST", "LATER", "NEVER", "Outing", "Outings", "Stage"]
