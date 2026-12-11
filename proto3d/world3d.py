"""T1-1: the game's map coordinates in Panda3D's world, one way only
(simulation -> view).

Map: x right (east), y down (south), px (map_data: 50 px a metre), heights
in px over the floor (FP_FIXTURE_HEIGHTS and the like), yaw in degrees
(-90 north, 0 east), pitch in degrees (up positive).
Panda3D: Z up, right-handed, metres; heading 0 looks along +Y (north here)
and turns counter-clockwise; pitch up positive.
"""

from __future__ import annotations

from math import atan2, degrees, hypot

from map_data import FP_FLOOR_HEIGHT, RectData

PX_PER_M = 50.0

Point = tuple[float, float]
Vec3 = tuple[float, float, float]


def floor_height(floor: int) -> float:
    """How high a floor's floor is over the ground floor's (px)."""
    return (floor - 1) * FP_FLOOR_HEIGHT


def to_world(x: float, y: float, height: float = 0.0) -> Vec3:
    """A map point ``height`` px over the ground floor's floor."""
    return (x / PX_PER_M, -y / PX_PER_M, height / PX_PER_M)


def direction_to_world(dx: float, dy: float) -> Vec3:
    return (dx, -dy, 0.0)


def heading(yaw_deg: float) -> float:
    """Panda3D heading for a map yaw (north -90 -> 0, east 0 -> -90)."""
    return -yaw_deg - 90.0


def pitch(pitch_deg: float) -> float:
    return pitch_deg


def box_corners(rect: RectData, low: float, high: float) -> tuple[Vec3, Vec3]:
    """A map rect from ``low`` to ``high`` px up, as the box's (min, max)
    corners in the world (the y flip swaps the rect's top and bottom)."""
    x, y, width, height = rect
    return to_world(x, y + height, low), to_world(x + width, y, high)


def panel_placement(corners) -> tuple[Vec3, float, float, float]:
    """A door panel (a rectangle's four map corners, as StallDoor.corners)
    as (centre in the world at height 0, heading of its long side, length,
    thickness) in metres: a box from -length/2..length/2 along local X and
    -thickness/2..thickness/2 along local Y, turned by the heading."""
    (ax, ay), (bx, by), (cx, cy), _ = corners
    first = hypot(bx - ax, by - ay)
    second = hypot(cx - bx, cy - by)
    if first >= second:
        along, length, thickness = (bx - ax, by - ay), first, second
    else:
        along, length, thickness = (cx - bx, cy - by), second, first
    middle_x = sum(point[0] for point in corners) / 4
    middle_y = sum(point[1] for point in corners) / 4
    world_x, world_y, _ = direction_to_world(*along)
    return (
        to_world(middle_x, middle_y),
        degrees(atan2(world_y, world_x)),
        length / PX_PER_M,
        thickness / PX_PER_M,
    )
