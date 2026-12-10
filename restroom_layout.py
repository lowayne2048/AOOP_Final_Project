"""Where NPCs walk and wait in a restroom (R1d-2).

Every piece is in map coordinates and carries its own direction: a line of
people knows which way it runs from its head, a lane which way it runs into
the room. Nothing assumes which way a whole restroom faces, and nothing
needs a coordinate frame of its own, so a restroom can be turned any way
(the real ones have their stalls on the right, V5 along the top) and
moved anywhere (``translated``): the game is to become one big map
(hallways, classrooms, stairs and restrooms joined, no transitions).

Directions are axis-aligned unit vectors for now, so the projections
(``along``, ``across``) only pick a coordinate and maybe flip its sign:
exact in floating point, which keeps the NPCs' behaviour bit for bit what
it was before this refactor.

This module depends on nothing else in the game (map_data builds the real
restrooms' layouts from its constants).
"""

from __future__ import annotations

from dataclasses import dataclass, replace

Point = tuple[float, float]
Vector = tuple[int, int]

_AXES = ((1, 0), (-1, 0), (0, 1), (0, -1))


def dot(point: Point, vector: Vector) -> float:
    """``point`` projected on ``vector`` (no origin: compare two of these)."""
    return point[0] * vector[0] + point[1] * vector[1]


def _check_axes(*vectors: Vector) -> None:
    for vector in vectors:
        if vector not in _AXES:
            raise ValueError(f"{vector} is not an axis-aligned unit vector")


def _moved(point: Point, dx: float, dy: float) -> Point:
    return (point[0] + dx, point[1] + dy)


@dataclass(frozen=True)
class QueueLine:
    """A straight line of people in front of one stall door.

    ``head`` is where the first person stands (a body's centre) and each
    next place is ``spacing`` further along ``direction``. ``side`` is
    square to it: the side someone walking round the line keeps to by
    default (the real restrooms: towards the entrance). ``front`` is any
    point on the face of the stall front: the strip counted as the line
    runs from just behind its last place up to there.
    """

    head: Point
    direction: Vector
    side: Vector
    front: Point
    spacing: int
    capacity: int
    # Someone joining the back walks along this far to the side of the
    # line, then steps into place.
    approach_offset: int
    # Half the width of the strip in front of the stall counted as its line.
    half_width: int

    def __post_init__(self) -> None:
        _check_axes(self.direction, self.side)
        if dot(self.direction, self.side) != 0:
            raise ValueError("side must be square to direction")
        if self.capacity < 1:
            raise ValueError("capacity must be at least 1")

    def place(self, index: int) -> Point:
        """The centre of place ``index`` (0 is the head), however far back:
        a gap in the line puts people one place further than its capacity."""
        step = index * self.spacing
        return (
            self.head[0] + step * self.direction[0],
            self.head[1] + step * self.direction[1],
        )

    def along(self, point: Point) -> float:
        """How far back along the line ``point`` is (compare two of these)."""
        return dot(point, self.direction)

    def across(self, point: Point) -> float:
        """How far to ``side`` ``point`` is (compare two of these)."""
        return dot(point, self.side)

    def strip_contains(self, point: Point, capacity: int | None = None) -> bool:
        """Whether ``point`` is in the strip in front of the stall door, for
        a line of ``capacity`` places (its own unless given)."""
        places = self.capacity if capacity is None else capacity
        along = self.along(point)
        back = self.along(self.place(places - 1)) + self.spacing // 2
        return (
            self.along(self.front) < along <= back
            and abs(self.across(point) - self.across(self.head)) <= self.half_width
        )

    def translated(self, dx: float, dy: float) -> QueueLine:
        return replace(self, head=_moved(self.head, dx, dy), front=_moved(self.front, dx, dy))


def queue_line_for(
    interaction_point: Point,
    *,
    front: Point,
    direction: Vector,
    side: Vector,
    head_distance: int,
    spacing: int,
    capacity: int,
    approach_offset: int,
    half_width: int,
) -> QueueLine:
    """The line in front of a stall whose door faces ``direction``: in line
    with the stall's interaction point, its head ``head_distance`` out from
    the stall front (the face through ``front``)."""
    _check_axes(direction, side)
    along = dot(front, direction) + head_distance
    level = dot(interaction_point, side)
    head = (
        along * direction[0] + level * side[0],
        along * direction[1] + level * side[1],
    )
    return QueueLine(
        head=head,
        direction=direction,
        side=side,
        front=front,
        spacing=spacing,
        capacity=capacity,
        approach_offset=approach_offset,
        half_width=half_width,
    )


@dataclass(frozen=True)
class Lane:
    """A one-way lane NPCs walk along: from ``start`` (the entrance end) to
    ``end``. Someone within ``half_width`` of its line is in it."""

    start: Point
    end: Point
    half_width: int

    def __post_init__(self) -> None:
        _check_axes(self.direction)

    @property
    def direction(self) -> Vector:
        """From the entrance end into the room."""
        dx, dy = self.end[0] - self.start[0], self.end[1] - self.start[1]
        return (int(dx > 0) - int(dx < 0), int(dy > 0) - int(dy < 0))

    @property
    def across(self) -> Vector:
        """Square to the lane (a quarter turn from its direction)."""
        dx, dy = self.direction
        return (-dy, dx)

    def offset(self, point: Point) -> float:
        """How far ``point`` is off the lane's line, signed along ``across``."""
        return dot(point, self.across) - dot(self.start, self.across)

    def contains(self, point: Point) -> bool:
        return abs(self.offset(point)) <= self.half_width

    def translated(self, dx: float, dy: float) -> Lane:
        return replace(self, start=_moved(self.start, dx, dy), end=_moved(self.end, dx, dy))


@dataclass(frozen=True)
class RestroomLayout:
    """The ways NPCs take through one restroom (a map's ``npc_layout``);
    each stall's line is its ``StallConfig.queue``.

    NPCs come in at ``entry`` (the foot of ``up_lane``) and leave by
    ``exit`` (the foot of ``down_lane``); the way out is the whole of the
    exit, from ``exit_span[0]`` to ``exit_span[1]``.
    """

    up_lane: Lane
    down_lane: Lane
    entry: Point
    exit: Point
    exit_span: tuple[Point, Point]

    def translated(self, dx: float, dy: float) -> RestroomLayout:
        return RestroomLayout(
            up_lane=self.up_lane.translated(dx, dy),
            down_lane=self.down_lane.translated(dx, dy),
            entry=_moved(self.entry, dx, dy),
            exit=_moved(self.exit, dx, dy),
            exit_span=(
                _moved(self.exit_span[0], dx, dy),
                _moved(self.exit_span[1], dx, dy),
            ),
        )
