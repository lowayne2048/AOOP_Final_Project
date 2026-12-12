"""T1-1b: the left staircase in 3D, the ground floor to the roof."""

import os

import pytest

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")

from floor_plan import FLOORS, MAP_FLOORS, ROOF, floor_plan  # noqa: E402
from map_data import FP_FIXTURE_HEIGHTS, FP_FLOOR_HEIGHT, FP_PARTITION_HEIGHTS, FP_RISER  # noqa: E402
from frontend3d import building3d  # noqa: E402
from frontend3d.building3d import PYGAME_ONLY, SHARED, cropped, left_staircase, stair_boxes  # noqa: E402
from frontend3d.world3d import floor_height  # noqa: E402

CEILING = floor_plan(2).map.ceiling_height
SLAB = FP_FLOOR_HEIGHT - CEILING
STAIRS = left_staircase()


def _of(boxes, floor, kind):
    return [b for b in boxes if b.floor == floor and b.kind == kind]


def _inside(point, rect) -> bool:
    x, y = point
    return rect[0] <= x < rect[0] + rect[2] and rect[1] <= y < rect[1] + rect[3]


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
        open_ = [STAIRS.opening] if floor != min(FLOORS) else []
        for point in points:
            slab = sum(_inside(point, b.rect) for b in floors)
            other = any(_inside(point, r) for r in walls + open_)
            assert slab == (0 if other else 1), (floor, point)
    assert STAIRS.opening == (14, 164, 180, 225)  # the flights, the well, the landing at the back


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
    assert not {b.kind for b in boxes} & PYGAME_ONLY
    assert "sky" not in {b.kind for b in boxes}  # the view's background
    for floor in MAP_FLOORS:
        data = floor_plan(floor).map
        base = floor_height(floor)
        partitions = [
            ("partition", p, base + FP_PARTITION_HEIGHTS[0], base + FP_PARTITION_HEIGHTS[1])
            for r in data.partitions
            for p in cropped(r, STAIRS.region)
        ]
        things = partitions + [
            (t.kind, p, base + FP_FIXTURE_HEIGHTS[t.kind][0], base + FP_FIXTURE_HEIGHTS[t.kind][1])
            for t in (*data.fixtures, *data.scenery, *data.steps)
            if t.kind not in PYGAME_ONLY | SHARED
            for p in cropped(t.rect, STAIRS.region)
        ]
        built = [
            (b.kind, b.rect, b.low, b.high)
            for b in boxes
            if b.floor == floor and b.kind not in ("floor", "ceiling", "wall")
        ]
        assert built == things  # at their heights (the low walls round the well 1.1 m over the treads)
    roof = {b.kind for b in boxes if b.floor == ROOF}
    assert {"stair_parapet", "roof_guard"} <= roof
    assert any(b.kind.startswith("stair_under") for b in boxes if b.floor == min(FLOORS))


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
        assert seen["flight up from 2F"] > 300 and seen["flight down from 3F"] > 300, (x, seen)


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
        open_ = openings if floor != min(FLOORS) else []
        for point in points:
            slab = sum(_inside(point, b.rect) for b in floors)
            other = any(_inside(point, r) for r in walls + open_)
            assert slab == (0 if other else 1), (floor, point)
        base = floor_height(floor)
        partitions = _of(boxes, floor, "partition")
        assert [b.rect for b in partitions] == list(data.partitions)
        assert {(b.low, b.high) for b in partitions} <= {(base + FP_PARTITION_HEIGHTS[0], base + FP_PARTITION_HEIGHTS[1])}
        fixtures = [b for b in boxes if b.floor == floor and b.kind not in ("floor", "ceiling", "wall", "partition")]
        expected = [t for t in (*data.fixtures, *data.scenery, *data.steps) if t.kind not in PYGAME_ONLY | SHARED]
        assert [(b.kind, b.rect) for b in fixtures] == [(t.kind, t.rect) for t in expected]
    (ground,) = [b for b in boxes if b.kind == "ground"]
    assert (ground.low, ground.high) == GROUND and ground.high < 0  # under the ground floor's floor
    gx, gy, gw, gh = ground.rect
    assert gx < region[0] and gy < region[1] and gx + gw > region[0] + region[2] and gy + gh > region[1] + region[3]
    assert sum(b.kind.startswith("desk") for b in boxes) == 3 * 6 * 36  # every classroom on every floor
