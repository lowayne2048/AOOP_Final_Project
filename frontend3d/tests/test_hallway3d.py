"""M1c-3: what hangs in the hallways (hallway3d)."""

import math
import os
import random

import pytest

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")

from panda3d.core import LightAttrib  # noqa: E402

from floor_plan import CEILING, HALLWAY_WIDTH, ROOF, floor_plan  # noqa: E402
from frontend3d import hallway3d  # noqa: E402
from frontend3d.building3d import build_building  # noqa: E402
from frontend3d.hallway3d import Hallway  # noqa: E402
from frontend3d.shapes3d import EAST, NO_SHADOW, NORTH, WEST  # noqa: E402
from frontend3d.world3d import floor_height  # noqa: E402
from map_data import FLOORS  # noqa: E402

WALL_Y = 478  # the hallway's side of its wall


@pytest.fixture(scope="module")
def hallway():
    return Hallway(floor_plan(2))


def _on_map(mesh) -> list:
    return [(x * 50, -y * 50, z * 50 - mesh.base) for (x, y, z), _, _ in mesh.rows]


def _near(mesh, rect, around=3) -> list:
    return [p for p in _on_map(mesh) if rect[0] - around <= p[0] <= rect[0] + rect[2] + around]


def test_the_signs_are_over_2_1_m_up_and_the_rest_flat_on_the_wall(hallway) -> None:
    plan = floor_plan(2)
    for thing in plan.hallway:
        x, y, width, depth = thing.rect
        if thing.kind.endswith("sign"):
            mine = [p for p in _near(hallway.plates, thing.rect, 0.5)]
            solid = [p for p in _near(hallway.solid, thing.rect, 1) if p[2] > 95]
            lowest = 120 if thing.kind == "class_sign" else 105  # 2.4 m, 2.1 m (the user)
            assert mine and min(p[2] for p in mine + solid) >= lowest
            assert max(p[2] for p in mine + solid) < CEILING
            assert max(p[1] for p in solid) == pytest.approx(y + depth)
        elif thing.kind != "hallway_lamp":
            mine = _near(hallway.solid, thing.rect, 2)
            assert min(p[0] for p in mine) < x + 1 and max(p[0] for p in mine) > x + width - 1
            assert WALL_Y - 0.01 <= min(p[1] for p in mine)
            low = [p for p in mine if p[2] < 105]  # (a class's sign is near, over them)
            assert max(p[1] for p in low) <= y + 7  # 14 cm, the alarm's lamp


def test_a_classs_sign_is_read_from_both_sides_and_a_restrooms_has_no_words(monkeypatch) -> None:
    written = []
    monkeypatch.setattr(Hallway, "_write", lambda self, text, x, y, h, size, color, looking: written.append((text, x, looking)))
    plan = floor_plan(3)
    Hallway(plan)
    for thing in plan.hallway:
        if thing.kind == "class_sign":
            middle = thing.rect[0] + thing.rect[2] / 2
            here = [(x, looking) for text, x, looking in written if text == thing.label]
            assert len(here) == 2
            for x, looking in here:  # whoever looks east is west of it
                assert (looking == EAST and x < middle - 1) or (looking == WEST and x > middle + 1)
    assert [t for t, _, looking in written if t in ("公佈欄", "消防栓") and looking == NORTH].count("公佈欄") == 2
    assert {"3-1", "3-6", "消防栓"} <= {t for t, _, _ in written}
    signs = [thing.rect[0] for thing in plan.hallway if thing.kind in ("mens_sign", "womens_sign")]
    assert len(signs) == 2 and not [t for t, x, _ in written if any(abs(x - sign) < 5 for sign in signs)]


def test_the_womens_and_the_mens_signs_differ(hallway) -> None:
    plan = floor_plan(2)
    for kind, color in (("mens_sign", hallway3d.MENS), ("womens_sign", hallway3d.WOMENS)):
        (sign,) = [thing for thing in plan.hallway if thing.kind == kind]
        x, _, width, _ = sign.rect
        mine = [row[2] for p, row in zip(_on_map(hallway.plates), hallway.plates.rows) if x - 1 <= p[0] <= x + width + 1]
        assert set(mine) == {color, hallway3d.PLATE}  # M1c-5: on white
        for side in (-1, 1):  # the figure on both
            middle = x + width / 2
            assert [p for p, row in zip(_on_map(hallway.plates), hallway.plates.rows)
                    if row[2] == color and 1 < (p[0] - middle) * side < 2]


def test_the_lamps_are_on_the_ceiling_and_cast_no_shadow(hallway) -> None:
    for mesh in (hallway.overhead, hallway.glow):
        heights = [p[2] for p in _on_map(mesh)]
        assert CEILING - 8 < min(heights) and max(heights) < CEILING
        assert all(WALL_Y < p[1] < WALL_Y + HALLWAY_WIDTH for p in _on_map(mesh))
    lamps = hallway.node.find("overhead")
    assert lamps.isHidden(NO_SHADOW)
    assert lamps.find("tubes").getAttrib(LightAttrib).hasAllOff()
    assert len(hallway.glow.rows) == 16 * 24


def test_every_face_is_seen_from_its_lit_side(hallway) -> None:
    for mesh in (hallway.solid, hallway.plates, hallway.overhead, hallway.glow):
        for corners in mesh.triangles:
            (a, normal, _), (b, _, _), (c, _, _) = (mesh.rows[i] for i in corners)
            u, v = [q - p for p, q in zip(a, b)], [q - p for p, q in zip(a, c)]
            face = (u[1] * v[2] - u[2] * v[1], u[2] * v[0] - u[0] * v[2], u[0] * v[1] - u[1] * v[0])
            assert sum(f * n for f, n in zip(face, normal)) == pytest.approx(math.hypot(*face), rel=0.01)


def test_a_round_studs_face_is_seen_from_the_hallway(hallway) -> None:
    # (Out from the wall: the map's +y, the world's -y.)
    alarms = [row[1] for row in hallway.solid.rows if row[2] == hallway3d.ALARM]
    assert alarms and any(normal == pytest.approx((0, -1, 0)) for normal in alarms)
    assert not any(normal[1] > 0.1 for normal in alarms)


def test_the_building_has_every_floors_but_the_roofs() -> None:
    before = random.getstate()
    scene = build_building()
    assert random.getstate() == before
    for floor in FLOORS:
        assert scene.root.findAllMatches(f"**/hallway {floor}").getNumPaths() == 1
        low, high = scene.root.find(f"**/hallway {floor}").getTightBounds()
        assert floor_height(floor) <= low.z * 50 and high.z * 50 <= floor_height(floor) + CEILING
    assert floor_plan(ROOF).hallway == ()


def test_the_restroom_signs_figures_are_the_users_pictograms(monkeypatch) -> None:
    """G3 (the user): the man an inverted triangle, the woman in a
    trapezoid skirt (pictogram.restroom_figure, on the big map's signs)."""
    from frontend3d import pictogram

    man, woman = pictogram.restroom_figure(False), pictogram.restroom_figure(True)
    (top_left, top_right, point) = man[1]
    assert top_right[0] - top_left[0] > 6 and point[1] < top_left[1]  # wide at the shoulders, to a point
    (left, right, hem_right, hem_left) = woman[1]
    assert hem_right[0] - hem_left[0] > 2 * (right[0] - left[0])  # wider at the hem
    drawn = []
    monkeypatch.setattr(pictogram, "restroom_figure", lambda women: drawn.append(women) or [((0, 0), (1, 0), (0, 1))])
    Hallway(floor_plan(2))
    assert sorted(drawn) == [False, True]
