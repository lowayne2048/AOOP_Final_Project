"""Bodies the shape of a person (R1d-1.4 the player, R1d-3a NPCs).

A body is (across the shoulders, front to back) in px and lies along one
of the map's axes: the one nearer the way its owner faces. It turns to the
other axis only well past the diagonal (BODY_TURN_MARGIN_DEG), so looking
or walking about near 45 degrees does not flip it back and forth.
"""

from __future__ import annotations

import math

BODY_TURN_MARGIN_DEG = 10.0

Body = tuple[int, int]


def faces_across(yaw_deg: float, now_across: bool | None) -> bool:
    """Whether a body facing ``yaw_deg`` lies across the map (facing left or
    right). ``now_across`` is how it lies now (None: no margin)."""
    off_horizontal = abs((yaw_deg + 90.0) % 180.0 - 90.0)  # 0 facing left/right
    if now_across is None:
        return off_horizontal < 45.0
    if now_across:
        return off_horizontal < 45.0 + BODY_TURN_MARGIN_DEG
    return off_horizontal < 45.0 - BODY_TURN_MARGIN_DEG


def yaw_of(dx: float, dy: float) -> float:
    """The yaw (degrees on the map, x right, y down) of a heading."""
    return math.degrees(math.atan2(dy, dx))


def body_size(body: Body, across: bool) -> tuple[int, int]:
    """Width and height on the map of ``body`` lying across or not."""
    shoulders, depth = body
    return (depth, shoulders) if across else (shoulders, depth)
