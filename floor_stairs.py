"""The way up and down the big map's stairs, for its NPCs (M5-1).

The floors are one over another on the same map coordinates: up the left
flight to the landing halfway, across it, and on up the next floor's right
flight; down is the same way back. Each keeps to their right, on the flights
and on the landing. Halfway across the landing someone is on the other floor
(as the player is, FloorScene).
"""

from __future__ import annotations

from floor_plan import FLIGHT, LANDING, STAIR_WALL, TREADS, FloorPlan
from map_data import FP_FLOOR_HEIGHT, Point, RectData

# From the middle of a flight, to one's own side.
KEEP = 17
# Across the landing, from its far end: west, and east (clear of the low wall).
ACROSS_WEST, ACROSS_EAST = 20, 48


def stair_way(stairs: RectData, up: bool) -> tuple[list[Point], list[Point]]:
    """From the hallway's end of a staircase to its middle of the landing,
    and on from there to the hallway's end again, a floor up or down."""
    x, top, width, depth = stairs
    far, near = top + LANDING, top + depth - LANDING
    left, right = x + FLIGHT / 2, x + width - FLIGHT / 2
    if up:
        first, second, across = left + KEEP, right - KEEP, top + ACROSS_EAST
    else:
        first, second, across = right + KEEP, left - KEEP, top + ACROSS_WEST
    middle = (x + FLIGHT + STAIR_WALL / 2, across)
    return (
        [(first, near), (first, far), (first, across), middle],
        [(second, across), (second, far), (second, near)],
    )


def stair_height(plan: FloorPlan, x: float, y: float) -> float:
    """How far over (or under) its floor's floor someone at (x, y) stands:
    along the slope of a flight, level on the landing halfway."""
    for left, top, width, depth in plan.stairwells:
        if left <= x < left + width and top <= y < top + depth:
            near, far = top + depth - LANDING, top + LANDING
            if y >= near:
                return 0.0
            share = min(1.0, (near - y) / (near - far) * TREADS / (TREADS - 0.5))
            half = FP_FLOOR_HEIGHT / 2
            return share * half if x < left + FLIGHT + STAIR_WALL / 2 else -share * half
    return 0.0


__all__ = ["stair_height", "stair_way"]
