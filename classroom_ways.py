"""The ways NPCs take between their seats and the hallway (M4-2, the big map).

``ClassroomWays`` is one classroom: an aisle beside every column of seats, a
passage across the front and the back of the room joining them, and the two
doors. An NPC stands up beside its chair (``spot``), tucked in against it so
that others still get past along the aisle. Where two people meet there is
often no room to pass, so ways go by one side of a passage down to the doors
and the other side up from them, and a doorway is walked one way at a time
(``gates``: the route points in and about it, and which way they go).

``FloorWays`` is a floor: every classroom, the hallway's two lanes (people
keep to their right), who sits where (M5-2a: and who is in each class,
``rosters``), and the routes from a seat to a
restroom and back, the shortest one nobody stands in. The ways are plain map
coordinates worked out from the FloorPlan. ``FloorGround`` is what is in the
way there.
"""

from __future__ import annotations

import heapq
import math
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass
from random import Random
from typing import TYPE_CHECKING

import pygame

from body_shape import Body
from floor_plan import (
    COLUMNS,
    DESK,
    HALLWAY_WIDTH,
    PLAYER_SEAT,
    WALL,
    FloorPlan,
)
from map_data import Point, RectData
from npc import NPC
from walk_grid import _line_meets

if TYPE_CHECKING:
    from class_roster import ClassRoster

# The widest body (layout_prototypes.LAYOUT_BODIES: a man's): across the
# shoulders, front to back, with a px to spare.
WIDEST = SHOULDERS, DEPTH = 25, 14
# Beside a column of desks: this far from the next one (half the shoulders,
# and a px), so the rest of the aisle is left to whoever stands at a seat.
FROM_DESK = 14
# Standing at a seat: this far from the desk's near edge, against the chair.
FROM_OWN_DESK = 2
# The passages across the room, from its back wall (left) and from its front
# wall (right): down to the doors, up from them.
BACK_DOWN, BACK_UP = 36, 61
FRONT_DOWN, FRONT_UP = 82, 56
BACK_OUT = 57  # through the back door on the way out
BACK_END = 49  # where an aisle meets the passage at the back
# Before the doors, from the room's bottom wall: where someone on their way
# out waits their turn, the middle of the lowest aisle (right inside the
# doorway), and how far up someone coming in is clear of it.
WAIT_UP, IN_DOORWAY, CLEAR_UP = 65, 14, 80
# The teacher's desk leaves room for one beside the front desks: from here up.
PAST_TEACHER = 180
# In the hallway, from its wall: where someone has come out of a door, where
# they turn in to one, and the two lanes (west on the map, and east).
OUT_OF_DOOR, INTO_DOOR = 45, 49
WEST_LANE, EAST_LANE = 45, 105
# Each NPC keeps its own line within its lane, this far either side.
LANE_SPREAD = 10
# Off its way (round someone) with no straight way back onto it, an NPC
# first steps aside this far, one way or another.
STEPS_ASIDE = (6, 12, 20, 32)
# Nearer than this along the hallway: straight there, not over to a lane.
NO_LANE = 40

Gate = tuple[int, str]  # class number, which door
Node = tuple[str, int]


class FloorGround:
    """The walls and fixtures of a floor, looked up by where along it
    (``blocks`` as GameMap's, for the hallway and the classrooms; the
    restrooms, with their stall doors, have maps of their own)."""

    STRIP = 100  # px along the floor

    def __init__(self, plan: FloorPlan) -> None:
        data = plan.map
        self.bounds = pygame.Rect(data.walkable_bounds)
        self._strips: dict[int, list[pygame.Rect]] = {}
        for rect in (*data.walls, *data.partitions, *(thing.rect for thing in data.fixtures)):
            found = pygame.Rect(rect)
            for strip in range(found.left // self.STRIP, (found.right - 1) // self.STRIP + 1):
                self._strips.setdefault(strip, []).append(found)

    def near(self, left: float, right: float) -> list[pygame.Rect]:
        """Everything with a part between ``left`` and ``right`` (and more)."""
        strips = range(int(left) // self.STRIP, int(right) // self.STRIP + 1)
        if len(strips) == 1:
            return self._strips.get(strips[0], [])
        return [rect for strip in strips for rect in self._strips.get(strip, [])]

    def blocks(self, rect: pygame.Rect) -> bool:
        return (
            not self.bounds.contains(rect)
            or rect.collidelist(self.near(rect.left, rect.right - 1)) != -1
        )

    def clear(self, start: Point, end: Point, body: Body = WIDEST) -> bool:
        """Whether someone walks straight from ``start`` to ``end``."""
        left, right = sorted((start[0], end[0]))
        return not _meets(start, end, self.near(left - SHOULDERS, right + SHOULDERS), body)


def _meets(start: Point, end: Point, rects: Iterable[pygame.Rect], body: Body = WIDEST) -> bool:
    """Whether ``body`` walking straight from ``start`` to ``end`` meets any
    of ``rects``: lying square to an axis it walks along, either way on a
    slant."""
    dx, dy = abs(end[0] - start[0]), abs(end[1] - start[1])
    across, deep = body
    size = (deep if dy < 1 <= dx else across, deep if dx < 1 <= dy else across)
    return any(_line_meets(start, end, size, rect) for rect in rects)


def _route_meets(route: Sequence[Point], people: Sequence[pygame.Rect]) -> bool:
    """Whether someone walking ``route`` meets any of ``people``; stepping
    away from one they stand against does not count."""
    return any(
        _meets(start, end, (rect,)) and not _steps_away(start, end, rect)
        for start, end in zip(route, route[1:])
        for rect in people
    )


def _steps_away(start: Point, end: Point, rect: pygame.Rect) -> bool:
    towards = (end[0] - start[0]) * (rect.centerx - start[0]) + (end[1] - start[1]) * (rect.centery - start[1])
    return towards <= 0 and _line_meets(start, start, (SHOULDERS, SHOULDERS), rect)


@dataclass(frozen=True)
class Seat:
    """A seat of a class: ``spot`` is where its owner stands up (beside the
    chair), in the aisle ``aisle`` (0: the one by the first column)."""

    class_number: int
    index: int  # in FloorPlan.seats
    aisle: int
    spot: Point

    @property
    def chair(self) -> Point:
        """The middle of its chair."""
        return (self.spot[0], self.spot[1] - DESK[1] / 2 - FROM_OWN_DESK)


@dataclass(frozen=True)
class Way:
    """A route to a node of a classroom, or on from one. In the hallway
    nobody standing about shuts it: there is room to go round them."""

    node: Node
    route: list[Point]
    in_hallway: bool = False

    @property
    def length(self) -> float:
        return sum(math.dist(a, b) for a, b in zip(self.route, self.route[1:]))

    def shut_by(self, standing: Sequence[pygame.Rect]) -> bool:
        return not self.in_hallway and _route_meets(self.route, standing)


class ClassroomWays:
    def __init__(self, plan: FloorPlan, class_number: int) -> None:
        self.number = class_number
        self.room: RectData = plan.classrooms[class_number - 1]
        left, top, width, depth = self.room
        right, bottom = left + width, top + depth
        self._bottom = bottom
        self.hallway_top = bottom + WALL
        seats = plan.seats[class_number - 1]
        half_desk = DESK[1] / 2
        columns = [seats[column][1] for column in range(COLUMNS)]
        # How far down each aisle is walked: beside the next column's desks,
        # the last one along the wall.
        self.aisles = [y - half_desk - FROM_DESK for y in columns[1:]] + [bottom - IN_DOORWAY]
        mine = PLAYER_SEAT[0] * COLUMNS + PLAYER_SEAT[1]
        self.seats = tuple(
            Seat(class_number, index, index % COLUMNS, (x, y + half_desk + FROM_OWN_DESK))
            for index, (x, y) in enumerate(seats)
            if index != mine
        )
        out = self.hallway_top + OUT_OF_DOOR
        into = self.hallway_top + INTO_DOOR
        back_out, back_in = left + BACK_OUT, left + BACK_UP
        front = right - FRONT_UP
        self._end = {"back": left + BACK_END, "front": right - FRONT_DOWN}
        self._down = {"back": left + BACK_DOWN, "front": right - FRONT_DOWN}
        self._up = {"back": back_in, "front": front}
        self._beside_teacher = bottom - PAST_TEACHER
        self._out_x = {"back": back_out, "front": front}
        # The last point on the way out, the first on the way in.
        self.outside = {"back": (back_out, out), "front": (front, out)}
        self.turn_in = {"back": (back_in, into), "front": (front, into)}
        # Route points at each door, and the way they are walked.
        self.gates: dict[Point, tuple[Gate, str]] = {}
        for door in ("back", "front"):
            gate = (class_number, door)
            x, up = self._out_x[door], self._up[door]
            for point in ((x, bottom - WAIT_UP), (x, bottom - IN_DOORWAY - 1), self.outside[door]):
                self.gates[point] = (gate, "out")
            for point in (self.turn_in[door], (up, bottom - IN_DOORWAY), (up, bottom - CLEAR_UP)):
                self.gates[point] = (gate, "in")
        self._legs = self._all_legs()

    # --- The ways, as legs between nodes -----------------------------------------
    # A node: ("back" or "front", aisle), where that aisle meets that
    # passage; ("back" or "front", DOOR), in the hallway outside that door.

    DOOR = COLUMNS

    def node_point(self, node: Node) -> Point:
        side, aisle = node
        if aisle == self.DOOR:
            return self.outside[side]
        return (self._end[side], self.aisles[aisle])

    def _all_legs(self) -> dict[Node, list[tuple[Node, list[Point]]]]:
        legs: dict[Node, list[tuple[Node, list[Point]]]] = {}

        def add(start: Node, end: Node, *between: Point) -> None:
            route = [*between]
            if start[1] != self.DOOR:
                route.insert(0, self.node_point(start))
            if end[1] != self.DOOR:
                route.append(self.node_point(end))
            legs.setdefault(start, []).append((end, route))

        bottom, last = self._bottom, COLUMNS - 1
        for side in ("back", "front"):
            down, up, x = self._down[side], self._up[side], self._out_x[side]
            for aisle, (y, below) in enumerate(zip(self.aisles, self.aisles[1:])):
                if side == "back" and aisle + 1 == last:
                    # Round the door standing open.
                    add((side, aisle), (side, aisle + 1), (down, y), (down, bottom - WAIT_UP),
                        (x + 1, bottom - WAIT_UP), (x + 1, below))
                else:
                    add((side, aisle), (side, aisle + 1), (down, y), (down, below))
                if side == "front" and y < self._beside_teacher:
                    teacher = self._beside_teacher
                    climb = [(up, below), (up, teacher), (down, teacher)] if below > teacher else []
                    add((side, aisle + 1), (side, aisle), *climb)
                else:
                    add((side, aisle + 1), (side, aisle), (up, below), (up, y))
            door = (side, self.DOOR)
            doorway = (x, bottom - IN_DOORWAY - 1)
            # Out: from the last aisle straight into the doorway, from the
            # passage by where one waits one's turn.
            y = self.aisles[last - 1]
            add((side, last), door, doorway, self.outside[side])
            add((side, last - 1), door, (down, y), (down, bottom - WAIT_UP),
                (x, bottom - WAIT_UP), doorway, self.outside[side])
            inside = (up, bottom - IN_DOORWAY)
            add(door, (side, last), self.turn_in[side], inside)
            add(door, (side, last - 1), self.turn_in[side], inside, (up, bottom - CLEAR_UP), (up, y))
            # Out by one door and along to the other.
            other = "front" if side == "back" else "back"
            add(door, (other, self.DOOR), self.outside[side], self.turn_in[other])
        for aisle in range(COLUMNS):
            add(("back", aisle), ("front", aisle))
            add(("front", aisle), ("back", aisle))
        return legs

    def is_in(self, point: Point) -> bool:
        """Whether ``point`` is in the room or its doorways."""
        left, top, width, _ = self.room
        return left <= point[0] < left + width and top <= point[1] < self.hallway_top

    def ways_on(self, here: Point, ground: FloorGround, body: Body) -> list[Way]:
        """From anywhere in the room onto the ways: straight, or a step
        aside first."""
        found = self._straight_on(here, ground, body)
        x, y = here
        for step in STEPS_ASIDE:
            # (In a doorway someone may stand outside it: the way back too.)
            if any(way.node[1] != self.DOOR for way in found):
                break
            for aside in ((x - step, y), (x + step, y), (x, y - step), (x, y + step)):
                if ground.clear(here, aside, body):
                    found += [
                        Way(way.node, [here, *way.route])
                        for way in self._straight_on(aside, ground, body)
                    ]
        return found

    def _straight_on(self, here: Point, ground: FloorGround, body: Body) -> list[Way]:
        """Out of the seats into the aisle if in one, then straight to any
        node in reach."""
        foot = here
        among_desks = self._end["back"] + SHOULDERS < here[0] < self._end["front"] - SHOULDERS / 2
        mine = min(range(COLUMNS), key=lambda aisle: abs(self.aisles[aisle] - here[1]))
        if among_desks:
            foot = (here[0], self.aisles[mine])
        steps = []
        for node in self._legs:
            side, aisle = node
            if aisle == self.DOOR:
                # Through the doorway from right inside it only.
                if abs(here[0] - self._out_x[side]) > SHOULDERS or here[1] < self._bottom - WAIT_UP:
                    continue
            elif among_desks and aisle != mine:
                continue
            route = [here, foot, self.node_point(node)]
            if all(ground.clear(a, b, body) for a, b in zip(route, route[1:])):
                steps.append(Way(node, route))
        return steps

    def ways_to(self, seat: Seat) -> list[Way]:
        turn = (seat.spot[0], self.aisles[seat.aisle])
        nodes = [(side, seat.aisle) for side in ("back", "front")]
        return [Way(node, [self.node_point(node), turn, seat.spot]) for node in nodes]

    def way(
        self,
        starts: Sequence[Way],
        ends: Sequence[Way],
        standing: Sequence[pygame.Rect],
    ) -> list[Point] | None:
        """The shortest way from one of ``starts`` to one of ``ends`` (a
        route on from its node) that meets nobody in ``standing``."""
        last = {way.node: way for way in ends}
        best: dict[Node, float] = {}
        came: dict[Node, tuple[Node | None, list[Point]]] = {}
        todo: list[tuple[float, Node]] = []
        for way in starts:
            if way.length < best.get(way.node, math.inf) and not way.shut_by(standing):
                best[way.node] = way.length
                came[way.node] = (None, way.route)
                heapq.heappush(todo, (way.length, way.node))
        found: tuple[float, Node] | None = None
        while todo:
            so_far, node = heapq.heappop(todo)
            if so_far > best[node]:
                continue
            if found is not None and so_far >= found[0]:
                break
            way = last.get(node)
            if way is not None and not way.shut_by(standing):
                if found is None or so_far + way.length < found[0]:
                    found = (so_far + way.length, node)
            for after, leg in self._legs[node]:
                cost = so_far + Way(after, leg).length
                if cost < best.get(after, math.inf) and not _route_meets(leg, standing):
                    best[after] = cost
                    came[after] = (node, leg)
                    heapq.heappush(todo, (cost, after))
        if found is None:
            return None
        step: Node | None = found[1]
        parts = [last[found[1]].route]
        while step is not None:
            step, route = came[step]
            parts.append(route)
        return [point for part in reversed(parts) for point in part]


class FloorWays:
    """The classrooms and the hallway of one floor, for its NPCs."""

    def __init__(self, plan: FloorPlan, sees: Callable[[Point], bool] = lambda point: False) -> None:
        self.ground = FloorGround(plan)
        # Whether the player sees someone standing at a point of this floor.
        self.sees = sees
        self.classrooms = {
            number: ClassroomWays(plan, number) for number in range(1, len(plan.classrooms) + 1)
        }
        self.gates = {
            point: gate for room in self.classrooms.values() for point, gate in room.gates.items()
        }
        self.hallway_top = next(iter(self.classrooms.values())).hallway_top
        self.hallway_bottom = self.hallway_top + HALLWAY_WIDTH
        # Seats whose owner is out, or (but in the player's class) back.
        self.taken: set[Seat] = set()
        # M4-4 (classmates): the player's class, None on the other floors,
        # and everyone sitting at their desk.
        self.home: int | None = None
        self.seated: dict[Seat, NPC] = {}
        # M5-2a (class_roster): every class's pupils and where each is.
        self.rosters: dict[int, ClassRoster] = {}

    def room_at(self, point: Point) -> ClassroomWays | None:
        return next((room for room in self.classrooms.values() if room.is_in(point)), None)

    def free_seats(self, class_number: int) -> list[Seat]:
        return [
            seat
            for seat in self.classrooms[class_number].seats
            if seat not in self.taken and seat not in self.seated
        ]

    def sit_down(self, seat: Seat, npc: NPC) -> None:
        """``npc`` is back at its ``seat``."""
        self.seated[seat] = npc if npc.looks_like is None else npc.looks_like
        roster = self.rosters.get(seat.class_number)
        if roster is not None:
            roster.back(seat)
        if seat.class_number == self.home:
            self.taken.discard(seat)

    def let_go(self) -> None:
        """Whoever is back in another class is there only while seen."""
        for seat in [seat for seat in self.seated if seat.class_number != self.home]:
            if not self.sees(seat.spot) and not self.sees(seat.chair):
                del self.seated[seat]
                self.taken.discard(seat)

    def along_the_hallway(self, start: Point, end: Point, offset: float) -> list[Point]:
        """Between two points at the hallway's wall: over to the lane for
        that way (facing along it, on the right), ``offset`` from its
        middle, and along it."""
        if abs(end[0] - start[0]) < NO_LANE:
            return [start, end]
        lane = self.hallway_top + (WEST_LANE if end[0] < start[0] else EAST_LANE) + offset
        return [start, (start[0], lane), (end[0], lane), end]

    def way_out(
        self,
        here: Point,
        to: Point,
        offset: float,
        standing: Sequence[pygame.Rect] = (),
        body: Body = WIDEST,
    ) -> list[Point] | None:
        """From ``here`` (in a classroom, or the hallway) to ``to``, at the
        hallway's wall; None when people stand in every way there."""
        room = self.room_at(here)
        if room is None:
            return self._tidy(here, self.along_the_hallway(here, to, offset))
        ends = [
            Way((door, room.DOOR), self.along_the_hallway(point, to, offset), in_hallway=True)
            for door, point in room.outside.items()
        ]
        route = room.way(room.ways_on(here, self.ground, body), ends, standing)
        return None if route is None else self._tidy(here, route)

    def way_home(
        self,
        here: Point,
        seat: Seat,
        offset: float,
        standing: Sequence[pygame.Rect] = (),
        body: Body = WIDEST,
    ) -> list[Point] | None:
        """From ``here`` (in its own classroom, or the hallway) to ``seat``,
        in by either door; None when people stand in every way there."""
        room = self.classrooms[seat.class_number]
        if room.is_in(here):
            starts = room.ways_on(here, self.ground, body)
        else:
            starts = [
                Way((door, room.DOOR), self.along_the_hallway(here, point, offset), in_hallway=True)
                for door, point in room.turn_in.items()
            ]
        route = room.way(starts, room.ways_to(seat), standing)
        return None if route is None else self._tidy(here, route)

    def _tidy(self, here: Point, route: Sequence[Point]) -> list[Point]:
        """``route`` without points twice over or where it starts, nor any
        on a line with the ones before and after (but for the gates')."""
        tidy: list[Point] = [here]
        for point in route:
            if math.dist(point, tidy[-1]) < 0.5:
                continue
            if len(tidy) > 1 and tidy[-1] not in self.gates:
                (ax, ay), (bx, by) = tidy[-2:]
                if abs((bx - ax) * (point[1] - by) - (by - ay) * (point[0] - bx)) < 0.01:
                    tidy.pop()
            tidy.append(point)
        return tidy[1:]


def seat_order(npc_id: str, walk_speed: float) -> Random:
    """Random numbers of an NPC's own for where it sits (not the game's:
    those are drawn as before)."""
    return Random(f"seat {npc_id} {walk_speed}")
