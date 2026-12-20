"""M1b: one floor of the big map (floor_plan) and playing on it (FloorScene):
the sizes the user gave, the order of the rooms, the women's restroom, the
classrooms and stairs, every stall reachable from the desk, starting at the
desk, walking from it into a stall and winning, and ``main.py --map``."""

import math

import pygame
import pytest

import walk_grid
from floor_plan import (
    CEILING,
    CLASSROOM_DOOR,
    CLASSROOM_DOOR_INSET,
    COLUMNS,
    FLIGHT,
    HALLWAY_WIDTH,
    LANDING,
    MAP_FLOORS,
    PARAPET,
    PLAYER_SEAT,
    ROOF,
    ROWS,
    SKY_GAP,
    STAIR_WIDTH,
    TREADS,
    WELL,
    WELL_WALL,
    FloorPlan,
    floor_location,
    floor_plan,
)
from frontend3d.colors3d import FIXTURE_COLORS
from game_map import GameMap
from layout_prototypes import BODIES, LAYOUTS_BY_NAME
from main import parse_args
from map_data import FLOORS, FP_FIXTURE_HEIGHTS, FP_FIXTURE_RISES, FP_STORE, LEFT_RESTROOM, RectData
from floor_scene import FloorScene
from scenes import FLOOR_START_YAW_DEG, GameState, SceneManager
from stall_manager import StallManager
from walk_grid import Obstacles, WalkGrid, find_path, smooth

PX_PER_M = 50
FRAME_S = 1 / 60


@pytest.fixture(autouse=True)
def initialize_pygame_font() -> None:
    pygame.font.init()


@pytest.fixture(scope="module")
def plan() -> FloorPlan:
    return floor_plan(2)


def _inside(rect: RectData, inner: RectData) -> bool:
    return pygame.Rect(rect).contains(pygame.Rect(inner))


def _fixtures(plan: FloorPlan, kind: str, room: RectData | None = None):
    return [
        fixture for fixture in plan.map.fixtures
        if fixture.kind == kind and (room is None or _inside(room, fixture.rect))
    ]


def _wall_gaps(plan: FloorPlan, top: int) -> list[tuple[int, int]]:
    """(x, width) of each gap in the wall whose top is at ``top``, left to
    right."""
    pieces = sorted((x, x + w) for x, y, w, h in plan.map.walls if y == top and h == 14)
    return [(end, start - end) for (_, end), (start, _) in zip(pieces, pieces[1:])]


def _window_gaps(plan: FloorPlan, top: int) -> list[tuple[int, int]]:
    """M1b.1: the gaps a window fills."""
    sills = {(f.rect[0], f.rect[2]) for f in plan.map.fixtures if f.kind == "window_sill" and f.rect[1] == top}
    return [gap for gap in _wall_gaps(plan, top) if gap in sills]


def _hallway_wall_gaps(plan: FloorPlan) -> list[tuple[int, int]]:
    """(x, width) of each doorway in the hallway wall, left to right
    (M1b.1: not the windows)."""
    top = plan.classrooms[0][1] + plan.classrooms[0][3]
    windows = set(_window_gaps(plan, top))
    return [gap for gap in _wall_gaps(plan, top) if gap not in windows]


# --- The floor ----------------------------------------------------------------------


def test_a_floor_is_stairs_restroom_six_classrooms_restroom_stairs(plan) -> None:
    rooms = sorted(
        [("stairs", r) for r in plan.stairwells]
        + [("restroom", r) for r in plan.restrooms]
        + [("classroom", r) for r in plan.classrooms],
        key=lambda item: item[1][0],
    )
    assert [kind for kind, _ in rooms] == (
        ["stairs", "restroom"] + ["classroom"] * 6 + ["restroom", "stairs"]
    )
    for stairs in plan.stairwells:
        assert stairs[2:] == (3.6 * PX_PER_M, 6 * PX_PER_M)  # M2b: with a well
    for classroom in plan.classrooms:
        assert classroom[2:] == (10 * PX_PER_M, 9 * PX_PER_M)  # 90 m²
    for restroom in plan.restrooms:
        assert restroom[2:] == LAYOUTS_BY_NAME["V5"].room[2:]
    # Every room stands on the hallway wall; the length follows from them.
    hallway_wall = plan.classrooms[0][1] + plan.classrooms[0][3]
    assert {room[1] + room[3] for _, room in rooms} == {hallway_wall}
    width = plan.map.walkable_bounds[2]
    assert width == sum(room[2] for _, room in rooms) + 11 * 14
    assert 84 <= width / PX_PER_M <= 85


def test_the_hallway_is_3_m_wide_with_a_parapet_and_sky_beyond(plan) -> None:
    # M2b-2: and one at either end (below).
    (parapet, *ends) = _fixtures(plan, "parapet")
    assert len(ends) == 2
    hallway_top = plan.classrooms[0][1] + plan.classrooms[0][3] + 14
    assert parapet.rect[1] - hallway_top == HALLWAY_WIDTH == 3 * PX_PER_M
    assert parapet.rect[3] == PARAPET[0]
    assert FP_FIXTURE_HEIGHTS["parapet"] == (0, 1.3 * PX_PER_M)
    bounds = pygame.Rect(plan.map.walkable_bounds)
    assert bounds.bottom == parapet.rect[1] + parapet.rect[3]
    sky = plan.map.sky[0]
    assert sky[1] == bounds.bottom + SKY_GAP and sky[2] == bounds.width
    assert plan.map.ceiling_height == CEILING == 3.2 * PX_PER_M


@pytest.mark.parametrize("floor", FLOORS)
def test_the_restrooms_alternate_ends_from_floor_to_floor(floor) -> None:
    plan = floor_plan(floor)
    left, right = plan.restrooms
    kinds = {}
    for stall in plan.map.stalls:
        side = "left" if _inside(left, stall.door_rect) else "right"
        kinds.setdefault(side, set()).add(stall.restroom_id.split("-")[0])
    assert kinds["left"] == {LEFT_RESTROOM[floor]}
    assert kinds["right"] == {"womens" if LEFT_RESTROOM[floor] == "mens" else "mens"}
    assert plan.location_id == floor_location(floor)


def test_the_womens_restroom_is_v5_left_for_right_with_stalls_for_urinals(plan) -> None:
    mens, womens = plan.restrooms  # 2F: the men's on the left
    assert _fixtures(plan, "urinal", womens) == []
    assert _fixtures(plan, "urinal_accessible", womens) == []
    assert _fixtures(plan, "urinal", mens) != []
    women_stalls = [s for s in plan.map.stalls if s.restroom_id == "womens"]
    men_stalls = [s for s in plan.map.stalls if s.restroom_id == "mens"]
    assert (len(men_stalls), len(women_stalls)) == (3, 5)
    # Left for right: the entrance stands as far from the right wall as the
    # men's does from the left, the screen wall begins at it. (M1b.1: the
    # women's screen wall is longer, their sink behind it, the closet over
    # it: test_the_womens_sink_is_behind_the_screen_wall.)
    for kind in ("screen_wall",):
        (man,) = _fixtures(plan, kind, mens)
        (woman,) = _fixtures(plan, kind, womens)
        from_left = man.rect[0] - mens[0]
        from_right = womens[0] + womens[2] - (woman.rect[0] + woman.rect[2])
        assert (from_left, man.rect[1], man.rect[3]) == (from_right, woman.rect[1], woman.rect[3])
    gaps = _hallway_wall_gaps(plan)
    men_door = next(g for g in gaps if mens[0] < g[0] < mens[0] + mens[2])
    women_door = next(g for g in gaps if womens[0] < g[0] < womens[0] + womens[2])
    assert men_door[0] - mens[0] == womens[0] + womens[2] - (women_door[0] + women_door[1])
    assert {s.hinge_side for s in men_stalls} == {"start"}
    assert {s.hinge_side for s in women_stalls} == {"end"}


def test_a_restroom_is_as_deep_as_a_classroom_and_six_stalls_wide(plan) -> None:
    # M1b.1: the user's sizes. The women's: five stalls and the closet.
    from layout_prototypes import STALL_PITCH

    for room in plan.restrooms:
        assert room[3] == plan.classrooms[0][3] == 9 * PX_PER_M
        assert room[1] == plan.classrooms[0][1]
        assert room[2] == 6 * STALL_PITCH
    mens, womens = plan.restrooms
    assert len(_fixtures(plan, "closet_door", womens)) == 1
    # Nothing solid is left above them.
    assert not any(
        pygame.Rect(wall).colliderect(pygame.Rect(room).move(0, -14))
        and wall[1] + wall[3] > room[1] - 14
        and wall[3] > 14
        and wall[2] == room[2]
        for wall in plan.map.walls
        for room in plan.restrooms
    )


def test_the_womens_sink_is_behind_the_screen_wall(plan) -> None:
    # M1b.1: against the back of the 2.4 m screen wall (3.2 m long, the
    # men's is 2.8 m), facing the stalls, with a mirror and four faucets;
    # the tool closet in the corner over it (the far right of the floor),
    # so no line stands over most of it; the lines that still do stand
    # closer, so a full one is well clear of anyone washing.
    from layout_prototypes import SINK_USE_DEPTH

    mens, womens = plan.restrooms
    (screen,) = _fixtures(plan, "screen_wall", womens)
    (sink,) = _fixtures(plan, "sink", womens)
    (mirror,) = _fixtures(plan, "mirror", womens)
    sink, screen, mirror = pygame.Rect(sink.rect), pygame.Rect(screen.rect), pygame.Rect(mirror.rect)
    assert sink.bottom == screen.top
    assert screen.left <= sink.left and sink.right <= screen.right
    assert screen.right == womens[0] + womens[2]  # from the right wall
    assert (screen.width, sink.width) == (3.2 * PX_PER_M, 152)
    (men_screen,) = _fixtures(plan, "screen_wall", mens)
    assert men_screen.rect[2] == 2.8 * PX_PER_M
    (closet,) = _fixtures(plan, "closet_door", womens)
    closet = pygame.Rect(closet.rect)
    assert sink.left < closet.centerx < sink.right
    assert womens[0] + womens[2] - closet.right < 61 // 2  # in the corner
    assert mirror.bottom == screen.top and sink.contains(mirror)
    faucets = _fixtures(plan, "faucet", womens)
    assert len(faucets) == 4
    assert all(sink.contains(pygame.Rect(f.rect)) for f in faucets)
    (men_sink,) = _fixtures(plan, "sink", mens)
    assert len(_fixtures(plan, "faucet", mens)) == 2
    assert pygame.Rect(men_sink.rect).top >= screen.bottom  # the men's is in the entry
    washing = sink.top - SINK_USE_DEPTH
    for stall in plan.map.stalls:
        line = stall.queue
        last = line.place(line.capacity - 1)
        body = pygame.Rect(0, 0, 24, 24)
        body.center = last
        if stall.restroom_id == "womens" and body.left < sink.right and sink.left < body.right:
            assert washing - body.bottom >= 0.7 * PX_PER_M, stall.stall_id
    women = [s.queue for s in plan.map.stalls if s.restroom_id == "womens"]
    men = [s.queue for s in plan.map.stalls if s.restroom_id == "mens"]
    assert {q.spacing for q in women} == {32} and {q.spacing for q in men} == {40}


def test_a_classroom_has_windows_cut_through_both_long_walls(plan) -> None:
    # M1b.1: holes in the wall, the same both sides (the user's spec): a
    # 1.0 m sill, a 1.4 m window and a 0.5 m vent, wall from 2.9 m to the
    # ceiling, 2.7 m wide; three in the outer wall, two in the hallway one
    # between the doors; the sky outside the outer wall.
    from floor_plan import WINDOW_WIDTH

    hallway_wall = plan.classrooms[0][1] + plan.classrooms[0][3]
    outer = _window_gaps(plan, 0)
    inner = _window_gaps(plan, hallway_wall)
    assert WINDOW_WIDTH == 2.7 * PX_PER_M
    doors = _hallway_wall_gaps(plan)
    for room in plan.classrooms:
        x, _, width, _ = room
        mine = [g for g in outer if x <= g[0] < x + width]
        assert len(mine) == 3 and all(g[1] == WINDOW_WIDTH and g[0] + g[1] <= x + width for g in mine)
        front, back = sorted(g for g in doors if x <= g[0] < x + width)
        mine = [g for g in inner if x <= g[0] < x + width]
        assert len(mine) == 2
        assert all(front[0] + front[1] < g[0] and g[0] + g[1] < back[0] for g in mine)
    # The only gaps there but the restrooms' windows (M1c-4).
    others = [g for g in _wall_gaps(plan, 0) if g not in outer]
    assert len(outer) == 18 and len(others) == 11
    assert all(any(r[0] <= g[0] and g[0] + g[1] <= r[0] + r[2] for r in plan.restrooms) for g in others)


@pytest.mark.parametrize("floor", FLOORS)
def test_a_restroom_has_a_window_up_high_over_each_stall(floor) -> None:
    # M1c-4: real openings in the outer wall, over the stalls' boards.
    plan = floor_plan(floor)
    assert not _fixtures(plan, "window")
    gaps = _wall_gaps(plan, 0)
    for room in plan.restrooms:
        sills = [f.rect for f in _fixtures(plan, "vent_sill") if room[0] <= f.rect[0] < room[0] + room[2]]
        assert all((x, width) in gaps and (y, depth) == (0, 14) for x, y, width, depth in sills)
        stalls = [s for s in plan.map.stalls if _inside(room, s.door_rect)]
        assert len(sills) >= len(stalls) >= 3
        for stall in stalls:
            x, _, width, _ = stall.door_rect
            assert any(abs(sill[0] + sill[2] / 2 - x - width / 2) < 3 for sill in sills)
    low, high = FP_FIXTURE_HEIGHTS["vent_sill"][1], FP_FIXTURE_HEIGHTS["vent_lintel"][0]
    assert 110 < low and high - low >= 20
    assert FP_FIXTURE_HEIGHTS["window_sill"] == (0, 1.0 * PX_PER_M)
    assert FP_FIXTURE_HEIGHTS["window_lintel"] == (2.9 * PX_PER_M, CEILING)
    top, bottom = FP_FIXTURE_HEIGHTS["window_transom"]
    assert top <= 2.4 * PX_PER_M <= bottom
    assert any(sky[1] + sky[3] <= 0 and sky[2] >= plan.map.walkable_bounds[2] for sky in plan.map.sky)


def test_a_window_is_not_walked_through(plan) -> None:
    # (Seen through: frontend3d/tests/test_building3d.py.)
    game_map = GameMap(plan.map, StallManager(plan.location_id, plan.map.stalls, any_restroom=True))
    hallway_wall = plan.classrooms[0][1] + plan.classrooms[0][3]
    gap_x, gap_width = _window_gaps(plan, hallway_wall)[2]
    middle = gap_x + gap_width // 2
    body = pygame.Rect(0, 0, 24, 24)
    body.midtop = (middle, hallway_wall)
    assert game_map.blocks(body)


def test_a_classroom_door_is_as_high_as_the_windows_with_a_vent_over_it(plan) -> None:
    # M1b.1 (the user): 2.4 m, as the windows' top; a thicker frame over it
    # and a vent as the windows', all over the way through.
    hallway_wall = plan.classrooms[0][1] + plan.classrooms[0][3]
    game_map = GameMap(plan.map, StallManager(plan.location_id, plan.map.stalls, any_restroom=True))
    doors = [g for g in _hallway_wall_gaps(plan) if any(r[0] <= g[0] < r[0] + r[2] for r in plan.classrooms)]
    assert len(doors) == 12
    header_top, _ = FP_FIXTURE_HEIGHTS["door_header"]
    assert header_top == 2.4 * PX_PER_M == FP_FIXTURE_HEIGHTS["window_transom"][0] + 1
    assert header_top - FP_FIXTURE_HEIGHTS["door_header"][1] < (
        FP_FIXTURE_HEIGHTS["window_transom"][0] - FP_FIXTURE_HEIGHTS["window_transom"][1]
    )  # thicker
    assert FP_FIXTURE_HEIGHTS["door_mullion"] == (FP_FIXTURE_HEIGHTS["door_header"][1], 2.9 * PX_PER_M)
    for gap_x, gap_width in doors:
        kinds = sorted(f.kind for f in plan.map.scenery if gap_x <= f.rect[0] < gap_x + gap_width)
        assert kinds == ["door_header", "door_mullion", "window_lintel"]
        body = pygame.Rect(0, 0, 24, 24)
        body.center = (gap_x + gap_width // 2, hallway_wall + 7)
        assert not game_map.blocks(body)  # walked through


def test_a_classroom_has_its_blackboard_desks_and_two_doors(plan) -> None:
    gaps = _hallway_wall_gaps(plan)
    for room in plan.classrooms:
        x, y, width, depth = room
        (board,) = _fixtures(plan, "blackboard", room)
        # M1b.1: on the right wall (windows on the left, doors on the right
        # of whoever faces it), the cabinets at the back (left).
        assert board.rect[0] + board.rect[2] == x + width
        (cabinet,) = _fixtures(plan, "cabinet", room)
        assert cabinet.rect[0] == x
        assert len(_fixtures(plan, "desk", room)) == ROWS * COLUMNS
        assert len(_fixtures(plan, "chair", room)) == ROWS * COLUMNS - 1  # the player's
        doors = [gap for gap in gaps if x <= gap[0] < x + width]
        assert doors == [
            (x + CLASSROOM_DOOR_INSET, CLASSROOM_DOOR),
            (x + width - CLASSROOM_DOOR_INSET - CLASSROOM_DOOR, CLASSROOM_DOOR),
        ]
        assert CLASSROOM_DOOR == 1.0 * PX_PER_M
    # Desks face the blackboard: each seat is behind (M1b.1: left of) its
    # desk; rows counted from the front (the right).
    seat = plan.player_seat(4)
    room = plan.classrooms[3]
    assert pygame.Rect(room).collidepoint(seat)
    row, column = PLAYER_SEAT
    desks = sorted(_fixtures(plan, "desk", room), key=lambda f: (-f.rect[0], f.rect[1]))
    desk = pygame.Rect(desks[row * COLUMNS + column].rect)
    assert seat[0] < desk.left and desk.top < seat[1] < desk.bottom


@pytest.mark.parametrize("floor", FLOORS)
def test_a_classrooms_doors_stand_open_beside_their_doorways(floor) -> None:
    # M1c-2 (the user): open, some as far as the side wall, some less, 75
    # degrees at least; the way through them straight, the cabinets clear.
    plan = floor_plan(floor)
    doorways = sorted(f.rect for f in plan.map.scenery if f.kind == "door_header")
    assert len(plan.door_leaves) == len(doorways) == 12
    blocks = [f.rect for f in _fixtures(plan, "classroom_door")]
    game_map = GameMap(plan.map)
    for index, leaf in enumerate(plan.door_leaves):
        room = plan.classrooms[index // 2]
        way = [w for w in doorways if room[0] <= w[0] < room[0] + room[2]][index % 2]
        assert 75 <= leaf.angle <= 116
        assert leaf.hinge == (way[0] if leaf.swing > 0 else way[0] + way[2], way[1])
        assert (leaf.swing > 0) == (index % 2 == 0)  # by the corner
        for block in leaf.blocks():
            assert block in blocks and _inside(room, block)
        (cabinet,) = _fixtures(plan, "cabinet", room)
        assert cabinet.rect[1] + cabinet.rect[3] < min(b[1] for b in leaf.blocks())
        # Straight through, a little to the latch's side.
        player = pygame.Rect(0, 0, 24, 24)
        player.midbottom = (way[0] + way[2] // 2 + 6 * leaf.swing, way[1] - 60)
        for _ in range(60):
            player.y += 2
            assert not any(player.colliderect(wall) for wall in game_map.walls)
            assert not any(player.colliderect(f.rect) for f in plan.map.fixtures), (leaf, player)


def test_class_1_is_at_the_east_end_and_class_6_at_the_west(plan) -> None:
    # M1c-3 (the user). The map's right is the east.
    lefts = [room[0] for room in plan.classrooms]
    assert lefts == sorted(lefts, reverse=True) and len(lefts) == 6
    for number, room in enumerate(plan.classrooms, 1):
        assert all(_inside(room, (round(x), round(y), 0, 0)) for x, y in plan.seats[number - 1])
        assert _inside(room, (*map(round, plan.player_seat(number)), 0, 0))


@pytest.mark.parametrize("floor", FLOORS)
def test_a_classs_sign_is_by_its_front_door(floor) -> None:
    # The user: on the wall between the front door and the window.
    plan = floor_plan(floor)
    signs = [thing for thing in plan.hallway if thing.kind == "class_sign"]
    assert [sign.label for sign in signs] == [f"{floor}-{number}" for number in range(1, 7)]
    wall_y = plan.classrooms[0][1] + plan.classrooms[0][3]
    windows = [f.rect for f in _fixtures(plan, "window_sill") if f.rect[1] == wall_y]
    for sign, room in zip(signs, plan.classrooms):
        x, y, width, reach = sign.rect
        door = room[0] + room[2] - 75
        window = max(x + width for x, _, width, _ in windows if x < door)
        assert window + 3 < x and x + width < door - 3  # clear of the door's frame
        assert y == room[1] + room[3] + 14 and 20 < reach < 40  # out from the hallway's wall


@pytest.mark.parametrize("floor", FLOORS)
def test_what_hangs_in_the_hallway_is_beside_the_openings_and_not_in_the_way(floor) -> None:
    plan = floor_plan(floor)
    hanging = [thing for thing in plan.hallway if thing.kind != "hallway_lamp"]
    assert sorted(thing.kind for thing in hanging) == sorted(
        ["class_sign"] * 6 + ["mens_sign", "womens_sign"] + ["hose_box", "hallway_notices"] * 2
    )
    wall_y = plan.classrooms[0][1] + plan.classrooms[0][3]
    walls = [w for w in plan.map.walls if w[1] == wall_y and w[3] == 14]
    for thing in hanging:
        x, y, width, depth = thing.rect
        assert y == wall_y + 14
        assert any(w[0] <= x and x + width <= w[0] + w[2] for w in walls), thing  # all of it on the wall
        assert "sign" in thing.kind or depth <= 4  # 8 cm
    # None over another (the doors' frames stand 3 px out from the doorways).
    ends = sorted((thing.rect[0], thing.rect[0] + thing.rect[2]) for thing in hanging)
    assert all(a[1] + 3 <= b[0] for a, b in zip(ends, ends[1:]))
    # Each restroom's sign at its own entrance.
    for kind, room in zip((LEFT_RESTROOM[floor], "womens" if LEFT_RESTROOM[floor] == "mens" else "mens"), plan.restrooms):
        (sign,) = [thing for thing in hanging if thing.kind == f"{kind}_sign"]
        gaps = [g for g in _hallway_wall_gaps(plan) if room[0] <= g[0] < room[0] + room[2]]
        assert min(abs(sign.rect[0] - edge) for x, width in gaps for edge in (x, x + width)) < 14
    lamps = [thing.rect for thing in plan.hallway if thing.kind == "hallway_lamp"]
    assert len(lamps) == 16
    assert all(b[0] - a[0] < 7 * PX_PER_M for a, b in zip(lamps, lamps[1:]))
    assert {y + depth / 2 for _, y, _, depth in lamps} == {wall_y + 14 + 75}  # down the middle


def test_the_doors_are_not_all_open_as_far() -> None:
    angles = [leaf.angle for floor in FLOORS for leaf in floor_plan(floor).door_leaves]
    assert angles == [leaf.angle for floor in FLOORS for leaf in floor_plan(floor).door_leaves]
    assert 20 <= angles.count(116) <= 28 and len(set(angles)) >= 8  # two in three at the wall (the user)


@pytest.mark.parametrize("floor", FLOORS)
def test_the_stairs_go_up_on_the_left_and_down_on_the_right(floor) -> None:
    # M2a: walked steps (map_data.Step), no longer fixtures in the way.
    plan = floor_plan(floor)
    ups = sorted((s for s in plan.map.steps if s.kind.startswith("stair_up")), key=lambda s: (s.rect[0], -s.rect[1]))
    downs = [s for s in plan.map.steps if s.kind.startswith("stair_down")]
    assert not any(f.kind.startswith(("stair_up", "stair_down", "landing")) for f in plan.map.fixtures)
    if True:  # M2b: the top floor's go on up to the roof
        assert len(ups) == 2 * TREADS
        heights = [step.height for step in ups[:TREADS]]
        assert heights == [step * 7.5 for step in range(1, TREADS + 1)]  # 15 cm risers
        for step in ups[:TREADS - 1]:
            assert step.rect[3] in (13, 14)  # 27 cm treads
        assert FP_FIXTURE_HEIGHTS["landing_up"][1] == 1.8 * PX_PER_M
    assert len(downs) == (0 if floor == min(FLOORS) else 2 * TREADS)
    for down in downs:
        stairs = next(r for r in plan.stairwells if _inside(r, down.rect))
        assert down.rect[0] > stairs[0] + stairs[2] // 2


@pytest.mark.parametrize("floor", (*FLOORS, ROOF))
def test_the_low_walls_round_the_well_are_one_line_from_flight_to_flight(floor) -> None:
    # M2b-2 (the user): the walls along the flights run smoothly into the
    # ones across the well's ends, on the floor and on the landings, with no
    # step; they may leave 1.1 m for it (1.0 to 1.15 m over the steps).
    plan = floor_plan(floor)
    for x, top, _, depth in plan.stairwells:
        ends = (top + 75, top + depth - 75)  # the flights' ends: the landing's, the floor's
        ways = [(way, at) for way, at, there in (
            ("up", x + FLIGHT + 4, floor != ROOF), ("down", x + FLIGHT + WELL_WALL + WELL + 4, floor > 1)) if there]
        landing = {"up": 90, "down": -90}
        for way, wall_x in ways:
            wall = next(f for f in plan.map.fixtures if f.kind.startswith(f"well_wall_{way}") or (
                way == "up" and f.kind == "well_wall_ground") if f.rect[0] <= wall_x < f.rect[0] + WELL_WALL)
            bottom_y = wall.rect[1] + wall.rect[3]
            assert (wall.rect[1], bottom_y) == ends
            high = FP_FIXTURE_HEIGHTS[wall.kind][1]
            far = high + FP_FIXTURE_RISES[wall.kind][1]
            across = next(f for f in plan.map.fixtures if f.kind == f"well_wall_landing_{way}" and f.rect[0] == x + FLIGHT)
            assert across.rect == (x + FLIGHT, ends[0] - WELL_WALL, STAIR_WIDTH - 2 * FLIGHT, WELL_WALL)
            assert FP_FIXTURE_HEIGHTS[across.kind] == (landing[way], far)
            if floor != min(FLOORS):  # (on the ground floor the wall just ends)
                kind = "roof_guard" if floor == ROOF else "well_wall_front"
                front = next(
                    f for f in plan.map.fixtures if f.kind == kind and f.rect[0] <= wall_x < f.rect[0] + f.rect[2]
                )
                assert front.rect[1] == ends[1] and FP_FIXTURE_HEIGHTS[kind] == (0, high)
            for step in _steps(plan, f"stair_{way}_", x):
                nosing = step.rect[1] + (step.rect[3] if way == "up" else 0)
                over = high + FP_FIXTURE_RISES[wall.kind][1] * (bottom_y - nosing) / wall.rect[3] - step.height
                assert 1.0 * PX_PER_M - 1 <= over <= 1.15 * PX_PER_M, step


def test_a_staircase_has_two_flights_and_a_well_between_low_walls() -> None:
    # M2b (the user): 1.5 m flights, 0.16 m low walls, a 0.28 m well.
    assert STAIR_WIDTH == 2 * FLIGHT + 2 * WELL_WALL + WELL
    assert (FLIGHT, WELL_WALL, WELL) == (1.5 * PX_PER_M, 8, 14)
    plan = floor_plan(2)
    walls = [f.rect for f in plan.map.fixtures if f.kind == "well_wall_up"]
    assert {rect[0] for rect in walls} == {x + FLIGHT for x, *_ in plan.stairwells}
    assert {rect[2] for rect in walls} == {WELL_WALL}


def _steps(plan: FloorPlan, kind: str, stairs_x: int):
    return [s for s in plan.map.steps if s.kind.startswith(kind) and stairs_x <= s.rect[0] < stairs_x + STAIR_WIDTH]


def _top_at(plan: FloorPlan, x: float, y: float) -> float | None:
    """How high what stands at (x, y) reaches (None: nothing there)."""
    tops = []
    for fixture in plan.map.fixtures:
        left, top, width, length = fixture.rect
        if left <= x < left + width and top <= y <= top + length:
            rise = FP_FIXTURE_RISES.get(fixture.kind, (0, 0))[1]
            tops.append(FP_FIXTURE_HEIGHTS[fixture.kind][1] + rise * (top + length - y) / length)
    return max(tops, default=None)


@pytest.mark.parametrize("floor", FLOORS)
def test_the_buildings_ends_are_open_over_parapets_that_follow_the_stairs(floor) -> None:
    # M2b-2 (the user): no walls at the hallway's ends nor on the stairs'
    # outer sides but parapets, 1.3 m high: level along the hallway and the
    # landings, along the flights a smooth slope, the stairs' own.
    plan = floor_plan(floor)
    (left, top, _, depth), (right, *_) = plan.stairwells
    width, bottom = plan.map.walkable_bounds[2:]
    assert (left, right + STAIR_WIDTH) == (14, width - 14)
    high = 1.3 * PX_PER_M
    for strip_x, stairs_x, way in ((7, left, "up"), (width - 7, right, "down")):
        walls = [w for w in plan.map.walls if w[0] <= strip_x < w[0] + w[2]]
        assert max(w[1] + w[3] for w in walls) == top  # as far as the stairs' back
        # Along the hallway and the landing in front of the stairs (M1c-5:
        # on the ground floor nothing, open to the grounds; M1c-6f: no
        # planter in front of the stairs either).
        level = None if floor == min(FLOORS) else high
        assert _top_at(plan, strip_x, bottom - 1) == level
        for y in (bottom - 80, top + depth, top + depth - 50):
            assert _top_at(plan, strip_x, y) == level
        assert _top_at(plan, strip_x, top + 30) == 90 + high  # the landing at the back
        profile = [_top_at(plan, strip_x, y) for y in range(top, bottom + 1)]
        if floor == min(FLOORS):  # as far as the flight (the store room)
            profile = profile[: profile.index(None)]
            assert len(profile) > LANDING
        assert None not in profile  # no gap
        if way == "down" and floor == min(FLOORS):
            continue  # no flight down (the floor above's parapet is over the store room)
        steps = _steps(plan, f"stair_{way}_", stairs_x)
        assert len(steps) == TREADS
        for step in steps:
            nosing = step.rect[1] + (step.rect[3] if way == "up" else 0)
            slopes = [f for f in plan.map.fixtures if f.kind == f"stair_parapet_{way}"]
            (slope,) = slopes
            x, y0, w, length = slope.rect
            assert x <= strip_x < x + w
            over = (
                FP_FIXTURE_HEIGHTS[slope.kind][1]
                + FP_FIXTURE_RISES[slope.kind][1] * (y0 + length - nosing) / length
                - step.height
            )
            assert over == pytest.approx(high, abs=1), step  # (treads are whole px)
        if way == "up":  # no step anywhere, from the hallway up to the landing
            climbs = [a - b for a, b in zip(profile, profile[1:])]
            assert max(climbs) == pytest.approx(7.5 / 13.5) and min(climbs) >= 0


def test_the_ground_floor_has_a_store_room_with_a_small_blue_door_under_both_stairs() -> None:
    # M2b-2 (the user, docs/art_references/一樓樓梯參考.jpg).
    plan = floor_plan(min(FLOORS))
    bounds = plan.map.walkable_bounds
    doors = [f.rect for f in plan.map.scenery if f.kind == "store_door"]
    stores = _fixtures(plan, "store")
    assert len(doors) == len(stores) == 2
    for (x, top, width, depth), store, door in zip(plan.stairwells, stores, doors):
        # Under the flight down from the floor above, right of the low wall,
        # out to the wall or the building's end.
        left = x + FLIGHT + WELL_WALL
        right = bounds[2] if x > 1000 else x + width
        front = store.rect[1] + store.rect[3]
        assert store.rect == (left, top + 75, right - left, FP_STORE)
        assert door[1] == front and left < door[0] and door[0] + door[2] < x + width
        assert (door[2], FP_FIXTURE_HEIGHTS["store_door"]) == (0.8 * PX_PER_M, (0, 1.8 * PX_PER_M))
        # Open floor in front of it.
        bay = pygame.Rect(left, front, x + width - left, top + depth - front)
        assert not any(bay.colliderect(f.rect) for f in plan.map.fixtures)
    red, green, blue = FIXTURE_COLORS["store_door"]
    assert blue > green > red
    for floor in MAP_FLOORS[1:]:
        assert not any("store" in f.kind for f in (*floor_plan(floor).map.fixtures, *floor_plan(floor).map.scenery))


def test_the_ground_floor_is_open_to_a_walkway_with_planters_along_it() -> None:
    # M1c-1 (the user): no parapet on 1F; 3 m out a brick planter. M1c-5
    # (the user): none across the walkway's and the hallway's ends. M1c-6f
    # (the user): two, along the classrooms: none in front of the stairs
    # and the restrooms, 4 m open between classes 3 and 4.
    plan = floor_plan(min(FLOORS))
    upper = floor_plan(2)
    edge = upper.map.walkable_bounds[3] - PARAPET[0]  # the hallway's
    width, bottom = plan.map.walkable_bounds[2:]
    assert not _fixtures(plan, "parapet") and len(_fixtures(upper, "parapet")) == 3
    (walkway,) = [f.rect for f in plan.map.scenery if f.kind == "walkway"]
    assert walkway == (0, edge, width, 3 * PX_PER_M)
    west, east = sorted((pygame.Rect(f.rect) for f in _fixtures(plan, "planter")), key=lambda r: r.x)
    for bed in (west, east):
        assert bed.top == edge + 3 * PX_PER_M and bed.height == 1.5 * PX_PER_M and bed.bottom == bottom
    rooms = sorted(plan.classrooms)
    assert (west.left, east.right) == (rooms[0][0], rooms[-1][0] + rooms[-1][2])
    assert east.left - west.right == 4 * PX_PER_M
    middle = (rooms[2][0] + rooms[2][2] + rooms[3][0]) / 2  # the wall between classes 3 and 4
    assert west.right < middle < east.left
    for stairs_x, _, stairs_w, _ in plan.stairwells:  # 11 m or more open in front of them
        assert stairs_x + stairs_w < west.left - 7 * PX_PER_M or stairs_x > east.right + 7 * PX_PER_M
    assert west.left > 11 * PX_PER_M and width - east.right > 11 * PX_PER_M
    # Nothing in the way between the hallway's wall and the planter, out to
    # both ends.
    open_floor = pygame.Rect(0, edge - HALLWAY_WIDTH, width, west.top - edge + HALLWAY_WIDTH)
    solid = (*plan.map.walls, *(f.rect for f in plan.map.fixtures))
    assert open_floor.collidelist([pygame.Rect(r) for r in solid]) == -1
    for floor in MAP_FLOORS[1:]:
        assert not floor_plan(floor).garden


def test_what_grows_outside_stands_in_the_planters() -> None:
    plan = floor_plan(min(FLOORS))
    beds = [pygame.Rect(f.rect) for f in _fixtures(plan, "planter")]
    kinds = [f.kind for f in plan.garden]
    # M1c-6f (the user): no trees there, only flowers and low shrubs.
    assert {"bush", "flowers", "notice_board"} == set(kinds)
    assert kinds.count("flowers") == len(beds) == kinds.count("notice_board") == 2 and kinds.count("bush") >= 10
    for thing in plan.garden:
        assert any(bed.contains(pygame.Rect(thing.rect)) for bed in beds), thing
    solid = [pygame.Rect(f.rect) for f in plan.garden if f.kind != "flowers"]
    assert all(not a.colliderect(b) for i, a in enumerate(solid) for b in solid[i + 1:])


@pytest.mark.parametrize("floor", FLOORS)
def test_nobody_walks_out_at_the_buildings_ends(floor) -> None:
    data = floor_plan(floor).map
    _, _, width, bottom = data.walkable_bounds
    solid = [pygame.Rect(r) for r in (*data.walls, *(f.rect for f in data.fixtures))]
    if floor == min(FLOORS):
        # M1c-5: open to the grounds; the map's edge stops whoever walks out.
        game_map, top = GameMap(data), bottom - PARAPET[0] - 2 * PX_PER_M
        assert not game_map.blocks(pygame.Rect(0, top, 24, 24))
        assert game_map.blocks(pygame.Rect(-1, top, 24, 24))
        assert game_map.blocks(pygame.Rect(width - 23, top, 24, 24))
    else:
        for x in (0, 13, width - 14, width - 1):
            for y in range(bottom):
                assert any(r.collidepoint(x, y) for r in solid), (x, y)
    if floor == min(FLOORS):  # M1c-6f: the planters, open where they are not
        beds = [pygame.Rect(f.rect) for f in data.fixtures if f.kind == "planter"]
        for x in range(0, width, 7):
            assert any(r.collidepoint(x, bottom - 1) for r in solid) == any(b.collidepoint(x, bottom - 1) for b in beds)
            body = pygame.Rect(min(x, width - 24), bottom - 24, 24, 24)
            if body.collidelist(beds) == -1:  # out to the map's edge, no farther
                assert not game_map.blocks(body) and game_map.blocks(body.move(0, 1)), x
        return
    for x in range(0, width, 7):  # along the hallway's outside
        assert any(r.collidepoint(x, bottom - 1) for r in solid), x


def test_the_roof_has_only_the_stairs_and_the_sky() -> None:
    # M2b: 4F, the roof: the flights down at both ends, fenced, sky all
    # round; nothing else on it yet (the user).
    roof = floor_plan(ROOF)
    below = floor_plan(max(FLOORS))
    assert roof.map.open_sky and not below.map.open_sky
    assert roof.map.walls == () and roof.classrooms == () and roof.restrooms == ()
    assert roof.stairwells == below.stairwells
    assert roof.map.walkable_bounds == below.map.walkable_bounds
    assert not any(s.kind.startswith("stair_up") for s in roof.map.steps)
    assert sum(1 for s in roof.map.steps if s.kind.startswith("stair_down")) == 2 * TREADS
    kinds = {f.kind for f in roof.map.fixtures}
    assert {"stair_parapet", "roof_guard", "roof_parapet"} <= kinds
    # M1c-5 (the user): a parapet all round its edge, 1.3 m high, but over
    # the flights at the building's ends (they have their own).
    assert FP_FIXTURE_HEIGHTS["roof_parapet"] == (0, 1.3 * PX_PER_M)
    solid = [pygame.Rect(f.rect) for f in roof.map.fixtures]
    _, _, width, bottom = roof.map.walkable_bounds
    (_, top, _, depth), _ = roof.stairwells
    for x in range(0, width, 7):
        for y in (3, bottom - 3):
            assert any(r.collidepoint(x, y) for r in solid), (x, y)
    for y in (*range(top), *range(top + depth - LANDING, bottom)):
        for x in (3, width - 3):
            assert any(r.collidepoint(x, y) for r in solid), (x, y)
    with pytest.raises(ValueError):
        floor_plan(ROOF + 1)


@pytest.mark.parametrize("gender", ["male", "female"])
def test_every_stall_door_can_be_reached_from_the_desk(plan, gender) -> None:
    data = plan.map
    walls = [pygame.Rect(r) for r in (*data.walls, *data.partitions, *(f.rect for f in data.fixtures))]
    grid = WalkGrid(pygame.Rect(data.walkable_bounds), BODIES[gender], walls)
    class_number = 3 if gender == "male" else 4
    room = plan.classrooms[class_number - 1]
    gaps = _hallway_wall_gaps(plan)
    back_door = [g for g in gaps if room[0] <= g[0] < room[0] + room[2]][0]  # M1b.1: the left one
    hallway_y = room[1] + room[3] + 14 + HALLWAY_WIDTH // 2
    outside = (back_door[0] + back_door[1] // 2, hallway_y)
    legs = [(plan.player_seat(class_number), outside)]
    for restroom in plan.restrooms:
        entrance = next(g for g in gaps if restroom[0] < g[0] < restroom[0] + restroom[2])
        middle = entrance[0] + entrance[1] // 2
        legs.append((outside, (middle, hallway_y)))
        for stall in data.stalls:
            if _inside(restroom, stall.door_rect):
                legs.append(((middle, hallway_y), stall.interaction_point))
    for start, goal in legs:
        assert find_path(Obstacles(grid), start, goal) is not None, (start, goal)


# --- Playing on it -------------------------------------------------------------------


def _game(gender: str = "male") -> SceneManager:
    manager = SceneManager(floor_plan=floor_plan(2))
    manager.first_person = True
    manager.urgency_frozen = True
    manager.start_game(gender)
    return manager


@pytest.mark.parametrize("gender, class_number", [("male", 3), ("female", 4)])
def test_the_big_map_starts_at_the_desk_facing_the_blackboard(plan, gender, class_number) -> None:
    manager = _game(gender)
    player = manager.player

    assert isinstance(manager.current_scene, FloorScene)
    assert manager.player_location() == plan.location_id
    assert player.rect.center == pytest.approx(plan.player_seat(class_number), abs=1)
    assert player.yaw_deg == FLOOR_START_YAW_DEG == 0  # M1b.1: the board is to the east
    assert player.body == BODIES[gender]
    assert manager.first_person_controls


def test_walking_from_the_desk_into_a_stall_and_using_it_wins(plan, monkeypatch) -> None:
    # The way there found at once (the floor is bigger than a restroom).
    monkeypatch.setattr(walk_grid, "MAX_EXPANSIONS", 1_000_000)
    manager = _game("male")
    player = manager.player
    data = plan.map
    walls = [pygame.Rect(r) for r in (*data.walls, *data.partitions, *(f.rect for f in data.fixtures))]
    grid = WalkGrid(pygame.Rect(data.walkable_bounds), BODIES["male"], walls)
    stall = next(s for s in data.stalls if s.stall_id == "mens-2")
    path = smooth(Obstacles(grid), player.rect.center, find_path(Obstacles(grid), player.rect.center, stall.interaction_point))
    keys = {key: False for key in (pygame.K_w, pygame.K_a, pygame.K_s, pygame.K_d, pygame.K_LSHIFT, pygame.K_RSHIFT)}
    # In, then right up to the toilet (clear of the door swinging shut).
    for target in [*path, stall.inside_interaction_point, stall.npc_use_point]:
        for _ in range(60 * 30):
            towards = pygame.Vector2(target) - pygame.Vector2(player.rect.center)
            if towards.length() < 3:
                break
            player.yaw_deg = math.degrees(math.atan2(towards.y, towards.x))
            manager.update(FRAME_S, {**keys, pygame.K_w: True})
        else:
            pytest.fail(f"stuck on the way to {target} at {player.rect.center}")
    scene = manager.current_scene
    assert scene.current_stall() is scene.stall_manager.stalls["mens-2"]
    for _ in range(3 * 60):  # the door swings shut behind
        manager.update(FRAME_S, keys)
    manager.handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_l))
    from tests.big_map import get_it_out

    get_it_out(manager)  # (G4-5a: sit down, push it all out)

    assert manager.state is GameState.SUCCESS


# --- Starting it -------------------------------------------------------------------


def test_main_map_starts_the_big_map() -> None:
    assert parse_args(["--map"]).map == "male"
    assert parse_args(["--map", "female"]).map == "female"
    assert not parse_args(["--map"]).debug  # A3: the 3D view's tools only when asked for
    assert parse_args([]).map is None
    with pytest.raises(SystemExit):
        parse_args(["--map", "--layout", "V5"])


def test_a_floor_moved_moves_its_sky_and_keeps_its_ceiling(plan) -> None:
    moved = plan.map.translated(30, 40)
    assert moved.sky == tuple((x + 30, y + 40, w, h) for x, y, w, h in plan.map.sky)
    assert moved.scenery == tuple(f.translated(30, 40) for f in plan.map.scenery) != ()
    assert moved.steps == tuple(s.translated(30, 40) for s in plan.map.steps) != ()
    assert moved.ceiling_height == plan.map.ceiling_height
