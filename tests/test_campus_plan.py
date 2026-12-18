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


# --- M1c-7a: what blocks the player out there ---------------------------------

STEP = 0.5  # m: the grid the player's way is looked for on
BODY = 0.5  # m: about the player's (24 px)


def _blocked_cells(things):
    """Cells where a body's middle cannot be: within half a body of what
    blocks (``things``: rects), or of the wall."""
    x0, y0, x1, y1 = cp.walk_area()
    columns, rows = round((cp.CAMPUS[2]) / STEP), round((cp.CAMPUS[3]) / STEP)
    blocked = set()
    half = BODY / 2
    for rx0, ry0, rx1, ry1 in things:
        for i in range(max(0, int((rx0 - half) / STEP)), min(columns, int((rx1 + half) / STEP) + 1)):
            for j in range(max(0, int((ry0 - half) / STEP)), min(rows, int((ry1 + half) / STEP) + 1)):
                x, y = (i + 0.5) * STEP, (j + 0.5) * STEP
                if rx0 - half < x < rx1 + half and ry0 - half < y < ry1 + half:
                    blocked.add((i, j))
    for i in range(columns):
        for j in range(rows):
            x, y = (i + 0.5) * STEP, (j + 0.5) * STEP
            if not (x0 + half <= x <= x1 - half and y0 + half <= y <= y1 - half):
                blocked.add((i, j))
    return blocked, columns, rows


def _reach(things):
    """Every cell walked to from in front of the home building."""
    home = (*cp.home_front()[:2], *cp.home_rect()[2:])
    blocked, columns, rows = _blocked_cells([*things, home])
    start = (int(cp.HOME_MIDDLE_X / STEP), int((cp.home_front()[1] - 2) / STEP))
    assert start not in blocked
    seen, todo = {start}, [start]
    while todo:
        i, j = todo.pop()
        for cell in ((i + 1, j), (i - 1, j), (i, j + 1), (i, j - 1)):
            if 0 <= cell[0] < columns and 0 <= cell[1] < rows and cell not in blocked and cell not in seen:
                seen.add(cell)
                todo.append(cell)
    return seen


def _cell(x, y):
    return (int(x / STEP), int(y / STEP))


def _rects(kinds=None):
    return [o.rect for o in cp.obstacles() if kinds is None or o.kind in kinds]


def test_out_there_one_walks_everywhere_but_into_the_buildings():
    # M1c-7b (the user): the whole campus walked; none of its buildings
    # walked into but the home building (its own map).
    reached = _reach(_rects())
    places = {
        "校門內": (170, 2), "後門內": (39, 243), "穿堂": (170, 48), "中庭": (170, 75),
        "內場": (cp.TRACK.middle_x, cp.TRACK.south + 30), "直線跑道": (150, cp.TRACK.south + 1),
        "停車場": (40, 20), "單車棚下": (126, 9), "生態區": (20, 175), "綠帶": (148, 135),
        "池塘步道": cp.pond_path()[0], "本棟北側": (cp.HOME_MIDDLE_X, cp.home_rect()[3] + 2),
        "回收場": (20, 225),
    }
    for court in cp.COURTS:
        px0, py0, px1, py1 = cp.play_rect(court)
        places[f"{court.kind} {px0:.0f}"] = (px0 + 1, py0 + 1)  # its south half (the nets across it)
    for name, (x, y) in places.items():
        assert _cell(x, y) in reached, name
    # Not into a building, the water, nor out of the wall.
    for building in cp.BUILDINGS:
        if building.kind == "shed":
            continue
        for x0, y0, x1, y1 in building.parts:
            middle = ((x0 + x1) / 2, (y0 + y1) / 2)
            if building.passage and cp.overlap((*middle, *middle), building.passage):
                continue
            assert _cell(x0 + 1, y0 + 1) not in reached, building.name
    assert _cell(*cp.POND_MIDDLE) not in reached
    for gate in cp.GATES:
        assert _cell((gate.x0 + gate.x1) / 2, gate.y + (0.1 if gate.y == 0 else -0.1)) not in reached


def test_the_tennis_courts_are_walked_into_by_their_gate():
    # With the gates closed, nobody gets in.
    closed = [cp._bar((c.rect[0], c.rect[1]), (c.rect[2], c.rect[1]), cp.FENCE) for c in cp.COURTS if c.kind == "tennis"]
    reached = _reach([*_rects(), *closed])
    for court in cp.COURTS:
        if court.kind == "tennis":
            px0, py0, *_ = cp.play_rect(court)
            assert _cell(px0 + 1, py0 + 1) not in reached  # shut all round
    # Its gate: in the middle of the south side, the fence on both sides.
    for court in cp.COURTS:
        if court.kind == "tennis":
            x0, y0, x1, _ = court.rect
            south = sorted(r for r in _rects({"fence"}) if r[1] < y0 < r[3] and r[2] - r[0] > 1 and x0 - 1 < r[0] < x1)
            assert len(south) == 2
            # 2 m between the posts' middles, in the middle.
            assert south[1][0] - south[0][2] == pytest.approx(2.0 - cp.FENCE)
            assert (south[0][2] + south[1][0]) / 2 == pytest.approx((x0 + x1) / 2)


def test_what_blocks_is_where_it_is_drawn():
    kinds = {o.kind for o in cp.obstacles()}
    assert kinds == {"building", "gate_pillar", "post", "pit", "tree", "shrub", "garden", "bench", "water", "net",
                     "fence", "pole", "goal", "planter"}
    # Every tree, pit and shed post, at its trunk.
    blocks = cp.obstacles()

    def at(x, y, kind, size=0.0):
        """Whether a ``kind`` covers the square ``size`` round (x, y)."""
        h = size / 2
        return any(o.kind == kind and o.rect[0] <= x - h and x + h <= o.rect[2] and o.rect[1] <= y - h
                   and y + h <= o.rect[3] for o in blocks)

    assert all(at(x, y, "tree", 0.3) for x, y in (*cp.TREE_ROWS, *cp.TREES))  # its trunk (0.2 m round)
    assert all(at(x, y, "pit", 1.9) for x, y in cp.TREE_PITS)
    for building in cp.BUILDINGS:
        if building.kind == "shed":
            assert all(at(x, y, "post") for x, y in cp.shed_posts(building))
    assert all(at(x, y, "shrub") for x, y, *_ in (*cp.woods_shrubs(), *cp.belt_shrubs()))
    assert all(at(x, y, "bench") for x, y, _ in cp.benches())
    # The water, all of it, the path round it clear.
    mx, my = cp.POND_MIDDLE
    for px, py in cp.pond_outline():
        for share in (0.0, 0.5, 0.95):
            assert at(mx + (px - mx) * share, my + (py - my) * share, "water")
    assert not any(cp.overlap(o.rect, (x - 0.5, y - 0.5, x + 0.5, y + 0.5)) for o in blocks for x, y in cp.pond_path())
    # Nets from post to post; a pole behind each basket; a goal's posts.
    for court in cp.COURTS:
        if court.kind in cp.NET_OUT:
            x0, x1, y = cp.net_line(court)
            assert at(x0, y, "net") and at(x1, y, "net") and at((x0 + x1) / 2, y, "net")
        if court.kind == "basketball":
            assert all(at(x, y, "pole") for x, y, *_ in cp.hoop_poles(court))
    for x, y, _ in cp.goals():
        assert at(x, y + cp.GOAL[0] / 2, "goal") and at(x, y - cp.GOAL[0] / 2, "goal")
        assert not at(x, y, "goal")  # its mouth open


def test_only_the_buildings_the_gates_and_the_trees_are_walls():
    # M1c-7b: walking into these costs urgency; M5-3a: the trees too.
    for o in cp.obstacles():
        assert o.wall == (o.kind in ("building", "gate_pillar", "tree")), o


def test_nothing_out_there_blocks_inside_the_home_buildings_own_map():
    home = (*cp.home_front()[:2], *cp.home_rect()[2:])
    for o in cp.obstacles():
        assert not cp.overlap(o.rect, home), o
        assert _inside(o.rect, cp.walk_area()) or o.kind == "gate_pillar", o


def test_a_campus_rect_on_the_ground_floors_map():
    # The home building's corners where the map has them.
    x0, y0, x1, y1 = cp.home_rect()
    _, _, width, _ = floor_plan(1).map.walkable_bounds
    assert cp.to_map_rect((x0, y0, x1, y1))[0] == 0 and cp.to_map_rect((x0, y0, x1, y1))[1] == 0
    assert abs(cp.to_map_rect((x0, y0, x1, y1))[2] - width) <= 1
    left, top, w, h = cp.to_map_rect((10.01, 20.01, 10.99, 20.99))
    assert w >= 0.98 * PX_PER_M and h >= 0.98 * PX_PER_M  # rounded outwards


def test_planters_by_some_buildings_as_the_home_buildings():
    # The user (M1c-7): some by the buildings, or it is too bare. Each
    # 1.5 m deep, 1.5 m off a building's side, bushes along that side.
    assert len(cp.PLANTERS) >= 5
    for rect, side in cp.PLANTERS:
        x0, y0, x1, y1 = rect
        assert min(x1 - x0, y1 - y0) == pytest.approx(cp.PLANTER_DEEP)
        assert max(x1 - x0, y1 - y0) >= 10
        probe = {"north": (x0, y1 + 1.5, x1, y1 + 1.6), "south": (x0, y0 - 1.6, x1, y0 - 1.5),
                 "east": (x1 + 1.5, y0, x1 + 1.6, y1), "west": (x0 - 1.6, y0, x0 - 1.5, y1)}[side]
        assert any(cp.overlap(probe, part) for b in cp.BUILDINGS for part in b.parts), rect
        for bx, by in cp.planter_bushes(rect, side):
            assert x0 < bx < x1 and y0 < by < y1
        assert any(o.kind == "planter" and o.rect == rect for o in cp.obstacles())
