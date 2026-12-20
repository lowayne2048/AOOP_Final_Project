"""T1-1b: the left staircase in 3D, the ground floor to the roof."""

import os

import pytest

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")

from floor_plan import FLOORS, MAP_FLOORS, ROOF, floor_plan  # noqa: E402
from map_data import (  # noqa: E402
    FP_FIXTURE_HEIGHTS,
    FP_FIXTURE_RISES,
    FP_FLOOR_HEIGHT,
    FP_PARTITION_HEIGHTS,
    FP_RISER,
)
from frontend3d import building3d  # noqa: E402
from frontend3d.building3d import SHARED, cropped, left_staircase, stair_boxes  # noqa: E402
from frontend3d.world3d import floor_height  # noqa: E402

CEILING = floor_plan(2).map.ceiling_height
SLAB = FP_FLOOR_HEIGHT - CEILING
STAIRS = left_staircase()


def _of(boxes, floor, kind):
    return [b for b in boxes if b.floor == floor and b.kind == kind]


def _inside(point, rect) -> bool:
    x, y = point
    return rect[0] <= x < rect[0] + rect[2] and rect[1] <= y < rect[1] + rect[3]


def _outside(plan) -> list:
    """M1c-1: the walkway and the planters: on the ground, no slab."""
    return [f.rect for f in (*plan.map.fixtures, *plan.map.scenery) if f.kind in ("walkway", "planter")]


def test_each_floor_is_built_at_its_own_height() -> None:
    boxes = stair_boxes()
    for floor in MAP_FLOORS:
        base = floor_height(floor)
        for step in range(1, 12):
            if floor != ROOF:
                (up,) = _of(boxes, floor, f"stair_up_{step}")
                assert up.high == base + step * FP_RISER
            if floor != min(FLOORS):
                (down,) = _of(boxes, floor, f"stair_down_{step}")
                assert down.high == base - step * FP_RISER
        if floor != ROOF:
            (landing,) = _of(boxes, floor, "landing_up")
            assert landing.high == base + FP_FLOOR_HEIGHT / 2
    assert floor_height(4) == 3 * 180  # 3.6 m a storey


def test_the_floors_meet_at_the_landings() -> None:
    boxes = stair_boxes()
    landings = [b for b in boxes if b.kind.startswith("landing")]
    for floor in FLOORS:
        middle = floor_height(floor) + FP_FLOOR_HEIGHT / 2
        # One landing halfway up: the floor above's landing halfway down.
        assert [b.high for b in landings if b.high == middle] == [middle]
        (last_up,) = _of(boxes, floor, "stair_up_11")
        (last_down,) = _of(boxes, floor + 1, "stair_down_11")
        assert last_up.high + FP_RISER == middle == last_down.high - FP_RISER
        (first_up,) = _of(boxes, floor, "stair_up_1")
        (first_down,) = _of(boxes, floor + 1, "stair_down_1")
        assert first_up.high - FP_RISER == floor_height(floor)
        assert first_down.high + FP_RISER == floor_height(floor + 1)
    assert not {b.kind for b in boxes} & SHARED


def test_the_slabs_leave_the_stairwell_open_from_floor_to_floor() -> None:
    boxes = stair_boxes()
    points = [
        (x + 0.5, y + 0.5)
        for area in STAIRS.region
        for x in range(area[0], area[0] + area[2], 3)
        for y in range(area[1], area[1] + area[3], 3)
    ]
    for floor in MAP_FLOORS:
        base = floor_height(floor)
        floors = _of(boxes, floor, "floor")
        ceilings = _of(boxes, floor, "ceiling")
        assert {(b.low, b.high) for b in floors} == {(base - 2, base)}
        assert {(b.low, b.high) for b in ceilings} == {(base - SLAB, base - 2)}
        assert [b.rect for b in floors] == [b.rect for b in ceilings]
        walls = [p for r in floor_plan(floor).map.walls for p in cropped(r, STAIRS.region)]
        open_ = [STAIRS.opening] if floor != min(FLOORS) else _outside(floor_plan(floor))
        for point in points:
            slab = sum(_inside(point, b.rect) for b in floors)
            other = any(_inside(point, r) for r in walls + open_)
            assert slab == (0 if other else 1), (floor, point)
    # The flights, the well, the landing at the back; M2b-2: out to the
    # building's end.
    assert STAIRS.opening == (0, 164, 194, 225)
    # The hallway in front as far as the upper floors' parapets (M1c-1).
    _, hallway = STAIRS.region
    assert hallway[1] + hallway[3] == floor_plan(2).map.walkable_bounds[3]


def test_walls_stand_from_the_slab_to_the_ceiling_a_whole_storey_up() -> None:
    boxes = stair_boxes()
    for floor in FLOORS:
        base = floor_height(floor)
        walls = _of(boxes, floor, "wall")
        expected = [p for r in floor_plan(floor).map.walls for p in cropped(r, STAIRS.region)]
        assert [b.rect for b in walls] == expected and expected
        assert {(b.low, b.high) for b in walls} == {(base - SLAB, base + CEILING)}
        assert base + CEILING == floor_height(floor + 1) - SLAB  # on up into the next slab's walls
    assert not _of(boxes, ROOF, "wall")


def test_only_what_is_there_is_built() -> None:
    boxes = stair_boxes()
    assert "sky" not in {b.kind for b in boxes}  # the view's background
    for floor in MAP_FLOORS:
        data = floor_plan(floor).map
        base = floor_height(floor)
        partitions = [
            ("partition", p, base + FP_PARTITION_HEIGHTS[0], base + FP_PARTITION_HEIGHTS[1], (0, 0))
            for r in data.partitions
            for p in cropped(r, STAIRS.region)
        ]
        things = partitions + [
            (
                t.kind, p, base + FP_FIXTURE_HEIGHTS[t.kind][0], base + FP_FIXTURE_HEIGHTS[t.kind][1],
                FP_FIXTURE_RISES.get(t.kind, (0, 0)),  # M2b-2 (no slope is cut by the region)
            )
            for t in (*data.fixtures, *data.scenery, *data.steps)
            if t.kind not in SHARED
            for p in cropped(t.rect, STAIRS.region)
        ]
        built = [
            (b.kind, b.rect, b.low, b.high, b.rises)
            for b in boxes
            if b.floor == floor and b.kind not in ("floor", "ceiling", "wall")
        ]
        assert built == things  # at their heights
    roof = {b.kind for b in boxes if b.floor == ROOF}
    assert {"stair_parapet", "roof_guard"} <= roof
    assert any(b.kind == "store_door" for b in boxes if b.floor == min(FLOORS))


# --- what is seen (offscreen, every box flat in its tag's color) -------------


@pytest.fixture(scope="module")
def camera():
    from frontend3d.tests.tagshot import TagCamera

    tag_camera = TagCamera()
    yield tag_camera
    tag_camera.close()


RED, BLUE = (255, 0, 0), (0, 0, 255)
HALLWAY = 553  # map y: the middle of the hallway


def _flights(box):
    """The treads of the two flights from 2F's landing halfway up."""
    if box.floor == 2 and box.kind.startswith("stair_up_"):
        return "flight up from 2F"
    if box.floor == 3 and box.kind.startswith("stair_down_"):
        return "flight down from 3F"
    return None


def test_both_flights_are_seen_from_either_half_of_a_landing(camera) -> None:
    camera.show(stair_boxes(), _flights, {"flight up from 2F": RED, "flight down from 3F": BLUE})
    eye = floor_height(2) + FP_FLOOR_HEIGHT / 2 + 80  # on 2F's landing halfway up
    # Looking across, down the stairs: the treads over the low walls round
    # the well.
    for x, yaw, pitch in ((STAIRS.up_x, 60, -35), (STAIRS.down_x, 120, -20)):
        seen = camera.count(x, STAIRS.back, eye, yaw, pitch)
        assert min(seen["flight up from 2F"], seen["flight down from 3F"]) > 200, (x, seen)  # (M2b-2: higher low walls)


def _past_2f(box):
    if box.kind in ("floor", "ceiling") and box.floor in (2, 3):
        return None  # 2F's floor, its ceiling (3F's slab)
    if box.low >= floor_height(3) - SLAB:
        return "above the ceiling"
    if box.high <= floor_height(2) - SLAB:
        return "below the floor"
    return None


def test_from_the_hallway_nothing_past_the_ceiling_or_the_floor_is_seen_but_up_the_stairwell(camera) -> None:
    camera.show(stair_boxes(), _past_2f, {"above the ceiling": RED, "below the floor": BLUE})
    eye = floor_height(2) + 80
    for pitch in (45, -45):  # along the hallway, up and down
        seen = camera.count(180, HALLWAY, eye, 0, pitch)
        assert seen["above the ceiling"] == 0 and seen["below the floor"] == 0, (pitch, seen)
    # Up the stairwell from its front landing: 3F's flights.
    seen = camera.count(STAIRS.up_x + 40, STAIRS.flights[1] + 30, eye, -90, 35)
    assert seen["above the ceiling"] > 300, seen


def test_the_floor_below_is_seen_down_through_the_opening(camera) -> None:
    under_3f = floor_height(3) - SLAB
    camera.show(stair_boxes(), lambda b: "2F" if b.floor == 2 and b.high <= under_3f else None, {"2F": RED})
    # From 3F at the top of its flight down: down it to 2F's landing.
    seen = camera.count(STAIRS.down_x, STAIRS.flights[1] + 20, floor_height(3) + 80, -90, -45)
    assert seen["2F"] > 300, seen



# --- T1-2b: the whole building ---------------------------------------------------


def test_the_whole_building_has_every_floor_with_both_staircases_open() -> None:
    from frontend3d.building3d import GROUND, building_boxes, stairwell_openings

    boxes = building_boxes()
    plan = floor_plan(min(FLOORS))
    region = plan.map.walkable_bounds
    openings = stairwell_openings(plan)
    assert len(openings) == 2
    points = [
        (x + 0.5, y + 0.5)
        for x in range(region[0], region[0] + region[2], 7)
        for y in range(region[1], region[1] + region[3], 7)
    ]
    for floor in MAP_FLOORS:
        data = floor_plan(floor).map
        floors = _of(boxes, floor, "floor")
        walls = list(data.walls)
        open_ = openings if floor != min(FLOORS) else _outside(floor_plan(floor))
        for point in points:
            if not _inside(point, data.walkable_bounds):
                continue  # (M1c-1: the ground floor's reaches farther)
            slab = sum(_inside(point, b.rect) for b in floors)
            other = any(_inside(point, r) for r in walls + open_)
            assert slab == (0 if other else 1), (floor, point)
        base = floor_height(floor)
        partitions = _of(boxes, floor, "partition")
        assert [b.rect for b in partitions] == list(data.partitions)
        assert {(b.low, b.high) for b in partitions} <= {(base + FP_PARTITION_HEIGHTS[0], base + FP_PARTITION_HEIGHTS[1])}
        fixtures = [b for b in boxes if b.floor == floor and b.kind not in ("floor", "ceiling", "wall", "partition")]
        expected = [t for t in (*data.fixtures, *data.scenery, *data.steps) if t.kind not in SHARED]
        assert [(b.kind, b.rect) for b in fixtures] == [(t.kind, t.rect) for t in expected]
    (ground,) = [b for b in boxes if b.kind == "ground"]
    assert (ground.low, ground.high) == GROUND and ground.high < 0  # under the ground floor's floor
    gx, gy, gw, gh = ground.rect
    assert gx < region[0] and gy < region[1] and gx + gw > region[0] + region[2] and gy + gh > region[1] + region[3]
    assert sum(b.kind.startswith("desk") for b in boxes) == 3 * 6 * 36  # every classroom on every floor


# --- A3: what is seen through the building (were tests of the old first person) ----


def _seen(boxes, start, direction) -> tuple[str, float] | None:
    """The kind of the first box a look from ``start`` (map x, y, height)
    along ``direction`` meets and how far off; None: out to the sky."""
    best = None
    for box in boxes:
        x, y, width, height = box.rect
        enter, leave = 0.0, float("inf")
        # M2b-2: over the bottom and under the top, which may slope (by map
        # y): heights over each.
        spans = [(start[0], direction[0], x, x + width), (start[1], direction[1], y, y + height)]
        for level, rise, low, high in (
            (box.low, box.rises[0], 0.0, float("inf")), (box.high, box.rises[1], float("-inf"), 0.0)
        ):
            slope = rise / height
            over = start[2] - level - slope * (y + height - start[1])
            spans.append((over, direction[2] + slope * direction[1], low, high))
        for at, way, low, high in spans:
            if way == 0:
                if not low < at < high:
                    break
                continue
            near, far = sorted(((low - at) / way, (high - at) / way))
            enter, leave = max(enter, near), min(leave, far)
            if enter >= leave:
                break
        else:
            if leave > 0 and (best is None or enter < best[1]):
                best = (box.kind, enter)
    return best


@pytest.fixture(scope="module")
def building():
    from frontend3d.building3d import building_boxes

    return building_boxes()


def _openings(plan, wall_y) -> list[tuple[int, int]]:
    """The windows (middle x, width) in the wall whose sills are at ``wall_y``."""
    sills = [f.rect for f in plan.map.fixtures if f.kind == "window_sill" and f.rect[1] <= wall_y < f.rect[1] + f.rect[3]]
    return [(x + width // 2, width) for x, _, width, _ in sills]


def test_a_classroom_window_is_seen_through_over_its_sill_and_under_its_lintel(building) -> None:
    plan, base = floor_plan(2), floor_height(2)
    room = plan.classrooms[2]
    for wall_y, inside in ((room[1] + room[3] + 5, True), (room[1] - 5, False)):
        windows = [w for w in _openings(plan, wall_y) if room[0] < w[0] < room[0] + room[2]]
        assert len(windows) == (2 if inside else 3)
        for middle, width in windows:
            x = middle + width // 4 + 3  # beside the frame's upright
            start_y = wall_y + 60 if inside else room[1] + 5  # (a desk stands farther in)
            looks = {h: _seen(building, (x, start_y, base + h), (0, -1, 0)) for h in (20, 80, 150)}
            assert looks[20][0] == "window_sill" and looks[150][0] == "window_lintel"
            if inside:  # in from the hallway: on into the room (or out of it again)
                assert looks[80] is None or looks[80][1] > looks[20][1] + 100
            else:
                assert looks[80] is None  # out to the sky


def test_a_classroom_doorway_is_open_up_to_its_header_with_a_vent_over_it(building) -> None:
    plan, base = floor_plan(2), floor_height(2)
    wall_y = plan.classrooms[0][1] + plan.classrooms[0][3]
    headers = [f.rect for f in plan.map.scenery if f.kind == "door_header"]
    doors = [r for r in headers if any(room[0] <= r[0] < room[0] + room[2] for room in plan.classrooms) and r[1] >= wall_y - 1]
    assert len(doors) == 12
    for x, _, width, _ in doors:
        at = x + width // 4 + 1  # beside the vent's upright
        looks = {h: _seen(building, (at, wall_y + 60, base + h), (0, -1, 0)) for h in (80, 119, 122, 135, 150)}
        assert looks[122][0] == "door_header" and looks[150][0] == "window_lintel"
        for h in (80, 119, 135):
            assert looks[h] is None or looks[h][1] > looks[122][1] + 50, (x, h, looks[h])


def test_the_hallway_has_its_ceiling_at_3_2_m_and_the_sky_over_the_parapet(building) -> None:
    plan, base = floor_plan(2), floor_height(2)
    hallway_y = plan.classrooms[0][1] + plan.classrooms[0][3] + 14 + 75
    eye = (2000, hallway_y, base + 80)
    assert _seen(building, eye, (0, 0, 1)) == ("ceiling", 3.2 * 50 - 80)
    assert _seen(building, (*eye[:2], base + 40), (0, 1, 0))[0] == "parapet"
    assert _seen(building, eye, (0, 1, 0)) is None  # over it, at eye level
    assert _seen(building, eye, (0, 1, 0.5)) is None  # and up, past the ceiling's edge


# --- M2b-2: the building's ends, open over parapets ------------------------------


def test_the_hallways_ends_are_open_to_the_sky_over_the_parapet(building) -> None:
    plan = floor_plan(2)
    for floor in FLOORS:
        base = floor_height(floor)
        for x, way in ((300, -1), (plan.map.walkable_bounds[2] - 300, 1)):
            low = ((60, None), (15, None)) if floor == min(FLOORS) else ((60, "parapet"),)  # M1c-5
            for height, met in ((80, None), (160 - 2, None), *low):
                seen = _seen(building, (x, HALLWAY, base + height), (way, 0, 0))
                assert (seen and seen[0]) == met, (floor, x, height, seen)


def test_the_stairs_outer_side_is_open_over_a_parapet_as_steep_as_they_are(building) -> None:
    plan = floor_plan(2)
    (left, top, width, _), (right, *_) = plan.stairwells
    for floor in (1, 2, 3):
        base = floor_height(floor)
        # Up from this floor (left), down to it from the floor above (right):
        # over each step and over the landing, out to the sky at eye level,
        # the parapet under 1.3 m.
        for stairs_x, kind, way, plan_floor in ((left, "stair_up_", -1, floor), (right, "stair_down_", 1, floor + 1)):
            from_floor = floor_height(plan_floor)
            steps = [
                s for s in floor_plan(plan_floor).map.steps
                if s.kind.startswith(kind) and stairs_x <= s.rect[0] < stairs_x + width
            ]
            places = [(s.rect[0] + 40, s.rect[1] + s.rect[3] / 2, from_floor + s.height) for s in steps]
            places.append((stairs_x + (40 if way < 0 else width - 40), top + 35, base + FP_FLOOR_HEIGHT / 2))
            assert len(places) == 12
            for x, y, stands in places:
                assert _seen(building, (x, y, stands + 80), (way, 0, 0)) is None, (floor, x, y)
                met = _seen(building, (x, y, stands + 58), (way, 0, 0))
                assert met[0].startswith("stair_parapet"), (floor, x, y, met)


def test_a_slope_cut_off_keeps_its_line() -> None:
    from frontend3d.building3d import storey

    plan = floor_plan(2)
    (whole,) = [b for b in storey(plan, [plan.map.walkable_bounds], []) if b.kind == "stair_parapet_up"]
    x, y, width, length = whole.rect
    (piece,) = [b for b in storey(plan, [(0, y + 40, 100, 50)], []) if b.kind == "stair_parapet_up"]
    assert piece.rect == (x, y + 40, width, 50)

    def top(box, at: float) -> float:
        return box.high + box.rises[1] * (box.rect[1] + box.rect[3] - at) / box.rect[3]

    for at in (y + 40, y + 65, y + 90):
        assert top(piece, at) == pytest.approx(top(whole, at))
    assert whole.high - whole.low == piece.high - piece.low


def test_a_sloping_box_is_drawn_with_upright_sides_and_a_tilted_top() -> None:
    from panda3d.core import GeomVertexReader

    from frontend3d.geometry import box_node

    data = box_node("slope", (0, 0, 0), (1, 4, 2), (1, 1, 1, 1), rises=(0.0, 3.0)).getGeom(0).getVertexData()
    vertex, normal = GeomVertexReader(data, "vertex"), GeomVertexReader(data, "normal")
    tops = 0
    while not vertex.isAtEnd():
        (x, y, z), (nx, ny, nz) = vertex.getData3(), normal.getData3()
        assert z in (0, 2 + 3.0 * y / 4)  # the bottom level, the top climbing
        assert nx * nx + ny * ny + nz * nz == pytest.approx(1)
        if nz > 0:
            tops += 1
            assert (ny, nz) == (pytest.approx(-0.6), pytest.approx(0.8))  # square to the 3-4-5 slope
        elif nz < 0:
            assert (nx, ny, nz) == (0, 0, -1)
        else:
            assert abs(nx) + abs(ny) == 1
    assert tops == 4


def test_the_slopes_are_drawn_and_nothing_by_the_stairs_is_built_twice(building) -> None:
    from frontend3d.scene3d import scene_from_boxes

    (slope,) = [b for b in building if b.kind == "stair_parapet_up" and b.floor == 2]
    low, high = scene_from_boxes([slope], merge=False).root.getTightBounds()
    assert low[2] == pytest.approx(slope.low / 50) and high[2] == pytest.approx((slope.high + slope.rises[1]) / 50)
    parapets = [(b.rect, b.low, b.high) for b in building if "parapet" in b.kind]
    assert len(parapets) == len(set(parapets))  # a landing between two floors is one


def test_the_flights_undersides_are_one_smooth_slope_meeting_the_landings(building) -> None:
    # M2b-2 (the user): from below a flight is a plane, not steps.
    plan = floor_plan(2)
    x, top, width, depth = plan.stairwells[0]
    landing_y, floor_y = top + 75, top + depth - 75
    up = [(52, y) for y in range(landing_y - 11, floor_y - 4, 3)]  # 2F's flight up, from 1F's
    down = [(156, y) for y in range(landing_y + 1, floor_y, 3)]  # 2F's flight down, from 1F
    for places, kind, end in ((up, "stair_slab_up", 180 + 80), (down, "stair_slab_down", 80)):
        heights = []
        for px, py in places:
            start = 180 - 20 if kind == "stair_slab_up" else 10
            met = _seen([b for b in building if b.floor == 2 or b.kind == "landing_up"], (px, py, start), (0, 0, 1))
            assert met[0] == kind or (py < landing_y and met[0] == "landing_up"), (px, py, met)
            heights.append(start + met[1])
        climbs = [(a - b) / 3 for a, b in zip(heights, heights[1:])]
        assert max(climbs) - min(climbs) < 1e-6 and abs(climbs[0]) == pytest.approx(7.5 / 13.5, abs=0.01)
        assert heights[0] == pytest.approx(end, abs=1.5)  # on into the landing's underside


def test_nothing_of_a_flight_shows_over_its_steps(building) -> None:
    for step in (s for s in floor_plan(2).map.steps if s.kind.startswith("stair_")):
        x, y, width, length = step.rect
        for at in (y + 0.5, y + length / 2, y + length - 0.5):
            met = _seen([b for b in building if b.floor == 2], (x + 30, at, 180 + step.height + 5), (0, 0, -1))
            assert met == (step.kind, pytest.approx(5)), step


def test_the_stairs_hang_no_lower_than_the_slab_over_the_floor_below(building) -> None:
    # Or the ceiling's light would shade a strip of what is under them.
    _, flights_bottom = STAIRS.flights
    for box in building:
        if box.floor > 1 and box.kind.startswith(("well_wall", "stair_")) and box.rect[1] + box.rect[3] >= flights_bottom:
            assert box.low >= floor_height(box.floor) - SLAB, box


def test_the_other_floors_hallways_are_seen_from_the_stairs(camera) -> None:
    # M2c: halfway between 2F and 3F, looking back at the hallways.
    def hallway(box):
        # Its parapets (the floor's tiles are not one flat color).
        return f"{box.floor}F" if box.kind == "parapet" and box.floor in (2, 3) else None

    camera.show(stair_boxes(), hallway, {"2F": RED, "3F": BLUE})
    between = floor_height(2) + FP_FLOOR_HEIGHT / 2
    down = camera.count(STAIRS.up_x, STAIRS.back, between + 80, 90, -25)
    up = camera.count(STAIRS.down_x, 340, floor_height(3) - 4 * FP_RISER + 80, 90, -10)
    assert down["2F"] > 300, down
    assert up["3F"] > 300, up


def test_the_building_is_built_ahead_in_small_pieces(monkeypatch) -> None:
    """B7: a classroom, the town, the green: none in one piece (a frame of
    the cover or the loading photos each)."""
    from frontend3d import geometry

    corners = [0]
    real_corner = geometry.Mesh.corner

    def corner(mesh, *args):
        corners[0] += 1
        return real_corner(mesh, *args)

    monkeypatch.setattr(geometry.Mesh, "corner", corner)
    steps = building3d.building_steps()
    most = 0
    try:
        while True:
            corners[0] = 0
            next(steps)
            most = max(most, corners[0])
    except StopIteration as done:
        scene = done.value
    assert most <= 30000  # (a classroom alone was 140000)
    assert not scene.root.find("classroom 2-1").isEmpty() and not scene.root.find("campus/town").isEmpty()
