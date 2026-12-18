"""M1c-6c: the campus's buildings (campus_buildings3d), from outside."""

import os

import pytest

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")

import campus_plan as cp  # noqa: E402
from frontend3d import campus_buildings3d as cb  # noqa: E402
from frontend3d import colors3d  # noqa: E402
from frontend3d.campus3d import FOOT  # noqa: E402


def _campus(at):
    west, _, _, north = cp.home_rect()
    return (at[0] + west, at[1] + north, at[2] - FOOT)


def _named(name):
    return next(b for b in cp.BUILDINGS if b.name == name)


def _parts(name):
    return cb.building_parts([_named(name)])


def _wound(mesh):
    """Each triangle's normal from its corners' order, with the one given."""
    for a, b, c in mesh.triangles:
        (pa, na, _), (pb, _, _), (pc, _, _) = mesh.rows[a], mesh.rows[b], mesh.rows[c]
        u = [q - p for p, q in zip(pa, pb)]
        v = [q - p for p, q in zip(pa, pc)]
        across = (u[1] * v[2] - u[2] * v[1], u[2] * v[0] - u[0] * v[2], u[0] * v[1] - u[1] * v[0])
        yield across, na


def test_every_face_is_wound_to_be_seen_from_where_it_faces() -> None:
    """Panda3D leaves out a triangle seen from behind: its corners'
    order must agree with its normal."""
    parts = cb.building_parts()
    for mesh in (parts.body, parts.face):
        for across, normal in _wound(mesh):
            if sum(c * c for c in across) < 1e-12:
                continue
            assert sum(a * n for a, n in zip(across, normal)) > 0


def test_each_building_stands_on_its_footprint_as_high_as_its_floors() -> None:
    reach = max(cb.BAND[1], cb.SHED_ROOF[1]) + 0.01
    for building in cp.BUILDINGS:
        parts = cb.building_parts([building])
        points = [_campus(at) for mesh in (parts.body, parts.face) for at, _, _ in mesh.rows]
        for x, y, z in points:
            assert any(r[0] - reach <= x <= r[2] + reach and r[1] - reach <= y <= r[3] + reach for r in building.parts), building.name
            assert z >= -1e-6
        top = max(z for _, _, z in points)
        expected = building.top
        if building.kind not in ("hall", "shed", "tower") and building.floors >= 3:
            expected += cb.STAIRS_HEAD[2] + 0.4 + cb.TANK[1]  # the stairs' head and the tank on it
        if building.kind == "shed":
            expected += cb.SHED_ROOF[0]
        assert top == pytest.approx(expected), building.name


def test_the_clock_tower_is_a_floor_higher_with_the_passage_under_it() -> None:
    tower, admin = _named("鐘樓"), _named("行政大樓")
    assert tower.top - admin.top == pytest.approx(cp.FLOOR_HEIGHT)
    px0, py0, px1, py1 = tower.passage
    parts = _parts("鐘樓")
    for x, y, z in (_campus(at) for at, _, _ in parts.body.rows):
        if px0 + 0.01 < x < px1 - 0.01:
            assert z >= cp.FLOOR_HEIGHT - 1e-6  # the passage's ceiling and over it
    # The administration building leaves the tower's place to it: none of
    # its faces reaches across the passage.
    mesh = _parts("行政大樓").body
    for triangle in mesh.triangles:
        xs = [_campus(mesh.rows[i][0])[0] for i in triangle]
        assert not (min(xs) < px0 + 0.01 and max(xs) > px1 - 0.01)


def test_the_clock_faces_the_gate_and_the_courtyard() -> None:
    faces = {normal for _, normal, color in _parts("鐘樓").face.rows if color == colors3d.CLOCK_FACE}
    assert faces == {(0, -1, 0), (0, 1, 0)}
    hands = [_campus(at) for at, _, color in _parts("鐘樓").face.rows if color == colors3d.CLOCK_HANDS]
    gate = next(g for g in cp.GATES if g.name == "校門")
    assert all(abs(x - (gate.x0 + gate.x1) / 2) < cb.CLOCK[0] for x, _, _ in hands)


def test_the_courtyard_group_is_one_palette() -> None:
    allowed = set(colors3d.CAMPUS_PALETTES["courtyard"].values()) | {
        colors3d.CAMPUS_TANK, colors3d.CAMPUS_POST, colors3d.CLOCK_FACE, colors3d.CLOCK_RIM, colors3d.CLOCK_HANDS,
        tuple(round(c * 0.74) for c in colors3d.CAMPUS_TANK),  # the tank's foot, darker (Mesh.lathe)
    }
    for building in cp.BUILDINGS:
        parts = cb.building_parts([building])
        colors = {color for mesh in (parts.body, parts.face) for _, _, color in mesh.rows}
        if building.kind in ("courtyard", "tower"):
            assert colors <= allowed, building.name
        else:
            assert colors3d.CAMPUS_PALETTES["courtyard"]["wall"] not in colors, building.name


def test_the_courtyard_groups_hallways_face_the_courtyard() -> None:
    cx = (cp.COURTYARD[0] + cp.COURTYARD[2]) / 2
    cy = (cp.COURTYARD[1] + cp.COURTYARD[3]) / 2
    shade = colors3d.CAMPUS_PALETTES["courtyard"]["shade"]
    for name in ("行政大樓", "教學大樓（西）", "教學大樓（東）", "高中部教學大樓"):
        rows = [(at, normal) for at, normal, color in _parts(name).face.rows if color == shade]
        assert rows, name
        for at, normal in rows:
            x, y, _ = _campus(at)
            assert normal[0] * (cx - x) + normal[1] * (cy - y) > 0, name


def test_the_windows_of_the_high_schools_building_face_the_home_building() -> None:
    glass = colors3d.CAMPUS_PALETTES["courtyard"]["glass"]
    normals = {normal for _, normal, color in _parts("高中部教學大樓").face.rows if color == glass}
    assert normals == {(0, 1, 0)}
