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
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field

import pygame

from body_shape import Body, body_size, faces_across, yaw_of
from map_data import Point

# How big a cell is (px): a way between two lines is 36 px for a 25 px body,
# so the grid has to be finer than the room to spare in it.
CELL = 4
# A search giving up after this many cells taken from the open list finds
# no way (the whole of V5 is about 9,000 cells).
MAX_EXPANSIONS = 40_000
# How far apart the points checked along a straight stretch are (px).
SIGHT_STEP = 2

_SQRT2 = math.sqrt(2.0)
# The eight neighbours: (dx, dy, cost).
_STEPS = (
    (1, 0, 1.0), (-1, 0, 1.0), (0, 1, 1.0), (0, -1, 1.0),
    (1, 1, _SQRT2), (1, -1, _SQRT2), (-1, 1, _SQRT2), (-1, -1, _SQRT2),
)


def _centred(size: tuple[int, int], x: float, y: float) -> pygame.Rect:
    """The rect of ``size`` centred on (x, y) as a body there would be."""
    rect = pygame.Rect((0, 0), size)
    rect.center = (round(x), round(y))
    return rect


class WalkGrid:
    """Where a body fits in one map, walls and fixtures only.

    ``blocked`` says whether a rect is in a wall, a fixture or out of
    bounds (GameMap without its doors). The grid's cells are counted from
    the top left of ``bounds``, so a restroom moved by whole pixels finds
    the same ways, moved.
    """

    def __init__(
        self,
        bounds: pygame.Rect,
        body: Body,
        blocked: Callable[[pygame.Rect], bool],
    ) -> None:
        self.bounds = pygame.Rect(bounds)
        self.body = body
        self.columns = self.bounds.width // CELL
        self.rows = self.bounds.height // CELL
        # Sizes of the body lying along y (walking up or down) and across.
        self.sizes = (body_size(body, False), body_size(body, True))
        self.blocked = blocked
        self.free: tuple[bytearray, bytearray] = (
            self._fits(self.sizes[0], blocked),
            self._fits(self.sizes[1], blocked),
        )

    def _fits(self, size: tuple[int, int], blocked: Callable[[pygame.Rect], bool]) -> bytearray:
        free = bytearray(self.columns * self.rows)
        for row in range(self.rows):
            for column in range(self.columns):
                x, y = self.centre(column, row)
                free[row * self.columns + column] = not blocked(_centred(size, x, y))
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
        for row in range(first_row, last_row + 1):
            base = row * self.columns
            for column in range(first_column, last_column + 1):
                yield base + column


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


def find_path(obstacles: Obstacles, start: Point, goal: Point) -> list[Point] | None:
    """The cheapest way for the grid's body from ``start`` to ``goal`` (the
    cell centres in between, then ``goal`` itself), or None if there is
    none. The start cell is open whatever is there (it is being stepped
    away from); the goal cell must fit the body one way or the other."""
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
    gx, gy = goal_cell

    def estimate(column: int, row: int) -> float:
        dx = abs(column - gx)
        dy = abs(row - gy)
        return (dx + dy) + (_SQRT2 - 2) * min(dx, dy)

    rows = grid.rows
    best = {start_index: 0.0}
    came_from: dict[int, int] = {}
    open_list = [(estimate(*start_cell), 0.0, start_index)]
    expansions = 0
    closed: set[int] = set()
    while open_list:
        _, so_far, index = heapq.heappop(open_list)
        if index in closed:
            continue
        if index == goal_index:
            return _cells_to_points(grid, came_from, index, start, goal)
        closed.add(index)
        expansions += 1
        if expansions > MAX_EXPANSIONS:
            return None
        column, row = index % columns, index // columns
        for dx, dy, length in _STEPS:
            c, r = column + dx, row + dy
            if not (0 <= c < columns and 0 <= r < rows):
                continue
            nxt = r * columns + c
            if nxt in closed:
                continue
            if dy == 0:
                ok = obstacles.open(nxt, 1)
            elif dx == 0:
                ok = obstacles.open(nxt, 0)
            else:
                # On the slant: the body fits either way there, and neither
                # corner it cuts is shut.
                ok = (
                    obstacles.open(nxt, 0)
                    and obstacles.open(nxt, 1)
                    and obstacles.open(row * columns + c, 1)
                    and obstacles.open(r * columns + column, 0)
                )
            if not ok:
                continue
            cost = so_far + length * (1.0 + obstacles.cost[nxt])
            if cost < best.get(nxt, math.inf):
                best[nxt] = cost
                came_from[nxt] = index
                heapq.heappush(open_list, (cost + estimate(c, r), cost, nxt))
    return None


def _cells_to_points(
    grid: WalkGrid, came_from: dict[int, int], index: int, start: Point, goal: Point
) -> list[Point]:
    cells = [index]
    while cells[-1] in came_from:
        cells.append(came_from[cells[-1]])
    cells.reverse()
    columns = grid.columns
    points = [grid.centre(i % columns, i // columns) for i in cells[1:-1]]
    return [*points, goal] if cells[0] != index else [goal]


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
    lying = 1 if faces_across(yaw_of(dx, dy), None) else 0
    steps = max(1, math.ceil(length / SIGHT_STEP))
    first = grid.cell_of(start)
    limit = 0.0
    if first is not None:
        limit = obstacles.cost[first[1] * grid.columns + first[0]]
    size = grid.sizes[lying]
    for step in range(1, steps + 1):
        share = step / steps
        x, y = start[0] + dx * share, start[1] + dy * share
        cell = grid.cell_of((x, y))
        if cell is None or obstacles.cost[cell[1] * grid.columns + cell[0]] > limit:
            return False
        body = _centred(size, x, y)
        if grid.blocked(body) or body.collidelist(obstacles.rects) != -1:
            return False
    return True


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
