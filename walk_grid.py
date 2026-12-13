"""A* over a fine grid of a restroom (R1d-3c, V5 only).

The walkable bounds of one map are cut into ``CELL`` px cells. A body (a
person's: across the shoulders, front to back) lies along one of the map's
axes, the one nearer the way it walks (body_shape), so every cell says,
for each of the two ways a body can lie, whether that body fits with its
centre there. Walls, fixtures and the bounds are worked out once
(``WalkGrid``); people, stall doors and costs are laid on top for each
search (``Obstacles``).

A step along x needs the body turned across (its shoulders along y), a step
along y needs it the other way and a step on the slant needs both, so the
path never asks for a turn where the turned body would not fit. The path
found is pulled straight (``smooth``): each corner is dropped while the
straight way past it is clear, so NPCs walk a few straight stretches, not
a staircase of cells.
"""

from __future__ import annotations

import heapq
import math
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field

import pygame

from body_shape import BODY_TURN_MARGIN_DEG, Body, body_size, faces_across, yaw_of
from map_data import Point

# How big a cell is (px): a way between two lines is 36 px for a 25 px body,
# so the grid has to be finer than the room to spare in it.
CELL = 4
# A search giving up after this many cells taken from the open list finds
# no way (the whole of V5 is about 9,000 cells).
MAX_EXPANSIONS = 40_000
# R1d-3c-1.1: before searching, the cells round the goal are flooded this
# far: shut off from the start within it, there is no way (found at once,
# not by searching the whole room, a few hundred ms).
CUT_OFF_CELLS = 3_000
# How far apart the points checked along a straight stretch are (px).
SIGHT_STEP = 2

_SQRT2 = math.sqrt(2.0)


def _centred(size: tuple[int, int], x: float, y: float) -> pygame.Rect:
    """The rect of ``size`` centred on (x, y) as a body there would be."""
    rect = pygame.Rect((0, 0), size)
    rect.center = (round(x), round(y))
    return rect


class WalkGrid:
    """Where a body fits in one map, walls and fixtures only.

    ``walls`` are the walls and fixtures (GameMap without its doors); a
    body must also keep within ``bounds``. The grid's cells are counted
    from the top left of ``bounds``, so a restroom moved by whole pixels
    finds the same ways, moved.
    """

    def __init__(
        self,
        bounds: pygame.Rect,
        body: Body,
        walls: Sequence[pygame.Rect],
    ) -> None:
        self.bounds = pygame.Rect(bounds)
        self.body = body
        self.walls = [pygame.Rect(wall) for wall in walls]
        self.columns = self.bounds.width // CELL
        self.rows = self.bounds.height // CELL
        # Sizes of the body lying along y (walking up or down) and across.
        self.sizes = (body_size(body, False), body_size(body, True))
        self.free: tuple[bytearray, bytearray] = (
            self._fits(self.sizes[0]),
            self._fits(self.sizes[1]),
        )

    def blocked(self, rect: pygame.Rect) -> bool:
        """Whether ``rect`` is in a wall or fixture, or out of bounds."""
        return not self.bounds.contains(rect) or rect.collidelist(self.walls) != -1

    def walks_clear(
        self,
        start: Point,
        end: Point,
        lying: int,
        others: Sequence[pygame.Rect] = (),
    ) -> bool:
        """Whether a body lying ``lying`` walks straight from ``start`` to
        ``end`` clear of the walls, fixtures and ``others`` and within
        bounds, at every point on the way (exactly: each rect, grown by the
        body and the rounding of a body's place to whole pixels, against the
        line its centre walks; R1d-3c-1.1). Someone in ``others`` it already
        stands against is being stepped away from."""
        size = self.sizes[lying]
        if not (
            self.bounds.contains(_centred(size, *start))
            and self.bounds.contains(_centred(size, *end))
        ):
            return False
        if any(_line_meets(start, end, size, wall) for wall in self.walls):
            return False
        for other in others:
            if _centred(size, *start).colliderect(other):
                continue
            if _line_meets(start, end, size, other):
                return False
        return True

    def _fits(self, size: tuple[int, int]) -> bytearray:
        """Every cell where a body of ``size`` is within bounds and clear of
        the walls: all that is within, but for what each wall shuts (M4-3:
        not asked cell by cell, 150 ms a body on a floor of the big map)."""
        columns, rows = self.columns, self.rows
        free = bytearray(columns * rows)
        bounds = self.bounds
        row_of = [bounds.contains(_centred(size, bounds.centerx, self.centre(0, row)[1])) for row in range(rows)]
        column_of = bytes(
            bounds.contains(_centred(size, self.centre(column, 0)[0], bounds.centery)) for column in range(columns)
        )
        for row in range(rows):
            if row_of[row]:
                free[row * columns : (row + 1) * columns] = column_of
        for wall in self.walls:
            for cells in self._rows_touching(wall, size):
                free[cells.start : cells.stop] = bytes(len(cells))
        return free

    def centre(self, column: int, row: int) -> Point:
        return (
            self.bounds.left + column * CELL + CELL // 2,
            self.bounds.top + row * CELL + CELL // 2,
        )

    def cell_of(self, point: Point) -> tuple[int, int] | None:
        column = math.floor((point[0] - self.bounds.left) / CELL)
        row = math.floor((point[1] - self.bounds.top) / CELL)
        if 0 <= column < self.columns and 0 <= row < self.rows:
            return column, row
        return None

    def cells_touching(
        self, rect: pygame.Rect, size: tuple[int, int]
    ) -> Iterable[int]:
        """The cells where a body of ``size`` centred there would overlap
        ``rect`` (pygame's rule: touching edges do not overlap)."""
        for cells in self._rows_touching(rect, size):
            yield from cells

    def _rows_touching(self, rect: pygame.Rect, size: tuple[int, int]) -> Iterable[range]:
        """``cells_touching``, a row of cells at a time."""
        width, height = size
        # A body centred on integer cx spans [cx - width // 2, cx - width // 2 + width).
        low_x = rect.left - width + width // 2
        high_x = rect.right + width // 2
        low_y = rect.top - height + height // 2
        high_y = rect.bottom + height // 2
        first_column = max(0, math.floor((low_x - self.bounds.left - CELL // 2) / CELL) + 1)
        last_column = min(self.columns - 1, math.ceil((high_x - self.bounds.left - CELL // 2) / CELL) - 1)
        first_row = max(0, math.floor((low_y - self.bounds.top - CELL // 2) / CELL) + 1)
        last_row = min(self.rows - 1, math.ceil((high_y - self.bounds.top - CELL // 2) / CELL) - 1)
        if first_column <= last_column:
            for row in range(first_row, last_row + 1):
                base = row * self.columns
                yield range(base + first_column, base + last_column + 1)


@dataclass
class Obstacles:
    """What lies on top of a WalkGrid for one search: cells shut (people
    standing, the one in the way, doors) and extra cost per cell (lines
    people stand in, people walking), for each way the body lies."""

    grid: WalkGrid
    shut: tuple[bytearray, bytearray] = field(init=False)
    cost: list[float] = field(init=False)

    def __post_init__(self) -> None:
        size = self.grid.columns * self.grid.rows
        self.shut = (bytearray(size), bytearray(size))
        self.cost = [0.0] * size
        self.rects: list[pygame.Rect] = []

    def shut_rect(self, rect: pygame.Rect) -> None:
        """Nobody may stand where their body would overlap ``rect``."""
        self.rects.append(pygame.Rect(rect))
        for lying in (0, 1):
            shut = self.shut[lying]
            for index in self.grid.cells_touching(rect, self.grid.sizes[lying]):
                shut[index] = 1

    def add_cost(self, area: pygame.Rect, extra: float) -> None:
        """Walking with the body's centre in ``area`` costs ``extra`` times
        more (a line of people, someone walking)."""
        for index in self.grid.cells_touching(area, (1, 1)):
            self.cost[index] = max(self.cost[index], extra)

    def open(self, index: int, lying: int) -> bool:
        return bool(self.grid.free[lying][index]) and not self.shut[lying][index]

    def all_open(self) -> tuple[bytes, bytes, bytes]:
        """M4-3: ``open`` of every cell at once, for a search: lying along
        y, across, and either way."""
        size = len(self.cost)
        lying = [
            int.from_bytes(free, "little") & ~int.from_bytes(shut, "little")
            for free, shut in zip(self.grid.free, self.shut)
        ]
        return tuple(cells.to_bytes(size, "little") for cells in (*lying, lying[0] & lying[1]))  # type: ignore[return-value]


def find_path(
    obstacles: Obstacles, start: Point, goal: Point, start_lying: int | None = None
) -> list[Point] | None:
    """The cheapest way for the grid's body from ``start`` to ``goal`` (the
    cell centres in between, then ``goal`` itself), or None if there is
    none. The start cell is open whatever is there (it is being stepped
    away from); the goal cell must fit the body one way or the other.

    The search goes by where the body is and which way it lies (0 along y,
    1 across: ``start_lying`` is how it lies at the start, None if either
    will do): a step along x needs it across, along y the other way, as the
    body turns when walking (body_shape), and it turns only where it fits
    both ways (R1d-3c-1.1: in a narrow corner it cannot); a step on the
    slant must fit either way and clear both corners it cuts.

    M4-3: the loop is written out (a search took 25 to 45 ms, now a third):
    the same steps, and the same way found, as asking ``open`` of each. No
    body fits with its centre in a cell on the edge of the bounds, so a
    cell it stands in has all eight neighbours."""
    grid = obstacles.grid
    start_cell = grid.cell_of(start)
    goal_cell = grid.cell_of(goal)
    if start_cell is None or goal_cell is None:
        return None
    columns = grid.columns
    start_index = start_cell[1] * columns + start_cell[0]
    goal_index = goal_cell[1] * columns + goal_cell[0]
    if not (obstacles.open(goal_index, 0) or obstacles.open(goal_index, 1)):
        return None
    opens = obstacles.all_open()
    if _cut_off(grid, opens, start_cell, goal_index):
        return None
    gx, gy = goal_cell

    def estimate(index: int) -> float:
        dx = abs(index % columns - gx)
        dy = abs(index // columns - gy)
        return (dx + dy) + (_SQRT2 - 2) * min(dx, dy)

    rows = grid.rows
    # A state is a cell and how the body lies there: index * 2 + lying. It
    # sets off to a cell centre next to it that it can walk straight to
    # (it rarely stands right on one).
    lyings = (0, 1) if start_lying is None else (start_lying,)
    starts: dict[int, float] = {}
    for dr in (-1, 0, 1):
        for dc in (-1, 0, 1):
            c, r = start_cell[0] + dc, start_cell[1] + dr
            if not (0 <= c < columns and 0 <= r < rows):
                continue
            index = r * columns + c
            centre = grid.centre(c, r)
            for lying in lyings:
                if start_lying is not None and centre != start:
                    # Walking there it turns as body_shape turns it.
                    sx, sy = centre[0] - start[0], centre[1] - start[1]
                    lying = 1 if faces_across(yaw_of(sx, sy), bool(start_lying)) else 0
                if grid.free[lying][index] and _straight(grid, start, centre, lying):
                    state = index * 2 + lying
                    cost = math.dist(start, centre) / CELL
                    starts[state] = min(starts.get(state, math.inf), cost)
    if not starts:
        return None
    # Where it may turn to lie the other way: where that is open, and next
    # to the start wherever walls and fixtures let it (whatever else stands
    # there is being stepped away from).
    turns = [bytearray(opens[0]), bytearray(opens[1])]
    for r in range(max(0, start_cell[1] - 1), min(rows, start_cell[1] + 2)):
        for c in range(max(0, start_cell[0] - 1), min(columns, start_cell[0] + 2)):
            for lying in (0, 1):
                turns[lying][r * columns + c] = grid.free[lying][r * columns + c]
    along, across, either = opens
    weight = [1.0 + extra for extra in obstacles.cost]
    best = [math.inf] * (2 * columns * rows)
    for state, cost in starts.items():
        best[state] = cost
    closed = bytearray(2 * columns * rows)
    came_from: dict[int, int] = {}
    open_list = [(cost + estimate(state // 2), cost, state) for state, cost in starts.items()]
    heapq.heapify(open_list)
    push, pop = heapq.heappush, heapq.heappop
    expansions = 0
    while open_list:
        _, so_far, state = pop(open_list)
        if closed[state]:
            continue
        index = state >> 1
        if index == goal_index:
            return _states_to_points(grid, came_from, state, goal)
        closed[state] = 1
        expansions += 1
        if expansions > MAX_EXPANSIONS:
            return None
        lying = state & 1
        # (the cell, the state there, how long the step is)
        moves = []
        right, left, down, up = index + 1, index - 1, index + columns, index - columns
        # Along an axis the body lies square to it, turning here first if it
        # lay the other way.
        if lying or turns[1][index]:
            if across[right]:
                moves.append((right, right * 2 + 1, 1.0))
            if across[left]:
                moves.append((left, left * 2 + 1, 1.0))
        if not lying or turns[0][index]:
            if along[down]:
                moves.append((down, down * 2, 1.0))
            if along[up]:
                moves.append((up, up * 2, 1.0))
        # On the slant it keeps lying as it did (body_shape), which may not
        # be as the search had it once the way is pulled straight: there it
        # must fit either way (and clear both corners it cuts).
        if either[right]:
            if either[down] and either[down + 1]:
                moves.append((down + 1, down * 2 + 2 + lying, _SQRT2))
            if either[up] and either[up + 1]:
                moves.append((up + 1, up * 2 + 2 + lying, _SQRT2))
        if either[left]:
            if either[down] and either[down - 1]:
                moves.append((down - 1, down * 2 - 2 + lying, _SQRT2))
            if either[up] and either[up - 1]:
                moves.append((up - 1, up * 2 - 2 + lying, _SQRT2))
        for nxt, nxt_state, length in moves:
            cost = so_far + length * weight[nxt]
            if cost < best[nxt_state] and not closed[nxt_state]:
                best[nxt_state] = cost
                came_from[nxt_state] = state
                push(open_list, (cost + estimate(nxt), cost, nxt_state))
    return None


def _cut_off(
    grid: WalkGrid, opens: tuple[bytes, bytes, bytes], start_cell: tuple[int, int], goal_index: int
) -> bool:
    """Whether the goal is shut off from the start: working back from it by
    the steps a search may take (into a cell along x only open to a body
    lying across, along y to one lying the other way, on the slant to one
    lying either way; turning and corners left out, so never fewer), the
    cells run out within CUT_OFF_CELLS before coming next to the start.
    False if not known."""
    columns = grid.columns
    along, across, either = opens
    sc, sr = start_cell
    # (The goal, and so every cell worked back from, is open: no cell on
    # the edge, as in find_path.)
    near_start = {
        r * columns + c
        for r in range(sr - 1, sr + 2)
        for c in range(sc - 1, sc + 2)
        if 0 <= c < columns and 0 <= r < grid.rows
    }
    seen = {goal_index}
    todo = [goal_index]
    while todo:
        index = todo.pop()
        came_from: tuple[int, ...] = ()
        if across[index]:
            came_from = (index - 1, index + 1)
        if along[index]:
            came_from += (index - columns, index + columns)
        if either[index]:
            came_from += (index - columns - 1, index - columns + 1, index + columns - 1, index + columns + 1)
        for came in came_from:
            if came in near_start:
                # The start's own cells are set off from whatever is there.
                return False
            if came not in seen and (along[came] or across[came]):
                seen.add(came)
                todo.append(came)
        if len(seen) > CUT_OFF_CELLS:
            return False
    return True


def _states_to_points(
    grid: WalkGrid, came_from: dict[int, int], state: int, goal: Point
) -> list[Point]:
    states = [state]
    while states[-1] in came_from:
        states.append(came_from[states[-1]])
    states.reverse()
    cells: list[int] = []
    for each in states:
        index = each // 2
        if not cells or cells[-1] != index:
            cells.append(index)
    columns = grid.columns
    # From the first cell centre (where it sets off to), never the goal's.
    return [*(grid.centre(i % columns, i // columns) for i in cells[:-1]), goal]


def _straight(grid: WalkGrid, start: Point, end: Point, lying: int) -> bool:
    """Whether a body lying ``lying`` walks straight from ``start`` to
    ``end`` (a step or two) clear of walls and fixtures."""
    return grid.walks_clear(start, end, lying)


def _line_meets(start: Point, end: Point, size: tuple[int, int], rect: pygame.Rect) -> bool:
    """Whether a body of ``size`` whose centre walks the line from ``start``
    to ``end`` overlaps ``rect`` anywhere on the way. A body centred at
    (x, y) stands at (round(x), round(y)), and overlaps ``rect`` for whole
    centres from ``rect.left - width + width // 2 + 1`` to ``rect.right +
    width // 2 - 1`` (and likewise down): so where the line meets that box,
    half a pixel wider each side for the rounding, it overlaps."""
    width, height = size
    low_x = rect.left - width + width // 2 + 0.5
    high_x = rect.right + width // 2 - 0.5
    low_y = rect.top - height + height // 2 + 0.5
    high_y = rect.bottom + height // 2 - 0.5
    # Liang-Barsky: the part of the line (0..1) inside the box.
    enter, leave = 0.0, 1.0
    for origin, delta, low, high in (
        (start[0], end[0] - start[0], low_x, high_x),
        (start[1], end[1] - start[1], low_y, high_y),
    ):
        if delta == 0:
            if origin < low or origin > high:
                return False
            continue
        t1 = (low - origin) / delta
        t2 = (high - origin) / delta
        if t1 > t2:
            t1, t2 = t2, t1
        enter = max(enter, t1)
        leave = min(leave, t2)
        if enter > leave:
            return False
    return True


def clear_sight(obstacles: Obstacles, start: Point, end: Point) -> bool:
    """Whether a body walking straight from ``start`` to ``end`` (lying the
    way that stretch turns it) stays clear of walls, fixtures and whatever
    is shut, on cells that cost no more than where it set off (so
    straightening never cuts across a line)."""
    grid = obstacles.grid
    dx, dy = end[0] - start[0], end[1] - start[1]
    length = math.hypot(dx, dy)
    if length == 0:
        return True
    yaw = yaw_of(dx, dy)
    off_horizontal = abs((yaw + 90.0) % 180.0 - 90.0)
    if abs(off_horizontal - 45.0) <= BODY_TURN_MARGIN_DEG:
        # Near the slant a body keeps lying as it did (body_shape): it must
        # fit either way.
        lyings: tuple[int, ...] = (0, 1)
    else:
        lyings = (1 if faces_across(yaw, None) else 0,)
    steps = max(1, math.ceil(length / SIGHT_STEP))
    first = grid.cell_of(start)
    limit = 0.0
    if first is not None:
        limit = obstacles.cost[first[1] * grid.columns + first[0]]
    for step in range(1, steps + 1):
        share = step / steps
        cell = grid.cell_of((start[0] + dx * share, start[1] + dy * share))
        if cell is None or obstacles.cost[cell[1] * grid.columns + cell[0]] > limit:
            return False
    # Turned to this stretch where it sets off, and all the way.
    return all(grid.walks_clear(start, end, lying, obstacles.rects) for lying in lyings)


def smooth(obstacles: Obstacles, start: Point, path: list[Point]) -> list[Point]:
    """``path`` (from ``start``) with every corner dropped that a straight
    way past it makes unnecessary."""
    if len(path) <= 1:
        return list(path)
    result: list[Point] = []
    anchor = start
    i = 0
    while i < len(path):
        # The furthest point still in straight sight of the anchor.
        j = len(path) - 1
        while j > i and not clear_sight(obstacles, anchor, path[j]):
            j -= 1
        result.append(path[j])
        anchor = path[j]
        i = j + 1
    return result


__all__ = [
    "CELL",
    "MAX_EXPANSIONS",
    "Obstacles",
    "WalkGrid",
    "clear_sight",
    "find_path",
    "smooth",
]
