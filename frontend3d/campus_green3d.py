"""M1c-6e: what grows on the campus and the pond (campus_plan), seen only,
as the rest of the campus (campus3d: not lit; the ground in layers).

Trees where campus_plan has them: along the north and east walls, in pits
round the outside of the courtyard group (their edges high enough to sit
on), in the ecology area, the gardens, the green belt and by the pond. In
the ecology area and the green belt shrubs too, benches in the green belt;
the two gardens by the gate a low hedge round flowers. The pond: its water
in a stone edge, the path round it on its lawn.

Each tree, shrub and bed has its own random numbers, seeded by where it
stands (the game's are not touched): the same each time.
"""

from __future__ import annotations

from math import cos, pi, sin
from random import Random

from panda3d.core import NodePath

import campus_plan as cp
from frontend3d import colors3d
from frontend3d.campus3d import FOOT, LAWN, MARKS, campus_box, finish, world
from frontend3d.geometry import Mesh, Rgb
from frontend3d.sports3d import lay, strip

TREE_HIGH = (7.5, 10.0)
TRUNK = (0.2, 0.13)  # its radius at the foot, under the leaves
PIT_EDGE = (0.3, 0.45)  # a pit's edge: wide, high (a seat)
HEDGE = (0.5, 0.6)  # wide, high
BENCH = (1.8, 0.45, 0.45)  # long, deep, high
STONE = 0.5  # the pond's stone edge, wide
WATER_LAYER = MARKS + 1  # over the path's layer (the water and the stones)
SHRUBS_IN_WOODS = 26


class Green:
    def __init__(self) -> None:
        self.ground = Mesh("campus_green_ground")  # the pond's lawn
        self.path = Mesh("campus_green_path")  # the path round the pond
        self.water = Mesh("campus_green_water")  # the water and its stones
        self.solid = Mesh("campus_green")  # trees, shrubs, hedges, pits, benches


def green_parts() -> Green:
    parts = Green()
    for x, y in cp.TREE_PITS:
        _pit(parts.solid, x, y)
    for x, y in (*cp.TREE_ROWS, *cp.TREE_PITS, *cp.TREES):
        tree(parts.solid, x, y)
    _woods(parts.solid)
    _gardens(parts.solid)
    _green_belt(parts.solid)
    _pond(parts)
    return parts


def build_green() -> NodePath:
    parts = green_parts()
    root = NodePath("campus_green")
    for mesh, layer in ((parts.ground, LAWN), (parts.path, MARKS), (parts.water, WATER_LAYER)):
        finish(mesh, shade=False)
        root.attachNewNode(mesh.node()).setDepthOffset(layer)
    finish(parts.solid)
    root.attachNewNode(parts.solid.node())
    return root


def _named(name: str) -> cp.Rect:
    return next(rect for kind, rect in cp.LAWNS if kind == name)


# --- trees and shrubs ---------------------------------------------------------


def tree(mesh: Mesh, x: float, y: float, foot: float = 0.0) -> None:
    """A broadleaf tree: a trunk, leaves in heaps from a third of its height
    up."""
    random = Random(f"campus tree {x:.2f} {y:.2f}")
    high = random.uniform(*TREE_HIGH)
    leaves = random.choice(colors3d.GARDEN_LEAVES)
    trunk_top = high * 0.5
    mesh.lathe(world(x, y, FOOT + foot), [(0.0, TRUNK[0]), (trunk_top, TRUNK[1])], colors3d.GARDEN_BARK, 6)
    crown = high * 0.3
    for index in range(5):
        angle = 2 * pi * index / 5 + random.uniform(-0.4, 0.4)
        reach = 0.0 if index == 0 else crown * random.uniform(0.45, 0.7)
        up = high - crown * (1.0 if index == 0 else random.uniform(1.0, 1.4))
        size = crown * (1.0 if index == 0 else random.uniform(0.65, 0.85))
        at = world(x + reach * cos(angle), y + reach * sin(angle), FOOT + foot + up)
        mesh.ball(at, (size, size * 0.85), leaves, random, 9)


def shrub(mesh: Mesh, x: float, y: float, size: float, color: Rgb) -> None:
    random = Random(f"campus shrub {x:.2f} {y:.2f}")
    mesh.ball(world(x, y, FOOT + size * 0.7), (size, size * 0.75), color, random, 8)


def _pit(mesh: Mesh, x: float, y: float) -> None:
    """Its edge round it, high enough to sit on; the earth inside."""
    half, (wide, high) = cp.TREE_PIT / 2, PIT_EDGE
    color = colors3d.CAMPUS_PIT
    for lo, hi in (
        ((x - half, y - half), (x + half, y - half + wide)),
        ((x - half, y + half - wide), (x + half, y + half)),
        ((x - half, y - half + wide), (x - half + wide, y + half - wide)),
        ((x + half - wide, y - half + wide), (x + half, y + half - wide)),
    ):
        campus_box(mesh, (*lo, 0), (*hi, high), color)
    inner = half - wide
    campus_box(mesh, (x - inner, y - inner, 0), (x + inner, y + inner, high - 0.1), colors3d.CAMPUS_EARTH)


def _woods(mesh: Mesh) -> None:
    """Shrubs between the ecology area's trees."""
    x0, y0, x1, y1 = _named("生態區")
    random = Random("campus woods")
    trees = [t for t in cp.TREES if x0 <= t[0] <= x1 and y0 <= t[1] <= y1]
    placed = 0
    while placed < SHRUBS_IN_WOODS:
        x, y = random.uniform(x0 + 1.5, x1 - 1.5), random.uniform(y0 + 1.5, y1 - 1.5)
        if any((x - tx) ** 2 + (y - ty) ** 2 < 4.0 for tx, ty in trees):
            continue
        shrub(mesh, x, y, random.uniform(0.7, 1.3), random.choice((colors3d.GARDEN_SHRUB, colors3d.GARDEN_BUSH)))
        placed += 1


def _gardens(mesh: Mesh) -> None:
    """A low hedge round each garden by the gate, flowers in heaps inside."""
    wide, high = HEDGE
    for name, rect in cp.LAWNS:
        if name != "花園":
            continue
        x0, y0, x1, y1 = rect
        for lo, hi in (((x0, y0), (x1, y0 + wide)), ((x0, y1 - wide), (x1, y1)),
                       ((x0, y0 + wide), (x0 + wide, y1 - wide)), ((x1 - wide, y0 + wide), (x1, y1 - wide))):
            campus_box(mesh, (*lo, 0), (*hi, high), colors3d.GARDEN_BUSH)
        random = Random(f"campus garden {x0:.1f}")
        for row in range(2):
            y = y0 + (y1 - y0) * (row + 1) / 3
            at = x0 + 2.5
            while at < x1 - 2.5:
                color = random.choice(colors3d.CAMPUS_FLOWERS)
                shrub(mesh, at, y + random.uniform(-0.5, 0.5), random.uniform(0.45, 0.6), color)
                at += random.uniform(1.6, 2.4)


def _green_belt(mesh: Mesh) -> None:
    """Benches facing in along its long sides, shrubs at its corners."""
    x0, y0, x1, y1 = _named("綠帶")
    long, deep, high = BENCH
    for y, way in ((y0 + 3, 1), (y1 - 3, -1)):
        for share in (0.3, 0.5, 0.7):
            x = x0 + (x1 - x0) * share
            _bench(mesh, x, y, way)
    random = Random("campus green belt")
    for x, y in ((x0 + 3, y0 + 8), (x1 - 3, y0 + 8), (x0 + 3, y1 - 8), (x1 - 3, y1 - 8), ((x0 + x1) / 2, (y0 + y1) / 2)):
        for _ in range(3):
            shrub(mesh, x + random.uniform(-1.5, 1.5), y + random.uniform(-1.5, 1.5), random.uniform(0.6, 1.0), colors3d.GARDEN_SHRUB)


def _bench(mesh: Mesh, x: float, y: float, way: int) -> None:
    long, deep, high = BENCH
    color, legs = colors3d.CAMPUS_BENCH, colors3d.CAMPUS_POST
    campus_box(mesh, (x - long / 2, y - deep / 2, high - 0.06), (x + long / 2, y + deep / 2, high), color)
    back = y - way * deep / 2
    campus_box(mesh, (x - long / 2, back - 0.03, high + 0.1), (x + long / 2, back + 0.03, high + 0.45), color)
    for lx in (x - long / 2 + 0.1, x + long / 2 - 0.16):
        campus_box(mesh, (lx, y - deep / 2, 0), (lx + 0.06, y + deep / 2, high - 0.06), legs)


# --- the pond -----------------------------------------------------------------


def _pond(parts: Green) -> None:
    lay(parts.ground, list(cp.POND_LAWN), colors3d.CAMPUS_LAWN)
    strip(parts.path, cp.pond_path(), cp.POND_PATH_WIDTH, colors3d.CAMPUS_PAVING, closed=True)
    middle = cp.POND_MIDDLE
    outline = cp.pond_outline()
    for a, b in zip(outline, outline[1:] + outline[:1]):
        lay(parts.water, [middle, a, b], colors3d.POND_WATER)
    # The stones round it, half on the water's edge.
    mx, my = middle
    for a, b in zip(outline, outline[1:] + outline[:1]):
        outer = []
        for x, y in (a, b):
            reach = ((x - mx) ** 2 + (y - my) ** 2) ** 0.5
            share = (reach + STONE) / reach
            outer.append((mx + (x - mx) * share, my + (y - my) * share))
        lay(parts.water, [a, b, outer[1], outer[0]], colors3d.POND_STONE)
