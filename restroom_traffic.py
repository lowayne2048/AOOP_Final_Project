"""NPCs using one restroom: in, to a stall (or into a line for one), through
the door, a stay inside, out again (05B, 05C; 07B-1: from npc_traffic.py;
RF-3a: with TailJoinTraffic merged in, the old restroom V0's ways gone).

V5 (layout_prototypes) and the user's flow sketch for it
(docs/art_references/V5動線圖.jpg): a wall inside the entrance hides the
stalls, so an NPC first walks round it to the look point and only there
picks a stall. The lines run from the stall doors towards the way in, so it
walks along under their tails to its line and up it: to its place at the
tail or, the line empty, to the door. Out of a stall it goes down beside its
own line (between it and the next), along the bottom of the room and out.
Nobody walks along in front of the stall doors. Held up, its NPCs find
another way with A* (routing_walker, R1d-3c), round the lines people stand
in (queue_space) when they can. The player can stand in the same lines, but
never cuts in; NPCs sometimes do.

NPCs are not all-knowing (05D): they go by what they can see. A closed door
with nobody lined up could hide anyone, so they try it the way the player
does, by pushing it; only then do they know. What an NPC does inside, how
long it stays and whether it locks the door come from the NPC and its
behavior; this module decides *when* someone sets off, *which* stall they
take and moves them along, one step per trip phase (``RestroomTraffic._steps``).

On its own a restroom's NPCs come in at its entry and are gone once out;
FloorTraffic (the big map) has them walk from their classrooms and back.
"""
from __future__ import annotations

import math
from collections.abc import Callable, Iterator, Mapping
from dataclasses import dataclass, replace
from itertools import count
from random import Random

import pygame

from body_shape import Body
from collision import Bodies
from map_data import CLASSROOM_CENTERS, Point, floor_of, hallway_id
from npc import NPC
from npc_trip import NPCTrip, TripPhase
from npc_walker import EXCUSE_AFTER_S, NPCWalker
from queue_space import QueueSpace
from restroom_layout import Lane, QueueLine, TailJoinLayout
from routing_walker import Router, RoutingWalker
from stall import Availability, DoorState, LockState, ResultCode, Stall
from stall_manager import StallManager
from stall_queue import PLAYER, StallQueue
from traffic_settings import DEFAULT_TRAFFIC_SETTINGS, TrafficSettings

StallFilter = Callable[[Stall], bool]
TripStep = Callable[[NPCTrip, float, StallFilter], None]

# R1d-3c-2a: the player stepping out of their line keeps their place this
# long, as long as they stay this far beside it (a shoulder's width more
# than the strip counted as the line).
PLAYER_HOLD_S = 1.0
PLAYER_DRIFT = 25
# Moving up in line (and back to its place) at this share of walking speed;
# only once whoever is ahead has moved this share of a place on.
MOVE_UP_PACE = 0.5
MOVE_UP_AFTER = 0.5
# Bumping into the player while moving up: back to its place and wait at
# least this long before trying again.
BACK_OFF_S = 1.0
# R1d-3c-2d: the glowing circle on the floor where the player may line up
# (a line's next place): standing with their centre this near it joins.
PLAYER_SPOT_RADIUS = 14
# R1d-3c-2e: the one ahead moved up: the player may still stand at the
# place they left this long, to step up to the new one.
MOVE_UP_GRACE_S = 3.0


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
    """Runs the NPC trips in one restroom (V5, R1d-3b: its lines joined
    from their tails).

    On its own its NPCs come in at the entry and are gone once out of the
    exit; FloorTraffic has them walk from their classrooms and back.
    ``bodies`` are the person's bodies its NPCs take, by gender, and
    ``speed_scale`` the px/s they walk for every real m/s
    (NPC.walk_speed_range).
    """

    # R1d-3c-2e (the user's rule): cutting in, an NPC squeezes in half a
    # place ahead of the head (StallQueue); nobody steps back, nor up once it
    # has gone in.
    SQUEEZE_CUT_INS = True

    def __init__(
        self,
        stall_manager: StallManager,
        rng: Random,
        settings: TrafficSettings = DEFAULT_TRAFFIC_SETTINGS,
        *,
        layout: TailJoinLayout,
        bodies: Mapping[str, Body],
        speed_scale: float,
    ) -> None:
        self._person_bodies = dict(bodies)
        self._speed_scale = speed_scale
        gender = stall_manager.gender
        if gender is None or gender not in settings.npc_types:
            raise ValueError(
                f"Restroom {stall_manager.restroom_id!r} needs a gender with npc_types"
            )
        self._stall_manager = stall_manager
        # R1d-2: where NPCs walk in this restroom (entry, the way in, the
        # lines, the gaps out); each stall's line is its queue's ``line``.
        self._ways: TailJoinLayout = layout
        self._npc_types = settings.npc_types[gender]
        self._rng = rng
        self._settings = settings
        self._ids = count(1)
        self._trips: list[NPCTrip] = []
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
        # 07T-2b: a test can stop new NPCs from setting off.
        self._arrivals_stopped = False
        # Who else is around (Task 06C-1); None while nobody collides.
        self._bodies: Bodies | None = None
        # Times an NPC had to pass through other NPCs (a jam), for checks.
        self.pass_throughs = 0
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
        # R1d-3c: held up, its NPCs find another way with A*.
        self.queue_space = QueueSpace(self._queues.values())
        self.router = Router(self.restroom_id, self.queue_space)
        # R1d-3c-2a: since when the player has stood out of their line (None
        # while in it); NPCs moving up in line, from where; NPCs going back
        # to their place after bumping into the player, and the seconds
        # still to wait there.
        self._player_out_since: float | None = None
        # R1d-3c-2e: where the player's place in line was last frame, and
        # the place they may still stand at since the one ahead moved up
        # (since when). Where, not which: someone squeezing in ahead or going
        # in from there moves nobody.
        self._player_place_was: tuple[StallQueue, Point] | None = None
        self._moved_up_from: tuple[Point, float] | None = None
        # R1d-3c-2e: NPCs in line that have stood at their place (the
        # circle moves on behind someone only once they stand there).
        self._settled: set[NPC] = set()
        self._moving_up: dict[NPCTrip, Point] = {}
        # (where to, seconds still to wait there, standing there yet)
        self._backing: dict[NPCTrip, tuple[Point, float, bool]] = {}
        # Which stalls were reserved last frame (for an NPC turned away from
        # its line by the player, update_player, to pick again).
        self._is_reserved: StallFilter = lambda stall: False

    @property
    def stall_manager(self) -> StallManager:
        return self._stall_manager

    @property
    def restroom_id(self) -> str:
        return self._stall_manager.restroom_id

    @property
    def ways(self) -> TailJoinLayout:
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
        """R1d-3c-2d: the player joins a line only by stepping into the
        circle at its next place (player_spots), always at the back, out of
        another line if they were in one. R1d-3c-2e: in it, they stay only
        on their own place's circle (and, MOVE_UP_GRACE_S after the one
        ahead moved up, on the place they left); R1d-3c-2a: a little off
        it, not into another line, they keep their place for PLAYER_HOLD_S.
        Giving it up, the one behind says so before moving up."""
        self._player_position = position
        mine = next((queue for queue in self._queues.values() if PLAYER in queue), None)
        if position is None:
            if mine is not None:
                mine.remove(PLAYER)
            self._out_of_line()
            return
        joining = next(
            (
                queue
                for queue in self._queues.values()
                if queue is not mine and self._at_next_place(queue, position)
            ),
            None,
        )
        if joining is not None:
            if mine is not None:
                mine.remove(PLAYER)
            self._out_of_line()
            turned_away = self._last_on_the_way(joining) if joining.is_full else None
            if turned_away is not None:
                joining.remove(turned_away.npc)
                turned_away.queue = None
            joining.join(PLAYER)
            if turned_away is not None:
                self._head_for_a_stall(turned_away, self._is_reserved)
            place = self._next_place_before(joining)
            self._player_place_was = (joining, joining.spot(place))
            return
        if mine is None:
            self._out_of_line()
            return
        index = mine.position_of(PLAYER)
        assert index is not None
        spot = mine.spot(index)
        was = self._player_place_was
        row = mine.line
        if was is not None and was[0] is mine and row.along(spot) < row.along(was[1]):
            self._moved_up_from = (was[1], self.elapsed_s)
        self._player_place_was = (mine, spot)
        if math.dist(position, self._place_now(mine, index)) <= PLAYER_SPOT_RADIUS:
            self._player_out_since = None
            return
        moved_from = self._moved_up_from
        if moved_from is not None and math.dist(position, moved_from[0]) <= PLAYER_SPOT_RADIUS:
            if self.elapsed_s - moved_from[1] < MOVE_UP_GRACE_S:
                self._player_out_since = None
                return
            self._give_up_place(mine)
            return
        if self._keeps_player_place(position):
            return
        self._give_up_place(mine)

    def player_spots(self) -> list[Point]:
        """R1d-3c-2d: where the circles glow (R1d-3c-2e.1: never on someone
        still to move up, _place_now): each line's next place
        (R1d-3c-2e: behind whoever stands in it, the player too, not yet
        behind someone on their way), and in the player's own line their
        place while they do not stand on it. Then, with nobody standing
        behind them, only theirs: the next place is behind it anyway."""
        spots: list[Point] = []
        position = self._player_position
        for queue in self._queues.values():
            index = queue.position_of(PLAYER)
            away = False
            if index is not None:
                spot = self._place_now(queue, index)
                away = position is None or math.dist(position, spot) > PLAYER_SPOT_RADIUS
                if away:
                    spots.append(spot)
            if self._has_room(queue):
                place = self._next_place(queue)
                if not (away and index is not None and place == index + 1):
                    spots.append(self._place_now(queue, place))
        return [spot for spot in spots if not self._on_someone(spot)]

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

    # --- Set-ups for tests (07T-2b: once for the scenarios, removed in RF-2a)
    # Only tests call these: the game itself never does, so its random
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
        """A new NPC at this restroom's entry, about to walk in; None while
        someone stands there (try again later)."""
        if self._bodies is not None and not self._bodies.is_free(
            self.restroom_id, _body_at(self._ways.entry)
        ):
            return None
        trip = self._new_trip()
        self._step_out_of_classroom(trip)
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
        if bodies is not None:
            self.router.prepare(self._person_bodies.values(), bodies)
        for moving in (self._moving_up, self._backing):
            for trip in [trip for trip in moving if trip.queue is None]:
                del moving[trip]
        for trip in self._trips:
            trip.walker.faces = self._crab_facing(trip)
        self._is_reserved = is_reserved
        self._move_trips(dt, is_reserved, bodies)
        self._note_who_stands_in_line()

    def _move_trips(
        self, dt: float, is_reserved: StallFilter, bodies: Bodies | None
    ) -> None:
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
        """In at the entry: round the wall to the look point first (the
        stalls cannot be seen before)."""
        trip.waypoints = list(self._ways.way_in)

    def _step_queued(self, trip: NPCTrip, dt: float, is_reserved: StallFilter) -> None:
        self._fall_in_as_standing(trip)
        self._walk_up_to_the_line(trip)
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

    def _step_stepping_out(self, trip: NPCTrip, dt: float, is_reserved: StallFilter) -> None:
        """R1d-3c-2e: with someone squeezed in at the door, out only as far
        as just clear of the doorway (to go on sideways past them): they
        stand too close to the door to step out to its usual spot."""
        stall = trip.stall
        if stall is not None and self._queues[stall].squeezed:
            row = stall.queue_line
            assert row is not None
            door = stall.interaction_point
            out = self._just_out_of(row, door)
            here = (trip.npc.position.x, trip.npc.position.y)
            if trip.waypoints == [door] and row.along(here) <= row.along(out):
                trip.waypoints = [out]
        if trip.walk(dt, self._bodies, may_detour=False):
            self._vacate(trip)
            self._head_for_exit(trip)

    def _step_to_exit(self, trip: NPCTrip, dt: float, is_reserved: StallFilter) -> None:
        """RF-3a: out of a restroom on its own, gone (FloorTraffic: on into
        the hallway and back to a seat)."""
        if trip.walk(dt, self._bodies):
            self._gone(trip)

    def _step_to_classroom(
        self, trip: NPCTrip, dt: float, is_reserved: StallFilter
    ) -> None:
        """(FloorTraffic's: a restroom on its own sends nobody back.)"""
        self._gone(trip)

    def _gone(self, trip: NPCTrip) -> None:
        trip.npc.location = None
        self._trips.remove(trip)

    def _set_off(self) -> NPCTrip:
        """A new NPC sets off for this restroom: in at its entry as soon as
        nobody stands there (until then nowhere yet). FloorTraffic: from a
        seat in a classroom."""
        trip = self._new_trip()
        self._step_out_of_classroom(trip)
        return trip

    def _step_out_of_classroom(self, trip: NPCTrip) -> bool:
        """RF-3a: a restroom on its own has no classrooms: in at the entry
        unless someone stands there (FloorTraffic: up from a seat)."""
        if not self._place_if_free(trip, self.restroom_id, self._ways.entry):
            return False
        self._arrive(trip, self._is_reserved)
        return True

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
        """To the foot of the line: the place itself is walked to from there
        (up the line), wherever it is by then. Cutting in (someone behind),
        up beside the line instead, then into the place. R1d-3c-2c: from in
        among the lines (changing its mind on the way to a door), straight
        back to its place behind the last one, not down to the way in first:
        round people standing and behind any line in the way (A*: going
        through one costs far more)."""
        row = queue.line
        spot = queue.spot(index)
        across = row.across(spot)
        if index + 1 < len(queue):
            across += row.approach_offset
        here = (trip.npc.position.x, trip.npc.position.y)
        if self._ways.among_the_lines(here) and self._bodies is not None:
            way = self.router.way_to(trip.npc, row.point(row.along(spot), across), self._bodies)
            if way is not None:
                return way
        return self._route_up(trip, row, across, None)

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
        """R1d-3c-2c: the nearest place of those as short."""
        here = trip.npc.position
        return min(queues, key=lambda queue: here.distance_to(queue.spot(len(queue))))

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

    def _step_into_line(self, trip: NPCTrip, queue: StallQueue, index: int, dt: float) -> None:
        """Into its place from beside the line: move up as places come free,
        never round or through. Not in it yet (its place moved back while it came, someone cut in):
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

    def _move_up(self, trip: NPCTrip, queue: StallQueue, index: int, dt: float) -> None:
        """R1d-3c-2a: up its line as people do: only once whoever is ahead
        (in the line or not, the player too) has moved half a place on, at
        half its pace, never closer than a place behind them. Bumping into
        the player on the way (they step in ahead of it), back to where it
        stood, to wait there until the way is clear. Stepping into the line from beside it is as
        before."""
        row = queue.line
        npc = trip.npc
        here = (npc.position.x, npc.position.y)
        spot = queue.spot(index)
        backing = self._backing.get(trip)
        if backing is not None:
            where, wait_s, standing = backing
            # R1d-3c-2e.1: no further back than a place behind its own place
            # as it is now (from further back it would walk up again at
            # once); held up on the way (someone moved up into where it
            # stood), it stands where it is.
            back = min(row.along(where), row.along(spot) + row.spacing)
            if back < row.along(here):
                where, standing = here, True  # never forward: it stands
            else:
                where = row.point(back, row.across(spot))
            arrived = trip.walk_to(where, dt * MOVE_UP_PACE, self._bodies, may_pass_through=False, may_detour=False)
            standing = standing or arrived or trip.walker.blocked_by is not None
            if standing:
                wait_s -= dt
            # R1d-3c-2e: until the player is out of its own place (not out of
            # the place ahead of it too: theirs, often).
            if not standing or wait_s > 0 or self._nearest_ahead(trip, row, here, spot, places_beyond=0)[1] is PLAYER:
                self._backing[trip] = (where, max(0.0, wait_s), standing)
                return
            del self._backing[trip]
            return
        in_its_column = abs(row.across(here) - row.across(spot)) <= 1
        if not in_its_column or row.along(here) <= row.along(spot) + 1:
            self._moving_up.pop(trip, None)
            self._step_into_line(trip, queue, index, dt)
            return
        start = self._moving_up.get(trip)
        ahead, who = self._nearest_ahead(trip, row, here, spot)
        if who is not None and who is not PLAYER and (queue.position_of(who) or -1) > index:
            # Someone who joined later stands ahead: they are ahead (as
            # _fall_in_as_standing, without bumping into them first).
            queue.swap(trip.npc, who)
            return
        if start is None:
            if ahead is not None and ahead > row.along(spot) - row.spacing * MOVE_UP_AFTER:
                return  # whoever is ahead has not moved on yet
            start = self._moving_up[trip] = here
        to = row.along(spot)
        if ahead is not None:
            to = max(to, ahead + row.spacing)
        if to >= row.along(here):
            stepped_in = ahead is not None and ahead + row.spacing > row.along(here) + 1
            if who is PLAYER and stepped_in and row.along(here) < row.along(start) - 1:
                # The player stepped in ahead on its way (R1d-3c-2e: closer
                # than a place, not just where it stops a place behind them,
                # as when they stand a little back in their circle): back to
                # its place.
                del self._moving_up[trip]
                self._backing[trip] = (start, BACK_OFF_S, False)
            return
        trip.walk_to(
            row.point(to, row.across(spot)),
            dt * MOVE_UP_PACE,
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
        """R1d-3c-2b (the user's rule): found someone in it, an NPC does not
        go back the way it came. Anyone lined up for another stall means
        every stall is taken: the one in front of it, nobody lined up for
        it, is the best bet, and it lines up for it right there. Nobody
        lined up anywhere: along between the heads of the lines and the
        doors to push the nearest other door that might give."""
        others = [other for other in self._stall_manager.stalls.values() if other is not stall]
        queue = self._queues[stall]
        usable = stall.availability is Availability.AVAILABLE and not queue.is_full
        if any(len(self._queues[other]) > 0 for other in others):
            if usable:
                self._line_up_here(trip, queue)
                return
            self._head_for_a_stall(trip, is_reserved)
            return
        here = (trip.npc.position.x, trip.npc.position.y)
        row = stall.queue_line
        assert row is not None
        might_give = [
            other
            for other in others
            if self._looks(trip, other, is_reserved) in ("empty", "unknown")
        ]
        if might_give:
            nearest = min(might_give, key=lambda other: abs(row.across(other.interaction_point) - row.across(here)))
            trip.stall = nearest
            trip.has_turn = False
            trip.waypoints = self._along_the_doors(here, stall, nearest)
            trip.enter(TripPhase.TO_STALL)
            return
        if usable:
            self._line_up_here(trip, queue)
            return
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
        """Down a gap beside the lines (from in among them), along
        ``out_lane`` to its start and out."""
        here = (trip.npc.position.x, trip.npc.position.y)
        ways = self._ways
        route: list[Point] = []
        if ways.among_the_lines(here):
            gap = self._gap_near(here)
            route += [gap.level_with(here), *ways.down(gap)]
        elif abs(ways.out_lane.offset(here)) > 1:
            route.append(ways.out_lane.level_with(here))
        route += [ways.out_lane.start, ways.exit]
        return self._from_here(here, route)

    # --- The lanes ------------------------------------------------------------

    def _route_to_door(self, trip: NPCTrip, stall: Stall) -> list[Point]:
        line = stall.queue_line
        assert line is not None
        door = stall.interaction_point
        return self._route_up(trip, line, line.across(door), door)

    def _must_wait_to_cross(self, trip: NPCTrip) -> bool:
        """About to step from its line up to the stall door: wait while
        anyone else (the one just out of that stall, say) is still between
        the head of the line and the door. Nobody walks along in front of
        the doors here, so nobody else is coming."""
        stall = trip.stall
        bodies = self._bodies
        if (
            stall is None
            or bodies is None
            or trip.npc.location != self.restroom_id
            or trip.waypoints != [stall.interaction_point]
        ):
            return False
        line = stall.queue_line
        assert line is not None
        if abs(line.across(trip.npc.position) - line.across(stall.interaction_point)) > 1:
            return False
        front = self._ahead_of_the_line(self._queues[stall])
        return any(
            other is not trip
            and other.npc.location == self.restroom_id
            and other.npc.rect.colliderect(front)
            for other in self._trips
        )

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
        walker = trip.walker
        assert isinstance(walker, RoutingWalker)
        walker.heading_on = lambda: self._beyond_route(trip)
        walker.instead_of_end = lambda: self._other_look_spot(trip)
        return trip

    def _walk_speed_range(self, npc_type: type[NPC]) -> tuple[float, float]:
        return npc_type.walk_speed_range(self._speed_scale)

    def _dress(self, npc: NPC) -> None:
        # A new body lies across the way up and down the map: someone placed
        # at a toilet straight away faces V5's doors (the top wall).
        npc.set_body(self._person_bodies[npc.gender])

    def _walker_for(self, npc: NPC) -> NPCWalker | None:
        return RoutingWalker(npc, self.router)

    def _pick_npc_type(self) -> type[NPC]:
        types = [npc_type for npc_type, _ in self._npc_types]
        weights = [weight for _, weight in self._npc_types]
        return self._rng.choices(types, weights)[0]

    def _draw_arrival_interval(self) -> float:
        low, high = self._settings.arrival_interval_s
        factor = self._settings.arrival_factor(self._elapsed_s)
        return self._rng.uniform(low, high) * factor

    # --- R1d-3b/3c: the lines joined from their tails, the player in them ----------

    def _crab_facing(self, trip: NPCTrip) -> tuple[float, float] | None:
        """R1d-3c-2e.3 (the user's rule): squeezing in ahead of the head of
        a line, an NPC keeps facing the door it came up beside the line
        facing, and steps in sideways (as people squeezing in do, and
        facing the door it takes least room there)."""
        queue = trip.queue
        if (
            trip.phase is not TripPhase.QUEUED
            or queue is None
            or not queue.squeezed
            or queue.members[0] is not trip.npc
            or trip.npc.location != self.restroom_id
        ):
            return None
        row = queue.line
        if row.along(trip.npc.position) > row.along(queue.spot(1)) + 1:
            return None  # not up beside the line yet
        return (-row.direction[0], -row.direction[1])

    def _note_who_stands_in_line(self) -> None:
        for trip in self._trips:
            queue = trip.queue
            index = None if queue is None else queue.position_of(trip.npc)
            if queue is None or index is None or trip.phase is not TripPhase.QUEUED:
                self._settled.discard(trip.npc)
            elif any(
                math.dist(trip.npc.position, place) <= PLAYER_SPOT_RADIUS
                for place in (queue.spot(index), self._place_now(queue, index))
            ):
                # At its place, or (R1d-3c-2e.1) a place behind whoever is
                # ahead of it, waiting for them to move up.
                self._settled.add(trip.npc)
        self._settled &= {trip.npc for trip in self._trips}

    def _next_place(self, queue: StallQueue) -> int:
        """R1d-3c-2e: the next place of ``queue`` someone may take: behind
        everyone from its head who stands in it (the player, NPCs that
        have stood at their place), ahead of anyone still on their way.
        Someone squeezed in at the front takes no place."""
        place = 0
        for member in queue.members:
            squeezed = place == 0 and queue.squeezed
            if member is not PLAYER and member not in self._settled and not squeezed:
                break
            place += 1
        return place

    def _out_of_line(self) -> None:
        self._player_out_since = None
        self._player_place_was = None
        self._moved_up_from = None

    def _give_up_place(self, queue: StallQueue) -> None:
        """The player leaves ``queue``: whoever is next behind them says
        they will move up (then does, R1d-3c-2a)."""
        index = queue.position_of(PLAYER)
        members = queue.members
        behind = members[index + 1] if index is not None and index + 1 < len(members) else None
        queue.remove(PLAYER)
        self._out_of_line()
        if isinstance(behind, NPC):
            self._player_notices.append(behind.MOVE_UP_LINE)

    def _next_place_before(self, queue: StallQueue) -> int:
        """The player just joined ``queue`` at its back: ahead of anyone
        still on their way to it (R1d-3c-2e: they stood there first)."""
        place = queue.position_of(PLAYER)
        assert place is not None
        members = queue.members
        while (
            place > 0
            and members[place - 1] is not PLAYER
            and members[place - 1] not in self._settled
            and not (place == 1 and queue.squeezed)
        ):
            queue.swap(PLAYER, members[place - 1])
            members = queue.members
            place -= 1
        return place

    def _has_room(self, queue: StallQueue) -> bool:
        """R1d-3c-2e.3 (the user's rule): whether a place of ``queue`` is
        still free to stand in: full of people standing in it (someone
        squeezed in takes none), not of anyone on their way (its circle goes
        only once they stand in it)."""
        if queue.stall.availability is not Availability.AVAILABLE:
            return False
        return self._next_place(queue) - queue.squeezed < queue.capacity

    def _last_on_the_way(self, queue: StallQueue) -> NPCTrip | None:
        """The last of ``queue`` still on their way to it (their place the
        player took first, in a full line)."""
        members = queue.members
        for member in reversed(members[1:] if queue.squeezed else members):
            if member is not PLAYER and member not in self._settled:
                return next((trip for trip in self._trips if trip.npc is member), None)
        return None

    def _at_next_place(self, queue: StallQueue, position: Point) -> bool:
        """Whether ``position`` is in the circle at the next place of
        ``queue``, one the player may join."""
        if not self._has_room(queue):
            return False
        spot = self._place_now(queue, self._next_place(queue))
        return math.dist(position, spot) <= PLAYER_SPOT_RADIUS

    def _place_now(self, queue: StallQueue, index: int) -> Point:
        """R1d-3c-2e.1: where place ``index`` of ``queue`` is as the line
        stands now (its circle, for the player): the place, or further back,
        a place behind whoever is ahead in the line as they stand in it, when
        they are not at their own place yet (they move up a while after the
        line does, R1d-3c-2a); behind the player's own place if theirs."""
        row = queue.line
        spot = queue.spot(index)
        along = row.along(spot)
        if index > 0 and not (index == 1 and queue.squeezed):
            ahead = queue.members[index - 1]
            if ahead is PLAYER:
                along = max(along, row.along(self._place_now(queue, index - 1)) + row.spacing)
            else:
                where = (ahead.position.x, ahead.position.y)
                lags = row.along(where) - row.along(queue.spot(index - 1)) > PLAYER_SPOT_RADIUS
                # R1d-3c-2e.2: in its column, however far back (held up two
                # places back, the last of the line stands past its strip).
                in_its_column = abs(row.across(where) - row.across(row.head)) <= row.half_width
                if ahead.location == self.restroom_id and in_its_column and lags:
                    along = max(along, row.along(where) + row.spacing)
        return row.point(along, row.across(spot))

    def _on_someone(self, spot: Point) -> bool:
        """R1d-3c-2e.1: whether a circle at ``spot`` would lie on an NPC
        (one on their way to it, one still to move up in front of it)."""
        x, y = spot
        for trip in self._trips:
            rect = trip.npc.rect
            if trip.npc.location != self.restroom_id:
                continue
            nearest_x = min(max(x, rect.left), rect.right)
            nearest_y = min(max(y, rect.top), rect.bottom)
            if math.hypot(x - nearest_x, y - nearest_y) < PLAYER_SPOT_RADIUS:
                return True
        return False

    def _keeps_player_place(self, position: Point | None) -> bool:
        queue = next((queue for queue in self._queues.values() if PLAYER in queue), None)
        if queue is None or position is None:
            return False
        if any(other is not queue and other.lane_contains(position) for other in self._queues.values()):
            return False
        if self._player_out_since is None:
            self._player_out_since = self.elapsed_s
        if self.elapsed_s - self._player_out_since >= PLAYER_HOLD_S:
            return False
        line = queue.line
        beside = replace(line, half_width=line.half_width + PLAYER_DRIFT)
        return beside.strip_contains(position, queue.capacity)

    def _other_look_spot(self, trip: NPCTrip) -> Point | None:
        """R1d-3c-1.1: walking in to the look point, the stalls can be seen as
        well from the way out level with it (past the end of the wall too):
        with someone standing at the look point, in by the way out instead."""
        ways = self._ways
        if (
            trip.phase is not TripPhase.TO_RESTROOM
            or trip.npc.location != self.restroom_id
            or not trip.waypoints
            or trip.waypoints[-1] != ways.look_point
        ):
            return None
        return ways.out_lane.level_with(ways.look_point)

    @staticmethod
    def _beyond_route(trip: NPCTrip) -> Point | None:
        """Where ``trip`` goes once its route ends: on the way to its line,
        its place in it (the route ends at the line's foot)."""
        queue = trip.queue
        if trip.phase is not TripPhase.QUEUED or queue is None:
            return None
        index = queue.position_of(trip.npc)
        return None if index is None else queue.spot(index)

    def _just_out_of(self, row: QueueLine, door: Point) -> Point:
        """Level with ``door``, just out of its doorway: a body there clear
        of the stall front facing either way."""
        widest = max(shoulders for shoulders, _ in self._person_bodies.values())
        return row.point(row.along(row.front) + widest / 2 + 1, row.across(door))

    def _line_up_here(self, trip: NPCTrip, queue: StallQueue) -> None:
        trip.stall = None
        trip.has_turn = False
        index = queue.join(trip.npc)
        trip.queue = queue
        trip.waypoints = self._route_to_line(trip, queue, index)
        trip.enter(TripPhase.QUEUED)

    def _along_the_doors(self, here: Point, stall: Stall, other: Stall) -> list[Point]:
        """From the door of ``stall`` to that of ``other``: along halfway
        between the doors and the heads of the lines."""
        row = stall.queue_line
        assert row is not None
        door = other.interaction_point
        between = (row.along(stall.interaction_point) + row.along(row.head)) / 2
        return self._from_here(
            here,
            [
                row.point(between, row.across(here)),
                row.point(between, row.across(door)),
                door,
            ],
        )

    def _route_up(
        self, trip: NPCTrip, row: QueueLine, across: float, last: Point | None
    ) -> list[Point]:
        """Along ``in_lane`` to the column ``across`` of ``row`` (out from
        in among the lines down a gap first), then up it to ``last``; just
        up it when already in that column. R1d-3c-1.1: come in by the way
        out (the way in was taken), along that to the column instead."""
        here = (trip.npc.position.x, trip.npc.position.y)
        ways = self._ways
        if abs(row.across(here) - across) <= 1:
            return [] if last is None else [last]
        if abs(ways.out_lane.offset(here)) <= 1 and not ways.among_the_lines(here):
            column = ways.up_to(row.point(row.along(here), across), ways.out_lane)
            return self._from_here(here, [*column] if last is None else [*column, last])
        route: list[Point] = []
        point = here
        if ways.among_the_lines(here):
            gap = self._gap_near(here)
            route += [gap.level_with(here), *ways.down(gap)]
            point = route[-1]
        route.append(ways.in_lane.level_with(point))
        route += ways.up_to(row.point(row.along(point), across), ways.in_lane)
        if last is not None:
            route.append(last)
        return self._from_here(here, route)

    def _gap_near(self, point: Point) -> Lane:
        """The way down out of the lines from ``point``: the gap it is in,
        or the one beside the line it is in line with."""
        ways = self._ways
        for _, gap in ways.exit_gaps:
            if abs(gap.offset(point)) <= 1:
                return gap
        nearest = min(
            self._queues.values(),
            key=lambda queue: abs(queue.line.across(point) - queue.line.across(queue.line.head)),
        )
        return ways.gap_for(nearest.stall.stall_id)

    @staticmethod
    def _from_here(here: Point, route: list[Point]) -> list[Point]:
        route = _without_repeats(route)
        if route and route[0] == here:
            route.pop(0)
        return route

    def _walk_up_to_the_line(self, trip: NPCTrip) -> None:
        """R1d-3c-1.1: still more than a place behind its own place (up from
        the line's foot), an NPC walks there like anywhere else (round
        whoever else is in the way, A* if need be). Someone of its own line
        up the same column it stops a place behind instead: the last place,
        and anyone in its line, it meets as someone in line (moving up,
        swapping with a later joiner who got there first)."""
        queue = trip.queue
        if queue is None or trip.waypoints or trip.npc.location != self.restroom_id:
            return
        if trip in self._backing:
            return  # R1d-3c-2e.1: it waits (_move_up), not walks up at once
        index = queue.position_of(trip.npc)
        if index is None:
            return
        row = queue.line
        here = (trip.npc.position.x, trip.npc.position.y)
        mine = row.along(here)
        behind = row.along(queue.spot(index)) + row.spacing
        for other in queue.members:
            if other is trip.npc or other is PLAYER:
                continue
            theirs = row.along(other.position)
            if theirs < mine and abs(row.across(other.position) - row.across(here)) < NPC.SIZE:
                behind = max(behind, theirs + row.spacing)
        if mine > behind + 1:
            trip.waypoints = [row.point(behind, row.across(here))]

    def _nearest_ahead(
        self, trip: NPCTrip, row: QueueLine, here: Point, spot: Point, *, places_beyond: int = 1
    ) -> tuple[float | None, object | None]:
        """How far along the line the nearest person is who stands in the
        way from ``here`` up to ``places_beyond`` places beyond ``spot``, and who
        (an NPC or PLAYER; None, None: nobody)."""
        bodies = self._bodies
        if bodies is None:
            return None, None
        npc = trip.npc
        body = npc.rect.copy()
        body.center = (round(here[0]), round(here[1]))
        beyond = body.copy()
        bx, by = row.point(row.along(spot) - places_beyond * row.spacing, row.across(spot))
        beyond.center = (round(bx), round(by))
        way = body.union(beyond)
        others: list[tuple[pygame.Rect, object]] = [
            (other.rect, other) for other in bodies.npcs_at(self.restroom_id) if other is not npc
        ]
        player = bodies.player_rect_at(self.restroom_id)
        if player is not None:
            others.append((player, PLAYER))
        mine = row.along(here)
        ahead = [
            (row.along(rect.center), who)
            for rect, who in others
            if rect.colliderect(way) and row.along(rect.center) < mine
        ]
        if not ahead:
            return None, None
        return max(ahead, key=lambda found: found[0])

    def _fall_in_as_standing(self, trip: NPCTrip) -> None:
        """A line goes by who stands ahead: walking up its line, an NPC held
        up by someone standing ahead of it in that line who joined after it
        (and so got there first) swaps places with them. Coming up the line
        from its tail, nobody could get past them otherwise."""
        queue = trip.queue
        other = trip.walker.blocked_by
        if queue is None or trip.waypoints or other is None or other is PLAYER:
            return
        mine = queue.position_of(trip.npc)
        theirs = queue.position_of(other)
        if mine is None or theirs is None or theirs < mine:
            return
        row = queue.line
        if row.along(other.position) < row.along(trip.npc.position):
            queue.swap(trip.npc, other)

    @staticmethod
    def _ahead_of_the_line(queue: StallQueue) -> pygame.Rect:
        """Between the head of ``queue``'s place and its stall door, a body
        wide (not the place itself: the next in line moves up into it)."""
        row = queue.line
        head = queue.spot(0)
        level = round(row.across(head))
        return _rect_between(
            row.point(round(row.along(head)) - NPC.SIZE // 2, level - NPC.SIZE // 2),
            row.point(row.along(row.front) - row.front_thickness, level + NPC.SIZE // 2),
        )
