"""T1-1b: a staircase in 3D, every floor at its own height; T1-2b: the
whole building (building_boxes), on the ground.

The left staircase (floor_plan's stairwells[0]) from the ground floor to
the roof, with the hallway in front of it as far as the restroom's door
(past it the restroom is not built): each floor built from its own MapData
(floor_plan), raised by world3d.floor_height.

Each storey is a slab and the walls on it: the slab (SLAB_PX, the floor
above's underside to its floor; floor_plan.CEILING under it) everywhere but
where the stairwell is open from floor to floor and where walls stand; the
walls from the slab's underside to the ceiling, so slabs and walls stack
into whole walls up the building. The roof is a slab with the sky over it
(the view's background).
"""

from __future__ import annotations

from dataclasses import dataclass

from floor_plan import (
    FLIGHT,
    FLOORS,
    HALLWAY_WIDTH,
    LANDING,
    MAP_FLOORS,
    PARAPET,
    ROOF,
    STAIR_WALL,
    WALL,
    FloorPlan,
    floor_plan,
)
from map_data import FP_FLOOR_HEIGHT, FP_PARTITION_HEIGHTS, RectData
from frontend3d.classroom3d import Classroom, drawn_here
from frontend3d.hallway3d import Hallway
from frontend3d.garden3d import garden_steps
from frontend3d.restroom3d import restroom_steps
from frontend3d.restroom3d import drawn_here as drawn_in_restroom
from frontend3d import colors3d
from frontend3d.scene3d import Box, box_color, fixture_heights, fixture_rises, group_of, scene_steps
from frontend3d.campus3d import campus_steps
from frontend3d.world3d import floor_height

# Every floor but the ground floor has the landing halfway down (and the wall
# across the well and the parapet on it): it is the floor below's landing halfway up, built
# with that floor.
SHARED = frozenset({"landing_down", "well_wall_landing_down", "stair_parapet_landing_down"})
FLOOR_TOP = 2.0  # px: the slab's top, the floor's color; the rest the ceiling's
# T1-2b: the ground under the building, just under the ground floor's
# floor; M1c-6b: only a little past it, the campus's ground round it
# (campus3d).
GROUND = (-40.0, -3.0)
GROUND_REACH = 10
# M1c-1: they have ground of their own, no slab.
OUTSIDE = frozenset({"walkway", "planter"})
STEPS = ("stair_up_", "stair_down_", "landing_")
PARAPETS = frozenset(
    {"parapet", "stair_parapet_up", "stair_parapet_down", "stair_parapet_landing", "stair_parapet_landing_down"}
)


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
    # Open from floor to floor: the flights, the well, the landing at the
    # back, and (M2b-2) the building's end beside them.
    opening: RectData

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
    block = (0, 0, x + width + WALL, hallway_wall)
    hallway = (0, hallway_wall, hallway_end, WALL + HALLWAY_WIDTH + PARAPET[0])
    return Staircase((x, top, width, depth), (block, hallway), stairwell_openings(plan)[0])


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
    """One floor's boxes in the ``region`` (rects; None: all of it, whatever
    reaches out of its bounds too), at its height; its slab open over the
    ``openings`` (the stairwells; not on the ground floor)."""
    floor = plan.floor
    data = plan.map
    base = floor_height(floor)
    ceiling = data.ceiling_height
    slab = FP_FLOOR_HEIGHT - ceiling
    boxes: list[FloorBox] = []

    def inside(rect: RectData) -> list[RectData]:
        return [rect] if region is None else cropped(rect, region)

    def add(kind: str, rect: RectData, low: float, high: float, rises=(0.0, 0.0)) -> None:
        _, y, _, length = rect
        for piece in inside(rect):
            # A slope's piece starts as far up it as it was cut off.
            start = (y + length - piece[1] - piece[3]) / length
            boxes.append(
                FloorBox(
                    kind,
                    piece,
                    base + low + rises[0] * start,
                    base + high + rises[1] * start,
                    (rises[0] * piece[3] / length, rises[1] * piece[3] / length),
                    floor,
                )
            )

    walls = [piece for rect in data.walls for piece in inside(rect)]
    holes = walls + (list(openings) if floor > min(FLOORS) else [])
    holes += [thing.rect for thing in (*data.fixtures, *data.scenery) if thing.kind in OUTSIDE]
    for rect in cover([data.walkable_bounds] if region is None else region, holes):
        boxes.append(FloorBox("ceiling", rect, base - slab, base - FLOOR_TOP, floor=floor))
        boxes.append(FloorBox("floor", rect, base - FLOOR_TOP, base, floor=floor))
    for rect in data.walls:
        add("wall", rect, -slab, ceiling)
    for rect in data.partitions:
        add("partition", rect, *FP_PARTITION_HEIGHTS)
    for thing in (*data.fixtures, *data.scenery, *data.steps):
        if thing.kind not in SHARED:
            add(thing.kind, thing.rect, *fixture_heights(thing.kind), fixture_rises(thing.kind))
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
    """T1-2b: where every staircase is open from floor to floor; M2b-2: out
    to the building's end (the left staircase's left, the right one's right)."""
    (x, top, width, depth), (right_x, right_top, right_width, right_depth) = plan.stairwells
    return [
        (x - WALL, top, width + WALL, depth - LANDING),
        (right_x, right_top, right_width + WALL, right_depth - LANDING),
    ]


def building_boxes(plans=None) -> list[FloorBox]:
    """T1-2b: the whole building, every floor and the roof (``plans``: the
    floors' FloorPlans by floor, as FloorScene.plans; None: built here),
    on the ground."""
    plans = plans or {floor: floor_plan(floor) for floor in MAP_FLOORS}
    ground_plan = plans[min(FLOORS)]
    openings = stairwell_openings(ground_plan)
    boxes = [box for floor in sorted(plans) for box in storey(plans[floor], None, openings)]
    x, y, width, height = ground_plan.map.walkable_bounds
    around = GROUND_REACH
    boxes.append(FloorBox("ground", (x - around, y - around, width + 2 * around, height + 2 * around), *GROUND))
    return boxes


def build_building(plans=None, merge: bool = True, **options):
    """T1-2b: the building's static scene (no stall doors: view3d)."""
    from frontend3d.geometry import run_steps

    return run_steps(building_steps(plans, merge, **options))


def building_steps(plans=None, merge: bool = True, **options):
    """G2: build_building a piece at a time (a generator: it yields between
    pieces, its value is the scene), so that the game builds it a frame at
    a time from the cover on (a thread of its own crashed Panda3D)."""
    plans = plans or {floor: floor_plan(floor) for floor in MAP_FLOORS}
    ground = plans[min(FLOORS)]
    options.setdefault("color", lambda box: building_color(box, ground))
    boxes = [
        box for box in building_boxes(plans)
        if box.floor not in plans
        or not (drawn_here(plans[box.floor], box.kind, box.rect) or drawn_in_restroom(plans[box.floor], box.kind, box.rect))
    ]
    scene = yield from scene_steps(
        boxes, merge, name="building", group_for=lambda box: building_group(ground, box),
        sides=lambda box: inner_sides(ground, box), **options
    )
    yield
    for plan in plans.values():
        for number in range(1, len(plan.classrooms) + 1):  # M1c-2 (build_classrooms)
            (yield from Classroom.steps(plan, number)).node.reparentTo(scene.root)
            yield
        for restroom in (yield from restroom_steps(plan)):  # M1c-4
            restroom.reparentTo(scene.root)
        yield
        if plan.hallway:  # M1c-3
            (yield from Hallway.steps(plan)).node.reparentTo(scene.root)
        if plan.garden:  # M1c-1
            garden = yield from garden_steps(plan.garden)
            scene.root.attachNewNode((yield from garden.node_steps()))
        yield
    (yield from campus_steps()).reparentTo(scene.root)  # M1c-6b (M1c-5: the town round the building)
    return scene


def building_color(box, plan: FloorPlan) -> tuple[int, int, int]:
    if box.kind == "floor":
        if box.floor == ROOF:
            return colors3d.ROOF
        if building_group(plan, box) == "terrazzo":
            return colors3d.TERRAZZO
    return colors3d.GROUND_COLOR if box.kind == "ground" else box_color(box)


def building_group(plan: FloorPlan, box) -> str:
    """M1c-5 (the user): terrazzo in the hallways and on the stairs (and
    before them), tiles in the rooms."""
    if box.kind == "floor" and box.floor != ROOF:
        x, y, width, _ = box.rect
        (_, top, _, depth) = plan.stairwells[0]
        on_stairs = any(left <= x + width / 2 <= left + wide for left, _, wide, _ in plan.stairwells)
        return "terrazzo" if y >= top + depth or on_stairs else "floor"
    return "terrazzo" if box.kind.startswith(STEPS) else group_of(box.kind)


def inner_sides(plan: FloorPlan, box) -> dict:
    """M1c-5 (the user): a parapet's side towards the building is cement."""
    if box.kind not in PARAPETS:
        return {}
    x, _, width, _ = box.rect
    if width > WALL:  # along the hallway
        return {(0, 1, 0): colors3d.CEMENT}
    return {(1, 0, 0) if x < plan.map.walkable_bounds[2] / 2 else (-1, 0, 0): colors3d.CEMENT}
