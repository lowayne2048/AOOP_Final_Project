"""NPC traffic of one restroom on a floor of the big map (M4).

Inside the restroom everything is TailJoinTraffic's (V5). The floor is one
map, so nobody is put from one place into another: an NPC walks through the
entrance, and only its ``location`` changes there, from the hallway's to
the restroom's (which rules it goes by; Bodies' ``spaces`` says that both
are parts of the same floor, where everyone is in everyone's way).

M4-2: an NPC comes from a seat of its class and goes back to it
(classroom_ways: the ways through the classrooms and along the hallway,
shared by both restrooms of the floor). It stands up
only while the player does not see that seat: one who would be seen setting
off comes from another class instead.

M4-4 (classmates): in the player's class those who go are the pupils sitting
there, of the NPC's gender and personality, seen or not; it takes them a
moment to get up (GET_UP_S), and the chair is empty until they are back.
Back at its seat everyone sits down: the trip ends there. A classroom door is walked one way at a time.
"""

from __future__ import annotations

import math
from collections.abc import Iterator, Mapping
from random import Random

import pygame

from body_shape import Body
from classmates import GET_UP_S
from classroom_ways import LANE_SPREAD, FloorWays, Gate, Seat, seat_order
from floor_plan import FloorRestroom
from floor_walker import FloorWalker
from map_data import Point
from npc import NPC
from npc_trip import NPCTrip, TripPhase
from npc_walker import NPCWalker
from restroom_traffic import StallFilter
from routing_walker import STANDING_S
from stall_manager import StallManager
from tail_join_traffic import TailJoinTraffic
from traffic_settings import TrafficSettings

# How near a classroom door's first route point an NPC asks for its turn.
GATE_REACH = {"out": 40, "in": 60}
# Held up this near its seat (someone stands there): near enough.
SEAT_REACH = NPC.SIZE


class DoorTurns:
    """Who is walking through each classroom door of a floor, one way at a
    time (M4-2); shared by the traffic of both restrooms."""

    def __init__(self, gates: Mapping[Point, tuple[Gate, str]]) -> None:
        self._gates = gates
        self._walking: dict[Gate, dict[NPCTrip, str]] = {}

    def _next(self, trip: NPCTrip) -> tuple[Gate, str] | None:
        return self._gates.get(trip.waypoints[0]) if trip.waypoints else None

    def may_walk(self, trip: NPCTrip) -> bool:
        """Whether ``trip`` may walk on: False where it must wait for
        people coming through the door towards it."""
        ahead = self._next(trip)
        if ahead is None:
            return True
        gate, way = ahead
        walking = self._walking.setdefault(gate, {})
        for other, theirs in list(walking.items()):
            if other.npc.location is None or self._next(other) != (gate, theirs):
                del walking[other]
        if trip in walking or trip.npc.position.distance_to(trip.waypoints[0]) > GATE_REACH[way]:
            return True
        if any(theirs != way for theirs in walking.values()):
            return False
        walking[trip] = way
        return True


class FloorTraffic(TailJoinTraffic):
    """TailJoinTraffic for ``restroom``, its NPCs walking to it from their
    classrooms and back."""

    def __init__(
        self,
        restroom: FloorRestroom,
        stall_manager: StallManager,
        rng: Random,
        settings: TrafficSettings,
        *,
        bodies: Mapping[str, Body],
        speed_scale: float,
        ways: FloorWays,
        turns: DoorTurns,
    ) -> None:
        self._restroom = restroom
        self._floor = ways
        self._turns = turns
        # Where everyone out of their seat sits, and the line in the
        # hallway's lanes each keeps to (px from its middle).
        self._seats: dict[NPCTrip, Seat] = {}
        self._lines: dict[NPCTrip, float] = {}
        self._rising: dict[NPCTrip, float] = {}  # for how long they have been getting up
        layout = restroom.map.npc_layout
        assert layout is not None
        super().__init__(
            stall_manager, rng, settings, layout=layout, bodies=bodies, speed_scale=speed_scale
        )

    def _walker_for(self, npc: NPC) -> NPCWalker:
        return FloorWalker(npc, self.router, self._floor.ground)

    def _new_trip(self) -> NPCTrip:
        trip = super()._new_trip()
        walker = trip.walker
        assert isinstance(walker, FloorWalker)
        walker.other_route = lambda blocker: self._other_route(trip, blocker)
        self._lines[trip] = self._own_random(trip).uniform(-LANE_SPREAD, LANE_SPREAD)
        return trip

    @staticmethod
    def _own_random(trip: NPCTrip) -> Random:
        return seat_order(trip.npc.npc_id, trip.npc.walk_speed)

    def _place_if_free(self, trip: NPCTrip, location: str, point: Point) -> bool:
        """On through the entrance: it walked there, so nothing moves. Only
        someone who was nowhere yet is put at ``point``."""
        if trip.npc.location is None:
            return super()._place_if_free(trip, location, point)
        trip.npc.location = location
        return True

    def seat_of(self, trip: NPCTrip) -> Seat | None:
        return self._seats.get(trip)

    # --- From a seat to the restroom ------------------------------------------------

    def _set_off(self) -> NPCTrip:
        trip = self._new_trip()
        self._step_out_of_classroom(trip)
        return trip

    def _step_out_of_classroom(self, trip: NPCTrip) -> bool:
        """Up from a seat the player does not see, of its class or else of
        another; with none, it stays seated for now. A classmate of the
        player's may be seen."""
        for seat in self._seats_to_try(trip, leaving=True):
            mate = self._floor.seated.get(seat)
            if mate is None and self._floor.sees(seat.spot):
                continue
            route = self._route_out(trip, seat.spot, self._standing(trip))
            if route is None or not self._place_if_free(trip, self.hallway, seat.spot):
                continue
            trip.npc.face((0, -1))
            trip.waypoints = route
            trip.class_number = seat.class_number
            self._sit(trip, seat)
            if mate is not None:
                del self._floor.seated[seat]
                trip.npc.looks_like = mate
                self._rising[trip] = 0.0
            return True
        return False

    def getting_up(self) -> dict[NPC, tuple[Seat, float]]:
        """Who is getting up, from where, for how long already."""
        return {trip.npc: (self._seats[trip], since) for trip, since in self._rising.items()}

    def _seats_to_try(self, trip: NPCTrip, leaving: bool = False) -> Iterator[Seat]:
        """One free seat of its class, one of every other; then the rest.
        ``leaving``: in the player's class, those someone like it sits in."""
        order = self._own_random(trip)
        others = [number for number in self._floor.classrooms if number != trip.class_number]
        order.shuffle(others)
        rest = []
        for number in (trip.class_number, *others):
            if leaving and number == self._floor.home:
                seats = [
                    seat
                    for seat, mate in self._floor.seated.items()
                    if seat.class_number == number and type(mate) is type(trip.npc)
                ]
            else:
                seats = self._floor.free_seats(number)
            order.shuffle(seats)
            yield from seats[:1]
            rest += seats[1:]
        yield from rest

    def _sit(self, trip: NPCTrip, seat: Seat) -> None:
        self._seats[trip] = seat
        self._floor.taken.add(seat)

    def _route_out(self, trip: NPCTrip, here: Point, standing: list[pygame.Rect]) -> list[Point] | None:
        route = self._floor.way_out(here, self._restroom.outside_in, self._lines[trip], standing, trip.npc.body)
        return None if route is None else [*route, self._ways.entry]

    def send_in(self) -> NPCTrip | None:
        trip = self._new_trip()
        if not self._place_if_free(trip, self.hallway, self._restroom.outside_in):
            self._trips.remove(trip)
            return None
        trip.waypoints = [self._ways.entry]
        return trip

    def update(self, dt: float, *args, **kwargs) -> None:
        super().update(dt, *args, **kwargs)
        self._floor.let_go()

    def _step_to_restroom(self, trip: NPCTrip, dt: float, is_reserved: StallFilter) -> None:
        if trip in self._rising:
            self._rising[trip] += dt
            if self._rising[trip] < GET_UP_S:
                trip.walker.wait()  # type: ignore[attr-defined]
                return
            del self._rising[trip]
        if trip.npc.location != self.hallway or self._may_walk(trip):
            super()._step_to_restroom(trip, dt, is_reserved)

    def _may_walk(self, trip: NPCTrip) -> bool:
        if self._turns.may_walk(trip):
            return True
        trip.walker.wait()  # type: ignore[attr-defined]
        return False

    # --- And back -------------------------------------------------------------------

    def _step_to_exit(self, trip: NPCTrip, dt: float, is_reserved: StallFilter) -> None:
        if trip.walk(dt, self._bodies):
            trip.npc.location = self.hallway
            if trip not in self._seats:
                # (Here since the bell: never seen coming from anywhere.)
                self._sit(trip, next(self._seats_to_try(trip)))
            outside = self._restroom.outside_out
            route = self._route_home(trip, outside, self._standing(trip))
            if route is None:
                route = self._route_home(trip, outside, [])
                assert route is not None
            trip.waypoints = [outside, *route]
            trip.enter(TripPhase.TO_CLASSROOM)

    def _route_home(self, trip: NPCTrip, here: Point, standing: list[pygame.Rect]) -> list[Point] | None:
        return self._floor.way_home(here, self._seats[trip], self._lines[trip], standing, trip.npc.body)

    def _step_to_classroom(self, trip: NPCTrip, dt: float, is_reserved: StallFilter) -> None:
        if not self._may_walk(trip):
            return
        if trip.walk(dt, self._bodies) or self._at_seat(trip):
            trip.waypoints = []
            trip.npc.location = None
            self._trips.remove(trip)
            self._floor.sit_down(self._seats.pop(trip), trip.npc)
            del self._lines[trip]

    def _at_seat(self, trip: NPCTrip) -> bool:
        """Held up right at its seat, someone standing there."""
        return (
            trip.walker.blocked_s > 0
            and len(trip.waypoints) == 1
            and math.dist(trip.npc.position, trip.waypoints[0]) <= SEAT_REACH
        )

    # --- Held up --------------------------------------------------------------------

    def _standing(self, trip: NPCTrip, blocker: object | None = None) -> list[pygame.Rect]:
        """The bodies of those on this floor whom ``trip`` had better not
        count on moving: the player, ``blocker``, anyone who has stood still
        for a while."""
        bodies = self._bodies
        if bodies is None:
            return []
        mine = trip.npc.rect
        player = bodies.player_rect_at(self.hallway)
        rects = [] if player is None else [player]
        rects += [
            npc.rect
            for npc in bodies.npcs_at(self.hallway)
            if npc is not trip.npc and (npc is blocker or bodies.still_s_of(npc) >= STANDING_S)
        ]
        if trip.npc.location is None:
            return rects
        return [rect for rect in rects if not rect.colliderect(mine)]

    def _other_route(self, trip: NPCTrip, blocker: object | None) -> list[Point] | None:
        """From where ``trip`` stands on to where it is going, clear of
        everyone standing about."""
        here = (trip.npc.position.x, trip.npc.position.y)
        standing = self._standing(trip, blocker)
        if trip.phase is TripPhase.TO_RESTROOM:
            return self._route_out(trip, here, standing)
        if trip.phase is TripPhase.TO_CLASSROOM:
            return self._route_home(trip, here, standing)
        return None


__all__ = ["DoorTurns", "FloorTraffic"]
