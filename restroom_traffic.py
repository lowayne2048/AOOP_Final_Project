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

RF-3b: RestroomTraffic coordinates; the parts it has do the rest. Which way
to walk is ``routes`` (RestroomRoutes), the lines and the player's place in
them ``lines`` (StallLines), how NPCs in a line walk ``line_walking``
(LineWalking), who comes next and when ``arrivals`` (Arrivals), a way round
people standing ``router``. RF-3c: where NPCs come from and go to outside
the restroom is ``outside`` (restroom_outside): on its own they come in at
its entry and are gone once out (EntranceOnly); on the big map they walk
from their classrooms and back (FloorJourney, floor_journey.py).
"""
from __future__ import annotations

from collections.abc import Callable, Iterator, Mapping
from dataclasses import dataclass
from random import Random

import pygame

from arrivals import Arrivals
from body_shape import Body
from collision import Bodies
from map_data import Point, floor_of, hallway_id
from npc import NPC
from npc_trip import NPCTrip, TripPhase
from npc_walker import EXCUSE_AFTER_S
from queue_space import QueueSpace
from line_walking import LineWalking
from restroom_choice import CutIn, GoBackToClass, TryAnotherFloor
from restroom_layout import TailJoinLayout
from restroom_outside import EntranceOnly, Outside, body_at
from restroom_routes import RestroomRoutes
from routing_walker import Router, RoutingWalker
from stall_lines import Guard, StallLines
from stall import Availability, DoorState, LockState, ResultCode, Stall
from stall_manager import StallManager
from stall_queue import PLAYER, StallQueue
from traffic_settings import DEFAULT_TRAFFIC_SETTINGS, TrafficSettings

# B8 (the user): an NPC that pushed a door stands there a moment: one that
# swung open on a stall not to be had (someone in it, or someone's turn),
# about 1 s; one that did not give (locked), about 0.5 s (its own numbers).
DOOR_PAUSE_S = {"opened": (0.8, 1.2), "locked": (0.4, 0.6)}
# B8 (the user): one that had not locked its door, pushed open on it, locks
# it this long after it has shut again.
RELOCK_AFTER_S = 2.0


def door_pause(npc: NPC, stall: Stall, tried: str) -> float:
    """B8: how long ``npc`` stands at ``stall``'s door it ``tried``
    ("opened" or "locked"): its own numbers, not the game's."""
    low, high = DOOR_PAUSE_S[tried]
    return Random(f"door pause {npc.npc_id} {stall.stall_id}").uniform(low, high)

StallFilter = Callable[[Stall], bool]
TripStep = Callable[[NPCTrip, float, StallFilter], None]


def _here(trip: NPCTrip) -> Point:
    return (trip.npc.position.x, trip.npc.position.y)


class RestroomTraffic:
    """Runs the NPC trips in one restroom (V5, R1d-3b: its lines joined
    from their tails).

    Where its NPCs come from and go to outside it is ``outside``'s (RF-3c):
    on its own (EntranceOnly, the default) they come in at the entry and are
    gone once out of the exit; on the big map (FloorJourney) they walk from
    their classrooms and back.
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
        outside: Outside | None = None,
    ) -> None:
        self._person_bodies = dict(bodies)
        gender = stall_manager.gender
        if gender is None or gender not in settings.npc_types:
            raise ValueError(
                f"Restroom {stall_manager.restroom_id!r} needs a gender with npc_types"
            )
        self._stall_manager = stall_manager
        # R1d-2: where NPCs walk in this restroom (entry, the way in, the
        # lines, the gaps out); each stall's line is its queue's ``line``.
        self._ways: TailJoinLayout = layout
        self._rng = rng
        self._settings = settings
        self._trips: list[NPCTrip] = []
        self._hallway = hallway_id(floor_of(stall_manager.restroom_id))
        self._player_notices: list[str] = []
        # G4-8: those who cut in ahead of the player in their line (for the
        # achievements; taken by SceneManager each frame)
        self.cut_ahead: list[NPC] = []
        # B3-1: told whenever someone has used a stall (stall_events: it
        # may clog), and whether it went ahead of the player in their line.
        self.on_used: Callable[[Stall, bool], None] | None = None
        # RF-3b-2: the stalls' lines and the player's place in them.
        self.lines = StallLines(
            stall_manager.stalls.values(),
            restroom_id=stall_manager.restroom_id,
            squeeze_cut_ins=self.SQUEEZE_CUT_INS,
            trips=self._trips,
            turn_away=self._turned_away,
            notify=self._player_notices.append,
        )
        # Seconds since the bell (the traffic starts with the attempt).
        self._elapsed_s = 0.0
        # RF-3b-4: who comes next, and when (draws from the same rng).
        self.arrivals = Arrivals(
            rng,
            settings,
            restroom_id=stall_manager.restroom_id,
            npc_types=settings.npc_types[gender],
            bodies=self._person_bodies,
            speed_scale=speed_scale,
        )
        # Who else is around (Task 06C-1); None while nobody collides.
        self._bodies: Bodies | None = None
        # Times an NPC had to pass through other NPCs (a jam), for checks.
        self.pass_throughs = 0
        # G4-5b: cleared out for the player hiding here (clear_out): nobody
        # else goes in this break.
        self.cleared = False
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
        self.queue_space = QueueSpace(self.lines.queues)
        self.router = Router(self.restroom_id, self.queue_space)
        # RF-3b-1: which way to walk (the routes only plan; this decides).
        widest = max(shoulders for shoulders, _ in self._person_bodies.values())
        self.routes = RestroomRoutes(layout, self.lines.queues, self.router, widest)
        # RF-3b-3: how NPCs in a line walk (moving up, backing off, waiting
        # to cross to the door).
        self.line_walking = LineWalking(
            restroom_id=stall_manager.restroom_id,
            lines=self.lines,
            trips=self._trips,
            notify=self._player_notices.append,
        )
        # Which stalls were reserved last frame (for an NPC turned away from
        # its line by the player, update_player, to pick again).
        self._is_reserved: StallFilter = lambda stall: False
        # RF-3c: where NPCs come from and go to outside the restroom.
        self.outside: Outside = EntranceOnly() if outside is None else outside
        self.outside.attach(self)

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
    def bodies(self) -> Bodies | None:
        """Who is in the way this frame (None: nobody collides)."""
        return self._bodies

    def adopt(self, trip: NPCTrip) -> None:
        """``trip`` is this restroom's from now on (M5-1: from another
        floor's)."""
        self._trips.append(trip)

    def release(self, trip: NPCTrip) -> None:
        """``trip`` is no longer this restroom's: gone, back at its seat or
        another floor's."""
        self._trips.remove(trip)

    @property
    def next_arrival_s(self) -> float:
        return self.arrivals.next_s

    # RF-3b-2: the lines and the player in them are StallLines'; these keep
    # the traffic the one thing the scene and the view talk to.
    def queue_for(self, stall: Stall) -> StallQueue:
        return self.lines.queue_for(stall)

    @property
    def queues(self) -> tuple[StallQueue, ...]:
        return self.lines.queues

    def player_place(self) -> tuple[Stall, int] | None:
        return self.lines.player_place()

    def update_player(self, position: Point | None) -> None:
        self.lines.update_player(position, self.elapsed_s)

    def player_spots(self) -> list[Point]:
        return self.lines.player_spots()

    def player_reserves(self, stall: Stall, position: Point) -> bool:
        return self.lines.player_reserves(stall, position)

    def guards(self, position: Point | None) -> list[Guard]:
        """P2-5: where the player may not cut in (StallLines.guards)."""
        return self.lines.guards(position)

    def _turned_away(self, trip: NPCTrip) -> None:
        """The player took the place ``trip`` was on its way to (a full
        line): it picks again."""
        self._head_for_a_stall(trip, self._is_reserved)

    def take_cut_ahead(self) -> list[NPC]:
        """G4-8: who cut in ahead of the player since last asked."""
        found, self.cut_ahead = self.cut_ahead, []
        return found

    def take_player_notices(self) -> list[str]:
        """What NPCs did to the player since last asked (for messages)."""
        notices = list(self._player_notices)
        self._player_notices.clear()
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
        trip = self.new_trip()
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
        return self.arrivals.stopped

    def stop_arrivals(self) -> None:
        """No more NPCs set off for this restroom."""
        self.arrivals.stop()

    def place_in_stall(self, stall: Stall, stay_s: float) -> NPCTrip:
        """A new NPC inside ``stall``, coming out after ``stay_s`` seconds."""
        trip = self._occupy(stall)
        trip.npc.begin_stall_use(stay_s)
        self._try_lock(trip)
        return trip

    def place_in_line(self, stall: Stall, count: int) -> list[NPCTrip]:
        """``count`` new NPCs standing in line for ``stall``, behind whoever
        is in it already."""
        queue = self.lines.queue_for(stall)
        trips = []
        for _ in range(count):
            trip = self.new_trip()
            index = queue.join(trip.npc)
            trip.queue = queue
            trip.npc.place(self.restroom_id, queue.spot(index))
            trip.enter(TripPhase.QUEUED)
            trips.append(trip)
        return trips

    def send_out_from(self, point: Point, class_number: int | None = None) -> NPCTrip:
        """A new NPC at ``point`` in the restroom, on its way out and back
        to its classroom (``class_number``, or one drawn as usual)."""
        trip = self.new_trip()
        if class_number is not None:
            trip.class_number = class_number
        trip.npc.place(self.restroom_id, point)
        self._head_for_exit(trip)
        return trip

    def send_in(self) -> NPCTrip | None:
        """A new NPC just outside this restroom, about to walk in; None while
        that cannot be (someone stands there: try again later)."""
        return self.outside.send_in()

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
        self.line_walking.forget_the_gone()
        for trip in self._trips:
            trip.walker.faces = self.line_walking.crab_facing(trip)
        self._is_reserved = is_reserved
        self._move_trips(dt, is_reserved, bodies)
        self.lines.note_who_stands_in_line()
        self.outside.after_update()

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
        if self.arrivals.due(dt):
            self._set_off()
            self.arrivals.draw_next(self._elapsed_s)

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

    # --- G4-5b: cleared out ----------------------------------------------------

    def clear_out(self) -> None:
        """G4-5b (the user): the player hiding in one of its stalls near the
        bell, everyone leaves but those in the stalls (ENTERING, USING,
        OPENING_TO_LEAVE, STEPPING_OUT: they go on as ever); those in line,
        on their way to a stall or at its door go out, and for the rest of
        the break nobody else comes in (those on their way turn back at the
        door, ``_arrive``)."""
        if self.cleared:
            return
        self.cleared = True
        self.arrivals.stop()
        for trip in list(self._trips):
            phase = trip.phase
            if phase is TripPhase.TO_RESTROOM and trip.npc.location != self.restroom_id:
                continue  # (not in yet)
            if phase is TripPhase.QUEUED and trip.queue is not None:
                trip.queue.remove(trip.npc)
            elif phase is TripPhase.OPENING_DOOR and trip.stall is not None:
                self._stall_manager.leave_stall(trip.npc, trip.stall)
            elif phase not in (TripPhase.TO_RESTROOM, TripPhase.TO_STALL):
                continue
            trip.queue, trip.stall, trip.has_turn = None, None, False
            trip.paused_at, trip.door_pause_s = None, 0.0
            self._head_for_exit(trip)

    # --- Getting past a line (07B-3a) ----------------------------------------

    def place_if_free(self, trip: NPCTrip, location: str, point: Point) -> bool:
        """Step through a door to ``point``, unless someone stands there."""
        if self._bodies is not None and not self._bodies.is_free(
            location, body_at(point)
        ):
            return False
        trip.npc.place(location, point)
        return True

    # --- Trip steps ---------------------------------------------------------

    def _advance(self, trip: NPCTrip, dt: float, is_reserved: StallFilter) -> None:
        if self.outside.skips(trip):
            return
        self._steps[trip.phase](trip, dt, is_reserved)

    def _step_to_restroom(
        self, trip: NPCTrip, dt: float, is_reserved: StallFilter
    ) -> None:
        if not self.outside.on_the_way(trip, dt):
            return
        if trip.npc.location is None:
            self.outside.set_off(trip)
        elif trip.npc.location == self.restroom_id:
            # R1d-3b: in through the way in (``_arrive``); the stalls are
            # seen at its end. (In the real restrooms nobody is in here yet.)
            if trip.walk(dt, self._bodies):
                self._head_for_a_stall(trip, is_reserved)
        elif trip.walk(dt, self._bodies) and self.outside.place(
            trip, self.restroom_id, self._ways.entry
        ):
            self._arrive(trip, is_reserved)

    def _arrive(self, trip: NPCTrip, is_reserved: StallFilter) -> None:
        """In at the entry: round the wall to the look point first (the
        stalls cannot be seen before). G4-5b: cleared out, straight out
        again."""
        if self.cleared:
            self._head_for_exit(trip)
            return
        trip.waypoints = self.routes.way_in()

    def _step_queued(self, trip: NPCTrip, dt: float, is_reserved: StallFilter) -> None:
        self.line_walking.fall_in_as_standing(trip)
        self.line_walking.walk_up_to_the_line(trip)
        self._wait_in_line(trip, dt, is_reserved)

    def _step_to_stall(self, trip: NPCTrip, dt: float, is_reserved: StallFilter) -> None:
        if trip.paused_at is not None:  # B8: at the door it pushed, a moment
            if trip.paused_at is not trip.stall:  # (sent elsewhere meanwhile)
                trip.paused_at, trip.door_pause_s = None, 0.0
            else:
                trip.door_pause_s -= dt
                if trip.door_pause_s <= 0:
                    trip.paused_at, trip.door_pause_s = None, 0.0
                    self._found_taken(trip, trip.stall, is_reserved)
                return
        if self.line_walking.must_wait_to_cross(trip, self._bodies):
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
            stall = trip.stall
            assert stall is not None
            if stall.clogged:  # B3-1: seen only from in here
                self._find_clogged(trip)
                return
            self._begin_use(trip)

    def _step_using(self, trip: NPCTrip, dt: float, is_reserved: StallFilter) -> None:
        npc = trip.npc
        npc.update_behavior(dt)
        self._try_lock(trip)
        self._lock_again(trip, dt)
        if npc.is_done_using:
            if self.on_used is not None and trip.stall is not None:
                place = self.lines.player_place()
                self.on_used(trip.stall, place is not None and place[0] is trip.stall)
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
        if stall is not None and self.lines.queue_for(stall).squeezed:
            row = stall.queue_line
            assert row is not None
            door = stall.interaction_point
            out = self.routes.just_out_of(row, door)
            here = (trip.npc.position.x, trip.npc.position.y)
            if trip.waypoints == [door] and row.along(here) <= row.along(out):
                trip.waypoints = [out]
        if trip.walk(dt, self._bodies, may_detour=False):
            self._vacate(trip)
            if trip.out_of_clogged:  # B3-1: another stall, or the way out
                trip.out_of_clogged = False
                self._head_for_a_stall(trip, is_reserved)
                return
            self._head_for_exit(trip)

    def _step_to_exit(self, trip: NPCTrip, dt: float, is_reserved: StallFilter) -> None:
        """Out of the restroom's exit: outside's from there."""
        if trip.walk(dt, self._bodies):
            self.outside.out(trip)

    def _step_to_classroom(
        self, trip: NPCTrip, dt: float, is_reserved: StallFilter
    ) -> None:
        self.outside.step_home(trip, dt)

    def _set_off(self) -> NPCTrip:
        """A new NPC sets off for this restroom (outside's: from where; until
        it can, it is nowhere yet)."""
        trip = self.new_trip()
        self.outside.set_off(trip)
        return trip

    def _head_for_a_stall(self, trip: NPCTrip, is_reserved: StallFilter) -> None:
        """Pick a stall by what can be seen from the aisle.

        A stall seen to be empty (door open, nobody in it) comes first, then
        one that might be free (door shut, nobody waiting: worth a try).
        With neither, line up for one known to be taken; with every line
        full, go back. M5-1: outside may send it elsewhere instead (M5-2c-1:
        or back to class, or have it cut in or wait in line, when_full).
        G4-5b: cleared out, it goes.
        """
        if self.cleared:
            trip.queue = None
            self._head_for_exit(trip)
            return
        choice = self.outside.when_full(trip)
        if isinstance(choice, (GoBackToClass, TryAnotherFloor)):
            self._head_for_exit(trip)
            return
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
            trip.waypoints = self.routes.to_door(_here(trip), stall)
            trip.enter(TripPhase.TO_STALL)
            return

        queue = self._shortest_queue(
            trip, [stall for stall, look in looks.items() if look == "taken"]
        )
        if queue is None:
            # Every line is full: give up and go back.
            self._head_for_exit(trip)
            return
        # (Drawn as ever, for the random numbers after it; M5-2c-1: but at a
        # full restroom the chance event was decided before.)
        cut_in = trip.npc.decides_to_cut_in(self._rng)
        if choice is not None:
            cut_in = isinstance(choice, CutIn)
        index = queue.join(trip.npc, cut_in=cut_in)
        if cut_in and PLAYER in queue.members[index + 1:]:  # G4-8: ahead of the player
            self.cut_ahead.append(trip.npc)
        trip.queue = queue
        trip.waypoints = self.routes.to_line(trip.npc, queue, index, self._bodies)
        trip.enter(TripPhase.QUEUED)

    def _looks(self, trip: NPCTrip, stall: Stall, is_reserved: StallFilter) -> str:
        """How a stall looks to this NPC from the aisle.

        "unusable" (out of order, being cleaned), "taken" (someone is lined
        up, on the way in, seen inside, or the NPC found it so), "empty"
        (door open, nobody in it) or "unknown" (door shut: could be anyone).
        07D-2: someone inside behind the shut door is not seen.
        """
        if stall.availability is not Availability.AVAILABLE or stall in trip.known_clogged:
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
            or len(self.lines.queue_for(stall)) > 0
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
            self.lines.player_position is not None
            and stall.is_inside(self.lines.player_position)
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
            self.lines.queue_for(stall)
            for stall in stalls
            if stall.availability is Availability.AVAILABLE
            and not self.lines.queue_for(stall).is_full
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
        if its_turn and self.line_walking.player_at_door_front(queue, self._bodies):
            # 07B-3a.1: the player (just out of the stall, say) still stands
            # between the line and the door: wait in line until they move,
            # asking them once.
            self.line_walking.wait_for_player(trip, dt)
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
            trip.waypoints = self.routes.to_door(_here(trip), stall)
            trip.enter(TripPhase.TO_STALL)
            if not self.line_walking.must_wait_to_cross(trip, self._bodies):
                trip.walk(dt, self._bodies)
            return
        if trip.waypoints:
            # Still on the way to the line.
            trip.walk(dt, self._bodies)
            return
        self.line_walking.move_up(trip, queue, index, dt, self._bodies)

    def _reach_door(self, trip: NPCTrip, is_reserved: StallFilter) -> None:
        stall = trip.stall
        assert stall is not None
        if not trip.has_turn:
            tried = self._try_door(trip, stall, is_reserved)
            if tried != "free":
                # B8 (the user): it stands there a moment before it goes on.
                trip.known_taken.add(stall)
                trip.paused_at, trip.door_pause_s = stall, door_pause(trip.npc, stall, tried)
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
        queue = self.lines.queue_for(stall)
        usable = stall.availability is Availability.AVAILABLE and not queue.is_full
        if any(len(self.lines.queue_for(other)) > 0 for other in others):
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
            trip.waypoints = self.routes.along_the_doors(here, stall, nearest)
            trip.enter(TripPhase.TO_STALL)
            return
        if usable:
            self._line_up_here(trip, queue)
            return
        self._head_for_a_stall(trip, is_reserved)

    def _try_door(self, trip: NPCTrip, stall: Stall, is_reserved: StallFilter) -> str:
        """Push the door of a stall that might be free: "free" if it is,
        "locked" if it does not give, "opened" if it swung open on a stall
        not to be had.

        A locked door does not give. An unlocked one swings open on whoever
        is inside (an NPC reacts; a hidden player is told), and the NPC backs
        off. Only an empty stall lets the NPC in.
        """
        if stall.lock_state is LockState.LOCKED:
            return "locked"
        if stall.occupant is None and not is_reserved(stall):
            return "free"
        stall.push_door()
        if self.lines.player_position is not None and stall.is_inside(self.lines.player_position):
            self._player_notices.append("有人推開了門！")
        return "opened"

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
        npc.door_pushed_open, trip.shut_s = False, 0.0  # (B8: pushed on its way in: not yet its own)
        trip.lock_pending = npc.decides_to_lock(self._rng)
        trip.enter(TripPhase.USING)

    @staticmethod
    def _find_clogged(trip: NPCTrip) -> None:
        """B3-1: in a stall whose toilet is clogged, an NPC knows it now
        (nobody else does) and walks out again to choose another."""
        stall = trip.stall
        assert stall is not None
        trip.known_clogged.add(stall)
        trip.out_of_clogged = True
        stall.open_door()
        trip.enter(TripPhase.OPENING_TO_LEAVE)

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
    def _lock_again(trip: NPCTrip, dt: float) -> None:
        """B8 (the user): one that had not locked its door, pushed open on
        it, locks it RELOCK_AFTER_S after it has shut again."""
        npc, stall = trip.npc, trip.stall
        if not npc.door_pushed_open or stall is None:
            return
        if stall.lock_state is LockState.LOCKED:
            npc.door_pushed_open, trip.shut_s = False, 0.0
            return
        if stall.door_state is not DoorState.CLOSED:
            trip.shut_s = 0.0
            return
        trip.shut_s += dt
        if trip.shut_s >= RELOCK_AFTER_S:
            stall.lock_door()
            npc.door_pushed_open, trip.shut_s = False, 0.0

    @staticmethod
    def _start_leaving(trip: NPCTrip) -> None:
        stall = trip.stall
        assert stall is not None
        trip.lock_pending = False
        trip.npc.door_pushed_open, trip.shut_s = False, 0.0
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
        trip.waypoints = self.routes.out(_here(trip))
        trip.enter(TripPhase.TO_EXIT)

    # --- The lanes ------------------------------------------------------------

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
            and len(self.lines.queue_for(stall)) == 0
            and self._still_free(stall, is_reserved)
            and stall.door_state is DoorState.CLOSED
            and not stall.clogged  # B3-1: nobody is found in one at the bell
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

    def new_trip(self) -> NPCTrip:
        """A new NPC's trip, nowhere yet."""
        npc, class_number = self.arrivals.new_person()
        return self.trip_for(npc, class_number)

    def trip_for(self, npc: NPC, class_number: int) -> NPCTrip:
        """``npc``'s trip to this restroom (M5-3c: one from outside, none of
        Arrivals' random numbers drawn), nowhere yet."""
        trip = NPCTrip(npc, class_number, self.outside.walker_for(npc))
        self._trips.append(trip)
        if self._bodies is not None:
            self._bodies.include(npc)
        walker = trip.walker
        assert isinstance(walker, RoutingWalker)
        walker.heading_on = lambda: self._beyond_route(trip)
        walker.instead_of_end = lambda: self._other_look_spot(trip)
        self.outside.took_on(trip)
        return trip

    # --- R1d-3b/3c: the lines joined from their tails, the player in them ----------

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

    def _line_up_here(self, trip: NPCTrip, queue: StallQueue) -> None:
        trip.stall = None
        trip.has_turn = False
        index = queue.join(trip.npc)
        trip.queue = queue
        trip.waypoints = self.routes.to_line(trip.npc, queue, index, self._bodies)
        trip.enter(TripPhase.QUEUED)
