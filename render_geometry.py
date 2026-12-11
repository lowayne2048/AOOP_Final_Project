"""Geometry for the first-person view (R1a).

The world stays the 2D map: every wall, fixture and stall door is seen as a
set of vertical faces standing on its outline. A ``Segment`` is one such face
seen from above. The renderer projects these segments; interaction and line
of sight queries cast single rays against the same list (``cast_ray``), so
what the player sees and what they can reach come from one source.
"""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from dataclasses import dataclass, replace
from math import hypot
from typing import Literal

from map_data import MapData, RectData
from stall_manager import StallManager

Point = tuple[float, float]
SegmentKind = Literal["wall", "partition", "fixture", "door", "exit", "sky"]


@dataclass(frozen=True)
class Segment:
    """One vertical face, from ``a`` to ``b`` on the map. ``stall_id`` names
    the stall a door face belongs to, ``fixture`` the kind of fixture (as in
    ``map_data.Fixture.kind``) a fixture face belongs to."""

    a: Point
    b: Point
    kind: SegmentKind
    stall_id: str | None = None
    fixture: str | None = None
    # M2b: how much higher than its kind's heights a face is (another
    # floor's staircase), and the box (x, y, width, height) a fixture's
    # face is a side of (its top and bottom are drawn from it).
    lift: float = 0.0
    box: RectData | None = None

    @property
    def length(self) -> float:
        return hypot(self.b[0] - self.a[0], self.b[1] - self.a[1])


@dataclass(frozen=True)
class RayHit:
    """Where a ray first meets a segment: ``distance`` from the origin (px),
    ``index`` of the segment in the list cast against, ``along`` how far from
    the segment's ``a`` end the hit is (px) and the ``point`` itself."""

    distance: float
    index: int
    along: float
    point: Point


def rect_segments(
    rect: RectData, kind: SegmentKind, fixture: str | None = None
) -> tuple[Segment, ...]:
    """The four faces of an axis-aligned ``(x, y, width, height)``,
    clockwise from the top-left corner (y grows downwards)."""
    x, y, width, height = rect
    corners = ((x, y), (x + width, y), (x + width, y + height), (x, y + height))
    return polygon_segments(corners, kind, fixture=fixture)


def polygon_segments(
    corners: Sequence[Point],
    kind: SegmentKind,
    stall_id: str | None = None,
    fixture: str | None = None,
) -> tuple[Segment, ...]:
    """The faces of a closed outline through ``corners``."""
    return tuple(
        Segment(
            (float(corners[index][0]), float(corners[index][1])),
            (float(corners[(index + 1) % len(corners)][0]),
             float(corners[(index + 1) % len(corners)][1])),
            kind,
            stall_id,
            fixture,
        )
        for index in range(len(corners))
    )


def static_segments(data: MapData) -> tuple[Segment, ...]:
    """Every face that does not move: walls, stall partitions, fixtures,
    and the way out.

    A map door (such as a restroom's exit) is a gap in the walls with
    nothing behind it, so the side of its rect on the edge of the walkable
    area becomes an "exit" face: the view through the gap ends there.
    Faces shared by touching walls are kept; the depth buffer hides them.
    """
    segments: list[Segment] = []
    for wall in data.walls:
        segments.extend(rect_segments(wall, "wall"))
    for rect in data.sky:
        segments.extend(rect_segments(rect, "sky"))
    for partition in data.partitions:
        segments.extend(rect_segments(partition, "partition"))
    for fixture in data.fixtures:
        segments.extend(_box_segments(fixture.rect, fixture.kind))
    for fixture in data.scenery:  # M1b.1, M2a
        segments.extend(_box_segments(fixture.rect, fixture.kind))
    for step in data.steps:  # M2a
        segments.extend(_box_segments(step.rect, step.kind))
    for box in data.lifted:  # M2b
        segments.extend(_box_segments(box.rect, box.kind, box.lift))
    for door in data.doors:
        exit_face = _exit_face(door.rect, data.walkable_bounds)
        if exit_face is not None:
            segments.append(exit_face)
    return tuple(segments)


def _box_segments(rect: RectData, kind: str, lift: float = 0.0) -> tuple[Segment, ...]:
    """A fixture's four faces, each knowing its box (M2b)."""
    return tuple(
        replace(segment, lift=lift, box=rect) for segment in rect_segments(rect, "fixture", kind)
    )


def _exit_face(rect: RectData, bounds: RectData) -> Segment | None:
    x, y, width, height = rect
    left, top, bounds_width, bounds_height = bounds
    right, bottom = left + bounds_width, top + bounds_height
    if y + height == bottom:
        return Segment((x, bottom), (x + width, bottom), "exit")
    if y == top:
        return Segment((x, top), (x + width, top), "exit")
    if x == left:
        return Segment((left, y), (left, y + height), "exit")
    if x + width == right:
        return Segment((right, y), (right, y + height), "exit")
    return None


def door_segments(stall_manager: StallManager | None) -> tuple[Segment, ...]:
    """The faces of every stall door panel at its current angle."""
    if stall_manager is None:
        return ()
    segments: list[Segment] = []
    for stall_id, stall in stall_manager.stalls.items():
        segments.extend(polygon_segments(stall.door.corners, "door", stall_id))
    return tuple(segments)


def cast_ray(
    origin: Point,
    direction: Point,
    segments: Iterable[Segment],
    max_distance: float = float("inf"),
) -> RayHit | None:
    """The first segment a ray from ``origin`` along ``direction`` meets
    within ``max_distance`` (px), or None. ``direction`` need not be a unit
    vector. A ray starting exactly on a segment does not hit it."""
    length = hypot(direction[0], direction[1])
    if length == 0:
        raise ValueError("a ray needs a direction")
    dx, dy = direction[0] / length, direction[1] / length
    ox, oy = origin
    best: RayHit | None = None
    best_distance = max_distance
    for index, segment in enumerate(segments):
        (x1, y1), (x2, y2) = segment.a, segment.b
        ex, ey = x2 - x1, y2 - y1
        denominator = dx * ey - dy * ex
        if denominator == 0:
            continue  # parallel to the face
        distance = ((x1 - ox) * ey - (y1 - oy) * ex) / denominator
        fraction = ((x1 - ox) * dy - (y1 - oy) * dx) / denominator
        if 0 < distance <= best_distance and 0 <= fraction <= 1:
            best_distance = distance
            best = RayHit(
                distance,
                index,
                fraction * hypot(ex, ey),
                (ox + dx * distance, oy + dy * distance),
            )
    return best
