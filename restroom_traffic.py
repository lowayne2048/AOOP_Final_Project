"""NPCs walking from their classrooms to a restroom stall and back (05B, 05C;
07B-1: from npc_traffic.py).

Each NPC makes one trip (``NPCTrip``): out of a classroom, along the hallway
to the restroom of its gender, to a free stall (or into the shortest queue
for one), through the door, a stay inside, out again and back to the
classroom. The player can stand in the same queues, but never cuts in; NPCs
sometimes do.

NPCs are not all-knowing (05D): they go by what they can see. A closed door
with nobody lined up could hide anyone, so they try it the way the player
does, by pushing it; only then do they know. What an NPC does inside, how long it stays
and whether it locks the door come from the NPC and its behavior; this module
decides *when* someone sets off, *which* stall they take and moves them along,
one step per trip phase (``RestroomTraffic._steps``).

Every floor's hallway and restrooms always run, whether or not they are on
screen.
"""

from __future__ import annotations

from collections.abc import Callable, Iterator
from dataclasses import dataclass
from itertools import count
from random import Random

import pygame

from collision import Bodies
from map_data import (
    CLASSROOM_CENTERS,
    HALLWAY_NPC_DOOR_Y,
    HALLWAY_NPC_EASTBOUND_Y,
    HALLWAY_NPC_RESTROOM_LOWER_Y,
    HALLWAY_NPC_RESTROOM_UPPER_Y,
    HALLWAY_NPC_WESTBOUND_Y,
    RESTROOM_MAPS,
    Point,
    classroom_door_x,
    classroom_doors_x,
    floor_of,
    hallway_id,
    hallway_restroom_door_x,
)
from npc import NPC
from npc_trip import NPCTrip, TripPhase
from npc_walker import EXCUSE_AFTER_S, LOOK_AHEAD, STILL_SPEED, NPCWalker
from restroom_layout import NpcLayout, QueueLine, RestroomLayout, dot
from stall import Availability, DoorState, LockState, ResultCode, Stall
from stall_manager import StallManager
from stall_queue import PLAYER, StallQueue
from traffic_settings import DEFAULT_TRAFFIC_SETTINGS, TrafficSettings

StallFilter = Callable[[Stall], bool]
TripStep = Callable[[NPCTrip, float, StallFilter], None]

# The hallway of the player's floor (07A-1: every floor has its own).
HALLWAY = "hallway"

# 07B-3a: held up this long by someone standing in a line, an NPC gets past
# the line: round its tail if it is this short, otherwise the people in it
# step back to open a gap, for at most this long.
LINE_PASS_AFTER_S = 0.3
SHORT_LINE = 2
LINE_GAP_HOLD_S = 3.0
# 07C-1.2: held up this long on the way back to its classroom, an NPC looks
# again at which door to go in by. Held up this close to the door it goes
# in (the doors are wide).
DOOR_RETHINK_AFTER_S = 0.5
CLASSROOM_DOOR_REACH = NPC.SIZE + 2
# 07B-3a.1: held up this long in front of a stall door (no way past there),
# an NPC goes round that stall's line: across it at the first free place,
# at most this many places behind a full line. Before PASS_THROUGH_AFTER_S,
# so it goes round before it would push through anyone.
ROW_DETOUR_AFTER_S = 1.0
# Pixels stepped back off the one in the way before going round.
ROW_STEP_BACK = 2
ROW_CROSSING_TRIES = 3
# 07B-3a.2: someone seen a few steps ahead who has stood still this long
# (in a line, or in front of a stall door) is taken to stay there: an NPC
# starts on its way round them before it gets to them.
SETTLED_S = 1.0
# 07D-2: someone in the down lane who has stood still this long is stuck
# there (held up below), not coming down: the head of a line steps across.
STUCK_IN_LANE_S = 0.5


@dataclass
class _LineGap:
    """A gap a line opened for ``crosser`` to get to ``to_side`` of it."""

    crosser: NPC
    to_side: int
    elapsed_s: float = 0.0


def _hallway_lane(from_x: float, to_x: float) -> int:
    """The hallway lane for walking from ``from_x`` to ``to_x``."""
    return HALLWAY_NPC_WESTBOUND_Y if to_x < from_x else HALLWAY_NPC_EASTBOUND_Y


def _restroom_door_spot(lane_y: int, *, coming_out: bool) -> int:
    """Where at a restroom door someone arriving on ``lane_y`` goes in (and
    the others come out): the spot on that lane's side of the door."""
    going_in = (
        HALLWAY_NPC_RESTROOM_UPPER_Y
        if lane_y == HALLWAY_NPC_WESTBOUND_Y
        else HALLWAY_NPC_RESTROOM_LOWER_Y
    )
    if not coming_out:
        return going_in
    return (
        HALLWAY_NPC_RESTROOM_LOWER_Y
        if going_in == HALLWAY_NPC_RESTROOM_UPPER_Y
        else HALLWAY_NPC_RESTROOM_UPPER_Y
    )


def _exit_points(ways: RestroomLayout, here: Point) -> list[Point]:
    """Points of the exit an NPC at ``here`` may leave by, nearest first:
    anywhere a body fits through, except in front of the foot of the up
    lane (07B-3a.2)."""
    along = ways.exit_direction
    left, right = (dot(end, along) for end in ways.exit_span)
    left += NPC.SIZE / 2
    right -= NPC.SIZE / 2
    foot = dot(ways.up_lane.start, along)
    entry_left = foot - NPC.SIZE
    entry_right = foot + NPC.SIZE
    x = dot(here, along)
    points = [
        min(max(x, left), entry_left),
        min(max(x, entry_right), right),
        left,
        right,
    ]
    unique = list(dict.fromkeys(points))
    nearest_first = sorted(unique, key=lambda point: abs(point - x))
    return [ways.exit_point(point) for point in nearest_first]


def _without_repeats(points: list[Point]) -> list[Point]:
    route: list[Point] = []
    for point in points:
        if not route or route[-1] != point:
            route.append(point)
    return route


def _body_at(point: Point) -> pygame.Rect:
    rect = pygame.Rect(0, 0, NPC.SIZE, NPC.SIZE)
    rect.center = (round(point[0]), round(point[1]))
    return rect


def _rect_between(corner: Point, other: Point) -> pygame.Rect:
    """The rect with these two opposite corners."""
    left, right = sorted((corner[0], other[0]))
    top, bottom = sorted((corner[1], other[1]))
    return pygame.Rect(left, top, right - left, bottom - top)


class RestroomTraffic:
    """Runs the NPC trips to and from one restroom.

    Its NPCs come from the classrooms on the restroom's floor and walk that
    floor's hallway (07A-1: nobody changes floors yet).
    """

    # R1d-3c-2e: whether NPCs cutting in squeeze in half a place ahead of the
    # head (StallQueue) instead of everyone stepping back.
    SQUEEZE_CUT_INS = False

    def __init__(
        self,
        stall_manager: StallManager,
        rng: Random,
        settings: TrafficSettings = DEFAULT_TRAFFIC_SETTINGS,
        *,
        layout: NpcLayout | None = None,
    ) -> None:
        gender = stall_manager.gender
        if gender is None or gender not in settings.npc_types:
            raise ValueError(
                f"Restroom {stall_manager.restroom_id!r} needs a gender with npc_types"
            )
        if layout is None:
            restroom_map = RESTROOM_MAPS.get(stall_manager.restroom_id)
            layout = None if restroom_map is None else restroom_map.npc_layout
        if layout is None:
            raise ValueError(
                f"Restroom {stall_manager.restroom_id!r} has no NPC layout"
            )
        self._stall_manager = stall_manager
        # R1d-2: where NPCs walk in this restroom (its lanes, entry, exit);
        # each stall's line is its queue's ``line``. R1d-3b: a subclass
        # may take another kind of layout (TailJoinTraffic).
        self._ways = layout
        self._npc_types = settings.npc_types[gender]
        self._rng = rng
        self._settings = settings
        self._ids = count(1)
        self._trips: list[NPCTrip] = []
        self._door_x = hallway_restroom_door_x(stall_manager.restroom_id)
        self._hallway = hallway_id(floor_of(stall_manager.restroom_id))
        self._queues = {
            stall: StallQueue(stall, squeeze_cut_ins=self.SQUEEZE_CUT_INS)
            for stall in stall_manager.stalls.values()
        }
        self._player_position: Point | None = None
        self._player_notices: list[str] = []
        # Seconds since the bell (the traffic starts with the attempt).
        self._elapsed_s = 0.0
        self._next_arrival_s = self._draw_arrival_interval()
        # 07T-2b: a scenario can stop new NPCs from setting off.
        self._arrivals_stopped = False
        # Who else is around (Task 06C-1); None while nobody collides.
        self._bodies: Bodies | None = None
        # Times an NPC had to pass through other NPCs (a jam), for checks.
        self.pass_throughs = 0
        # 07B-3a: gaps lines have opened for someone to cross them.
        self._gaps: dict[StallQueue, _LineGap] = {}
        # What a trip does each frame, by its phase.
        self._steps: dict[TripPhase, TripStep] = {
            TripPhase.TO_RESTROOM: self._step_to_restroom,
            TripPhase.QUEUED: self._step_queued,
            TripPhase.TO_STALL: self._step_to_stall,
            TripPhase.OPENING_DOOR: self._step_opening_door,
            TripPhase.ENTERING: self._step_entering,
            TripPhase.USING: self._step_using,
            TripPhase.OPENING_TO_LEAVE: self._step_opening_to_leave,
            TripPhase.STEPPING_OUT: self._step_stepping_out,
            TripPhase.TO_EXIT: self._step_to_exit,
            TripPhase.TO_CLASSROOM: self._step_to_classroom,
        }

    @property
    def stall_manager(self) -> StallManager:
        return self._stall_manager

    @property
    def restroom_id(self) -> str:
        return self._stall_manager.restroom_id

    @property
    def ways(self) -> NpcLayout:
        """The ways NPCs take through this restroom."""
        return self._ways

    @property
    def hallway(self) -> str:
        """The hallway this restroom's NPCs walk."""
        return self._hallway

    @property
    def trips(self) -> tuple[NPCTrip, ...]:
        return tuple(self._trips)

    @property
    def npcs(self) -> frozenset[NPC]:
        """Every NPC on its way to, in, or back from this restroom."""
        return frozenset(trip.npc for trip in self._trips)

    @property
    def elapsed_s(self) -> float:
        """Seconds since the bell."""
        return self._elapsed_s

    @property
    def next_arrival_s(self) -> float:
        return self._next_arrival_s

    def queue_for(self, stall: Stall) -> StallQueue:
        return self._queues[stall]

    @property
    def queues(self) -> tuple[StallQueue, ...]:
        return tuple(self._queues.values())

    def player_place(self) -> tuple[Stall, int] | None:
        """The stall the player is lined up for and their place (0 = next)."""
        for queue in self._queues.values():
            index = queue.position_of(PLAYER)
            if index is not None:
                return queue.stall, index
        return None

    def update_player(self, position: Point | None) -> None:
        """Put the player in or take them out of a queue, by where they stand.

        ``position`` is the player's centre, or None when they are not in
        this restroom. Standing in the strip in front of a usable stall joins
        its line, always at the back (so a player who got there first is
        next). Stepping out of the strip (including into the stall) leaves it.
        """
        self._player_position = position
        lane_queue = None
        if position is not None:
            lane_queue = next(
                (q for q in self._queues.values() if q.lane_contains(position)),
                None,
            )
        for queue in self._queues.values():
            if queue is not lane_queue:
                queue.remove(PLAYER)
        if lane_queue is None or PLAYER in lane_queue:
            return
        stall = lane_queue.stall
        if stall.availability is Availability.AVAILABLE and not lane_queue.is_full:
            lane_queue.join(PLAYER)

    def player_spots(self) -> list[Point]:
        """R1d-3c-2d: where to show the player they may line up (none here:
        standing in a line's strip joins it)."""
        return []

    def player_reserves(self, stall: Stall, position: Point) -> bool:
        """Whether the player, standing at ``position``, holds this stall.

        They do when inside it, when they are next in its line, or when at
        its door with nobody lined up ahead. Standing at the door does not
        get them past NPCs already waiting: the player never cuts in.
        """
        if stall.is_inside(position):
            return True
        if any(trip.stall is stall and trip.has_turn for trip in self._trips):
            # Someone ahead of the player is on their way in.
            return False
        queue = self._queues[stall]
        if queue.head is PLAYER:
            return True
        return len(queue) == 0 and stall.is_near_interaction_point(position)

    def take_player_notices(self) -> list[str]:
        """What NPCs did to the player since last asked (for messages)."""
        notices, self._player_notices = self._player_notices, []
        return notices

    def trip_of(self, npc: NPC) -> NPCTrip | None:
        return next((trip for trip in self._trips if trip.npc is npc), None)

    def npcs_at(self, location: str) -> list[NPC]:
        return [trip.npc for trip in self._trips if trip.npc.location == location]

    def visible_npcs(self, location: str) -> list[NPC]:
        """NPCs to draw at ``location``: anyone not shut away inside a stall."""
        return [
            trip.npc
            for trip in self._trips
            if trip.npc.location == location
            and not (
                trip.phase is TripPhase.USING
                and trip.stall is not None
                and trip.stall.door.is_fully_closed
            )
        ]

    def restroom_rects(self) -> list[pygame.Rect]:
        """Bodies of the NPCs inside this restroom, for door collisions."""
        return [npc.rect for npc in self.npcs_at(self.restroom_id)]

    def doors_held_open(self) -> set[Stall]:
        """Stalls whose door an NPC is walking out through."""
        return {trip.stall for trip in self._trips if trip.holds_door_open}

    def populate_initial(self, is_reserved: StallFilter = lambda stall: False) -> None:
        """Fill part of the free stalls with NPCs already part-way through."""
        free = self._free_stalls(is_reserved)
        low, high = self._settings.initial_occupancy
        target = round(len(free) * self._rng.uniform(low, high))
        for stall in self._rng.sample(free, target):
            trip = self._occupy(stall)
            share_low, share_high = self._settings.initial_remaining_share
            trip.npc.begin_stall_use(
                trip.npc.remaining_use_s * self._rng.uniform(share_low, share_high)
            )
            self._try_lock(trip)

    def _occupy(self, stall: Stall) -> NPCTrip:
        """A new NPC already inside ``stall``, using it."""
        trip = self._new_trip()
        trip.npc.place(self.restroom_id, stall.npc_use_point)
        trip.stall = stall
        result = self._stall_manager.enter_stall(trip.npc, stall)
        if not result.success:
            raise RuntimeError(
                f"NPC could not enter free stall {stall.stall_id}: {result.message}"
            )
        self._begin_use(trip)
        return trip

    # --- Set-ups for scenarios (07T-2b) ---------------------------------------
    # Only scenarios call these: the game itself never does, so its random
    # numbers are drawn as before.

    @property
    def arrivals_stopped(self) -> bool:
        return self._arrivals_stopped

    def stop_arrivals(self) -> None:
        """No more NPCs set off for this restroom."""
        self._arrivals_stopped = True

    def place_in_stall(self, stall: Stall, stay_s: float) -> NPCTrip:
        """A new NPC inside ``stall``, coming out after ``stay_s`` seconds."""
        trip = self._occupy(stall)
        trip.npc.begin_stall_use(stay_s)
        self._try_lock(trip)
        return trip

    def place_in_line(self, stall: Stall, count: int) -> list[NPCTrip]:
        """``count`` new NPCs standing in line for ``stall``, behind whoever
        is in it already."""
        queue = self._queues[stall]
        trips = []
        for _ in range(count):
            trip = self._new_trip()
            index = queue.join(trip.npc)
            trip.queue = queue
            trip.npc.place(self.restroom_id, queue.spot(index))
            trip.enter(TripPhase.QUEUED)
            trips.append(trip)
        return trips

    def send_out_from(self, point: Point, class_number: int | None = None) -> NPCTrip:
        """A new NPC at ``point`` in the restroom, on its way out and back
        to its classroom (``class_number``, or one drawn as usual)."""
        trip = self._new_trip()
        if class_number is not None:
            trip.class_number = class_number
        trip.npc.place(self.restroom_id, point)
        self._head_for_exit(trip)
        return trip

    def send_in(self) -> NPCTrip | None:
        """A new NPC at this restroom's door in the hallway, about to walk
        in; None while someone stands there (try again later)."""
        lane_y = _hallway_lane(CLASSROOM_CENTERS[0][1], self._door_x)
        point = (self._door_x, _restroom_door_spot(lane_y, coming_out=False))
        if self._bodies is not None and not self._bodies.is_free(
            self._hallway, _body_at(point)
        ):
            return None
        trip = self._new_trip()
        trip.npc.place(self._hallway, point)
        return trip

    def update(
        self,
        dt: float,
        is_reserved: StallFilter = lambda stall: False,
        bodies: Bodies | None = None,
    ) -> None:
        """Move every trip along and send a new NPC off when it is time.

        ``is_reserved`` marks stalls no NPC may take right now (for example
        the one the player is standing at). ``bodies`` tells who is in the
        way; without it NPCs walk through everyone.
        """
        if dt <= 0:
            return

        self._bodies = bodies
        for trip in list(self._trips):
            walker = trip.walker
            before = walker.pass_throughs
            position = pygame.Vector2(trip.npc.position)
            location = trip.npc.location
            self._advance(trip, dt, is_reserved)
            walker.record_motion(
                (trip.npc.position - position) / dt
                if trip.npc.location == location
                else pygame.Vector2(),
                dt,
            )
            self.pass_throughs += walker.pass_throughs - before
            self._ask_player_to_step_aside(trip)
            self._get_past_a_line(trip)
            self._get_past_a_blocked_row(trip)
            self._replan_after_way_round(trip)
        self._close_gaps(dt)

        self._elapsed_s += dt
        if self._arrivals_stopped:
            return
        self._next_arrival_s -= dt
        if self._next_arrival_s <= 0:
            self._set_off()
            self._next_arrival_s = self._draw_arrival_interval()

    def _ask_player_to_step_aside(self, trip: NPCTrip) -> None:
        """An NPC kept waiting by the player in this restroom says so, once."""
        walker = trip.walker
        if (
            walker.blocked_by is PLAYER
            and walker.blocked_s >= EXCUSE_AFTER_S
            and not walker.excused
            and trip.npc.location == self.restroom_id
        ):
            walker.excused = True
            self._player_notices.append(trip.npc.EXCUSE_LINE)

    # --- Getting past a line (07B-3a) ----------------------------------------

    def _get_past_a_line(self, trip: NPCTrip) -> None:
        """Held up by someone standing in a line: get past it.

        Only brushing the line: step off it first. Crossing a short line:
        round its tail. Crossing a long one: the people in it step back one
        place to open a gap (round the tail after all when they cannot: the
        player is among them, or the wall is behind them).
        """
        walker = trip.walker
        bodies = self._bodies
        if (
            bodies is None
            or walker.detour
            or not walker.waypoints
            or trip.npc.location != self.restroom_id
            or trip.phase in (TripPhase.ENTERING, TripPhase.STEPPING_OUT)
        ):
            return
        in_the_way = self._in_the_way(trip)
        if in_the_way is None:
            return
        blocker, waited_s = in_the_way
        if blocker is PLAYER or waited_s < LINE_PASS_AFTER_S:
            return
        line = self._line_standing_in(blocker)
        if line is None:
            return
        npc = trip.npc
        across = line.line.across
        level = across(line.stall.interaction_point)
        here = pygame.Vector2(npc.position)
        my_side = 1 if across(here) >= level else -1
        to_side = 1 if across(walker.waypoints[0]) >= level else -1
        if to_side == my_side:
            step_off = self._beside(line, line.line.along(here), my_side)
            if bodies.path_clear(npc, [here, pygame.Vector2(step_off)]):
                walker.detour = [step_off]
            return
        if len(line) <= SHORT_LINE:
            if not self._round_the_tail(trip, line, my_side, to_side):
                self._through_a_gap(trip, line, blocker, my_side, to_side)
        elif not self._through_a_gap(trip, line, blocker, my_side, to_side):
            self._round_the_tail(trip, line, my_side, to_side)

    def _get_past_a_blocked_row(self, trip: NPCTrip) -> None:
        """Held up for a while by someone standing in front of a stall door
        (07B-3a.1): no way past there, so go round behind that stall's line
        instead, the same way as round the tail of a line.

        Only for getting past that row (going up or down the aisles), and
        only along a way clear of walls, fixtures and people; otherwise wait.
        """
        walker = trip.walker
        bodies = self._bodies
        if (
            bodies is None
            or walker.detour
            or not walker.waypoints
            or trip.npc.location != self.restroom_id
            or trip.phase not in (TripPhase.QUEUED, TripPhase.TO_STALL, TripPhase.TO_EXIT)
        ):
            return
        in_the_way = self._in_the_way(trip)
        if in_the_way is None:
            return
        blocker, waited_s = in_the_way
        if (
            waited_s < ROW_DETOUR_AFTER_S
            or bodies.velocity_of(blocker).length_squared() >= 1
            or self._line_standing_in(blocker) is not None
        ):
            return
        line = self._row_blocked_by(blocker)
        if line is None:
            return
        npc = trip.npc
        row = line.line
        level = row.across(line.stall.interaction_point)
        here = pygame.Vector2(npc.position)
        mine = row.across(here)
        goal = row.across(walker.waypoints[-1])
        if abs(goal - level) < NPC.SIZE:
            # Going to that row itself (its door, say): nothing to get past.
            return
        to_side = 1 if goal > level else -1
        if (mine - level) * to_side >= NPC.SIZE / 2:
            # Already past the row.
            return
        my_side = -to_side
        # Off to the side from where it stands when that is clear of the row
        # already (a step back first, off whoever it is up against),
        # otherwise from just this side of the row.
        beside = level + my_side * row.approach_offset
        if (mine - level) * my_side >= row.approach_offset:
            beside = mine + my_side * ROW_STEP_BACK
        # Across at the first place along the line from its head that nobody
        # stands in (a place someone in it is not at, or behind its last
        # one), as far as a few places behind the line; 07B-3a.2: not where
        # someone is already on their way across the other way.
        far = level + to_side * row.approach_offset
        start = row.along(here)
        places = line.capacity + ROW_CROSSING_TRIES
        for place in range(places):
            along = row.along(row.place(place))
            if self._crossed_the_other_way(trip, row, along, level, to_side):
                continue
            route = _without_repeats(
                [row.point(start, beside), row.point(along, beside), row.point(along, far)]
            )
            if bodies.path_clear(npc, [here, *map(pygame.Vector2, route)]):
                walker.detour = route
                trip.way_round_end = route[-1]
                return

    def _in_the_way(self, trip: NPCTrip) -> tuple[object, float] | None:
        """Who holds this NPC up, and for how long they have: whoever it
        is blocked by, or (07B-3a.2) someone a few steps ahead on its way
        who has stood still for ``SETTLED_S`` (for as long as they have
        stood), before it gets to them. None when nobody is in its way."""
        walker = trip.walker
        if walker.blocked_by is not None:
            return walker.blocked_by, walker.blocked_s
        bodies = self._bodies
        if bodies is None or walker.detour or not walker.waypoints:
            return None
        here = pygame.Vector2(trip.npc.position)
        to_point = pygame.Vector2(walker.waypoints[0]) - here
        distance = to_point.length()
        if distance < 1:
            return None
        found = bodies.ahead(
            trip.npc, to_point / distance, min(LOOK_AHEAD, distance + NPC.SIZE)
        )
        if found is None:
            return None
        who, _, _ = found
        if bodies.velocity_of(who).length() >= STILL_SPEED:
            return None
        still_s = bodies.still_s_of(who)
        if still_s < SETTLED_S:
            return None
        return who, still_s

    def _crossed_the_other_way(
        self, trip: NPCTrip, row: QueueLine, along: float, level: float, to_side: int
    ) -> bool:
        """Someone else is on a way round across ``row`` (its line at
        ``level``) at ``along`` it, going the other way (07B-3a.2): one body
        wide, so two of them would meet head on in it."""
        reach = 2 * row.approach_offset
        for other in self._trips:
            detour = other.walker.detour
            if (
                other is trip
                or other.npc.location != self.restroom_id
                or not detour
                or (row.across(detour[-1]) - row.across(other.npc.position)) * to_side
                >= 0
            ):
                continue
            if any(
                abs(row.along(point) - along) < NPC.SIZE
                and abs(row.across(point) - level) <= reach
                for point in detour
            ):
                return True
        return False

    def _row_blocked_by(self, blocker: object) -> StallQueue | None:
        """The stall line whose door front ``blocker`` stands in: level with
        the line, between its head and the stall door."""
        if blocker is PLAYER:
            if self._bodies is None:
                return None
            rect = self._bodies.player_rect_at(self.restroom_id)
            if rect is None:
                return None
            x, y = rect.center
        else:
            assert isinstance(blocker, NPC)
            x, y = blocker.position
        for line in self._queues.values():
            row = line.line
            head = line.spot(0)
            if (
                abs(row.across((x, y)) - row.across(head)) < NPC.SIZE
                and row.along(row.front)
                < row.along((x, y))
                <= row.along(head) - NPC.SIZE / 2
            ):
                return line
        return None

    def _line_standing_in(self, npc: object) -> StallQueue | None:
        """The line ``npc`` stands in: at its place, or stepping into it
        (not still walking up to the line)."""
        other = self.trip_of(npc) if isinstance(npc, NPC) else None
        if (
            other is None
            or other.phase is not TripPhase.QUEUED
            or other.queue is None
            or other.walker.waypoints
        ):
            return None
        index = other.queue.position_of(npc)
        if index is None or npc.position.distance_to(other.queue.spot(index)) > NPC.SIZE:
            return None
        return other.queue

    @staticmethod
    def _beside(line: StallQueue, along: float, side: int) -> Point:
        """The point ``along`` the line (in ``QueueLine.along`` terms),
        beside it on ``side``: where someone walking round it goes."""
        row = line.line
        level = row.across(line.stall.interaction_point)
        return row.point(along, level + side * row.approach_offset)

    def _crossing(
        self, line: StallQueue, along: float, my_side: int, to_side: int
    ) -> list[Point]:
        """From beside the line on this side, across it at ``along``."""
        return [
            self._beside(line, along, my_side),
            self._beside(line, along, to_side),
        ]

    @staticmethod
    def _behind_the_tail(line: StallQueue) -> float:
        """One place behind the last one in ``line`` (``along`` it)."""
        row = line.line
        return row.along(line.spot(len(line) - 1)) + row.spacing

    def _round_the_tail(
        self, trip: NPCTrip, line: StallQueue, my_side: int, to_side: int
    ) -> bool:
        """Off the line, along it past the last one in it, and across."""
        assert self._bodies is not None
        npc = trip.npc
        here = pygame.Vector2(npc.position)
        off = self._beside(line, line.line.along(here), my_side)
        route = [off, *self._crossing(line, self._behind_the_tail(line), my_side, to_side)]
        if not self._bodies.path_clear(npc, [here, *map(pygame.Vector2, route)]):
            return False
        trip.walker.detour = route
        trip.way_round_end = route[-1]
        return True

    def _through_a_gap(
        self,
        trip: NPCTrip,
        line: StallQueue,
        blocker: object,
        my_side: int,
        to_side: int,
    ) -> bool:
        """Ask the line to open a gap where ``blocker`` stands, and cross
        there (or through a gap already open)."""
        assert self._bodies is not None
        row = line.line
        if line.gap_before is None:
            level = row.across(line.stall.interaction_point)
            behind = row.point(self._behind_the_tail(line), level)
            if not line.can_open_gap(blocker) or self._bodies.blocked_by_map(
                self.restroom_id, _body_at(behind)
            ):
                return False
            line.open_gap(blocker)
            self._gaps[line] = _LineGap(trip.npc, to_side)
        gap = line.gap_point()
        assert gap is not None
        trip.walker.detour = self._crossing(line, row.along(gap), my_side, to_side)
        trip.way_round_end = trip.walker.detour[-1]
        return True

    def _close_gaps(self, dt: float) -> None:
        """Close a gap once its crosser is through (or after a while)."""
        for line, gap in list(self._gaps.items()):
            gap.elapsed_s += dt
            row = line.line
            crosser = gap.crosser
            offset = row.across(crosser.position) - row.across(
                line.stall.interaction_point
            )
            through = (
                crosser.location != self.restroom_id
                or (offset * gap.to_side > 0 and abs(offset) >= NPC.SIZE)
            )
            if (
                line.gap_before is None
                or through
                or gap.elapsed_s >= LINE_GAP_HOLD_S
                or self.trip_of(crosser) is None
            ):
                line.close_gap()
                del self._gaps[line]

    def _place_if_free(self, trip: NPCTrip, location: str, point: Point) -> bool:
        """Step through a door to ``point``, unless someone stands there."""
        if self._bodies is not None and not self._bodies.is_free(
            location, _body_at(point)
        ):
            return False
        trip.npc.place(location, point)
        return True

    # --- Trip steps ---------------------------------------------------------

    def _advance(self, trip: NPCTrip, dt: float, is_reserved: StallFilter) -> None:
        self._steps[trip.phase](trip, dt, is_reserved)

    def _step_to_restroom(
        self, trip: NPCTrip, dt: float, is_reserved: StallFilter
    ) -> None:
        if trip.npc.location is None:
            self._step_out_of_classroom(trip)
        elif trip.npc.location == self.restroom_id:
            # R1d-3b: in through the way in (``_arrive``); the stalls are
            # seen at its end. (In the real restrooms nobody is in here yet.)
            if trip.walk(dt, self._bodies):
                self._head_for_a_stall(trip, is_reserved)
        elif trip.walk(dt, self._bodies) and self._place_if_free(
            trip, self.restroom_id, self._ways.entry
        ):
            self._arrive(trip, is_reserved)

    def _arrive(self, trip: NPCTrip, is_reserved: StallFilter) -> None:
        """Just in at the entry: the real restrooms show their stalls from
        there, so pick one straight away."""
        self._head_for_a_stall(trip, is_reserved)

    def _step_queued(self, trip: NPCTrip, dt: float, is_reserved: StallFilter) -> None:
        self._wait_in_line(trip, dt, is_reserved)

    def _step_to_stall(self, trip: NPCTrip, dt: float, is_reserved: StallFilter) -> None:
        if self._must_wait_to_cross(trip):
            return
        assert trip.stall is not None
        if not self._still_worth_trying(trip, is_reserved):
            self._head_for_a_stall(trip, is_reserved)
            return
        if trip.walk(dt, self._bodies):
            self._reach_door(trip, is_reserved)

    def _step_opening_door(
        self, trip: NPCTrip, dt: float, is_reserved: StallFilter
    ) -> None:
        if self._door_ready(trip):
            assert trip.stall is not None
            trip.waypoints = [trip.stall.npc_use_point]
            trip.enter(TripPhase.ENTERING)

    def _step_entering(self, trip: NPCTrip, dt: float, is_reserved: StallFilter) -> None:
        # Through the doorway: no room to go round anyone.
        if trip.walk(dt, self._bodies, may_detour=False):
            self._begin_use(trip)

    def _step_using(self, trip: NPCTrip, dt: float, is_reserved: StallFilter) -> None:
        npc = trip.npc
        npc.update_behavior(dt)
        self._try_lock(trip)
        if npc.is_done_using:
            self._start_leaving(trip)

    def _step_opening_to_leave(
        self, trip: NPCTrip, dt: float, is_reserved: StallFilter
    ) -> None:
        if self._door_ready(trip):
            assert trip.stall is not None
            trip.waypoints = [trip.stall.interaction_point]
            trip.enter(TripPhase.STEPPING_OUT)

    def _step_stepping_out(
        self, trip: NPCTrip, dt: float, is_reserved: StallFilter
    ) -> None:
        if trip.walk(dt, self._bodies, may_detour=False):
            self._vacate(trip)
            self._head_for_exit(trip)

    def _step_to_exit(self, trip: NPCTrip, dt: float, is_reserved: StallFilter) -> None:
        self._rethink_exit(trip)
        # Back in by the door met first on the way (07C-1.2: unless someone
        # stands in its way in and nobody in the other's).
        near_x = classroom_door_x(trip.class_number, self._door_x)
        out_y = _restroom_door_spot(_hallway_lane(near_x, self._door_x), coming_out=True)
        if trip.walk(dt, self._bodies) and self._place_if_free(
            trip, self._hallway, (self._door_x, out_y)
        ):
            trip.waypoints = self._route_to_classroom(
                trip, self._classroom_door_back(trip, near_x)
            )
            trip.enter(TripPhase.TO_CLASSROOM)

    def _step_to_classroom(
        self, trip: NPCTrip, dt: float, is_reserved: StallFilter
    ) -> None:
        if trip.walk(dt, self._bodies) or self._at_classroom_door(trip):
            trip.npc.location = None
            self._trips.remove(trip)
            return
        if trip.walker.blocked_s >= DOOR_RETHINK_AFTER_S and trip.waypoints:
            heading_x = trip.waypoints[-1][0]
            class_x = self._classroom_door_back(trip, heading_x)
            if class_x != heading_x:
                trip.walker.detour.clear()
                trip.waypoints = self._route_to_classroom(trip, class_x)

    @staticmethod
    def _at_classroom_door(trip: NPCTrip) -> bool:
        """Held up right at its classroom door: close enough to go in (the
        doors are wide), instead of standing in front of whoever is there."""
        return (
            trip.walker.blocked_s > 0
            and len(trip.waypoints) == 1
            and trip.npc.position.distance_to(trip.waypoints[0])
            <= CLASSROOM_DOOR_REACH
        )

    def _route_to_classroom(self, trip: NPCTrip, class_x: int) -> list[Point]:
        """From where the NPC stands to the door at ``class_x``: onto the
        lane for that way first, along it, then up to the door."""
        x, _ = trip.npc.position
        lane_y = _hallway_lane(x, class_x)
        return _without_repeats([
            (x, lane_y),
            (class_x, lane_y),
            (class_x, HALLWAY_NPC_DOOR_Y),
        ])

    def _classroom_door_back(self, trip: NPCTrip, heading_x: int) -> int:
        """The classroom door to go back in by (07C-1.2): the one at
        ``heading_x``, or the other one when someone stands in the way in
        to this one and nobody in the other's. With both taken it keeps to
        the one it was heading for and waits."""
        other_x = next(
            x for x in classroom_doors_x(trip.class_number) if x != heading_x
        )
        if self._classroom_door_taken(
            trip, heading_x, from_x=self._door_x
        ) and not self._classroom_door_taken(
            trip, other_x, from_x=trip.npc.position.x
        ):
            return other_x
        return heading_x

    def _classroom_door_taken(
        self, trip: NPCTrip, class_x: int, *, from_x: float
    ) -> bool:
        """Whether the player or a standing NPC is in the way in to the door
        at ``class_x`` for someone coming from ``from_x``: in the doorway or
        on the lane right below it, where they would turn in."""
        if self._bodies is None:
            return False
        lane_y = _hallway_lane(from_x, class_x)
        return any(
            self._bodies.someone_still_in(
                self._hallway, _body_at(point), exclude=trip.npc
            )
            for point in ((class_x, lane_y), (class_x, HALLWAY_NPC_DOOR_Y))
        )

    def _set_off(self) -> NPCTrip:
        """A new NPC leaves a classroom for this restroom.

        It steps into the hallway as soon as nobody stands in the doorway;
        until then it is still in the classroom (no location).
        """
        trip = self._new_trip()
        trip.waypoints = self._route_from_classroom(
            classroom_door_x(trip.class_number, self._door_x)
        )
        self._step_out_of_classroom(trip)
        return trip

    def _route_from_classroom(self, class_x: int) -> list[Point]:
        lane_y = _hallway_lane(class_x, self._door_x)
        return _without_repeats([
            (class_x, lane_y),
            (self._door_x, lane_y),
            (self._door_x, _restroom_door_spot(lane_y, coming_out=False)),
        ])

    def _step_out_of_classroom(self, trip: NPCTrip) -> bool:
        """Out by the door nearer the restroom, or by the other one when
        someone stands in that doorway (07C-1); with both taken, stay in
        the classroom for now."""
        doors = sorted(
            classroom_doors_x(trip.class_number),
            key=lambda x: abs(x - self._door_x),
        )
        for class_x in doors:
            if self._place_if_free(trip, self._hallway, (class_x, HALLWAY_NPC_DOOR_Y)):
                trip.waypoints = self._route_from_classroom(class_x)
                return True
        return False

    def _head_for_a_stall(self, trip: NPCTrip, is_reserved: StallFilter) -> None:
        """Pick a stall by what can be seen from the aisle.

        A stall seen to be empty (door open, nobody in it) comes first, then
        one that might be free (door shut, nobody waiting: worth a try).
        With neither, line up for one known to be taken; with every line
        full, go back.
        """
        trip.stall = None
        trip.has_turn = False
        looks = {
            stall: self._looks(trip, stall, is_reserved)
            for stall in self._stall_manager.stalls.values()
        }
        empty = [stall for stall, look in looks.items() if look == "empty"]
        unknown = [stall for stall, look in looks.items() if look == "unknown"]
        if empty or unknown:
            stall = self._rng.choice(empty or unknown)
            trip.stall = stall
            trip.waypoints = self._route_to_door(trip, stall)
            trip.enter(TripPhase.TO_STALL)
            return

        queue = self._shortest_queue(
            trip, [stall for stall, look in looks.items() if look == "taken"]
        )
        if queue is None:
            # Every line is full: give up and go back.
            self._head_for_exit(trip)
            return
        index = queue.join(trip.npc, cut_in=trip.npc.decides_to_cut_in(self._rng))
        trip.queue = queue
        trip.waypoints = self._route_to_line(trip, queue, index)
        trip.enter(TripPhase.QUEUED)

    def _route_to_line(self, trip: NPCTrip, queue: StallQueue, index: int) -> list[Point]:
        """The way to place ``index`` of ``queue``, just joined: up the lane
        to just beside the line (below it, or above it when someone stands
        where that way leaves the lane), then along it; the place itself is
        walked to from there, wherever it is by then."""
        spot = queue.spot(index)
        row = queue.line
        beside = row.point(row.along(spot), self._approach_row(trip, queue, spot))
        return [*self._lane_route(trip, beside), beside]

    def _approach_row(self, trip: NPCTrip, queue: StallQueue, spot: Point) -> float:
        """The side to walk along a line to join it at ``spot`` (07B-3a),
        ``across`` it: its ``side``, as usual (below it in the real
        restrooms), unless someone stands where that way leaves the up
        lane."""
        row = queue.line
        level = row.across(spot)
        usual = level + row.approach_offset
        other = level - row.approach_offset
        for beside in (usual, other):
            leaves = self._ways.up_lane.level_with(row.point(row.along(spot), beside))
            if not self._someone_standing_at(trip, leaves):
                return beside
        return usual

    def _someone_standing_at(self, trip: NPCTrip, point: Point) -> bool:
        """Whether the player or a standing NPC is in the way at ``point``."""
        if self._bodies is None:
            return False
        rect = _body_at(point)
        player = self._bodies.player_rect_at(self.restroom_id)
        if player is not None and rect.colliderect(player):
            return True
        return any(
            other is not trip
            and other.npc.location == self.restroom_id
            and other.walker.velocity.length_squared() < 1
            and rect.colliderect(other.npc.rect)
            for other in self._trips
        )

    def _looks(self, trip: NPCTrip, stall: Stall, is_reserved: StallFilter) -> str:
        """How a stall looks to this NPC from the aisle.

        "unusable" (out of order, being cleaned), "taken" (someone is lined
        up, on the way in, seen inside, or the NPC found it so), "empty"
        (door open, nobody in it) or "unknown" (door shut: could be anyone).
        07D-2: someone inside behind the shut door is not seen.
        """
        if stall.availability is not Availability.AVAILABLE:
            return "unusable"
        claimed = any(
            other is not trip
            and other.stall is stall
            and not self._hidden_inside(other, stall)
            for other in self._trips
        )
        if (
            stall in trip.known_taken
            or claimed
            or len(self._queues[stall]) > 0
            or self._player_seen_holding(stall, is_reserved)
        ):
            return "taken"
        if stall.door.is_fully_closed:
            return "unknown"
        return "taken" if stall.occupant is not None else "empty"

    @staticmethod
    def _hidden_inside(other: NPCTrip, stall: Stall) -> bool:
        """Whether ``other`` is inside ``stall`` behind its shut door, out of
        sight from the aisle (07D-2)."""
        return stall.door.is_fully_closed and stall.is_inside(
            tuple(other.npc.position)
        )

    def _player_seen_holding(self, stall: Stall, is_reserved: StallFilter) -> bool:
        """Whether the player visibly holds the stall (not hidden inside it)."""
        return is_reserved(stall) and not self._player_hidden_in(stall)

    def _player_hidden_in(self, stall: Stall) -> bool:
        return (
            self._player_position is not None
            and stall.is_inside(self._player_position)
            and stall.door.is_fully_closed
        )

    def _still_worth_trying(self, trip: NPCTrip, is_reserved: StallFilter) -> bool:
        """Whether a stall an NPC is walking to still looks worth it.

        An NPC whose turn it is knows the stall is free and only stops if
        someone is in it after all. Others change their mind on what they
        see: a line forming, the player standing at it, it going out of use,
        07D-2: someone coming out of it, or someone else going for it.
        """
        stall = trip.stall
        assert stall is not None
        if trip.has_turn:
            return self._still_free(stall, is_reserved)
        return self._looks(trip, stall, is_reserved) in ("empty", "unknown")

    def _shortest_queue(self, trip: NPCTrip, stalls: list[Stall]) -> StallQueue | None:
        open_queues = [
            self._queues[stall]
            for stall in stalls
            if stall.availability is Availability.AVAILABLE
            and not self._queues[stall].is_full
        ]
        if not open_queues:
            return None
        shortest = min(len(queue) for queue in open_queues)
        return self._one_of_the_shortest(
            trip, [q for q in open_queues if len(q) == shortest]
        )

    def _one_of_the_shortest(self, trip: NPCTrip, queues: list[StallQueue]) -> StallQueue:
        """Which of these lines, all as short, ``trip`` joins: any."""
        return self._rng.choice(queues)

    def _wait_in_line(self, trip: NPCTrip, dt: float, is_reserved: StallFilter) -> None:
        queue = trip.queue
        assert queue is not None
        stall = queue.stall
        index = queue.position_of(trip.npc)
        assert index is not None
        its_turn = (
            index == 0
            and stall not in set(self._claimed())
            and self._still_free(stall, is_reserved)
        )
        if its_turn and self._player_at_door_front(queue):
            # 07B-3a.1: the player (just out of the stall, say) still stands
            # between the line and the door: wait in line until they move,
            # asking them once.
            self._wait_for_player(trip, dt)
            its_turn = False
        else:
            trip.waiting_for_player_s = 0.0
        if its_turn:
            # Its turn (even if it is still on its way to the line): leave
            # the line and go to the door.
            queue.remove(trip.npc)
            trip.queue = None
            trip.stall = stall
            trip.has_turn = True
            trip.waypoints = self._route_to_door(trip, stall)
            trip.enter(TripPhase.TO_STALL)
            if not self._must_wait_to_cross(trip):
                trip.walk(dt, self._bodies)
            return
        if trip.waypoints:
            # Still on the way to the line.
            trip.walk(dt, self._bodies)
            return
        self._move_up(trip, queue, index, dt)

    def _move_up(self, trip: NPCTrip, queue: StallQueue, index: int, dt: float) -> None:
        """In line: move up as places come free, never round or through. Not
        in it yet (its place moved back while it came, someone cut in):
        along beside the line to its place first, then step in (07B-3a)."""
        row = queue.line
        spot = queue.spot(index)
        here = trip.npc.position
        if (
            abs(row.across(here) - row.across(spot)) > 1
            and abs(row.along(here) - row.along(spot)) > 1
        ):
            spot = row.point(row.along(spot), row.across(here))
        trip.walk_to(
            spot,
            dt,
            self._bodies,
            may_pass_through=False,
            may_detour=False,
        )

    def _player_at_door_front(self, queue: StallQueue) -> bool:
        """Whether the player stands on the way from the head of ``queue``
        to its stall door: anywhere from that place to the doorway."""
        if self._bodies is None:
            return False
        player = self._bodies.player_rect_at(self.restroom_id)
        if player is None:
            return False
        return self._door_front(queue).colliderect(player)

    @staticmethod
    def _door_front(queue: StallQueue) -> pygame.Rect:
        """The way from the head of ``queue`` to its stall door: from that
        place to the doorway, a body wide."""
        row = queue.line
        head = queue.spot(0)
        back = round(row.along(head)) + NPC.SIZE // 2
        doorway = row.along(row.front) - row.front_thickness
        level = round(row.across(head))
        return _rect_between(
            row.point(back, level - NPC.SIZE // 2),
            row.point(doorway, level + NPC.SIZE // 2),
        )

    def _wait_for_player(self, trip: NPCTrip, dt: float) -> None:
        before = trip.waiting_for_player_s
        trip.waiting_for_player_s += dt
        if before < EXCUSE_AFTER_S <= trip.waiting_for_player_s:
            self._player_notices.append(trip.npc.EXCUSE_LINE)

    def _reach_door(self, trip: NPCTrip, is_reserved: StallFilter) -> None:
        stall = trip.stall
        assert stall is not None
        if not trip.has_turn and not self._try_door(trip, stall, is_reserved):
            trip.known_taken.add(stall)
            self._found_taken(trip, stall, is_reserved)
            return
        # From here on the stall is this NPC's, even before it is inside.
        if not self._stall_manager.enter_stall(trip.npc, stall).success:
            self._head_for_a_stall(trip, is_reserved)
            return
        if stall.open_door().result_code is ResultCode.DOOR_LOCKED:
            self._stall_manager.leave_stall(trip.npc, stall)
            self._head_for_a_stall(trip, is_reserved)
            return
        trip.enter(TripPhase.OPENING_DOOR)

    def _found_taken(self, trip: NPCTrip, stall: Stall, is_reserved: StallFilter) -> None:
        """At the door of ``stall``, found someone in it: pick again."""
        self._head_for_a_stall(trip, is_reserved)

    def _try_door(self, trip: NPCTrip, stall: Stall, is_reserved: StallFilter) -> bool:
        """Push the door of a stall that might be free; True if it is.

        A locked door does not give. An unlocked one swings open on whoever
        is inside (an NPC reacts; a hidden player is told), and the NPC backs
        off. Only an empty stall lets the NPC in.
        """
        if stall.lock_state is LockState.LOCKED:
            return False
        if stall.occupant is None and not is_reserved(stall):
            return True
        stall.push_door()
        if self._player_position is not None and stall.is_inside(self._player_position):
            self._player_notices.append("有人推開了門！")
        return False

    @staticmethod
    def _door_ready(trip: NPCTrip) -> bool:
        """Whether the stall door is fully open to walk through.

        A door that started closing again (its hold ran out) is reopened.
        """
        stall = trip.stall
        assert stall is not None
        if stall.door.is_fully_open:
            return True
        if stall.door_state in (DoorState.CLOSED, DoorState.CLOSING, DoorState.BLOCKED):
            stall.open_door()
        return False

    def _begin_use(self, trip: NPCTrip) -> None:
        npc = trip.npc
        context = self._settings.behavior_context
        behavior = npc.choose_behavior(context, self._rng)
        npc.change_behavior(behavior, context)
        npc.begin_stall_use(behavior.get_duration(npc, self._rng))
        trip.lock_pending = npc.decides_to_lock(self._rng)
        trip.enter(TripPhase.USING)

    @staticmethod
    def _try_lock(trip: NPCTrip) -> None:
        """Lock once the door has shut behind the NPC, if it wants to."""
        stall = trip.stall
        if (
            trip.lock_pending
            and stall is not None
            and stall.door_state is DoorState.CLOSED
        ):
            stall.lock_door()
            trip.lock_pending = False

    @staticmethod
    def _start_leaving(trip: NPCTrip) -> None:
        stall = trip.stall
        assert stall is not None
        trip.lock_pending = False
        trip.npc.finish_stall_use()
        stall.unlock_door()
        stall.open_door()
        trip.enter(TripPhase.OPENING_TO_LEAVE)

    def _vacate(self, trip: NPCTrip) -> None:
        stall = trip.stall
        assert stall is not None
        self._stall_manager.leave_stall(trip.npc, stall)
        trip.npc.end_behavior()
        trip.stall = None

    def _head_for_exit(self, trip: NPCTrip) -> None:
        trip.waypoints = self._exit_route(trip)
        trip.enter(TripPhase.TO_EXIT)

    def _exit_route(self, trip: NPCTrip) -> list[Point]:
        """The way out (07B-3a.2: the exit is wide). Down the down lane, as
        usual; from left of the lanes (behind a line, by the sinks) straight
        out when it can."""
        ways = self._ways
        lane = self._lane_route(trip, ways.exit)
        up = ways.up_lane
        toward_the_lanes = ways.lanes_side
        if (
            up.side_of(trip.npc.position) * toward_the_lanes
            > up.side_of(up.start) * toward_the_lanes - NPC.SIZE
        ):
            return lane
        return self._straight_out(trip) or lane

    def _straight_out(self, trip: NPCTrip) -> list[Point] | None:
        """Straight to the nearest point of the exit that can be walked to
        in a line, keeping off the foot of the up lane; None if none can."""
        bodies = self._bodies
        npc = trip.npc
        if bodies is None or npc.location != self.restroom_id:
            return None
        here = pygame.Vector2(npc.position)
        for point in _exit_points(self._ways, here):
            if bodies.path_clear(npc, [here, pygame.Vector2(point)]):
                return [point]
        return None

    def _rethink_exit(self, trip: NPCTrip) -> None:
        """Held up on the way out below the last row (07B-3a.2): another
        point of the wide exit, if one can be walked to in a line."""
        walker = trip.walker
        if (
            walker.blocked_s < DOOR_RETHINK_AFTER_S
            or walker.detour
            or trip.npc.location != self.restroom_id
            or not trip.waypoints
            or self._ways.up_lane.depth(trip.npc.position) > self._rows_end_depth()
        ):
            return
        route = self._straight_out(trip)
        if route is not None and route[-1] != trip.waypoints[-1]:
            trip.waypoints = route
            walker.restart_progress()

    def _rows_end_depth(self) -> float:
        """How deep into the room (``up_lane.depth``) the rows of lines
        reach: nearer the way in than this nobody stands in a line (nor
        walks along one). The lines run across the lanes."""
        up = self._ways.up_lane
        return min(
            up.depth(line.stall.interaction_point) - line.line.approach_offset
            for line in self._queues.values()
        )

    def _replan_after_way_round(self, trip: NPCTrip) -> None:
        """A way round over (or given up): the way on from here, not back
        onto the old way (07B-3a.2). Going to its place in a line it walks
        along the line to it anyway. Over also when the walker has gone
        another way round since (one it planned itself right after, on the
        old way): that one is dropped."""
        end = trip.way_round_end
        walker = trip.walker
        if end is None or (walker.detour and walker.detour[-1] == end):
            return
        trip.way_round_end = None
        if trip.npc.location != self.restroom_id:
            return
        walker.detour.clear()
        if trip.phase is TripPhase.TO_EXIT:
            trip.waypoints = self._exit_route(trip)
        elif trip.phase is TripPhase.TO_STALL and trip.stall is not None:
            trip.waypoints = self._route_to_door(trip, trip.stall)
        else:
            return
        trip.walker.restart_progress()

    # --- The lanes ------------------------------------------------------------

    def _lane_route(self, trip: NPCTrip, to: Point) -> list[Point]:
        """Into the lane for the way to go (up the up lane into the room,
        down the down lane out of it) and along it as far in as ``to``."""
        here = trip.npc.position
        up = self._ways.up_lane
        lane = up if up.depth(to) > up.depth(here) + 1 else self._ways.down_lane
        route = [lane.level_with(to)]
        if abs(lane.offset(here)) > 0.5:
            route.insert(0, lane.level_with(here))
        return _without_repeats(route)

    def _route_to_door(self, trip: NPCTrip, stall: Stall) -> list[Point]:
        """Along a lane to level with the stall door, then across to it."""
        return _without_repeats(
            [*self._lane_route(trip, stall.interaction_point), stall.interaction_point]
        )

    def _must_wait_to_cross(self, trip: NPCTrip) -> bool:
        """Someone about to step across to a stall door (it stands in the
        down lane) waits while anyone coming down that lane will pass it
        (07D-2: walking down it, not stuck in it)."""
        npc = trip.npc
        down = self._ways.down_lane
        if (
            npc.location != self.restroom_id
            or len(trip.waypoints) != 1
            or down.contains(npc.position)
        ):
            return False
        door = trip.waypoints[0]
        door_depth = down.depth(door)
        if down.offset(door) != 0 or abs(door_depth - down.depth(npc.position)) > 1:
            return False
        for other in self._trips:
            if other is trip or other.npc.location != self.restroom_id:
                continue
            if not down.contains(other.npc.position):
                continue
            depth = down.depth(other.npc.position)
            # 07D-2: someone stuck in the lane (held up nearer the way out)
            # is not coming.
            stuck = other.walker.still_s >= STUCK_IN_LANE_S
            coming_down = not stuck and (
                other.phase is TripPhase.STEPPING_OUT
                or any(down.depth(point) < depth - 1 for point in other.waypoints)
            )
            if coming_down and door_depth - NPC.SIZE < depth <= door_depth + 3 * NPC.SIZE:
                return True
        return False

    # --- Stall choice -------------------------------------------------------

    def _claimed(self) -> Iterator[Stall]:
        for trip in self._trips:
            if trip.stall is not None:
                yield trip.stall

    def _free_stalls(self, is_reserved: StallFilter) -> list[Stall]:
        claimed = set(self._claimed())
        return [
            stall
            for stall in self._stall_manager.stalls.values()
            if stall not in claimed
            and len(self._queues[stall]) == 0
            and self._still_free(stall, is_reserved)
            and stall.door_state is DoorState.CLOSED
        ]

    @staticmethod
    def _still_free(stall: Stall, is_reserved: StallFilter) -> bool:
        """Usable, empty, unlocked and not taken by the player.

        Choosing a stall also needs its door closed; an NPC already walking
        to one keeps going if the door is opened meanwhile.
        """
        return (
            stall.availability is Availability.AVAILABLE
            and stall.occupant is None
            and stall.lock_state is LockState.UNLOCKED
            and not is_reserved(stall)
        )

    # --- Helpers ------------------------------------------------------------

    def _new_trip(self) -> NPCTrip:
        npc_type = self._pick_npc_type()
        number = next(self._ids)
        low, high = self._walk_speed_range(npc_type)
        npc = npc_type(
            f"{self.restroom_id}-npc-{number}",
            f"{npc_type.__name__} {number}",
            walk_speed=self._rng.uniform(low, high),
        )
        self._dress(npc)
        class_number = self._rng.choice(CLASSROOM_CENTERS)[0]
        trip = NPCTrip(npc, class_number, self._walker_for(npc))
        self._trips.append(trip)
        if self._bodies is not None:
            self._bodies.include(npc)
        return trip

    def _walk_speed_range(self, npc_type: type[NPC]) -> tuple[float, float]:
        """How fast (px/s) a new NPC may walk: this floor's setting."""
        return self._settings.walk_speed

    def _dress(self, npc: NPC) -> None:
        """Anything a new NPC needs before it sets off (nothing here)."""

    def _walker_for(self, npc: NPC) -> NPCWalker | None:
        """How a new NPC walks (R1d-3c): None for the usual NPCWalker."""
        return None

    def _pick_npc_type(self) -> type[NPC]:
        types = [npc_type for npc_type, _ in self._npc_types]
        weights = [weight for _, weight in self._npc_types]
        return self._rng.choices(types, weights)[0]

    def _draw_arrival_interval(self) -> float:
        low, high = self._settings.arrival_interval_s
        factor = self._settings.arrival_factor(self._elapsed_s)
        return self._rng.uniform(low, high) * factor
