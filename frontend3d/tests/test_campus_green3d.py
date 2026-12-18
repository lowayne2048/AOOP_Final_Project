"""M1c-6e: the trees, the gardens and the pond (campus_green3d)."""

import os
from math import atan2, hypot, pi

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")

import campus_plan as cp  # noqa: E402
from frontend3d import campus_green3d as cg  # noqa: E402
from frontend3d import colors3d  # noqa: E402
from frontend3d.campus3d import FOOT  # noqa: E402

PARTS = cg.green_parts()


def _campus(at):
    west, _, _, north = cp.home_rect()
    return (at[0] + west, at[1] + north, at[2] - FOOT)


def _rows(mesh, color):
    return [_campus(at) for at, _, c in mesh.rows if c == color]


def test_every_face_is_wound_to_be_seen_from_where_it_faces() -> None:
    for mesh in (PARTS.ground, PARTS.path, PARTS.water, PARTS.solid):
        for a, b, c in mesh.triangles:
            (pa, na, _), (pb, _, _), (pc, _, _) = mesh.rows[a], mesh.rows[b], mesh.rows[c]
            u = [q - p for p, q in zip(pa, pb)]
            v = [q - p for p, q in zip(pa, pc)]
            across = (u[1] * v[2] - u[2] * v[1], u[2] * v[0] - u[0] * v[2], u[0] * v[1] - u[1] * v[0])
            if sum(x * x for x in across) > 1e-12:
                assert sum(x * n for x, n in zip(across, na)) > 0


def test_a_tree_stands_on_each_of_the_plans_spots_and_nowhere_else() -> None:
    foot = tuple(round(c * 0.74) for c in colors3d.GARDEN_BARK)  # a trunk's foot, darker (Mesh.lathe)
    feet = [(x, y) for x, y, z in _rows(PARTS.solid, foot) if abs(z) < 1e-6]
    spots = (*cp.TREE_ROWS, *cp.TREE_PITS, *cp.TREES)
    for x, y in spots:
        assert any(hypot(fx - x, fy - y) <= cg.TRUNK[0] + 1e-6 for fx, fy in feet), (x, y)
    for fx, fy in feet:
        assert any(hypot(fx - x, fy - y) <= cg.TRUNK[0] + 1e-6 for x, y in spots), (fx, fy)
    leaves = [z for color in colors3d.GARDEN_LEAVES for _, _, z in _rows(PARTS.solid, color)]
    assert max(leaves) <= cg.TREE_HIGH[1] + 0.5


def test_the_pits_have_edges_to_sit_on() -> None:
    edges = _rows(PARTS.solid, colors3d.CAMPUS_PIT)
    for x, y in cp.TREE_PITS:
        mine = [(px, py, z) for px, py, z in edges if abs(px - x) <= cp.TREE_PIT / 2 + 1e-6 and abs(py - y) <= cp.TREE_PIT / 2 + 1e-6]
        assert mine and 0.4 <= max(z for _, _, z in mine) <= 0.5  # as high as a seat


def test_nothing_grows_in_front_of_the_home_building() -> None:
    x0, _, x1, _ = cp.home_rect()
    front = cp.home_front()
    for x, y, z in (_campus(at) for at, _, _ in PARTS.solid.rows):
        assert not (x0 < x < x1 and front[1] - 20 < y < front[3]), (x, y)


def test_the_pond_lies_in_its_lawn_with_the_path_round_the_water() -> None:
    mx, my = cp.POND_MIDDLE
    outline = cp.pond_outline()

    def edge(angle):
        """How far the water reaches that way."""
        best = min(outline, key=lambda p: abs((atan2(p[1] - my, p[0] - mx) - angle + pi) % (2 * pi) - pi))
        return hypot(best[0] - mx, best[1] - my)

    water = _rows(PARTS.water, colors3d.POND_WATER)
    assert water
    for x, y, _ in water:
        assert hypot(x - mx, y - my) <= edge(atan2(y - my, x - mx)) + 0.5
    for x, y, _ in (_campus(at) for at, _, _ in PARTS.path.rows):
        assert hypot(x - mx, y - my) > edge(atan2(y - my, x - mx)) + cg.STONE
    lx = [p[0] for p in cp.POND_LAWN]
    ly = [p[1] for p in cp.POND_LAWN]
    for x, y, _ in (_campus(at) for mesh in (PARTS.path, PARTS.water) for at, _, _ in mesh.rows):
        assert min(lx) < x < max(lx) and min(ly) < y < max(ly)
    assert cg.LAWN < cg.MARKS < cg.WATER_LAYER


def test_benches_in_the_green_belt_and_flowers_in_the_gardens() -> None:
    belt = next(rect for name, rect in cp.LAWNS if name == "綠帶")
    benches = _rows(PARTS.solid, colors3d.CAMPUS_BENCH)
    assert benches and all(belt[0] < x < belt[2] and belt[1] < y < belt[3] for x, y, _ in benches)
    gardens = [rect for name, rect in cp.LAWNS if name == "花園"]
    for rect in gardens:
        flowers = [p for color in colors3d.CAMPUS_FLOWERS for p in _rows(PARTS.solid, color)
                   if rect[0] < p[0] < rect[2] and rect[1] < p[1] < rect[3]]
        assert len(flowers) > 100


def test_planters_by_some_buildings_as_the_home_buildings() -> None:
    # The user (M1c-7): brick planters with flowers and low bushes, as in
    # front of the home building.
    parts = PARTS
    west, _, _, north = cp.home_rect()
    beds = [rect for rect, _ in cp.PLANTERS]

    def in_a_bed(at):
        x, y = at[0] + west, at[1] + north
        return any(x0 - 0.01 <= x <= x1 + 0.01 and y0 - 0.01 <= y <= y1 + 0.01 for x0, y0, x1, y1 in beds)

    assert parts.bricks.rows and all(in_a_bed(at) for at, _, _ in parts.bricks.rows)
    grown = [at for at, _, _ in parts.garden.rows]
    assert grown and all(in_a_bed(at) for at in grown)
    # On the earth (0.49 m up), the bushes about 0.6 m over it.
    assert min(z for _, _, z in grown) >= FOOT + 0.3
    assert max(z for _, _, z in grown) < FOOT + 0.49 + 0.75
    root = cg.build_green()
    assert root.find("**/campus_planter_bricks").getTexture().getName() == "bricks"
