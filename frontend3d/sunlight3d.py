"""M1c-5: the sun through a classroom's outer windows, painted: a paler
patch for each pane on the floor, the desks and the chairs, each thing's
own shadow left out of what is under it. Worked out once, when the room is
built (no second light, no shadows to draw each frame).
"""

from __future__ import annotations

from panda3d.core import NodePath, TransparencyAttrib

from frontend3d.colors3d import (
    SUNLIGHT as COLOR,
)
from frontend3d.geometry import Rgb
from frontend3d.shapes3d import NO_SHADOW, Shapes
from map_data import FP_FIXTURE_HEIGHTS, RectData

# How far the light goes into the room, and along it, for each px down.
INTO, ALONG = 0.95, 0.42
STRENGTH = 0.55
LIFT = 0.35  # px over what it falls on
CURTAIN = 9  # px of a window its curtains keep dark on both sides

Polygon = list[tuple[float, float]]


def clip(polygon: Polygon, axis: int, at: float, side: int) -> Polygon:
    """What of it is past ``at`` along ``axis`` (0: x, 1: y), towards
    ``side`` (+1, -1)."""
    kept: Polygon = []
    for a, b in zip(polygon, polygon[1:] + polygon[:1]):
        da, db = (a[axis] - at) * side, (b[axis] - at) * side
        if da >= 0:
            kept.append(a)
        if da * db < 0:
            share = da / (da - db)
            kept.append((a[0] + (b[0] - a[0]) * share, a[1] + (b[1] - a[1]) * share))
    return kept if len(kept) >= 3 else []


def within(polygon: Polygon, rect: RectData) -> Polygon:
    x, y, width, depth = rect
    for axis, at, side in ((0, x, 1), (0, x + width, -1), (1, y, 1), (1, y + depth, -1)):
        polygon = clip(polygon, axis, at, side)
        if not polygon:
            return []
    return polygon


def without(polygon: Polygon, rect: RectData) -> list[Polygon]:
    """The rest of it, in pieces."""
    if not within(polygon, rect):
        return [polygon]
    x, y, width, depth = rect
    middle = clip(clip(polygon, 0, x, 1), 0, x + width, -1)
    pieces = [clip(polygon, 0, x, -1), clip(polygon, 0, x + width, 1), clip(middle, 1, y, -1), clip(middle, 1, y + depth, 1)]
    return [piece for piece in pieces if piece]


def patch(x: float, wall_y: float, width: float, low: float, high: float, on: float) -> Polygon:
    """Where the light of an opening (``width`` from ``x``, from ``low`` to
    ``high``) falls at the height ``on``."""
    low = max(low, on)
    near, far = low - on, high - on
    return [
        (x + near * ALONG, wall_y + near * INTO),
        (x + width + near * ALONG, wall_y + near * INTO),
        (x + width + far * ALONG, wall_y + far * INTO),
        (x + far * ALONG, wall_y + far * INTO),
    ]


def panes(x: float, width: float) -> list[tuple[float, float, float, float]]:
    """(x, width, low, high) of what lets the light in."""
    low, high = FP_FIXTURE_HEIGHTS["window_mullion"]
    bar_low, bar_high = FP_FIXTURE_HEIGHTS["window_transom"]
    left, right = x + CURTAIN, x + width - CURTAIN
    quarter = (right - left) / 4
    lower = [(left + quarter * index + 1.5, quarter - 3, low + 3, bar_low - 3) for index in range(4)]
    half = (right - left) / 2
    return lower + [(left + half * index + 1.5, half - 3, bar_high + 2, high - 3) for index in range(2)]


def sunlight(classroom) -> NodePath:
    room = classroom.room
    things = {"desk": [], "chair": []}
    openings = []
    for fixture in classroom.plan.map.fixtures:
        x, y, width, depth = fixture.rect
        inside = room[0] <= x < room[0] + room[2] and room[1] - 30 <= y < room[1] + room[3]
        if inside and fixture.kind in things:
            things[fixture.kind].append(fixture.rect)
        elif inside and fixture.kind == "window_sill" and y < room[1]:
            openings += [(y + depth / 2, pane) for pane in panes(x, width)]
    desk, chair = (FP_FIXTURE_HEIGHTS[kind][1] for kind in ("desk", "chair"))
    mesh = Shapes("sunlight", classroom.base)
    for wall_y, (x, width, low, high) in openings:
        for on, areas, over in (
            (0.0, [room], [(desk, things["desk"]), (chair, things["chair"])]),
            (chair, things["chair"], [(desk, things["desk"])]),
            (desk, things["desk"], []),
        ):
            light = patch(x, wall_y, width, low, high, on)
            for area in areas:
                pieces = [piece] if (piece := within(light, area)) else []
                for height, rects in over:
                    drop = height - on
                    for left, top, wide, deep in rects:
                        shadow = (left + drop * ALONG, top + drop * INTO, wide, deep)
                        pieces = [rest for piece in pieces for rest in without(piece, shadow)]
                for piece in pieces:
                    # The map's y goes down: turned round, it faces up.
                    corners = [mesh.at(px, py, on + LIFT) for px, py in piece]
                    mesh.flat(corners[::-1], COLOR, (0, 0, 1))
    node = NodePath(mesh.node())
    node.setLightOff(1)
    node.setShaderOff(1)
    node.setTransparency(TransparencyAttrib.MAlpha)
    node.setAlphaScale(STRENGTH)
    node.setDepthWrite(False)
    node.hide(NO_SHADOW)
    return node
