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
    """``point`` projected on ``vector``, an axis-aligned unit vector (no
    origin: compare two of these). Picks the one coordinate, with its sign:
    exact, and an int stays an int."""
    if vector[0] != 0:
        return point[0] * vector[0]
    return point[1] * vector[1]


def _check_axes(*vectors: Vector) -> None:
    for vector in vectors:
        if vector not in _AXES:
            raise ValueError(f"{vector} is not an axis-aligned unit vector")


def _moved(point: Point, dx: float, dy: float) -> Point:
    return (point[0] + dx, point[1] + dy)


def compose(along: float, direction: Vector, across: float, side: Vector) -> Point:
    """The point whose projections on ``direction`` and on ``side`` (square
    to each other, axis-aligned) are ``along`` and ``across``: the inverse
    of ``dot``, exact (a sign at most)."""
    if direction[0] != 0:
        return (along * direction[0], across * side[1])
    return (across * side[0], along * direction[1])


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
    # How thick the stall front is, from ``front`` into the stall.
    front_thickness: int = 0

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

    def point(self, along: float, across: float) -> Point:
        """The point ``along`` back and ``across`` to the side (in the
        terms of ``along`` and ``across``)."""
        return compose(along, self.direction, across, self.side)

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
    front_thickness: int = 0,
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
        front_thickness=front_thickness,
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

    def depth(self, point: Point) -> float:
        """How far into the room along the lane ``point`` is (compare two)."""
        return dot(point, self.direction)

    def side_of(self, point: Point) -> float:
        """How far along ``across`` ``point`` is (compare two)."""
        return dot(point, self.across)

    def at_depth(self, depth: float) -> Point:
        """The point of the lane's line ``depth`` into the room."""
        return compose(depth, self.direction, self.side_of(self.start), self.across)

    def level_with(self, point: Point) -> Point:
        """The point of the lane's line as far into the room as ``point``."""
        return self.at_depth(self.depth(point))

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
    exit, from ``exit_span[0]`` to ``exit_span[1]``. The two lanes run side
    by side, the same way: how deep into the room something is is measured
    along either (``up_lane.depth``).
    """

    up_lane: Lane
    down_lane: Lane
    entry: Point
    exit: Point
    exit_span: tuple[Point, Point]

    def __post_init__(self) -> None:
        _check_axes(self.exit_direction)
        if self.up_lane.direction != self.down_lane.direction:
            raise ValueError("The up and down lanes must run the same way")
        if self.up_lane.offset(self.down_lane.start) == 0:
            raise ValueError("The up and down lanes must not be the same line")

    @property
    def lanes_side(self) -> int:
        """Which way along ``up_lane.across`` the down lane lies from the
        up lane: 1 or -1. The other side of the up lane is away from the
        lanes (behind the lines, by the sinks in the real restrooms)."""
        return 1 if self.up_lane.offset(self.down_lane.start) > 0 else -1

    @property
    def exit_direction(self) -> Vector:
        """Along the exit, from ``exit_span[0]`` to ``exit_span[1]``."""
        (x0, y0), (x1, y1) = self.exit_span
        dx, dy = x1 - x0, y1 - y0
        return (int(dx > 0) - int(dx < 0), int(dy > 0) - int(dy < 0))

    def exit_point(self, along: float) -> Point:
        """The point of the exit ``along`` it (in ``exit_direction`` terms)."""
        dx, dy = self.exit_direction
        across = (-dy, dx)
        return compose(along, self.exit_direction, dot(self.exit, across), across)

    def polylines(self) -> tuple[tuple[Point, ...], ...]:
        """The ways, as lines to draw (the debug overlay)."""
        return ((self.up_lane.end, self.up_lane.start), (self.down_lane.end, self.down_lane.start))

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


@dataclass(frozen=True)
class BehindTheWall:
    """M4-1: the ways to and from lines that stand behind the wall inside
    the entrance (the women's restroom of the big map: its washbasins are
    against that wall, facing the first stalls), so that nobody can walk
    straight up to them from ``in_lane``.

    Both lanes run from beside the end of the wall (their ``start``) in
    behind it, between the tails of those lines and the washbasins:
    ``in_lane`` nearer the tails, ``out_lane`` nearer the basins. The way
    out meets the lines' gaps and comes round the end of the wall nearer to
    it than the way in does. A column further in than ``limit`` is behind
    the wall.
    """

    in_lane: Lane
    out_lane: Lane
    limit: Point

    def hides(self, point: Point) -> bool:
        """Whether the column of the room ``point`` is in is behind the wall."""
        return self.in_lane.depth(point) > self.in_lane.depth(self.limit)

    def translated(self, dx: float, dy: float) -> BehindTheWall:
        return BehindTheWall(
            self.in_lane.translated(dx, dy),
            self.out_lane.translated(dx, dy),
            _moved(self.limit, dx, dy),
        )


@dataclass(frozen=True)
class TailJoinLayout:
    """The ways NPCs take through a restroom whose lines are joined from
    their tails (R1d-3b, V5; the user's flow sketch
    docs/art_references/V5動線圖.jpg): a map's ``npc_layout``.

    NPCs come in at ``entry`` and walk ``way_in`` to its last point, the
    look point, the first place the stalls can be seen from (a wall hides
    them before). From there they walk ``in_lane`` (along the tails' side)
    to the line they join and up it, to their place or, the line empty, to
    the stall door. Leaving a stall they go down its ``exit_gaps`` lane
    (beside its own line, between it and the next) to ``out_lane`` and
    along it to its start, then out at ``exit``. Each gap runs from where
    it meets ``out_lane`` (its start) in among the lines. M4-1: lines
    behind the wall are reached and left by the lanes of ``behind``: their
    gaps start at its ``out_lane`` instead.
    """

    entry: Point
    exit: Point
    way_in: tuple[Point, ...]
    in_lane: Lane
    out_lane: Lane
    exit_gaps: tuple[tuple[str, Lane], ...]
    behind: BehindTheWall | None = None

    def __post_init__(self) -> None:
        if not self.way_in:
            raise ValueError("way_in must end at the look point")
        if not self.exit_gaps:
            raise ValueError("every stall needs a way out")
        directions = {gap.direction for _, gap in self.exit_gaps}
        if len(directions) != 1:
            raise ValueError("The exit gaps must all run the same way")

    @property
    def look_point(self) -> Point:
        return self.way_in[-1]

    def gap_for(self, stall_id: str) -> Lane:
        for owner, gap in self.exit_gaps:
            if owner == stall_id:
                return gap
        raise KeyError(stall_id)

    def among_the_lines(self, point: Point) -> bool:
        """Whether ``point`` is in among the lines (beyond ``out_lane``,
        towards the stall doors), as measured along the gaps."""
        first = self.exit_gaps[0][1]
        foot = min(first.depth(gap.start) for _, gap in self.exit_gaps)
        return first.depth(point) > foot + 1

    def up_to(self, column: Point, lane: Lane) -> tuple[Point, ...]:
        """From ``lane`` (``in_lane`` or ``out_lane``) up to the foot of
        the column of the room ``column`` is in: where to leave the lane,
        and (M4-1) behind the wall, round its end and along in there."""
        behind = self.behind
        if behind is None or not behind.hides(column):
            return (lane.level_with(column),)
        start = behind.in_lane.start
        return (lane.level_with(start), start, behind.in_lane.level_with(column))

    def down(self, gap: Lane) -> tuple[Point, ...]:
        """From in among the lines down ``gap`` to ``out_lane``."""
        behind = self.behind
        if behind is None or abs(behind.out_lane.offset(gap.start)) > 1:
            return (gap.start,)
        start = behind.out_lane.start
        return (gap.start, start, self.out_lane.level_with(start))

    def polylines(self) -> tuple[tuple[Point, ...], ...]:
        """The ways, as lines to draw (the debug overlay)."""
        return (
            (self.entry, *self.way_in),
            (self.in_lane.start, self.in_lane.end),
            (self.out_lane.end, self.out_lane.start, self.exit),
            *((gap.end, *self.down(gap)) for _, gap in self.exit_gaps),
            *(
                ()
                if self.behind is None
                else (self.up_to(self.behind.in_lane.end, self.in_lane),)
            ),
        )

    def translated(self, dx: float, dy: float) -> TailJoinLayout:
        return TailJoinLayout(
            entry=_moved(self.entry, dx, dy),
            exit=_moved(self.exit, dx, dy),
            way_in=tuple(_moved(point, dx, dy) for point in self.way_in),
            in_lane=self.in_lane.translated(dx, dy),
            out_lane=self.out_lane.translated(dx, dy),
            exit_gaps=tuple((owner, gap.translated(dx, dy)) for owner, gap in self.exit_gaps),
            behind=None if self.behind is None else self.behind.translated(dx, dy),
        )


NpcLayout = RestroomLayout | TailJoinLayout
