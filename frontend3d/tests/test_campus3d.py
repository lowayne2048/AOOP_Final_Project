"""M1c-6: the campus round the home building in 3D (campus3d), built from
campus_plan."""

import os

import pytest

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")

import campus_plan as cp  # noqa: E402
from frontend3d import campus3d  # noqa: E402
from frontend3d.camera3d import FAR_M  # noqa: E402
from frontend3d.surroundings3d import FAR as TOWN_FAR  # noqa: E402


def _triangles(mesh):
    for a, b, c in mesh.triangles:
        yield tuple(mesh.rows[i][0] for i in (a, b, c))


def _area(tri) -> float:
    (ax, ay, _), (bx, by, _), (cx, cy, _) = tri
    return abs((bx - ax) * (cy - ay) - (by - ay) * (cx - ax)) / 2


def _campus(at):
    """A world point back in campus metres."""
    west, _, _, north = cp.home_rect()
    return (at[0] + west, at[1] + north)


def _inside(spot, rect, margin=1e-6) -> bool:
    return rect[0] + margin < spot[0] < rect[2] - margin and rect[1] + margin < spot[1] < rect[3] - margin


# --- M1c-6b: the ground, the wall, the town ----------------------------------------


def test_the_world_frame_puts_the_home_building_where_the_map_has_it() -> None:
    from frontend3d.world3d import to_world

    x0, y0, x1, y1 = cp.home_rect()
    for spot in ((x0, y1), (x1, y0), (200.0, 30.0)):
        assert campus3d.world(*spot) == pytest.approx(to_world(*cp.to_map(*spot), 0))


def test_the_ground_is_paved_but_under_the_home_building() -> None:
    paving = campus3d.ground_layers()[campus3d.PAVING]
    x0, y0, x1, y1 = cp.CAMPUS
    hole = campus3d.home_ground()
    total = sum(_area(t) for t in _triangles(paving))
    assert total == pytest.approx((x1 - x0) * (y1 - y0) - (hole[2] - hole[0]) * (hole[3] - hole[1]))
    for tri in _triangles(paving):
        middle = _campus(tuple(sum(c) / 3 for c in zip(*tri)))
        assert not _inside(middle, hole)
        assert all(z == campus3d.FOOT for _, _, z in tri)
    # Squares no bigger than GRID, so the haze goes evenly over them.
    assert max(_area(t) for t in _triangles(paving)) <= campus3d.GRID ** 2 / 2 + 1e-6


def test_the_lawns_and_the_parking_lie_on_the_paving() -> None:
    layers = campus3d.ground_layers()
    lawn = sum(_area(t) for t in _triangles(layers[campus3d.LAWN]))
    rects = [rect for _, rect in cp.LAWNS] + [cp.PARKING]
    assert lawn == pytest.approx(sum((r[2] - r[0]) * (r[3] - r[1]) for r in rects))
    assert campus3d.PAVING < campus3d.LAWN < campus3d.MARKS  # each drawn over the one before
    marks = list(_triangles(layers[campus3d.MARKS]))
    assert marks
    for tri in marks:
        middle = _campus(tuple(sum(c) / 3 for c in zip(*tri)))
        assert _inside(middle, cp.PARKING)


def test_the_wall_goes_round_the_campus_its_gates_shut() -> None:
    parts = campus3d.wall_meshes()
    spots = {name: [_campus(at) for at, _, _ in mesh.rows] for name, mesh in parts.items()}
    x0, y0, x1, y1 = cp.CAMPUS
    # Round the edge only.
    for x, y in (spot for each in spots.values() for spot in each):
        assert min(abs(x - x0), abs(x - x1), abs(y - y0), abs(y - y1)) <= campus3d.GATE_PILLAR + 0.1
    for gate in cp.GATES:
        way = (gate.x0, gate.y - 2, gate.x1, gate.y + 2)
        # No bricks in the way: its pillars on both sides.
        assert not any(_inside(spot, way, 0.1) for spot in spots["bricks"]), gate.name  # (the caps overhang 8 cm)
        assert any(gate.x0 - campus3d.GATE_PILLAR - 0.1 <= x <= gate.x0 for x, _ in spots["bricks"])
        assert any(gate.x1 <= x <= gate.x1 + campus3d.GATE_PILLAR + 0.1 for x, _ in spots["bricks"])
        # M1c-6g (the user): shut, bars from pillar to pillar.
        across = [x for x, y in spots["bars"] if abs(y - gate.y) < 0.01 and gate.x0 - 0.01 <= x <= gate.x1 + 0.01]
        assert min(across) == pytest.approx(gate.x0) and max(across) == pytest.approx(gate.x1), gate.name
    top = max(at[2] for mesh in parts.values() for at, _, _ in mesh.rows)
    assert top == pytest.approx(campus3d.FOOT + campus3d.GATE_PILLAR_HIGH + 0.2)


def test_the_wall_is_orange_red_brick_all_the_way_up() -> None:
    # M1c-6g (the user, as 校門參考.jpg; then: no railing on it, bars
    # flicker from afar): brick up to its coping, iron only at the gates.
    from panda3d.core import TransparencyAttrib

    root = campus3d.build_campus()
    texture = root.find("**/campus_wall_bricks").getTexture()
    assert texture.getName() == "bricks"
    red, green, blue = campus3d.colors3d.CAMPUS_BRICK
    assert red > 0.8 and red > 1.6 * green and green > blue
    parts = campus3d.wall_meshes()
    high = campus3d.FOOT + cp.WALL_HEIGHT
    bricks = [(_campus(at), at[2]) for at, _, _ in parts["bricks"].rows]
    # The wall itself (not its pillars, wider): along the south one, as
    # high as the coping on it.
    body = [z for (_, by), z in bricks if abs(by - cp.CAMPUS[1]) <= campus3d.WALL_THICK / 2 + 1e-6]
    assert max(body) == pytest.approx(high - campus3d.COPING)
    assert min(body) == pytest.approx(campus3d.FOOT)
    for mesh in (parts["iron"], parts["bars"]):
        for at, _, _ in mesh.rows:
            x, y = _campus(at)
            assert any(g.x0 - 0.5 <= x <= g.x1 + 0.6 and abs(y - g.y) < 0.4 for g in cp.GATES), (x, y)
    bars = root.find("**/campus_wall_bars")  # the gates' bars, see-through between them
    assert bars.getTexture().getName() == "bars"
    assert bars.getTransparency() == TransparencyAttrib.MAlpha
    from panda3d.core import PNMImage

    pixels = PNMImage()
    campus3d.bar_texture().store(pixels)
    alpha = [round(pixels.getAlpha(x, 0)) for x in range(pixels.getXSize())]
    assert 0 < sum(alpha) < len(alpha) / 2


def test_the_town_is_past_the_wall_and_the_campus_within_the_view() -> None:
    root = campus3d.build_campus()
    (town,) = [n for n in root.findAllMatches("**/+GeomNode") if n.getName() == "town"]
    from panda3d.core import GeomVertexReader

    data = town.node().getGeom(0).getVertexData()
    reader = GeomVertexReader(data, "vertex")
    while not reader.isAtEnd():
        v = reader.getData3()
        assert not _inside(_campus((v[0], v[1])), cp.CAMPUS, 0.01)
    # From anywhere on the home building, the far corner and the houses past it.
    x0, y0, x1, y1 = cp.CAMPUS
    hx0, hy0, hx1, hy1 = cp.home_rect()
    farthest = max(
        ((cx - hx) ** 2 + (cy - hy) ** 2) ** 0.5
        for hx in (hx0, hx1) for hy in (hy0, hy1) for cx in (x0, x1) for cy in (y0, y1)
    )
    assert FAR_M > farthest + TOWN_FAR


def test_the_campus_has_no_light_its_shade_and_haze_are_in_its_colors() -> None:
    root = campus3d.build_campus()
    from panda3d.core import LightAttrib

    assert root.hasAttrib(LightAttrib)  # setLightOff
    # Nor in the ceilings' light's shadows (it would draw all of it each frame).
    from frontend3d.shapes3d import NO_SHADOW

    assert root.isHidden(NO_SHADOW)
    near, far = campus3d.hazy((100, 100, 100), 10), campus3d.hazy((100, 100, 100), 280)
    horizon = campus3d.colors3d.HORIZON
    assert abs(far[0] - horizon[0]) < abs(near[0] - horizon[0])
    assert campus3d.hazy((100, 100, 100), 0) == (100, 100, 100)
