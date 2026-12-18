"""M4-3: who of the NPCs the player can see, so that nobody else is drawn.

Panda3D leaves out what is beside the view, but not what is behind a wall,
and draws everyone near once more for the shadows. Here someone is seen if
any of them (``REACH_PX`` round their middle: their steps and swinging arms,
and their shadow, which the key light casts straight down) is

- within the camera's view, as it is this frame (``in_view``);
- not behind walls: exactly, not by a few lines of sight, so that nobody
  pops up late in a gap (windows and doorways are gaps in the walls);
- on another floor: seen through a staircase's opening. Every floor's slab
  hides what is past it anywhere else; M5-4a: with ``slabs``, only within
  the building (where each floor's floor is): past its edge, out over the
  parapets, those below on the walkway and the campus are seen.

What hides less (stalls' panels, doors, desks, parapets, the stairs
themselves) is taken not to hide anyone.
"""

from __future__ import annotations

import math
from collections.abc import Mapping, Sequence

import pygame

from frontend3d.world3d import PX_PER_M, floor_height, to_world
from map_data import Point, RectData

REACH_PX = 28.0
TALL_PX = 95.0  # the tallest, with hair to spare
# Nothing is hidden nearer than this to the eye's plane (px).
NEAR_PX = 0.5


def in_view(camera, lens, render):
    """``seen(x, y, base)``: whether anyone standing at map (x, y) on a
    floor ``base`` px up is within the view of ``camera`` as it is now."""
    from panda3d.core import BoundingSphere, BoundingVolume, Point3

    frustum = lens.makeBounds()
    frustum.xform(camera.getMat(render))
    radius = math.hypot(REACH_PX, TALL_PX / 2) / PX_PER_M

    def seen(x: float, y: float, base: float) -> bool:
        ball = BoundingSphere(Point3(*to_world(x, y, base + TALL_PX / 2)), radius)
        return frustum.contains(ball) != BoundingVolume.IF_no_intersection

    return seen


def clear(eye: Point, person: Point, walls: Sequence[pygame.Rect]) -> bool:
    """Whether anything within ``REACH_PX`` either side of ``person``, as
    seen from ``eye``, has no wall in front of it."""
    ex, ey = eye
    dx, dy = person[0] - ex, person[1] - ey
    distance = math.hypot(dx, dy)
    if distance <= 2 * REACH_PX:
        return True
    ux, uy = dx / distance, dy / distance
    sideways = (-uy * REACH_PX, ux * REACH_PX)
    xs = (ex, person[0] + sideways[0], person[0] - sideways[0])
    ys = (ey, person[1] + sideways[1], person[1] - sideways[1])
    left, top = math.floor(min(xs)), math.floor(min(ys))
    between = pygame.Rect(left, top, math.ceil(max(xs)) - left + 1, math.ceil(max(ys)) - top + 1)
    hidden = []  # of the line across at the person, what each wall hides
    for index in between.collidelistall(walls):  # type: ignore[arg-type]
        span = _hides(ex, ey, ux, uy, distance, walls[index])
        if span is not None:
            hidden.append(span)
    hidden.sort()
    reached = -REACH_PX
    for low, high in hidden:
        if low > reached:
            return True
        reached = max(reached, high)
        if reached >= REACH_PX:
            return False
    return True


def _hides(ex: float, ey: float, ux: float, uy: float, distance: float, wall: pygame.Rect) -> tuple[float, float] | None:
    """From where to where ``wall`` hides the line across the sight at
    ``distance`` (px from its middle); None if it is not in front of it."""
    corners = []
    for x, y in (wall.topleft, wall.topright, wall.bottomright, wall.bottomleft):
        rx, ry = x - ex, y - ey
        corners.append((rx * ux + ry * uy, ry * ux - rx * uy))  # how far ahead, how far across
    spans = []
    previous = corners[-1]
    for corner in corners:
        (a, p), (b, q) = previous, corner
        previous = corner
        if a > b:
            a, p, b, q = b, q, a, p
        if b < NEAR_PX or a > distance:
            continue
        # The part of this side between the eye and the person.
        for ahead in (max(a, NEAR_PX), min(b, distance)):
            across = p if b == a else p + (q - p) * (ahead - a) / (b - a)
            spans.append(across * distance / ahead)
        if b == a:
            spans.append(q * distance / a)
    return (min(spans), max(spans)) if spans else None


class Sight:
    """What can be seen from the ``eye`` (map x, y), ``height`` px over the
    ground floor's floor, past the ``walls`` of each floor; with
    ``openings``, where the floors' slabs are open; M5-4a: with ``slabs``,
    how far each floor's slab reaches (none given: everywhere)."""

    def __init__(
        self, eye: Point, height: float, walls: Mapping[int, Sequence[RectData | pygame.Rect]],
        openings: Sequence[RectData] = (), slabs: Mapping[int, RectData | pygame.Rect] | None = None,
    ) -> None:
        self.eye, self.height = eye, height
        self.walls = walls
        self.floors = sorted(walls)
        reach = 2 * math.ceil(REACH_PX)
        self.openings = [pygame.Rect(opening).inflate(reach, reach) for opening in openings]
        self.slabs = {floor: pygame.Rect(rect) for floor, rect in (slabs or {}).items()}
        # The floor the eye is over.
        self.floor = max((floor for floor in self.floors if floor_height(floor) <= height), default=self.floors[0])

    def sees(self, person: Point, floor: int) -> bool:
        """Whether anyone standing at ``person`` on ``floor`` is in sight."""
        if floor == self.floor:
            return clear(self.eye, person, self.walls[floor])
        through = self._through_the_slabs(person, floor_height(floor))
        if through is None:
            return False
        near, far = through
        return clear(self.eye, near, self.walls[self.floor]) and clear(far, person, self.walls[floor])

    def _through_the_slabs(self, person: Point, feet: float) -> tuple[Point, Point] | None:
        """Where the sight of them goes through the first slab in between
        and leaves the last; None if a slab is in the way."""
        eye, height = self.eye, self.height
        near, far = person, eye
        for floor in self.floors[1:]:
            slab = floor_height(floor)
            # How far along the sight of their feet, and of their head, goes
            # through this slab, if it does.
            head = feet + TALL_PX
            if not (height < slab <= feet or height > slab >= head):
                continue
            shares = [(slab - height) / (part - height) for part in (feet, head)]
            ends = [
                (eye[0] + (person[0] - eye[0]) * share, eye[1] + (person[1] - eye[1]) * share)
                for share in sorted(shares)
            ]
            slab = self.slabs.get(floor)
            past = [] if slab is None else [end for end in ends if not slab.collidepoint(end)]
            if past:
                inside = (past[0], past[0])  # (M5-4a: past the building's edge)
            else:
                for opening in self.openings:
                    inside = opening.clipline(*ends)
                    if inside:
                        break
                else:
                    return None
            near = min(near, inside[0], key=lambda point: math.dist(point, eye))
            far = max(far, inside[1], key=lambda point: math.dist(point, eye))
        return near, far


__all__ = ["REACH_PX", "Sight", "clear", "in_view"]
