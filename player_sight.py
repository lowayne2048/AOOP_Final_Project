"""What the player can see on a floor of the big map (M4-2).

NPCs stand up from their seats, and are gone from them, only where the
player does not see it. Seen is whatever is within the view (a little wider
than it is drawn, so turning a bit shows nobody popping up) with no wall in
between; walls have gaps where their windows and doorways are, and fixtures
(desks, sills, doors standing open) hide nobody.
"""

from __future__ import annotations

import math
from collections.abc import Iterable

import pygame

from fp_camera import DEFAULT_FOV_DEG
from map_data import Point, RectData

# Beyond each side of the view (degrees).
VIEW_MARGIN_DEG = 15.0
# How far from its middle a person is looked for (px): their shoulders, and
# an arm.
PERSON_REACH = 16


def sees(
    eye: Point,
    yaw_deg: float,
    person: Point,
    walls: Iterable[RectData | pygame.Rect],
    half_deg: float | None = None,
) -> bool:
    """Whether someone at ``eye`` looking along ``yaw_deg`` sees any of a
    person standing at ``person`` (B5: within ``half_deg`` of the middle of
    the view; the player's view and its margin unless given)."""
    x, y = person
    reach = PERSON_REACH
    spots = [(x, y), (x - reach, y), (x + reach, y), (x, y - reach), (x, y + reach)]
    if math.dist(eye, person) <= 2 * reach:
        return True
    half = DEFAULT_FOV_DEG / 2 + VIEW_MARGIN_DEG if half_deg is None else half_deg
    spots = [spot for spot in spots if _off(eye, yaw_deg, spot) <= half]
    if not spots:
        return False
    shut = [pygame.Rect(wall) for wall in walls]
    return any(not any(wall.clipline(eye, spot) for wall in shut) for spot in spots)


def _off(eye: Point, yaw_deg: float, spot: Point) -> float:
    """How far ``spot`` is from the middle of the view (degrees)."""
    yaw = math.degrees(math.atan2(spot[1] - eye[1], spot[0] - eye[0]))
    return abs((yaw - yaw_deg + 180.0) % 360.0 - 180.0)
