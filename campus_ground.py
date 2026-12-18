"""M1c-7b: the campus round the home building, walked by the player.

The ground floor's map (floor_plan) is the home building only, and so is
everything that reads it: the NPCs' ways (walk_grid), the 3D boxes. Out
past its edge the player walks the campus (campus_plan.obstacles, in the
ground floor's map px): ``CampusGround`` says what blocks there, looked up
by squares (``CELL_PX``) so that the few hundred things out there cost a
step no more than a handful. Nobody but the player goes out (M5-3 will).
"""

from __future__ import annotations

from collections import defaultdict
from functools import lru_cache
from math import ceil, floor

import pygame

import campus_plan as cp

CELL_PX = 250  # 5 m


class CampusGround:
    """What blocks the player out on the campus, in the ground floor's map
    px: ``bounds`` (inside the campus wall), ``rects`` (what stands there)
    and which of them are walls (``walls``: walking into one costs
    urgency)."""

    def __init__(self) -> None:
        x0, y0, x1, y1 = cp.walk_area()
        (left, top), (right, bottom) = cp.to_map(x0, y1), cp.to_map(x1, y0)
        left, top, right, bottom = ceil(left), ceil(top), floor(right), floor(bottom)  # (inwards)
        self.bounds = pygame.Rect(left, top, right - left, bottom - top)
        self.rects: list[pygame.Rect] = []
        self.walls: list[bool] = []
        self.kinds: list[str] = []
        self._cells: dict[tuple[int, int], list[int]] = defaultdict(list)
        for obstacle in cp.obstacles():
            index = len(self.rects)
            rect = pygame.Rect(cp.to_map_rect(obstacle.rect))
            self.rects.append(rect)
            self.walls.append(obstacle.wall)
            self.kinds.append(obstacle.kind)
            for cell in _cells_of(rect):
                self._cells[cell].append(index)

    def hits(self, rect: pygame.Rect) -> list[int]:
        """The things ``rect`` overlaps (indices into ``rects``)."""
        found = set()
        for cell in _cells_of(rect):
            for index in self._cells.get(cell, ()):
                if index not in found and rect.colliderect(self.rects[index]):
                    found.add(index)
        return sorted(found)

    def blocks(self, rect: pygame.Rect) -> bool:
        return not self.bounds.contains(rect) or bool(self.hits(rect))

    def wall_hit(self, rect: pygame.Rect) -> bool:
        """Whether ``rect`` is in a wall out here: a building's, the
        campus wall (its edge), a gate's pillar or (M5-3a) a tree."""
        return not self.bounds.contains(rect) or any(self.walls[i] for i in self.hits(rect))


@lru_cache(maxsize=1)
def campus_ground() -> CampusGround:
    """The one there is (it never changes)."""
    return CampusGround()


def _cells_of(rect: pygame.Rect):
    for cx in range(rect.left // CELL_PX, (rect.right - 1) // CELL_PX + 1):
        for cy in range(rect.top // CELL_PX, (rect.bottom - 1) // CELL_PX + 1):
            yield (cx, cy)
