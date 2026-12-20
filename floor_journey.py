"""Where the NPCs of a restroom on the big map come from and go to (M4;
RF-3c: from FloorTraffic, a RestroomTraffic subclass, to an Outside
strategy its traffic has).

Inside the restroom everything is RestroomTraffic's (V5). The floor is one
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

M5-2a (class_roster): everyone who walks is a pupil of a class, the walking
NPC's ``looks_like``: one of its kind still at their desk sets off (none left
on the floor: nobody does), and goes once. Those in a restroom at the bell
were out of their rooms then, and are taken from those.

M5-1: someone who comes in to find two or more in every line may walk on to
a restroom of their gender a floor up or down (once; floor_stairs). The trip
is that restroom's while it is there, and comes back to this one, which holds
its seat, for the way home. A classroom door is walked one way at a time.

M5-2b (restroom_choice): setting off, someone may make for the nearest
restroom of their gender instead, a floor up or down (stairs included in how
far it is). Out of the classroom door they are that restroom's, as in M5-1.

M5-2c-1: who finds every line long decides by restroom_choice.when_full (in
place of M5-1's chances by personality): cut in, go back to class, wait, or
go to another floor's, two floors off too (1F's and 3F's are on the same
side), up or down two flights then.

M5-2c-2: each restroom one comes to full is judged again, by what the pupil
remembers seeing at the others (``memory``, shared by the whole school);
one's own floor's is one of them. Moving on from a restroom one came to from
another floor, one's seat stays with one's own; back at one's own floor's,
one is its traffic's as before. ``max_moves`` moves at most.

M5-2c-3: on the stairs nobody reroutes (there is one way up and down); one
who stepped aside off the line of the stairs and walks into a wall steps
back onto the stretch it is walking first (``_stair_ways``).
"""

from __future__ import annotations

import math
from collections import Counter
from collections.abc import Callable, Iterator, Mapping
from itertools import pairwise
from random import Random

import pygame

from class_roster import Whereabouts, pupil_code
from classmates import GET_UP_S
from classroom_ways import LANE_SPREAD, FloorGround, FloorWays, Gate, Seat, seat_order
from floor_plan import STAIR_WIDTH, FloorRestroom
from floor_stairs import stair_way
from floor_walker import FloorWalker
from map_data import FLOORS, Point, RectData, floor_of, hallway_id, restroom_id
from npc import NPC
from npc_trip import NPCTrip, TripPhase
from npc_walker import NPCWalker
import restroom_choice
from restroom_choice import Motives, RestroomMemory, TryAnotherFloor, WhenFull, pick_for, wait_there_s, when_full
from restroom_outside import Outside
from routing_walker import STANDING_S
from stall import Availability

# How near a classroom door's first route point an NPC asks for its turn.
GATE_REACH = {"out": 40, "in": 60}
# M5-2c-1.1: this near the exit just walked out of, still in its doorway.
DOORWAY_REACH = 60
# M5-2c-3: this far off the stretch of its way to the stairs it is walking,
# one who walks into a wall steps back onto it.
BACK_ON_THE_WAY_PX = 4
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


class FloorJourney(Outside):
    """The outside of ``restroom`` on the big map: its NPCs walk to it from
    their classrooms and back."""

    def __init__(
        self,
        restroom: FloorRestroom,
        *,
        ways: FloorWays,
        turns: DoorTurns,
    ) -> None:
        self._restroom = restroom
        self._floor = ways
        self._turns = turns
        # Where everyone out of their seat sits, and the line in the
        # hallway's lanes each keeps to (px from its middle).
        self._seats: dict[NPCTrip, Seat] = {}
        self._lanes: dict[NPCTrip, float] = {}
        self._rising: dict[NPCTrip, float] = {}  # for how long they have been getting up
        # M5-1: the traffic of this restroom's gender on every other floor;
        # whoever is here from one of them; who means to go to which; who is
        # on a staircase: each floor it comes onto, and the middle of the
        # landing where (M5-2c-1: two, two floors off), and who is to step
        # off a landing before the next counts; and who has found this
        # restroom full already.
        self.other_floors: Mapping[int, FloorJourney] = {}
        self.other_grounds: Mapping[int, FloorGround] = {}
        self._visitors: dict[NPCTrip, FloorJourney] = {}
        self._moving_to: dict[NPCTrip, int] = {}
        self._climbing: dict[NPCTrip, list[tuple[int, float]]] = {}
        self._off_the_landing: set[NPCTrip] = set()
        # M5-2c-1.1: the exit of the restroom each has just walked out of,
        # while still in its doorway.
        self._exits: dict[NPCTrip, Point] = {}
        # M5-2c-3: the whole way of each on its way up or down the stairs.
        self._stair_ways: dict[NPCTrip, list[Point]] = {}
        self._judged: set[NPCTrip] = set()
        # M5-2c-1 (the debug view): what those who found this restroom full
        # did, and how many of each.
        self.full_choices: dict[NPCTrip, WhenFull] = {}
        self.full_counts: Counter[str] = Counter()
        # M5-2c-2: what everyone saw at the restrooms of its gender (the
        # school's, shared), and (the debug view) how many in line at which
        # floor's each who judged remembered.
        self.memory = RestroomMemory()
        self.full_memory: dict[NPCTrip, dict[int, int]] = {}
        self._stepped: set[NPCTrip] = set()  # handed over, and moved this frame already
        # M5-2b: who set off for another floor's, still in their classroom.
        self._heading: dict[NPCTrip, int] = {}
        # M5-2b.1 (the debug panel): of this floor, how many set off for
        # another floor's restroom, moved on from this one (M5-1), and came
        # from another floor to this one, this break.
        self.sent_straight = 0
        self.sent_on = 0
        self.came_in = 0
        self.sent_again = 0  # M5-2c-2: of sent_on, here from another floor
        self._floor_number = floor_of(restroom.room_id)
        # M5-3c: out of the restroom, whether its pupil goes out of the
        # building now (outings takes the trip, given its seat and the way
        # out of the restroom door) instead of back to class.
        self.going_out: Callable[[NPCTrip, Seat, list[Point]], bool] | None = None

    def walker_for(self, npc: NPC) -> NPCWalker:
        return FloorWalker(npc, self._host.router, self._floor.ground)

    def took_on(self, trip: NPCTrip) -> None:
        self._take_on(trip, trip.walker)
        self._lanes[trip] = self._own_random(trip).uniform(-LANE_SPREAD, LANE_SPREAD)

    def _take_on(self, trip: NPCTrip, walker: NPCWalker) -> None:
        assert isinstance(walker, FloorWalker)
        trip.walker = walker
        walker.other_route = lambda blocker: self._other_route(trip, blocker)

    @staticmethod
    def _own_random(trip: NPCTrip) -> Random:
        return seat_order(trip.npc.npc_id, trip.npc.walk_speed)

    def place(self, trip: NPCTrip, location: str, point: Point) -> bool:
        """On through the entrance: it walked there, so nothing moves. Only
        someone who was nowhere yet is put at ``point``."""
        if trip.npc.location is None:
            return super().place(trip, location, point)
        trip.npc.location = location
        return True

    def seat_of(self, trip: NPCTrip) -> Seat | None:
        return self._seats.get(trip)

    # --- From a seat to the restroom ------------------------------------------------

    def set_off(self, trip: NPCTrip) -> bool:
        """Up from a seat the player does not see, of its class or else of
        another; with none, it stays seated for now. A classmate of the
        player's may be seen. M5-2a: nobody of its kind left at their desk
        on this floor, nobody goes (the trip is dropped)."""
        seats = list(self._seats_to_try(trip, Whereabouts.AT_DESK))
        if not seats:
            self._host.release(trip)
            return False
        return any(self.send(trip, seat) for seat in seats)

    def send(self, trip: NPCTrip, seat: Seat) -> bool:
        """``trip`` walks as the pupil of ``seat`` (at their desk), up from
        it now, unless the player would see someone appear there (False).
        M5-3c: outings sends one this way too."""
        mate = self._floor.seated.get(seat)
        if mate is None and self._floor.sees(seat.spot):
            return False
        self._pick_restroom(trip, seat)
        route = self._route_out(trip, seat.spot, self._standing(trip))
        if route is None or not self.place(trip, self._host.hallway, seat.spot):
            self._heading.pop(trip, None)
            return False
        trip.npc.face((0, -1))
        trip.waypoints = route
        self._claim(trip, seat)
        if mate is not None:
            del self._floor.seated[seat]
            self._rising[trip] = 0.0
        return True

    def dismiss(self, trip: NPCTrip) -> None:
        """M5-3c: ``trip`` (``trip_for``, not sent after all) is nobody's."""
        self._host.release(trip)
        self._lanes.pop(trip, None)

    def take_in(self, trip: NPCTrip, seat: Seat) -> None:
        """M5-3c: ``trip`` (this traffic's already, ``took_on``), the pupil of
        ``seat`` back from outside where it stands in the hallway, makes for
        this restroom; its seat is theirs still (Whereabouts.AWAY)."""
        self._sit(trip, seat)
        trip.npc.location = self._host.hallway
        here = (trip.npc.position.x, trip.npc.position.y)
        trip.waypoints = [
            *self._floor.along_the_hallway(here, self._restroom.outside_in, self._lanes[trip])[1:],
            self._host.ways.entry,
        ]

    def getting_up(self) -> dict[NPC, tuple[Seat, float]]:
        """Who is getting up, from where, for how long already."""
        return {trip.npc: (self._seats[trip], since) for trip, since in self._rising.items()}

    def _seats_to_try(self, trip: NPCTrip, where: Whereabouts, home_too: bool = True) -> Iterator[Seat]:
        """The seats of the pupils of its kind ``where``: one of its class,
        one of every other; then the rest. ``home_too``: the player's class
        as well."""
        order = self._own_random(trip)
        others = [number for number in self._floor.classrooms if number != trip.class_number]
        order.shuffle(others)
        rest = []
        for number in (trip.class_number, *others):
            if not home_too and number == self._floor.home:
                continue
            seats = self._floor.rosters[number].seats(where, type(trip.npc))
            order.shuffle(seats)
            yield from seats[:1]
            rest += seats[1:]
        yield from rest

    def _someone_for(self, trip: NPCTrip) -> Seat:
        """Whose seat ``trip``, here since the bell, goes back to: one of its
        kind out of their room then; else one at their desk where the player
        would not miss them."""
        for where, home_too in ((Whereabouts.OUT, True), (Whereabouts.AT_DESK, False)):
            seat = next(self._seats_to_try(trip, where, home_too), None)
            if seat is not None:
                return seat
        raise RuntimeError(f"nobody of {type(trip.npc).__name__} left on floor {self._floor_number}")

    def here_at_the_bell(self, trip: NPCTrip) -> None:
        """``trip`` was in the restroom when the bell rang: it is one of
        those out of their room then from the start."""
        if trip not in self._seats:
            self._claim(trip, self._someone_for(trip))

    def _claim(self, trip: NPCTrip, seat: Seat) -> None:
        """``trip`` walks as the pupil of ``seat`` from now on."""
        trip.npc.looks_like = self._floor.rosters[seat.class_number].go(seat)
        trip.class_number = seat.class_number
        self._sit(trip, seat)

    def _sit(self, trip: NPCTrip, seat: Seat) -> None:
        self._seats[trip] = seat
        self._floor.taken.add(seat)

    def _route_out(self, trip: NPCTrip, here: Point, standing: list[pygame.Rect]) -> list[Point] | None:
        floor = self._heading.get(trip)
        if floor is not None:
            # (M5-2b: out to the staircase; handed over at the door.)
            stairs = self._stairs_to(here, floor)
            foot = (stair_way(stairs, floor > self._floor_number)[0][0][0], self._floor.hallway_top)
            return self._floor.way_out(here, foot, self._lanes[trip], standing, trip.npc.body)
        route = self._floor.way_out(here, self._restroom.outside_in, self._lanes[trip], standing, trip.npc.body)
        return None if route is None else [*route, self._host.ways.entry]

    # --- M5-2b: which floor's restroom ----------------------------------------------

    def _pick_restroom(self, trip: NPCTrip, seat: Seat) -> None:
        """Whether ``trip``, setting off from ``seat``, makes for another
        floor's restroom (restroom_choice)."""
        motives = Motives.of(pupil_code(self._floor_number, seat), trip.npc.npc_id, trip.npc.walk_speed)
        floor = pick_for(motives).floor(self._floor_number, self.distances(seat.spot[0]))
        if floor == self._floor_number:
            self._heading.pop(trip, None)
        else:
            self._heading[trip] = floor

    def distances(self, x: float) -> dict[int, float]:
        """How far, along the hallway and the stairs, the restroom of this
        floor and of the floor up and down are from ``x`` at the hallway's
        wall (px)."""
        found = {self._floor_number: abs(x - self._restroom.outside_in[0])}
        for floor in self.other_floors:
            if abs(floor - self._floor_number) == 1:
                found[floor] = self._far_to(x, floor)
        return found

    def _far_to(self, x: float, floor: int) -> float:
        """How far ``floor``'s restroom is from ``x`` at the hallway's wall,
        by the stairs (px)."""
        return self._via(self._stairs_to((x, self._floor.hallway_top), floor), floor, x)

    def _stairs_to(self, here: Point, floor: int) -> RectData:
        """The staircase the shortest way from ``here`` to ``floor``'s
        restroom goes by."""
        return min(self._restroom.stairwells, key=lambda stairs: self._via(stairs, floor, here[0]))

    def _via(self, stairs: RectData, floor: int, start: float) -> float:
        """How far it is from ``start`` (x at the hallway's wall) to
        ``floor``'s restroom by ``stairs``, a floor or two up or down."""
        first, second = stair_way(stairs, floor > self._floor_number)
        top = self._floor.hallway_top
        foot, out = (first[0][0], top), (second[-1][0], top)
        climb = sum(math.dist(a, b) for a, b in pairwise([foot, *first, *second, out]))
        turn = sum(math.dist(a, b) for a, b in pairwise(self._floor.along_the_hallway(out, foot, 0)))
        flights = abs(floor - self._floor_number)
        end = self.other_floors[floor]._restroom.outside_in[0]
        return abs(start - foot[0]) + flights * climb + (flights - 1) * turn + abs(out[0] - end)

    def _leave_for(self, trip: NPCTrip) -> None:
        """Out of the classroom, on to the floor ``trip`` set off for: that
        floor's restroom's from now on (as in M5-1)."""
        floor = self._heading.pop(trip)
        there = self.other_floors[floor]
        line = self._lanes[trip]
        here = (trip.npc.position.x, trip.npc.position.y)
        to = there._restroom.outside_in
        way, landings, out = self._stair_route(here, self._floor_number, floor, line, self._stairs_to(here, floor))
        rest = self._floor.along_the_hallway(out, to, line)
        self._hand_over(trip, there)
        there._visitors[trip] = self
        there._lanes[trip] = line
        there._climbing[trip] = landings
        trip.waypoints = [*way[1:], *rest[1:], there._host.ways.entry]
        there._stair_ways[trip] = [here, *trip.waypoints]
        self.sent_straight += 1
        there.came_in += 1

    def send_in(self) -> NPCTrip | None:
        trip = self._host.new_trip()
        if not self.place(trip, self._host.hallway, self._restroom.outside_in):
            self._host.release(trip)
            return None
        trip.waypoints = [self._host.ways.entry]
        return trip

    def skips(self, trip: NPCTrip) -> bool:
        if trip in self._stepped:
            self._stepped.discard(trip)
            return True
        return False

    def after_update(self) -> None:
        self._floor.let_go()

    def on_the_way(self, trip: NPCTrip, dt: float) -> bool:
        if trip in self._rising:
            self._rising[trip] += dt
            if self._rising[trip] < GET_UP_S:
                trip.walker.wait()  # type: ignore[attr-defined]
                return False
            del self._rising[trip]
        self._climb(trip)
        self._in_the_doorway(trip)
        if trip in self._heading and self._floor.room_at(trip.npc.position) is None:
            self._leave_for(trip)
            return False
        return trip.npc.location != self._host.hallway or self._may_walk(trip)

    # --- M5-1: to another floor -----------------------------------------------------

    def when_full(self, trip: NPCTrip) -> WhenFull | None:
        """Just in, every line long (M5-2c-1): what ``trip`` does, once
        here. M5-2c-2: what it sees here it remembers; what it remembers of
        the others counts (``max_moves`` moves on at most)."""
        settings = restroom_choice.SETTINGS
        if trip.phase is not TripPhase.TO_RESTROOM or trip.npc.location != self._host.restroom_id:
            return None
        lines = [
            queue
            for queue in self._host.lines.queues
            if queue.stall.availability is Availability.AVAILABLE
        ]
        who, now = self._code(trip), self._host.elapsed_s
        if lines:
            self.memory.see(who, self._host.restroom_id, min(len(queue) for queue in lines), now)
        if trip in self._judged or not lines or any(len(queue) < settings.full_line for queue in lines):
            return None
        self._judged.add(trip)
        shortest = min(len(queue) for queue in lines)
        wait_here = shortest * settings.mean_use_s
        recalled = {
            floor: self.memory.recall(who, there._host.restroom_id, now, settings)
            for floor, there in self.other_floors.items()
        }
        elsewhere = {} if self.memory.moves(who) >= settings.max_moves else {
            floor: self.walk_s(trip, floor) + wait_there_s(recalled[floor], settings) for floor in self.other_floors
        }
        choice = when_full(self._motives(trip), trip.npc.CUT_IN_CHANCE, wait_here, elsewhere, settings, shortest)
        for there in self.other_floors.values():  # (what it did last is what counts)
            there.full_choices.pop(trip, None)
            there.full_memory.pop(trip, None)
        self.full_choices[trip] = choice
        self.full_memory[trip] = {floor: line for floor, line in recalled.items() if line is not None}
        self.full_counts["改去別層" if isinstance(choice, TryAnotherFloor) else choice.label] += 1
        if isinstance(choice, TryAnotherFloor):
            self._moving_to[trip] = choice.floor
        return choice

    def walk_s(self, trip: NPCTrip, floor: int) -> float:
        """How long ``trip`` would walk from this restroom's door to
        ``floor``'s (s)."""
        return self._far_to(self._restroom.outside_out[0], floor) / trip.npc.walk_speed

    @staticmethod
    def _code(trip: NPCTrip) -> str:
        """Who ``trip``'s pupil is (``2-1-66``)."""
        pupil = trip.npc.looks_like
        return pupil.npc_id if pupil is not None else trip.npc.npc_id

    @classmethod
    def _motives(cls, trip: NPCTrip) -> Motives:
        """``trip``'s pupil's motives (as when it set off, M5-2b)."""
        return Motives.of(cls._code(trip), trip.npc.npc_id, trip.npc.walk_speed)

    def _stair_route(
        self, here: Point, start: int, end: int, line: float, stairs: RectData | None = None
    ) -> tuple[list[Point], list[tuple[int, float]], Point]:
        """From ``here`` in the hallway up (or down) to floor ``end`` by
        ``stairs``, else the nearest staircase: the way, each floor it comes
        onto with the middle of the landing (x) where, and where it comes out
        into the hallway at last."""
        if stairs is None:
            stairs = min(self._restroom.stairwells, key=lambda r: abs(r[0] + r[2] / 2 - here[0]))
        step = 1 if end > start else -1
        first, second = stair_way(stairs, end > start)
        foot = (first[0][0], self._floor.hallway_top)
        out = (second[-1][0], self._floor.hallway_top)
        way = self._floor.along_the_hallway(here, foot, line)
        landings = []
        for floor in range(start + step, end + step, step):
            if landings:  # (round to the foot of the next flight up or down)
                way += self._floor.along_the_hallway(out, foot, line)[1:]
            way += [*first, *second, out]
            landings.append((floor, first[-1][0]))
        return way, landings, out

    def _climb(self, trip: NPCTrip) -> None:
        """Past the middle of the landing: on the next floor."""
        landings = self._climbing.get(trip)
        if landings is None:
            return
        floor, middle = landings[0]
        x, y = trip.npc.position
        stairs = self._restroom.stairwells[0]
        # Only on a landing, at the back of the staircase it climbs (M5-2c-1:
        # having come down off the last one first).
        if y > stairs[1] + stairs[3] / 2:
            self._off_the_landing.discard(trip)
            return
        if abs(x - middle) > STAIR_WIDTH / 2 or trip in self._off_the_landing:
            return
        # (Up and down alike they cross it from the first flight's side.)
        started_left = floor > floor_of_hallway(trip.npc.location)
        if (trip.npc.position.x >= middle) == started_left:
            trip.npc.location = hallway_id(floor)
            walker = trip.walker
            assert isinstance(walker, FloorWalker)
            walker.stand_on(self.other_grounds[floor])
            landings.pop(0)
            if landings:
                self._off_the_landing.add(trip)
            else:
                del self._climbing[trip]
                self._stair_ways.pop(trip, None)

    def _go_to_another_floor(self, trip: NPCTrip) -> None:
        floor = self._moving_to.pop(trip)
        there = self.other_floors[floor]
        line = self._lanes[trip]
        # (M5-2c-2: here from another floor, its seat is with its own.)
        home = self._visitors.pop(trip, None)
        if home is not None:
            self._forget(trip)
            self.sent_again += 1
        elif trip not in self._seats:
            self._claim(trip, self._someone_for(trip))
        here = self._restroom.outside_out
        way, landings, out = self._stair_route(here, self._floor_number, floor, line, self._stairs_to(here, floor))
        rest = self._floor.along_the_hallway(out, there._restroom.outside_in, line)
        trip.npc.location = self._host.hallway
        trip.enter(TripPhase.TO_RESTROOM)
        self._hand_over(trip, there)
        if there is not home:  # (back on its own floor: its traffic's again)
            there._visitors[trip] = home or self
            there._lanes[trip] = line
        there._climbing[trip] = landings
        trip.waypoints = [*self._back_to_the_exit(trip), here, *way, *rest[1:], there._host.ways.entry]
        there._stair_ways[trip] = [self._host.ways.exit, *trip.waypoints]
        there._exits[trip] = self._host.ways.exit
        self.memory.moved(self._code(trip))
        self.sent_on += 1
        there.came_in += 1

    def _go_home(self, trip: NPCTrip) -> None:
        home = self._visitors.pop(trip)
        self._forget(trip)
        here = self._restroom.outside_out
        line = home._lanes[trip]
        way, landings, out = self._stair_route(here, self._floor_number, home._floor_number, line)
        rest = home._route_home(trip, out, [])
        assert rest is not None
        trip.npc.location = self._host.hallway
        trip.enter(TripPhase.TO_CLASSROOM)
        self._hand_over(trip, home)
        trip.walker.homeward = True  # M5-3c: gives way to those going out
        home._climbing[trip] = landings
        trip.waypoints = [*self._back_to_the_exit(trip), here, *way, *rest]
        home._stair_ways[trip] = [self._host.ways.exit, *trip.waypoints]
        home._exits[trip] = self._host.ways.exit

    def _forget(self, trip: NPCTrip) -> None:
        """``trip``, here from another floor, goes on: nothing of it here."""
        del self._lanes[trip]
        self._exits.pop(trip, None)
        self._stair_ways.pop(trip, None)
        self._judged.discard(trip)
        self.full_choices.pop(trip, None)
        self.full_memory.pop(trip, None)

    def _hand_over(self, trip: NPCTrip, to: FloorJourney) -> None:
        """``trip`` is ``to``'s traffic's from now on, walking by its rules."""
        self._host.release(trip)
        if to._host.elapsed_s == self._host.elapsed_s:  # (not updated yet this frame)
            to._stepped.add(trip)
        to._host.adopt(trip)
        walker = to.walker_for(trip.npc)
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

    def out(self, trip: NPCTrip) -> None:
        if trip in self._moving_to:
            self._go_to_another_floor(trip)
            return
        if self._goes_out(trip):
            return
        if trip in self._visitors:
            self._go_home(trip)
            return
        trip.npc.location = self._host.hallway
        if trip not in self._seats:
            # (Here since the bell: never seen coming from anywhere.)
            self._claim(trip, self._someone_for(trip))
        outside = self._restroom.outside_out
        route = self._route_home(trip, outside, self._standing(trip))
        if route is None:
            route = self._route_home(trip, outside, [])
            assert route is not None
        trip.waypoints = [*self._back_to_the_exit(trip), outside, *route]
        self._exits[trip] = self._host.ways.exit
        trip.enter(TripPhase.TO_CLASSROOM)
        trip.walker.homeward = True  # M5-3c: gives way to those going out

    def _goes_out(self, trip: NPCTrip) -> bool:
        """M5-3c: ``trip``'s pupil, done here, goes out of the building
        (outings'); nothing of it is kept here, nor at its own floor's."""
        home = self._visitors.get(trip, self)
        seat = home._seats.get(trip)
        if self.going_out is None or seat is None:
            return False
        trip.npc.location = self._host.hallway
        if not self.going_out(trip, seat, [*self._back_to_the_exit(trip), self._restroom.outside_out]):
            return False
        self._host.release(trip)
        if home is not self:
            del self._visitors[trip]
            self._forget(trip)
        del home._seats[trip]
        home._lanes.pop(trip, None)
        for journey in {self, home}:
            journey._judged.discard(trip)
            journey.full_choices.pop(trip, None)
            journey.full_memory.pop(trip, None)
            journey._exits.pop(trip, None)
            journey._stair_ways.pop(trip, None)
            journey._climbing.pop(trip, None)
        return True

    def _in_the_doorway(self, trip: NPCTrip) -> Point | None:
        """The exit of the restroom ``trip`` has just walked out of, while
        it is still in that doorway (M5-2c-1.1); out of it, forgotten."""
        exit_point = self._exits.get(trip)
        if exit_point is None:
            return None
        position = trip.npc.position
        if position.y >= self._floor.hallway_top or math.dist(position, exit_point) > DOORWAY_REACH:
            del self._exits[trip]
            return None
        return exit_point

    def _back_to_the_exit(self, trip: NPCTrip) -> list[Point]:
        """M5-2c-1.1: someone at the exit but beside it (having stepped
        aside) steps back onto it first: from beside it straight out the
        door it would walk into the door frame."""
        exit_point = self._host.ways.exit
        return [exit_point] if math.dist(trip.npc.position, exit_point) > 2 else []

    def _route_home(self, trip: NPCTrip, here: Point, standing: list[pygame.Rect]) -> list[Point] | None:
        return self._floor.way_home(here, self._seats[trip], self._lanes[trip], standing, trip.npc.body)

    def step_home(self, trip: NPCTrip, dt: float) -> None:
        self._climb(trip)
        self._in_the_doorway(trip)
        if not self._may_walk(trip):
            return
        if trip.walk(dt, self._host.bodies) or self._at_seat(trip):
            trip.waypoints = []
            trip.npc.location = None
            self._host.release(trip)
            self._floor.sit_down(self._seats.pop(trip), trip.npc)
            del self._lanes[trip]
            self._judged.discard(trip)
            self.full_choices.pop(trip, None)
            self.full_memory.pop(trip, None)
            self._exits.pop(trip, None)
            self._stair_ways.pop(trip, None)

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
        bodies = self._host.bodies
        if bodies is None:
            return []
        mine = trip.npc.rect
        player = bodies.player_rect_at(self._host.hallway)
        rects = [] if player is None else [player]
        rects += [
            npc.rect
            for npc in bodies.npcs_at(self._host.hallway)
            if npc is not trip.npc and (npc is blocker or bodies.still_s_of(npc) >= STANDING_S)
        ]
        if trip.npc.location is None:
            return rects
        return [rect for rect in rects if not rect.colliderect(mine)]

    def _other_route(self, trip: NPCTrip, blocker: object | None) -> list[Point] | None:
        """From where ``trip`` stands on to where it is going, clear of
        everyone standing about."""
        exit_point = self._in_the_doorway(trip)
        if exit_point is not None:
            # (M5-2c-1.1: in the doorway, having stepped aside, it is in the
            # door frame's way: back onto the exit first.)
            return [exit_point, *trip.waypoints] if trip.waypoints[:1] != [exit_point] else None
        if trip in self._climbing:
            # (There is one way up and down; M5-2c-3: off it, into a wall,
            # back onto it.)
            return self._back_on_the_way(trip) if blocker is None else None
        here = (trip.npc.position.x, trip.npc.position.y)
        standing = self._standing(trip, blocker)
        if trip.phase is TripPhase.TO_RESTROOM:
            return self._route_out(trip, here, standing)
        if trip.phase is TripPhase.TO_CLASSROOM:
            return self._route_home(trip, here, standing)
        return None


    def _back_on_the_way(self, trip: NPCTrip) -> list[Point] | None:
        """M5-2c-3: from where ``trip`` stands, having stepped aside off the
        stretch of its way to the stairs it is walking, back onto that
        stretch first (the nearest point of it), then on."""
        way = self._stair_ways.get(trip)
        if not way:
            return None
        for skip in (0, 1):  # (it may be on its way back onto it already)
            ahead = trip.waypoints[skip:]
            if ahead and len(ahead) < len(way) and way[-len(ahead):] == ahead:
                break
        else:
            return None
        start, end = pygame.Vector2(way[-len(ahead) - 1]), pygame.Vector2(ahead[0])
        here = pygame.Vector2(trip.npc.position)
        along = end - start
        share = 0.0 if along.length_squared() == 0 else max(0.0, min(1.0, (here - start).dot(along) / along.length_squared()))
        back = start + along * share
        if here.distance_to(back) <= BACK_ON_THE_WAY_PX:
            return None
        return [(back.x, back.y), *ahead]


def floor_of_hallway(location: str | None) -> int:
    return next(floor for floor in FLOORS if hallway_id(floor) == location)


__all__ = ["DoorTurns", "FloorJourney"]
