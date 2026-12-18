"""What of the campus the player can see, for the simulation (M5-4a, the user).

The user: the campus is seldom looked at (from a window, the hallway's
edge), so who is out there is worked out only as closely as it is seen.
Out of sight nobody on the campus runs into anyone, and the other
buildings' pupils are not there at all (outings: they come out where the
player is about to look, and go once out of sight a while).

Two questions, both in the ground floor's map px:

- ``in_view(point)``: whether the player sees someone standing there now
  (player_sight's view and its margin, the walls of the player's floor;
  from upstairs, out over the parapets, as frontend3d's sight3d).
- ``near_view(point)``: whether it is anywhere the player might see within
  a turn of the head: ``WIDE_DEG`` either side of the view, worked out for
  each ``CELL_PX`` square of the campus every ``EVERY_S`` (any of its middle
  and corners).

Neither is seen beyond ``SIGHT_PX`` (as far as the view draws anyone out
there). Without a player (``eye`` None) nothing is seen.
"""

from __future__ import annotations

import math
from collections.abc import Callable, Mapping, Sequence

import pygame

from fp_camera import DEFAULT_FOV_DEG
from map_data import Point, RectData
from player_sight import sees

PX_PER_M = 50
SIGHT_PX = 100 * PX_PER_M  # (frontend3d.view3d draws nobody out there further off)
CELL_PX = 10 * PX_PER_M
EVERY_S = 0.25
WIDE_DEG = 45.0  # beyond each side of the view
# Out of sight this long, one is taken to be out of sight (outings).
LINGER_S = 3.0

# (floor, where the eye is, which way it looks in degrees) or None.
Eye = tuple[int, Point, float] | None


class CampusSight:
    """``eye()``: where the player is this frame; ``walls``: each floor's
    (what hides anyone behind it, as the view's)."""

    def __init__(self, eye: Callable[[], Eye], walls: Mapping[int, Sequence[RectData | pygame.Rect]]) -> None:
        self._eye = eye
        self._walls = {floor: [pygame.Rect(wall) for wall in rects] for floor, rects in walls.items()}
        self._now: Eye = None
        self._cells: dict[tuple[int, int], bool] = {}
        self._since_s = math.inf  # since the cells were last worked out

    def update(self, dt: float) -> None:
        """A frame on: where the player is now; the cells now and then."""
        self._now = self._eye()
        self._since_s += dt
        if self._since_s >= EVERY_S:
            self._cells = {}
            self._since_s = 0.0

    @property
    def watching(self) -> bool:
        """Whether there is anyone to see anything."""
        return self._now is not None

    def in_view(self, point: Point) -> bool:
        now = self._now
        if now is None:
            return False
        floor, eye, yaw = now
        if math.dist(eye, point) > SIGHT_PX:
            return False
        return sees(eye, yaw, point, self._walls.get(floor, ()))

    def near_view(self, point: Point) -> bool:
        if self._now is None:
            return False
        cell = (int(point[0] // CELL_PX), int(point[1] // CELL_PX))
        seen = self._cells.get(cell)
        if seen is None:
            seen = self._cells[cell] = self._cell_seen(cell)
        return seen

    def _cell_seen(self, cell: tuple[int, int]) -> bool:
        now = self._now
        assert now is not None
        floor, eye, yaw = now
        left, top = cell[0] * CELL_PX, cell[1] * CELL_PX
        spots = [
            (left + CELL_PX / 2, top + CELL_PX / 2),
            (left, top), (left + CELL_PX, top), (left, top + CELL_PX), (left + CELL_PX, top + CELL_PX),
        ]
        half = DEFAULT_FOV_DEG / 2 + WIDE_DEG
        walls = self._walls.get(floor, ())
        for spot in spots:
            if math.dist(eye, spot) > SIGHT_PX + CELL_PX:
                continue
            if _off(eye, yaw, spot) > half and math.dist(eye, spot) > CELL_PX:
                continue
            if not any(wall.clipline(eye, spot) for wall in walls):
                return True
        return False


def _off(eye: Point, yaw_deg: float, spot: Point) -> float:
    """How far ``spot`` is from the middle of the view (degrees)."""
    yaw = math.degrees(math.atan2(spot[1] - eye[1], spot[0] - eye[0]))
    return abs((yaw - yaw_deg + 180.0) % 360.0 - 180.0)


__all__ = ["CELL_PX", "EVERY_S", "LINGER_S", "SIGHT_PX", "WIDE_DEG", "CampusSight", "Eye"]
