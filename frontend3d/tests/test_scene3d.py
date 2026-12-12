"""T1-1: the V5 restroom's 3D scene, built from its MapData."""

import os

import pytest
from panda3d.core import NodePath, Point3

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")

from map_data import FP_CEILING_HEIGHT, FP_FIXTURE_HEIGHTS, FP_PARTITION_HEIGHTS  # noqa: E402
from frontend3d.app import load_game  # noqa: E402
from frontend3d.scene3d import UNLIT, build_scene  # noqa: E402
from frontend3d.world3d import box_corners, to_world  # noqa: E402


@pytest.fixture(scope="module")
def game():
    return load_game("V5")


@pytest.fixture(scope="module")
def data(game):
    return game.current_scene.game_map.data


def _bounds(node: NodePath, root: NodePath):
    low, high = node.getTightBounds(root)
    return tuple(low), tuple(high)


def _close(a, b, tolerance=1e-4) -> bool:
    return all(abs(p - q) <= tolerance for p, q in zip(a, b))


def test_every_wall_partition_and_fixture_is_a_box_at_its_heights(data) -> None:
    scene = build_scene(data, merge=False)
    by_kind = {}
    for box in scene.boxes:
        by_kind.setdefault(box.kind, []).append(box)
    assert [(b.rect, b.low, b.high) for b in by_kind["wall"]] == [(r, 0.0, FP_CEILING_HEIGHT) for r in data.walls]
    assert [(b.rect, b.low, b.high) for b in by_kind["partition"]] == [(r, *FP_PARTITION_HEIGHTS) for r in data.partitions]
    fixtures = [(b.kind, b.rect, b.low, b.high) for b in scene.boxes if b.kind not in ("floor", "ceiling", "wall", "partition", "exit")]
    assert fixtures == [(f.kind, f.rect, *FP_FIXTURE_HEIGHTS[f.kind]) for f in data.fixtures]
    assert len(by_kind["exit"]) == len(data.doors) == 1
    # And each is drawn where it should be (unmerged: one node per box).
    nodes = scene.root.findAllMatches("**/+GeomNode")
    assert nodes.getNumPaths() == len(scene.boxes)

    def rounded(name, corners):
        return (name, tuple(round(v, 4) for corner in corners for v in corner))

    drawn = sorted(rounded(node.getName(), _bounds(node, scene.root)) for node in nodes)
    expected = sorted(rounded(box.kind, box_corners(box.rect, box.low, box.high)) for box in scene.boxes)
    assert drawn == expected


def test_the_floor_and_ceiling_cover_the_room(data) -> None:
    scene = build_scene(data, merge=False)
    floor = next(b for b in scene.boxes if b.kind == "floor")
    ceiling = next(b for b in scene.boxes if b.kind == "ceiling")
    x, y, width, height = data.walkable_bounds
    for box in (floor, ceiling):
        fx, fy, fw, fh = box.rect
        assert fx <= x and fy <= y and fx + fw >= x + width and fy + fh >= y + height
    assert floor.high == 0 and ceiling.low == FP_CEILING_HEIGHT


def test_merged_by_light_into_few_nodes_with_windows_and_the_way_out_unlit(data) -> None:
    scene = build_scene(data)
    assert set(scene.groups) == {"lit", "unlit", "floor"}  # T1-3: the floor tiled, apart
    assert scene.groups["floor"].hasTexture() and not scene.groups["lit"].hasTexture()
    assert scene.groups["unlit"].hasLightOff() and not scene.groups["lit"].hasLightOff()
    unlit = {b.kind for b in scene.boxes if b.kind in UNLIT}
    assert unlit == {"window", "exit"}
    for group in scene.groups.values():
        assert group.findAllMatches("**/+GeomNode").getNumPaths() == 1


@pytest.mark.parametrize("angle", [0.0, 30.0, 75.0, 90.0])
def test_each_door_panel_stands_where_the_stall_door_is(game, data, angle) -> None:
    stalls = game.current_scene.game_map.stall_manager
    scene = build_scene(data, stalls)
    assert set(scene.doors) == set(stalls.stalls)
    low, high = FP_PARTITION_HEIGHTS
    for stall_id, view in scene.doors.items():
        door = stalls.stalls[stall_id].door
        door._angle_deg = angle  # as the door's physics would set it
        view.sync()
        panel = view.node.getChild(0)
        local_low, local_high = panel.getTightBounds(panel)
        drawn = []
        for x in (local_low.x, local_high.x):
            for y in (local_low.y, local_high.y):
                point = scene.root.getRelativePoint(panel, Point3(x, y, local_low.z))
                drawn.append((round(point.x, 4), round(point.y, 4)))
                assert point.z == pytest.approx(low / 50)
        expected = {(round(wx, 4), round(wy, 4)) for wx, wy, _ in (to_world(cx, cy) for cx, cy in door.corners_at(angle))}
        assert set(drawn) == expected, (stall_id, angle)
        assert scene.root.getRelativePoint(panel, Point3(0, 0, local_high.z)).z == pytest.approx(high / 50)
        door._angle_deg = 0.0
