"""M1c-6a: the campus layout keeps what the user decided (NOTES.md)."""

from itertools import combinations
from math import pi

import pytest

import campus_plan as cp
from floor_plan import floor_plan
from layout_prototypes import PX_PER_M


def _inside(rect, outer=cp.CAMPUS):
    return outer[0] <= rect[0] and rect[2] <= outer[2] and outer[1] <= rect[1] and rect[3] <= outer[3]


def _named(name):
    return next(b for b in cp.BUILDINGS if b.name == name)


def test_everything_is_inside_the_wall():
    for name, rect in cp.footprints():
        assert _inside(rect), name
    for spot in (*cp.TREE_ROWS, *cp.TREE_PITS, *cp.TREES, *cp.pond_path(), *cp.POND_LAWN):
        assert _inside((*spot, *spot)), spot


def test_nothing_stands_on_anything_else():
    # The 100 m straight is the oval's south straight run on: the only pair
    # laid one over the other.
    shared = {frozenset(("跑道", "直線跑道"))}
    for (a, ra), (b, rb) in combinations(cp.footprints(), 2):
        if frozenset((a, b)) in shared:
            continue
        assert not cp.overlap(ra, rb), (a, b)


def test_trees_stand_clear_of_buildings_courts_and_the_track():
    clear = 1.0  # a trunk and a little room round it
    for x, y in (*cp.TREE_ROWS, *cp.TREE_PITS, *cp.TREES):
        for name, rect in cp.footprints():
            assert not cp.overlap((x - clear, y - clear, x + clear, y + clear), rect), (name, x, y)


def test_the_courtyard_group_is_aligned():
    """The user: the four line up; the high school's is as long as the
    administration building; the courtyard is closed round."""
    parts = {b.name: b.parts[0] for b in cp.BUILDINGS if b.kind == "courtyard"}
    admin, school = parts["行政大樓"], parts["高中部教學大樓"]
    west, east = parts["教學大樓（西）"], parts["教學大樓（東）"]
    assert (admin[0], admin[2]) == (school[0], school[2]) == cp.COURTYARD_X
    assert west[0] == admin[0] and east[2] == admin[2]
    assert west[1] == east[1] == admin[3] and west[3] == east[3] == school[1]
    assert {b.floors for b in cp.BUILDINGS if b.kind == "courtyard"} == {4}


def test_the_clock_tower_is_one_floor_higher_over_the_way_from_the_gate():
    tower, admin = _named("鐘樓"), _named("行政大樓")
    assert tower.floors == admin.floors + 1
    x0, _, x1, _ = tower.passage
    gate = next(g for g in cp.GATES if g.name == "校門")
    middle = (gate.x0 + gate.x1) / 2
    assert x0 < middle < x1
    assert x0 < (cp.COURTYARD[0] + cp.COURTYARD[2]) / 2 < x1


def test_the_edges_on_each_side_line_up():
    west = [_named(n).parts[0] for n in ("活動中心", "科學大樓")] + [cp.PARKING]
    assert {r[0] for r in west} == {12} and {r[2] for r in west} == {75}
    assert _named("藝能大樓").parts[0][2] == 75
    east = [_named(n).parts for n in ("體育館", "社團大樓", "圖書館", "專科教室大樓")]
    assert {max(p[2] for p in parts) for parts in east} == {343}
    assert _named("圖書館").parts[0][0] == _named("專科教室大樓").parts[0][0]


def test_the_home_building_is_the_games_own():
    plan = floor_plan(1)
    _, _, width, depth = plan.map.walkable_bounds
    x0, y0, x1, y1 = cp.home_rect()
    fx0, fy0, fx1, fy1 = cp.home_front()
    assert (x1 - x0) * PX_PER_M == pytest.approx(width)
    assert (y1 - fy0) * PX_PER_M == pytest.approx(depth)
    assert (fx0, fx1, fy1) == (x0, x1, y0)
    assert (x0 + x1) / 2 == cp.HOME_MIDDLE_X
    # Its map's corners: the outer (north) wall at the top, its west end at 0.
    assert cp.to_map(x0, y1) == pytest.approx((0, 0))
    assert cp.to_map(x1, fy0) == pytest.approx((width, depth))
    assert cp.from_map(*cp.to_map(100.0, 50.0)) == pytest.approx((100.0, 50.0))


def test_the_home_building_stands_back_from_the_courtyard_group():
    """The user (v3): 40 m from the hallway to the high school's building."""
    school = _named("高中部教學大樓").parts[0]
    assert cp.home_rect()[1] - school[3] == pytest.approx(40)


def test_the_track_is_300_m_and_the_straight_as_long_as_it():
    track = cp.TRACK
    assert 2 * track.straight + 2 * pi * (track.inner_radius + 0.3) == pytest.approx(300)
    x0, y0, x1, y1 = track.rect
    sx0, sy0, sx1, sy1 = track.sprint_rect
    assert sx1 - sx0 == 135 and sy0 == y0 and sy1 - sy0 == pytest.approx(track.width)
    assert sx1 - sx0 == pytest.approx(x1 - x0, abs=0.5)
    assert _inside(track.field, (x0 + track.width, y0 + track.width, x1 - track.width, y1 - track.width))
    # Against the north wall, only the row of trees between.
    assert cp.CAMPUS[3] - y1 < 9
    assert all(y > y1 for _, y in cp.TREE_ROWS if track.rect[0] <= _ <= track.rect[2])
    # North of the home building, a way between.
    assert y0 - cp.home_rect()[3] > 8


def test_courts_of_a_kind_keep_apart_at_real_sizes():
    sizes = {"tennis": cp.TENNIS, "basketball": cp.BASKETBALL, "volleyball": cp.VOLLEYBALL}
    counts = {kind: 0 for kind in sizes}
    for court in cp.COURTS:
        x0, y0, x1, y1 = court.rect
        assert (x1 - x0, y1 - y0) == pytest.approx(sizes[court.kind])
        assert court.play[0] < x1 - x0 and court.play[1] < y1 - y0
        counts[court.kind] += 1
    assert counts == {"tennis": 2, "basketball": 2, "volleyball": 3}
    for a, b in combinations(cp.COURTS, 2):
        if a.kind == b.kind:
            gap = max(b.rect[0] - a.rect[2], a.rect[0] - b.rect[2], b.rect[1] - a.rect[3], a.rect[1] - b.rect[3])
            assert gap >= cp.COURT_GAP


def test_no_tree_pits_in_front_of_the_home_building():
    x0, _, x1, _ = cp.home_rect()
    front = cp.home_front()
    for x, y in (*cp.TREE_PITS, *cp.TREES):
        assert not (x0 <= x <= x1 and front[1] - 20 <= y <= front[3]), (x, y)


def test_the_pond_is_not_round_and_lies_in_its_lawn():
    from math import hypot

    x, y = cp.POND_MIDDLE
    reach = [hypot(px - x, py - y) for px, py in cp.pond_outline()]
    assert max(reach) / min(reach) > 1.3
    # The path goes round it, clear of the water.
    for (wx, wy), (px, py) in zip(cp.pond_outline(), cp.pond_path()):
        assert hypot(px - x, py - y) - hypot(wx - x, wy - y) >= cp.POND_PATH_WIDTH
    lx = [p[0] for p in cp.POND_LAWN]
    ly = [p[1] for p in cp.POND_LAWN]
    edge = cp.POND_PATH_WIDTH / 2
    for px, py in (*cp.pond_outline(), *cp.pond_path()):
        assert min(lx) < px - edge and px + edge < max(lx) and min(ly) < py - edge and py + edge < max(ly)


def test_gates_in_the_south_and_north_walls():
    gates = {g.name: g for g in cp.GATES}
    assert gates["校門"].y == cp.CAMPUS[1] and gates["後門"].y == cp.CAMPUS[3]
    assert gates["後門"].x1 < cp.TRACK.rect[0]
    # The user: wide enough for the whole school and cars.
    assert gates["校門"].x1 - gates["校門"].x0 >= 20


def test_nothing_stands_in_a_gates_way():
    """The user: the row of trees must not block the back gate."""
    for gate in cp.GATES:
        way = (gate.x0 - 2, gate.y - 8, gate.x1 + 2, gate.y + 8)
        for x, y in (*cp.TREE_ROWS, *cp.TREE_PITS, *cp.TREES):
            assert not cp.overlap((x - 1, y - 1, x + 1, y + 1), way), (gate.name, x, y)
        for name, rect in cp.footprints():
            assert not cp.overlap(rect, way), (gate.name, name)
