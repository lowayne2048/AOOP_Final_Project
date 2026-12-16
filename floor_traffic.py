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
Back at its seat everyone sits down: the trip ends there.

M5-1: someone who comes in to find two or more in every line may walk on to
a restroom of their gender a floor up or down (once; floor_stairs). The trip
is that restroom's while it is there, and comes back to this one, which holds
its seat, for the way home. A classroom door is walked one way at a time.
"""

from __future__ import annotations

import math
from collections.abc import Iterator, Mapping
from random import Random

import pygame

from body_shape import Body
from classmates import GET_UP_S
from classroom_ways import LANE_SPREAD, FloorGround, FloorWays, Gate, Seat, seat_order
from floor_plan import STAIR_WIDTH, FloorRestroom
from floor_stairs import stair_way
from floor_walker import FloorWalker
from map_data import FLOORS, Point, floor_of, hallway_id, restroom_id, restroom_kind
from npc import NPC, DelinquentPersonality, LonerPersonality
from npc_trip import NPCTrip, TripPhase
from npc_walker import NPCWalker
from restroom_traffic import StallFilter
from stall import Availability
from routing_walker import STANDING_S
from stall_manager import StallManager
from tail_join_traffic import TailJoinTraffic
from traffic_settings import TrafficSettings

# How near a classroom door's first route point an NPC asks for its turn.
GATE_REACH = {"out": 40, "in": 60}
# Held up this near its seat (someone stands there): near enough.
SEAT_REACH = NPC.SIZE
# M5-1 (the user): with this many in every line, the chance of trying a floor
# up or down instead.
LONG_LINE = 2
CHANCE_OF_MOVING = 0.5
CHANCE_BY_MANNER = {DelinquentPersonality: 0.7, LonerPersonality: 0.3}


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
        # M5-1: the traffic of this restroom's gender on every other floor;
        # whoever is here from one of them; who means to go to which; who is
        # on a staircase, to which floor; and who has moved once already.
        self.other_floors: Mapping[int, FloorTraffic] = {}
        self.other_grounds: Mapping[int, FloorGround] = {}
        self._visitors: dict[NPCTrip, FloorTraffic] = {}
        self._moving_to: dict[NPCTrip, int] = {}
        self._climbing: dict[NPCTrip, tuple[int, float]] = {}
        self._moved: set[NPCTrip] = set()
        self._stepped: set[NPCTrip] = set()  # handed over, and moved this frame already
        self._floor_number = floor_of(restroom.room_id)
        layout = restroom.map.npc_layout
        assert layout is not None
        super().__init__(
            stall_manager, rng, settings, layout=layout, bodies=bodies, speed_scale=speed_scale
        )

    def _walker_for(self, npc: NPC) -> NPCWalker:
        return FloorWalker(npc, self.router, self._floor.ground)

    def _new_trip(self) -> NPCTrip:
        trip = super()._new_trip()
        self._take_on(trip, trip.walker)
        self._lines[trip] = self._own_random(trip).uniform(-LANE_SPREAD, LANE_SPREAD)
        return trip

    def _take_on(self, trip: NPCTrip, walker: NPCWalker) -> None:
        assert isinstance(walker, FloorWalker)
        trip.walker = walker
        walker.other_route = lambda blocker: self._other_route(trip, blocker)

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

    def _advance(self, trip: NPCTrip, dt: float, is_reserved: StallFilter) -> None:
        if trip in self._stepped:
            self._stepped.discard(trip)
        else:
            super()._advance(trip, dt, is_reserved)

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
        self._climb(trip)
        if trip.npc.location != self.hallway or self._may_walk(trip):
            super()._step_to_restroom(trip, dt, is_reserved)

    # --- M5-1: to another floor -----------------------------------------------------

    def _head_for_a_stall(self, trip: NPCTrip, is_reserved: StallFilter) -> None:
        if self._try_elsewhere(trip):
            self._head_for_exit(trip)
        else:
            super()._head_for_a_stall(trip, is_reserved)

    def _try_elsewhere(self, trip: NPCTrip) -> bool:
        """Whether, just in and seeing how long every line is, ``trip``
        means to go a floor up or down."""
        if (
            trip.phase is not TripPhase.TO_RESTROOM
            or trip.npc.location != self.restroom_id
            or trip in self._moved
            or trip in self._visitors
            or not self.other_floors
        ):
            return False
        lines = [
            queue
            for stall, queue in self._queues.items()
            if stall.availability is Availability.AVAILABLE
        ]
        if not lines or any(len(queue) < LONG_LINE for queue in lines):
            return False
        self._moved.add(trip)
        random = Random(f"floor {trip.npc.npc_id} {trip.npc.walk_speed}")
        chance = next(
            (share for manner, share in CHANCE_BY_MANNER.items() if isinstance(trip.npc, manner)),
            CHANCE_OF_MOVING,
        )
        if random.random() >= chance:
            return False
        near = [floor for floor in self.other_floors if abs(floor - self._floor_number) == 1]
        self._moving_to[trip] = random.choice(near)
        return True

    def _stair_route(self, here: Point, start: int, end: int, line: float) -> tuple[list[Point], float, Point]:
        """From ``here`` in the hallway up (or down) a floor by the nearest
        staircase: the way, the middle of its landing (x), and where it comes
        out into the hallway."""
        stairs = min(self._restroom.stairwells, key=lambda r: abs(r[0] + r[2] / 2 - here[0]))
        first, second = stair_way(stairs, end > start)
        foot = (first[0][0], self._floor.hallway_top)
        out = (second[-1][0], self._floor.hallway_top)
        to_foot = self._floor.along_the_hallway(here, foot, line)
        return [*to_foot, *first, *second, out], first[-1][0], out

    def _climb(self, trip: NPCTrip) -> None:
        """Past the middle of the landing: on the next floor."""
        going = self._climbing.get(trip)
        if going is None:
            return
        floor, middle = going
        x, y = trip.npc.position
        stairs = self._restroom.stairwells[0]
        # Only on a landing, at the back of the staircase it climbs.
        if abs(x - middle) > STAIR_WIDTH / 2 or y > stairs[1] + stairs[3] / 2:
            return
        # (Up and down alike they cross it from the first flight's side.)
        started_left = floor > floor_of_hallway(trip.npc.location)
        if (trip.npc.position.x >= middle) == started_left:
            trip.npc.location = hallway_id(floor)
            walker = trip.walker
            assert isinstance(walker, FloorWalker)
            walker.stand_on(self.other_grounds[floor])
            del self._climbing[trip]

    def _go_to_another_floor(self, trip: NPCTrip) -> None:
        floor = self._moving_to.pop(trip)
        there = self.other_floors[floor]
        line = self._lines[trip]
        if trip not in self._seats:
            self._sit(trip, next(self._seats_to_try(trip)))
        here = self._restroom.outside_out
        way, middle, out = self._stair_route(here, self._floor_number, floor, line)
        rest = self._floor.along_the_hallway(out, there._restroom.outside_in, line)
        trip.npc.location = self.hallway
        trip.enter(TripPhase.TO_RESTROOM)
        self._hand_over(trip, there)
        there._visitors[trip] = self
        there._lines[trip] = line
        there._climbing[trip] = (floor, middle)
        trip.waypoints = [here, *way, *rest[1:], there._ways.entry]

    def _go_home(self, trip: NPCTrip) -> None:
        home = self._visitors.pop(trip)
        del self._lines[trip]
        here = self._restroom.outside_out
        line = home._lines[trip]
        way, middle, out = self._stair_route(here, self._floor_number, home._floor_number, line)
        rest = home._route_home(trip, out, [])
        assert rest is not None
        trip.npc.location = self.hallway
        trip.enter(TripPhase.TO_CLASSROOM)
        self._hand_over(trip, home)
        home._climbing[trip] = (home._floor_number, middle)
        trip.waypoints = [here, *way, *rest]

    def _hand_over(self, trip: NPCTrip, to: FloorTraffic) -> None:
        """``trip`` is ``to``'s from now on, walking by its rules."""
        self._trips.remove(trip)
        if to.elapsed_s == self.elapsed_s:  # (not updated yet this frame)
            to._stepped.add(trip)
        to._trips.append(trip)
        walker = to._walker_for(trip.npc)
        to._take_on(trip, walker)
        assert isinstance(walker, FloorWalker)
        walker.stand_on(self._ground_of(trip))

    def _ground_of(self, trip: NPCTrip):
        return self.other_grounds[floor_of_hallway(trip.npc.location)]

    def _may_walk(self, trip: NPCTrip) -> bool:
        if self._turns.may_walk(trip):
            return True
        trip.walker.wait()  # type: ignore[attr-defined]
        return False

    # --- And back -------------------------------------------------------------------

    def _step_to_exit(self, trip: NPCTrip, dt: float, is_reserved: StallFilter) -> None:
        if trip.walk(dt, self._bodies):
            if trip in self._moving_to:
                self._go_to_another_floor(trip)
                return
            if trip in self._visitors:
                self._go_home(trip)
                return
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
        self._climb(trip)
        if not self._may_walk(trip):
            return
        if trip.walk(dt, self._bodies) or self._at_seat(trip):
            trip.waypoints = []
            trip.npc.location = None
            self._trips.remove(trip)
            self._floor.sit_down(self._seats.pop(trip), trip.npc)
            del self._lines[trip]
            self._moved.discard(trip)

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
        if trip in self._climbing:
            return None  # (there is one way up and down)
        here = (trip.npc.position.x, trip.npc.position.y)
        standing = self._standing(trip, blocker)
        if trip.phase is TripPhase.TO_RESTROOM:
            return self._route_out(trip, here, standing)
        if trip.phase is TripPhase.TO_CLASSROOM:
            return self._route_home(trip, here, standing)
        return None


def floor_of_hallway(location: str | None) -> int:
    return next(floor for floor in FLOORS if hallway_id(floor) == location)


__all__ = ["DoorTurns", "FloorTraffic"]
