"""M1c-1: outside the ground floor: the planters' bricks and what grows in
them (garden3d)."""

import os
import random

import pytest

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")

from floor_plan import FLOORS, PARAPET, floor_plan  # noqa: E402
from frontend3d.building3d import build_building, building_boxes  # noqa: E402
from frontend3d.garden3d import BOARD, garden_mesh  # noqa: E402
from frontend3d.world3d import floor_height  # noqa: E402

PLAN = floor_plan(min(FLOORS))
EDGE = floor_plan(2).map.walkable_bounds[3]  # map y: the upper floors' outside
WALKWAY = next(f.rect for f in PLAN.map.scenery if f.kind == "walkway")


def _of(kind: str) -> list:
    return [f for f in PLAN.garden if f.kind == kind]


def _points(kind: str) -> list:
    """Every corner of the ``kind``'s shapes (metres: along, out, up)."""
    return [at for at, _, _ in garden_mesh(_of(kind)).rows]


def test_the_trees_reach_past_the_top_floors_parapet_and_clear_the_building() -> None:
    for tree in _of("tree"):
        points = [at for at, _, _ in garden_mesh([tree]).rows]
        # Seen from 3F over its parapet, not only its foot from 1F.
        assert max(z for _, _, z in points) > (floor_height(max(FLOORS)) + 65) / 50
        # The leaves stay half a metre off the parapets, and over the heads
        # of whoever is on the walkway.
        assert max(y for _, y, _ in points) < -EDGE / 50 - 0.5
        over_walkway = [z for _, y, z in points if y > -(WALKWAY[1] + WALKWAY[3]) / 50]
        assert over_walkway and min(over_walkway) > 2.5


def test_the_shrubs_and_flowers_are_seen_over_the_planters_edge() -> None:
    assert 1.8 < max(z for _, _, z in _points("shrub")) < 3.2
    assert 0.6 < max(z for _, _, z in _points("flowers")) < 1.0  # under the eyes
    for kind in ("shrub", "bush", "flowers"):
        assert min(z for _, _, z in _points(kind)) >= 0.3


def test_the_notice_boards_face_the_building_with_papers_on_them() -> None:
    mesh = garden_mesh(_of("notice_board")[:1])
    fronts = {}
    for at, normal, color in mesh.rows:
        if normal == pytest.approx((0, 1, 0)):  # (world +y: the map's up)
            fronts.setdefault(color, []).append(at)
    assert len(fronts) >= 3  # the frame, the board, papers
    heights = [z for _, _, z in fronts[BOARD]]
    assert 1.0 < min(heights) and max(heights) < 2.7


def test_every_triangle_faces_the_way_its_light_falls() -> None:
    # Counter-clockwise seen from outside, or it would not be drawn.
    for kind in ("tree", "shrub", "bush", "notice_board"):
        mesh = garden_mesh(_of(kind)[:1])
        for corners in mesh.triangles:
            (a, na, _), (b, nb, _), (c, nc, _) = (mesh.rows[i] for i in corners)
            u, v = [q - p for p, q in zip(a, b)], [q - p for p, q in zip(a, c)]
            face = (u[1] * v[2] - u[2] * v[1], u[2] * v[0] - u[0] * v[2], u[0] * v[1] - u[1] * v[0])
            size = sum(f * f for f in face) ** 0.5
            if size < 1e-6:
                continue  # (a ball's poles)
            light = [sum(n) / 3 for n in zip(na, nb, nc)]
            assert sum(f * n for f, n in zip(face, light)) / size > 0, (kind, corners)


def test_the_garden_is_the_same_each_time_and_takes_none_of_the_games_random_numbers() -> None:
    before = random.getstate()
    first, second = garden_mesh(PLAN.garden), garden_mesh(PLAN.garden)
    assert first.rows == second.rows and first.triangles == second.triangles
    assert random.getstate() == before
    assert len(first.triangles) < 100_000


def test_the_building_is_built_with_the_garden_and_brick_planters() -> None:
    scene = build_building()
    assert scene.root.findAllMatches("**/garden").getNumPaths() == 1
    bricks = scene.groups["brick"]
    assert bricks.hasTexture() and bricks.getTexture().getName() == "bricks"
    # Whole, though they reach out past the map.
    planters = [b for b in scene.boxes if b.kind == "planter"]
    assert [b.rect for b in planters] == [f.rect for f in PLAN.map.fixtures if f.kind == "planter"]
    assert min(b.rect[0] for b in planters) < 0


def test_the_upper_floors_end_at_their_parapets() -> None:
    # The walkway is only the ground floor's: no slab over it.
    for box in building_boxes():
        if box.floor > min(FLOORS):
            assert box.rect[1] + box.rect[3] <= EDGE, box
    assert WALKWAY[1] == EDGE - PARAPET[0]
