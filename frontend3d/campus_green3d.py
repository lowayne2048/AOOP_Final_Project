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
from frontend3d.campus3d import FOOT, LAWN, MARKS, campus_box, finish_steps, world
from floor_plan import PLANTER_EDGE
from frontend3d.geometry import ROWS_PER_STEP, Mesh, Rgb, run_steps
from frontend3d.scene3d import lay_bricks
from layout_prototypes import PX_PER_M
from frontend3d.sports3d import lay, strip

TREE_HIGH = (7.5, 10.0)
TRUNK = (0.2, 0.13)  # its radius at the foot, under the leaves
PIT_EDGE = (0.3, 0.45)  # a pit's edge: wide, high (a seat)
HEDGE = (0.5, 0.6)  # wide, high
STONE = 0.5  # the pond's stone edge, wide
WATER_LAYER = MARKS + 1  # over the path's layer (the water and the stones)


class Green:
    def __init__(self) -> None:
        self.ground = Mesh("campus_green_ground")  # the pond's lawn
        self.path = Mesh("campus_green_path")  # the path round the pond
        self.water = Mesh("campus_green_water")  # the water and its stones
        self.solid = Mesh("campus_green")  # trees, shrubs, hedges, pits, benches
        self.bricks = Mesh("campus_planter_bricks")  # the planters' (scene3d's bricks laid on them)
        self.garden = Mesh("campus_planter_garden")  # what grows in them (garden3d's)


def green_parts() -> Green:
    return run_steps(green_part_steps())


def green_part_steps():
    """G2: green_parts a piece at a time (a generator: it yields between
    pieces, its value is the parts), so that the game builds it a frame at
    a time."""
    parts = Green()
    for x, y in cp.TREE_PITS:
        _pit(parts.solid, x, y)
    for count, (x, y) in enumerate((*cp.TREE_ROWS, *cp.TREE_PITS, *cp.TREES), 1):
        tree(parts.solid, x, y)
        if count % 12 == 0:
            yield
    yield
    _woods(parts.solid)
    yield
    _gardens(parts.solid)
    yield
    _green_belt(parts.solid)
    yield
    _pond(parts)
    yield
    yield from _planters(parts)
    yield
    return parts


def build_green() -> NodePath:
    return run_steps(green_steps())


def green_steps():
    """G2: build_green a piece at a time (see green_part_steps)."""
    parts = yield from green_part_steps()
    root = NodePath("campus_green")
    for mesh, layer in ((parts.ground, LAWN), (parts.path, MARKS), (parts.water, WATER_LAYER)):
        yield from finish_steps(mesh, shade=False)
        root.attachNewNode((yield from mesh.node_steps())).setDepthOffset(layer)
    yield from finish_steps(parts.solid)
    root.attachNewNode((yield from parts.solid.node_steps()))
    for mesh in (parts.bricks, parts.garden):
        yield from finish_steps(mesh)
        node = root.attachNewNode((yield from mesh.node_steps()))
        if mesh is parts.bricks:
            lay_bricks(node)
    return root


# --- the planters -------------------------------------------------------------


def _planters(parts: Green):
    """As the home building's (floor_plan, garden3d): brick sides, a
    coping, earth with grass and flowers in it, low bushes along the side
    by the building. B7: a generator (the garden a thing at a time)."""
    from frontend3d.colors3d import FIXTURE_COLORS
    from frontend3d.garden3d import garden_steps
    from map_data import FP_FIXTURE_HEIGHTS, Fixture

    (_, brick), (_, edge), (_, earth) = (
        (k, FP_FIXTURE_HEIGHTS[k][1] / PX_PER_M) for k in ("planter", "planter_edge", "planter_earth")
    )
    rim = PLANTER_EDGE / PX_PER_M
    things = []
    for rect, side in cp.PLANTERS:
        x0, y0, x1, y1 = rect
        campus_box(parts.bricks, (x0, y0, 0), (x1, y1, brick), FIXTURE_COLORS["planter"])
        campus_box(parts.solid, (x0, y0, brick), (x1, y1, edge), FIXTURE_COLORS["planter_edge"])
        campus_box(parts.solid, (x0 + rim, y0 + rim, edge), (x1 - rim, y1 - rim, earth), FIXTURE_COLORS["planter_earth"])
        things.append(Fixture("flowers", cp.to_map_rect((x0 + rim, y0 + rim, x1 - rim, y1 - rim))))
        for bx, by in cp.planter_bushes(rect, side):
            mx, my = cp.to_map(bx, by)
            w, h = (56, 34) if side in ("north", "south") else (34, 56)  # along the bed
            things.append(Fixture("bush", (round(mx) - w // 2, round(my) - h // 2, w, h)))
    grown = yield from garden_steps(things)
    # (Its earth is the walkway's planters', on the ground at 0; here the
    # ground is FOOT.)
    rows = parts.garden.rows = []
    for start in range(0, len(grown.rows), ROWS_PER_STEP):
        rows += [((x, y, z + FOOT), normal, color) for (x, y, z), normal, color in grown.rows[start : start + ROWS_PER_STEP]]
        yield
    parts.garden.triangles = grown.triangles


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
    """Shrubs between the ecology area's trees (M1c-7a: where, campus_plan)."""
    for x, y, size, green in cp.woods_shrubs():
        shrub(mesh, x, y, size, (colors3d.GARDEN_SHRUB, colors3d.GARDEN_BUSH)[green])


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
    """Benches facing in along its long sides, shrubs at its corners
    (M1c-7a: where, campus_plan)."""
    for x, y, way in cp.benches():
        _bench(mesh, x, y, way)
    for x, y, size in cp.belt_shrubs():
        shrub(mesh, x, y, size, colors3d.GARDEN_SHRUB)


def _bench(mesh: Mesh, x: float, y: float, way: int) -> None:
    long, deep, high = cp.BENCH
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
