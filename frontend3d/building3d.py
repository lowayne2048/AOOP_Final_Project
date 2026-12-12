"""T1-1b: a staircase in 3D, every floor at its own height; T1-2b: the
whole building (building_boxes), on the ground.

The left staircase (floor_plan's stairwells[0]) from the ground floor to
the roof, with the hallway in front of it as far as the restroom's door
(past it the restroom is not built): each floor built from its own MapData
(floor_plan), raised by world3d.floor_height. One shaft through the
building, so none of the Pygame renderer's stand-ins for the other floors
(map_data.Lifted, MapData.lifted) and none of its drawing tricks are built.

Each storey is a slab and the walls on it: the slab (SLAB_PX, the floor
above's underside to its floor; floor_plan.CEILING under it) everywhere but
where the stairwell is open from floor to floor and where walls stand; the
walls from the slab's underside to the ceiling, so slabs and walls stack
into whole walls up the building. The roof is a slab with the sky over it
(the view's background).
"""

from __future__ import annotations

from dataclasses import dataclass

from floor_plan import FLIGHT, FLOORS, LANDING, MAP_FLOORS, STAIR_WALL, WALL, FloorPlan, floor_plan
from map_data import FP_FLOOR_HEIGHT, FP_PARTITION_HEIGHTS, RectData
from frontend3d.scene3d import Box, box_color, fixture_heights, scene_from_boxes
from frontend3d.world3d import floor_height

# What the Pygame renderer draws in place of what it cannot (fp_renderer):
# the floor's and the ceiling's edges, the other floors' slab fronts and
# walls, the walls on up past the ceiling, the sky over the roof's parapets.
PYGAME_ONLY = frozenset({"stair_edge", "ceiling_edge", "front_slab", "shaft_wall", "shaft_wall_top", "open_sky"})
# Every floor but the ground floor has the landing halfway down (and the wall
# across the well on it): it is the floor below's landing halfway up, built
# with that floor.
SHARED = frozenset({"landing_down", "well_wall_landing_down"})
FLOOR_TOP = 2.0  # px: the slab's top, the floor's color; the rest the ceiling's
# T1-2b: the ground round the building (seen from the windows and over the
# parapets), just under the ground floor's floor; 40 m out every way.
GROUND = (-40.0, -3.0)
GROUND_REACH = 2000
GROUND_COLOR = (118, 126, 108)
SKY_COLOR = (170, 206, 236)  # fp_renderer.WALL_COLORS["sky"]


@dataclass(frozen=True)
class FloorBox(Box):
    """A box of one floor (what it was built from), its heights over the
    ground floor's floor."""

    floor: int = 0


@dataclass(frozen=True)
class Staircase:
    """Where the staircase is, on every floor the same."""

    rect: RectData  # its inside
    region: tuple[RectData, RectData]  # the staircase with its walls; the hallway
    opening: RectData  # open from floor to floor: the flights, the well, the landing at the back

    @property
    def x(self) -> int:
        return self.rect[0]

    @property
    def flights(self) -> tuple[int, int]:
        _, top, _, depth = self.rect
        return top + LANDING, top + depth - LANDING

    @property
    def up_x(self) -> float:
        return self.x + FLIGHT / 2

    @property
    def down_x(self) -> float:
        return self.x + FLIGHT + STAIR_WALL + FLIGHT / 2

    @property
    def back(self) -> float:
        return self.rect[1] + LANDING / 2


def left_staircase(plan: FloorPlan | None = None) -> Staircase:
    plan = plan or floor_plan(min(FLOORS))
    x, top, width, depth = plan.stairwells[0]
    data = plan.map
    hallway_wall = top + depth  # the hallway wall's top
    # Along the hallway as far as the first gap in its wall (the restroom's
    # door); out to the parapet.
    pieces = sorted(r for r in data.walls if r[1] == hallway_wall and r[3] == WALL and r[0] < x + width + WALL)
    hallway_end = max(r[0] + r[2] for r in pieces)
    _, _, _, bounds_height = data.walkable_bounds
    block = (0, 0, x + width + WALL, hallway_wall)
    hallway = (0, hallway_wall, hallway_end, bounds_height - hallway_wall)
    opening = (x, top, width, depth - LANDING)
    return Staircase((x, top, width, depth), (block, hallway), opening)


def crop(rect: RectData, to: RectData) -> RectData | None:
    x, y, w, h = rect
    left, top = max(x, to[0]), max(y, to[1])
    right, bottom = min(x + w, to[0] + to[2]), min(y + h, to[1] + to[3])
    if right <= left or bottom <= top:
        return None
    return (left, top, right - left, bottom - top)


def cropped(rect: RectData, region) -> list[RectData]:
    return [piece for area in region if (piece := crop(rect, area)) is not None]


def cover(areas, holes) -> list[RectData]:
    """The ``areas`` but for the ``holes`` (all rects), as rects: a grid on
    every edge, its cells merged along each row, then rows of the same
    spans merged down."""
    xs = sorted({v for r in (*areas, *holes) for v in (r[0], r[0] + r[2])})
    ys = sorted({v for r in (*areas, *holes) for v in (r[1], r[1] + r[3])})

    def inside(px: float, py: float, rects) -> bool:
        return any(r[0] <= px < r[0] + r[2] and r[1] <= py < r[1] + r[3] for r in rects)

    rows: list[tuple[int, int, list[tuple[int, int]]]] = []
    for top, bottom in zip(ys, ys[1:]):
        spans: list[tuple[int, int]] = []
        for left, right in zip(xs, xs[1:]):
            middle = ((left + right) / 2, (top + bottom) / 2)
            if inside(*middle, areas) and not inside(*middle, holes):
                if spans and spans[-1][1] == left:
                    spans[-1] = (spans[-1][0], right)
                else:
                    spans.append((left, right))
        if rows and rows[-1][1] == top and rows[-1][2] == spans:
            rows[-1] = (rows[-1][0], bottom, spans)
        else:
            rows.append((top, bottom, spans))
    return [(left, top, right - left, bottom - top) for top, bottom, spans in rows for left, right in spans]


def storey(plan: FloorPlan, region, openings) -> list[FloorBox]:
    """One floor's boxes in the ``region`` (rects), at its height; its slab
    open over the ``openings`` (the stairwells; not on the ground floor)."""
    floor = plan.floor
    data = plan.map
    base = floor_height(floor)
    ceiling = data.ceiling_height
    slab = FP_FLOOR_HEIGHT - ceiling
    boxes: list[FloorBox] = []

    def add(kind: str, rect: RectData, low: float, high: float) -> None:
        for piece in cropped(rect, region):
            boxes.append(FloorBox(kind, piece, base + low, base + high, floor))

    walls = [piece for rect in data.walls for piece in cropped(rect, region)]
    holes = walls + (list(openings) if floor > min(FLOORS) else [])
    for rect in cover(region, holes):
        boxes.append(FloorBox("ceiling", rect, base - slab, base - FLOOR_TOP, floor))
        boxes.append(FloorBox("floor", rect, base - FLOOR_TOP, base, floor))
    for rect in data.walls:
        add("wall", rect, -slab, ceiling)
    for rect in data.partitions:
        add("partition", rect, *FP_PARTITION_HEIGHTS)
    for thing in (*data.fixtures, *data.scenery, *data.steps):
        if thing.kind not in PYGAME_ONLY and thing.kind not in SHARED:
            add(thing.kind, thing.rect, *fixture_heights(thing.kind))
    return boxes


def stair_boxes(floors=None) -> list[FloorBox]:
    """Every floor's boxes (``floors``: all, the roof's too)."""
    staircase = left_staircase()
    return [
        box
        for floor in floors or MAP_FLOORS
        for box in storey(floor_plan(floor), staircase.region, [staircase.opening])
    ]


def stairwell_openings(plan: FloorPlan) -> list[RectData]:
    """T1-2b: where every staircase is open from floor to floor."""
    return [(x, top, width, depth - LANDING) for x, top, width, depth in plan.stairwells]


def building_boxes(plans=None) -> list[FloorBox]:
    """T1-2b: the whole building, every floor and the roof (``plans``: the
    floors' FloorPlans by floor, as FloorScene.plans; None: built here),
    on the ground."""
    plans = plans or {floor: floor_plan(floor) for floor in MAP_FLOORS}
    ground_plan = plans[min(FLOORS)]
    region = [ground_plan.map.walkable_bounds]
    openings = stairwell_openings(ground_plan)
    boxes = [box for floor in sorted(plans) for box in storey(plans[floor], region, openings)]
    x, y, width, height = ground_plan.map.walkable_bounds
    around = GROUND_REACH
    boxes.append(FloorBox("ground", (x - around, y - around, width + 2 * around, height + 2 * around), *GROUND, 0))
    return boxes


def build_building(plans=None, merge: bool = True, **options):
    """T1-2b: the building's static scene (no stall doors: view3d)."""
    options.setdefault("color", building_color)
    return scene_from_boxes(building_boxes(plans), merge, name="building", **options)


def building_color(box) -> tuple[int, int, int]:
    return GROUND_COLOR if box.kind == "ground" else box_color(box)


def build_stairs(floors=None, merge: bool = True, **options):
    """The staircase's scene (scene3d.Scene3D), ``options`` as
    scene3d.scene_from_boxes."""
    return scene_from_boxes(stair_boxes(floors), merge, name="stairs", **options)
