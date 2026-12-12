"""M1c-2: a classroom's look (classroom3d): where the things in the way are,
and nothing in the way that is not."""

import math
import os
import random

import pytest

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")

from floor_plan import CEILING, MAP_FLOORS, WALL, DoorLeaf, floor_plan  # noqa: E402
from frontend3d import classroom3d  # noqa: E402
from frontend3d.building3d import build_building  # noqa: E402
from frontend3d.classroom3d import NO_SHADOW, REPLACED, Classroom, classroom_of, drawn_here  # noqa: E402
from frontend3d.world3d import floor_height  # noqa: E402
from map_data import FP_FIXTURE_HEIGHTS, HOME_FLOOR  # noqa: E402

PLAN = floor_plan(HOME_FLOOR)
NUMBER = 4
ROOM = PLAN.classrooms[NUMBER - 1]


@pytest.fixture(scope="module")
def classroom():
    return Classroom(PLAN, NUMBER)


def _mine(kind: str) -> list:
    return [f.rect for f in PLAN.map.fixtures if f.kind == kind and classroom_of(PLAN, f.rect) == NUMBER]


def _on_map(mesh) -> list:
    """Every corner as (map x, map y, height over the floor), in px."""
    return [(x * 50, -y * 50, z * 50 - floor_height(HOME_FLOOR)) for (x, y, z), _, _ in mesh.rows]


def _only(kind: str) -> list:
    """What is drawn for the first fixture of a kind, alone."""
    room = Classroom(PLAN, NUMBER)
    room.solid.rows.clear()
    room.solid.triangles.clear()
    rect = _mine(kind)[0]
    classroom3d._FIXTURES[kind](room, *rect)
    return rect, _on_map(room.solid)


@pytest.mark.parametrize("kind, over, beside", [
    # (px it may reach over its height: a chair's back, piled books;
    # px beside its rect, along x and y: a hung bag, the chalk tray, the
    # podium's slab)
    ("desk", 14, (0, 5)), ("chair", 21, (0.5, 0)), ("blackboard", 2, (4, 1.5)), ("teacher_desk", 4, (1, 1)),
    ("cabinet", 1, (0, 0)),
])
def test_things_stand_where_they_are_in_the_way(kind, over, beside) -> None:
    for _ in range(3):
        (x, y, width, depth), points = _only(kind)
        xs, ys, heights = zip(*points)
        assert x - beside[0] <= min(xs) + 0.01 and max(xs) - 0.01 <= x + width + beside[0]
        assert y - beside[1] <= min(ys) + 0.01 and max(ys) - 0.01 <= y + depth + beside[1]
        # All of its footprint, not less (one walks into what one sees).
        assert min(ys) <= y + 1 and max(ys) >= y + depth - 1
        low, high = FP_FIXTURE_HEIGHTS[kind]
        assert low - 2 <= min(heights) + 0.01 and high <= max(heights) + 0.01 <= high + over + 0.02


def test_everything_is_inside_the_room_and_out_of_the_doorways(classroom) -> None:
    x, y, width, depth = ROOM
    doors = [f.rect for f in PLAN.map.scenery if f.kind == "door_header" and classroom_of(PLAN, f.rect) == NUMBER]
    assert len(doors) == 2
    for mesh in (classroom.solid, classroom.overhead, classroom.glow, classroom.glass):
        for px, py, height in _on_map(mesh):
            assert x - 0.01 <= px <= x + width + 0.01
            # (the windows are in the walls, the doors' frames stand out 1 px)
            assert y - WALL <= py <= y + depth + WALL + 1
            assert -0.01 <= height <= CEILING + 0.01
            for left, top, wide, _ in doors:
                # (the frame, and the hinges' end of a door)
                assert not (left + 3 < px < left + wide - 3 and py > top and height < 118), (px, py, height)


def test_every_face_is_seen_from_its_lit_side(classroom) -> None:
    turned = Classroom(PLAN, NUMBER)
    turned._door(DoorLeaf((ROOM[0] + 25, ROOM[1] + ROOM[3]), 1, 116))
    for mesh in (classroom.solid, classroom.overhead, classroom.glow, turned.solid):
        for corners in mesh.triangles[::3]:
            (a, normal, _), (b, _, _), (c, _, _) = (mesh.rows[i] for i in corners)
            u, v = [q - p for p, q in zip(a, b)], [q - p for p, q in zip(a, c)]
            face = (u[1] * v[2] - u[2] * v[1], u[2] * v[0] - u[0] * v[2], u[0] * v[1] - u[1] * v[0])
            # Square to the face, not only on its side.
            assert sum(f * n for f, n in zip(face, normal)) == pytest.approx(math.hypot(*face), rel=0.01)


def test_a_desks_top_faces_up(classroom) -> None:
    tops = [row[1] for p, row in zip(_on_map(classroom.solid), classroom.solid.rows)
            if row[2] == classroom3d.WOOD and abs(p[2] - FP_FIXTURE_HEIGHTS["desk"][1]) < 0.01]
    assert sum(normal == pytest.approx((0, 0, 1)) for normal in tops) == 4 * len(_mine("desk"))


def test_the_big_notice_board_is_over_the_lockers(classroom) -> None:
    # The user: at the back, over the lockers.
    (locker,) = _mine("cabinet")
    low, high = classroom3d.NOTICE_HEIGHTS
    assert low > FP_FIXTURE_HEIGHTS["cabinet"][1] and high - low >= 60
    felt = [p for p, row in zip(_on_map(classroom.solid), classroom.solid.rows) if row[2] == classroom3d.FELT]
    assert max(p[0] for p in felt) < ROOM[0] + 2  # on the back wall
    ys = [p[1] for p in felt]
    assert max(ys) - min(ys) == pytest.approx(300) and locker[1] < min(ys) and max(ys) < locker[1] + locker[3]


def test_the_writing_is_what_it_should_be(monkeypatch) -> None:
    written = []
    monkeypatch.setattr(Classroom, "_write", lambda self, text, *rest, east: written.append((text, east)))
    Classroom(PLAN, NUMBER)
    assert ("二年四班　學習園地", False) in written  # read looking back, at the left wall
    assert [t for t, east in written if east] == list("月日值日生")  # on the blackboard
    written.clear()
    for number in range(1, 7):  # M1c-3: class 1 in the room at the right end
        room = Classroom(PLAN, number)
        assert room.room[0] == max(r[0] for r in PLAN.classrooms) - 514 * (number - 1)
    assert [t[:4] for t, _ in written if "學習園地" in t] == [f"二年{n}班" for n in "一二三四五六"]


def _colored(mesh, *colors) -> list:
    return [p for p, row in zip(_on_map(mesh), mesh.rows) if row[2] in colors]


def test_every_window_has_curtains_and_panes(classroom) -> None:
    curtain = _colored(classroom.solid, classroom3d.CURTAIN)
    sills = _mine("window_sill")
    assert len(sills) == 5  # three outer ones, two by the hallway
    for outside in (True, False):
        wall = ROOM[1] if outside else ROOM[1] + ROOM[3]
        edges = [edge for x, y, width, _ in sills if (y < wall) == outside for edge in (x, x + width)]
        here = [p for p in curtain if abs(p[1] - wall) < 10]
        assert len(edges) == (6 if outside else 4)
        assert all(0 <= (p[1] - wall if outside else wall - p[1]) < 7 for p in here)  # in the room
        assert all(min(abs(p[0] - edge) for edge in edges) < 16 for p in here)
        for edge in edges:
            assert any(abs(p[0] - edge) < 16 for p in here)
    assert all(min(abs(p[1] - ROOM[1]), abs(p[1] - ROOM[1] - ROOM[3])) < 10 for p in curtain)
    for x, y, width, depth in sills:
        mine = [p for p in _on_map(classroom.glass) if y < p[1] < y + depth and x < p[0] < x + width]
        assert min(p[2] for p in mine) < 60 and max(p[2] for p in mine) > 135  # the panes and the vent


def test_the_lockers_are_clear_of_the_curtains(classroom) -> None:
    # The user: the two ran into each other in the corner.
    (_, top, width, depth), = _mine("cabinet")
    beside = [p for p in _colored(classroom.solid, classroom3d.CURTAIN, classroom3d.CURTAIN_FOLD)
              if p[0] < ROOM[0] + width + 5]
    assert beside
    assert max(p[1] for p in beside if p[1] < ROOM[1] + 50) < top
    assert all(p[1] < top or p[1] > top + depth for p in beside)


def test_each_locker_has_its_own_numbered_door(monkeypatch) -> None:
    written = []
    monkeypatch.setattr(Classroom, "_write", lambda self, text, *rest, east: written.append((text, rest)))
    room = Classroom(PLAN, NUMBER)
    numbers = {int(text): rest for text, rest in written if text.isdigit()}
    assert sorted(numbers) == list(range(1, 37))  # one for each desk
    # From the top left for whoever faces them: the map's larger y.
    assert numbers[1][1] > numbers[2][1] and numbers[1][2] > numbers[13][2]
    (x, _, width, _), = _mine("cabinet")
    doors = _colored(room.solid, classroom3d.LOCKER_DOOR)
    assert len(doors) == 36 * 24 and max(p[0] for p in doors) > x + width - 1


@pytest.mark.parametrize("opened", [False, True])
def test_a_vent_is_two_panes_in_two_tracks(classroom, opened) -> None:
    # The user: two panes, so it slides open; frames like the big windows'.
    frames = []
    room = Classroom(PLAN, NUMBER)
    original = room._sash
    room._sash = lambda x, track, width, low, high: (frames.append((x, track, width)), original(x, track, width, low, high))
    room.glass.rows.clear()
    room._vent(0, 0, 100, 125, 143, opened)
    panes = room.glass.rows
    (left, behind, wide), (right, before, also) = frames
    assert behind != before and wide == also and panes
    gap = 100 - (right + also)
    assert (gap > 15) if opened else gap == pytest.approx(0)
    assert right < left + wide  # they meet


def test_the_vents_over_the_doorways_have_panes_too(classroom) -> None:
    for x, y, width, depth in (f.rect for f in PLAN.map.scenery
                               if f.kind == "door_header" and classroom_of(PLAN, f.rect) == NUMBER):
        mine = [p for p in _on_map(classroom.glass) if y - 1 < p[1] < y + depth + 1 and x < p[0] < x + width]
        assert mine and min(p[2] for p in mine) > 119


def test_the_blackboards_lamps_run_across_before_the_first_row(classroom) -> None:
    # The user: between the teacher's desk and the first desks, across.
    tubes = _on_map(classroom.glow)
    desk_x = _mine("teacher_desk")[0][0]
    first_row = max(x + width for x, _, width, _ in _mine("desk"))
    across = [p for p in tubes if first_row < p[0] < desk_x]
    assert len(across) == 2 * 2 * 24  # two lamps of two tubes
    assert max(p[0] for p in across) - min(p[0] for p in across) < 10
    assert len({round(p[1]) for p in across}) == 4
    others = [p for p in tubes if p not in across]
    assert len(others) == 9 * 2 * 24 and max(p[0] for p in others) <= first_row
    # Over whoever stands, and under the ceiling on rods.
    assert min(p[2] for p in _on_map(classroom.overhead)) > 2.6 * 50
    assert max(p[2] for p in _on_map(classroom.overhead)) > CEILING - 0.1


def test_no_green_books_and_some_are_open(monkeypatch) -> None:
    for red, green, blue in classroom3d.BOOKS:
        assert min(red, green, blue) > 160 and not (green > red + 8 and green > blue + 8)
    opened = []
    original = Classroom._open_book
    monkeypatch.setattr(
        Classroom, "_open_book",
        lambda self, x, y, top, ruled: (opened.append((x, y, ruled)), original(self, x, y, top, ruled)),
    )
    room = Classroom(PLAN, NUMBER)
    assert sum(r for *_, r in opened) >= 3 and sum(not r for *_, r in opened) >= 3
    lines = [row[1] for row in room.solid.rows if row[2] == classroom3d.RULED]
    assert lines and all(normal == pytest.approx((0, 0, 1)) for normal in lines)  # seen from above
    desks = _mine("desk")
    for x, y, _ in opened:  # the whole of it on a desk
        assert any(a <= x and x + 12.5 <= a + w and b <= y and y + 18.4 <= b + d for a, b, w, d in desks)


def test_the_lamps_shine_and_cast_no_shadow(classroom) -> None:
    lamps = classroom.node.find("overhead")
    assert lamps.isHidden(NO_SHADOW) and not classroom.node.find("furniture").isHidden(NO_SHADOW)
    from panda3d.core import LightAttrib

    tubes = lamps.find("tubes")
    assert tubes.getAttrib(LightAttrib).hasAllOff()


def test_the_building_has_every_classroom_in_place_of_its_boxes() -> None:
    scene = build_building()
    assert scene.root.findAllMatches("**/classroom *-*").getNumPaths() == 18
    plans = {floor: floor_plan(floor) for floor in MAP_FLOORS}
    for box in scene.boxes:
        assert box.kind not in REPLACED or classroom_of(plans[box.floor], box.rect) is None, box
    sills = [b for b in scene.boxes if b.kind == "window_sill" and drawn_here(PLAN, "desk", b.rect)]
    assert sills  # the wall round the windows stays


def _desks_of(number: int, floor: int = HOME_FLOOR) -> list:
    """What stands on and in the desks, from the room's corner."""
    plan = floor_plan(floor)
    room = Classroom(plan, number)
    x = plan.classrooms[number - 1][0]
    base = floor_height(floor)
    return [(round(p[0] * 50 - x, 3), round(p[1], 3), round(p[2] * 50 - base, 3), row[2])
            for row in room.solid.rows for p in [row[0]] if row[2] in classroom3d.BOOKS]


def test_every_class_has_its_own_books() -> None:
    # The user: at random, no two classes the same.
    classes = [_desks_of(number, floor) for floor in (1, 2) for number in (1, 2, 3)]
    for index, one in enumerate(classes):
        assert one not in classes[:index]


def test_some_desks_are_piled_with_books_and_some_trays_are_empty() -> None:
    low, high = FP_FIXTURE_HEIGHTS["desk"]
    piled, full, empty, desks = 0, 0, 0, 0
    for number in range(1, 7):
        room = Classroom(PLAN, number)
        books = [p for p, row in zip(_on_map(room.solid), room.solid.rows) if row[2] in classroom3d.BOOKS]
        for x, y, width, depth in (f.rect for f in PLAN.map.fixtures
                                   if f.kind == "desk" and classroom_of(PLAN, f.rect) == number):
            here = [p[2] for p in books if x <= p[0] <= x + width and y <= p[1] <= y + depth]
            tray = [h for h in here if h < high - 1.6]
            assert all(h > high - 8 for h in tray)  # in the tray, not under it
            assert not [h for h in here if high - 1.6 < h < high - 0.01]  # nor through the top
            desks += 1
            piled += any(h > high + 3 for h in here)
            full += bool(tray)
            empty += not tray
    assert desks == 216
    assert 0.05 < piled / desks < 0.3 and full / desks > 0.4 and empty / desks > 0.2


def _door_of(leaf) -> tuple[list, list]:
    room = Classroom(PLAN, NUMBER)
    for mesh in (room.solid, room.glass):
        mesh.rows.clear()
        mesh.triangles.clear()
    room._door(leaf)
    return _on_map(room.solid), _on_map(room.glass)


def test_a_door_is_drawn_where_it_is_in_the_way(classroom) -> None:
    steel = _colored(classroom.solid, classroom3d.DOOR)
    for leaf in PLAN.door_leaves[2 * NUMBER - 2 : 2 * NUMBER]:
        assert any(math.dist(p[:2], leaf.at(47)) < 4 for p in steel)  # both of the room's
    for angle in (75, 90, 104, 116):
        for swing in (1, -1):
            # Both hinges 0.5 m from the room's corner.
            corner = ROOM[0] if swing > 0 else ROOM[0] + ROOM[2]
            leaf = DoorLeaf((corner + 25 * swing, ROOM[1] + ROOM[3]), swing, angle)
            points, _ = _door_of(leaf)
            blocks = leaf.blocks()
            for x, y, _ in points:
                assert ROOM[0] <= x <= ROOM[0] + ROOM[2], (angle, x)  # not through the side wall
                assert any(a - 2.5 <= x <= a + w + 2.5 and b - 2.5 <= y <= b + d + 2.5 for a, b, w, d in blocks)
            tip = min(y for _, y, _ in points)
            assert tip == pytest.approx(min(b for _, b, _, _ in blocks), abs=3)
            if angle == 116:  # (the handle) against the wall
                assert min(abs(x - corner) for x, _, _ in points) < 1.5


def test_a_doors_glass_is_most_of_its_upper_half() -> None:
    # The user: a small pane looks like a prison's.
    _, glass = _door_of(PLAN.door_leaves[2 * NUMBER - 1])
    heights = [p[2] for p in glass]
    assert min(heights) == pytest.approx(50) and max(heights) > 110
    ends = [(p[0], p[1]) for p in glass]
    assert max(math.dist(a, b) for a in ends for b in ends) > 36  # of a 50 px door


def test_a_doorway_has_a_frame_on_both_faces_of_the_wall(classroom) -> None:
    frame = _colored(classroom.solid, classroom3d.DOOR_FRAME)
    for x, y, width, depth in (f.rect for f in PLAN.map.scenery
                               if f.kind == "door_header" and classroom_of(PLAN, f.rect) == NUMBER):
        mine = [p for p in frame if x - 5 < p[0] < x + width + 5]
        assert min(p[0] for p in mine) < x and max(p[0] for p in mine) > x + width
        assert min(p[1] for p in mine) < y and max(p[1] for p in mine) > y + depth
        assert min(p[2] for p in mine) == pytest.approx(0) and max(p[2] for p in mine) > 145


def test_the_same_each_time_and_none_of_the_games_random_numbers() -> None:
    before = random.getstate()
    first, second = Classroom(PLAN, NUMBER), Classroom(PLAN, NUMBER)
    assert first.solid.rows == second.solid.rows
    assert random.getstate() == before
    assert len(first.solid.triangles) < 45_000


def test_all_of_the_building_is_drawn_at_first_then_what_is_in_view() -> None:
    # So nothing is seen for the first time (slowly) at a turn of the head.
    from panda3d.core import NodePath

    from frontend3d.game3d import new_game
    from frontend3d.view3d import SHOW_ALL_FRAMES, View3D

    view = View3D(NodePath("render"), NodePath("camera"), new_game(None, 7, "male"))
    view.sync()
    root = view.scene.root.node()
    assert root.isFinal() and root.getBounds().isInfinite()
    for _ in range(SHOW_ALL_FRAMES):
        view.sync()
    assert not root.isFinal() and not root.getBounds().isInfinite()
