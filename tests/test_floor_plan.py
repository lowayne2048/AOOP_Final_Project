"""M1b: one floor of the big map (floor_plan) and playing on it (FloorScene):
the sizes the user gave, the order of the rooms, the women's restroom, the
classrooms and stairs, every stall reachable from the desk, starting at the
desk, walking from it into a stall and winning, the first-person view only
leaving out what is not seen, and ``main.py --map``."""

import math

import pygame
import pytest

import walk_grid
from floor_plan import (
    CEILING,
    CLASSROOM_DOOR,
    CLASSROOM_DOOR_INSET,
    COLUMNS,
    HALLWAY_WIDTH,
    SKY_GAP,
    PARAPET,
    PLAYER_SEAT,
    ROOF,
    ROWS,
    FLIGHT,
    STAIR_WIDTH,
    TREADS,
    WELL,
    WELL_WALL,
    FloorPlan,
    floor_location,
    floor_plan,
)
from fp_renderer import CULL_CELL, CULL_DISTANCE, FirstPersonRenderer, _FaceIndex
from game_map import GameMap
from layout_prototypes import BODIES, LAYOUTS_BY_NAME
from main import parse_args
from map_data import FLOORS, FP_FIXTURE_HEIGHTS, LEFT_RESTROOM, RectData
from map_renderer import MapRenderer
from scenes import FLOOR_START_YAW_DEG, FloorScene, GameState, SceneManager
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
    (parapet,) = _fixtures(plan, "parapet")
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
    assert len(outer) == len(_wall_gaps(plan, 0)) == 18  # the only gaps there
    assert FP_FIXTURE_HEIGHTS["window_sill"] == (0, 1.0 * PX_PER_M)
    assert FP_FIXTURE_HEIGHTS["window_lintel"] == (2.9 * PX_PER_M, CEILING)
    top, bottom = FP_FIXTURE_HEIGHTS["window_transom"]
    assert top <= 2.4 * PX_PER_M <= bottom
    assert any(sky[1] + sky[3] <= 0 and sky[2] >= plan.map.walkable_bounds[2] for sky in plan.map.sky)


def test_a_window_is_seen_through_but_not_walked_through(plan) -> None:
    from fp_camera import FirstPersonCamera

    game_map = GameMap(plan.map, StallManager(plan.location_id, plan.map.stalls, any_restroom=True))
    hallway_wall = plan.classrooms[0][1] + plan.classrooms[0][3]
    gap_x, gap_width = _window_gaps(plan, hallway_wall)[2]
    middle = gap_x + gap_width // 2
    # Not walked through.
    body = pygame.Rect(0, 0, 24, 24)
    body.midtop = (middle, hallway_wall)
    assert game_map.blocks(body)
    # From the hallway, looking in at the middle of the window: past the
    # wall, at eye height, is the classroom (a far wall), not this wall.
    eye = FirstPersonCamera((middle, hallway_wall + 14 + 60), -90)
    view = _view(game_map, eye)
    shut = _view(GameMap(_shut_windows(plan.map), game_map.stall_manager), eye)
    assert view != shut
    # And from inside, the sky through the outer wall.
    room = plan.classrooms[2]
    out_x, out_width = _window_gaps(plan, 0)[7]
    look_out = FirstPersonCamera((out_x + out_width // 2, 120), -90)
    renderer = FirstPersonRenderer()
    renderer.draw(pygame.Surface((1280, 720)), game_map, look_out)
    from fp_renderer import WALL_COLORS

    assert room[0] <= out_x < room[0] + room[2]
    horizon = int(look_out.horizon_row(180))
    assert tuple(renderer.view.get_at((140, horizon)))[:3] == WALL_COLORS["sky"]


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
    # Seen: from in the classroom, 5 m off, the doorway has a top.
    from fp_camera import FirstPersonCamera
    from dataclasses import replace

    gap_x, gap_width = doors[5]
    eye = FirstPersonCamera((gap_x + gap_width // 2, hallway_wall - 250), 90)
    open_top = GameMap(replace(plan.map, scenery=()), game_map.stall_manager)
    assert _view(game_map, eye) != _view(open_top, eye)


def test_the_top_of_the_parapet_has_no_spikes(plan) -> None:
    # M1b.1: the sky stood on the parapet's far face, so that face was drawn
    # in some columns and not in others: one-column spikes along its top.
    from fp_camera import FirstPersonCamera
    from fp_renderer import WALL_COLORS

    game_map = GameMap(plan.map, StallManager(plan.location_id, plan.map.stalls, any_restroom=True))
    room = plan.classrooms[3]
    y = room[1] + room[3] + 14 + HALLWAY_WIDTH // 2
    sky = WALL_COLORS["sky"]
    for yaw in (150, 130, 30):
        renderer = FirstPersonRenderer()
        renderer.draw(pygame.Surface((1280, 720)), game_map, FirstPersonCamera((room[0] + 100, y), yaw))
        view = renderer.view
        tops = []
        for column in range(view.get_width()):
            rows = [row for row in range(view.get_height()) if tuple(view.get_at((column, row)))[:3] == sky]
            tops.append(rows[-1] + 1 if rows else None)
        spikes = [
            column for column in range(1, len(tops) - 1)
            if None not in tops[column - 1:column + 2]
            and tops[column] < tops[column - 1] - 1 and tops[column] < tops[column + 1] - 1
        ]
        assert sum(t is not None for t in tops) > 50, yaw
        assert spikes == [], (yaw, spikes)


def _shut_windows(data):
    """The map with its window gaps walled up again."""
    from dataclasses import replace

    sills = tuple(f.rect for f in data.fixtures if f.kind == "window_sill")
    return replace(data, walls=data.walls + sills)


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


def test_a_staircase_has_two_flights_and_a_well_between_low_walls() -> None:
    # M2b (the user): 1.5 m flights, 0.16 m low walls 1.1 m over the
    # treads, a 0.28 m well.
    assert STAIR_WIDTH == 2 * FLIGHT + 2 * WELL_WALL + WELL
    assert (FLIGHT, WELL_WALL, WELL) == (1.5 * PX_PER_M, 8, 14)
    for step in range(1, TREADS + 1):
        for way in ("up", "down"):
            over = FP_FIXTURE_HEIGHTS[f"well_wall_{way}_{step}"][1] - FP_FIXTURE_HEIGHTS[f"stair_{way}_{step}"][1]
            assert over == pytest.approx(1.1 * PX_PER_M)
    plan = floor_plan(2)
    walls = [f.rect for f in plan.map.fixtures if f.kind.startswith("well_wall_up")]
    assert {rect[0] for rect in walls} == {x + FLIGHT for x, *_ in plan.stairwells}
    assert {rect[2] for rect in walls} == {WELL_WALL}


@pytest.mark.parametrize("floor", FLOORS)
def test_each_staircase_shows_the_other_floors_ones_over_and_under_it(floor) -> None:
    # M2b: the floors' staircases stand one over the other, seen up and down
    # the well: each floor's map has the others' (not walked on: lifted).
    plan = floor_plan(floor)
    lifts = {box.lift for box in plan.map.lifted if box.kind != "open_sky"}
    assert lifts == {(other - floor) * 180 for other in (*FLOORS, ROOF) if other != floor}
    for box in plan.map.lifted:
        other = floor_plan(floor + round(box.lift / 180))
        assert any(f.rect == box.rect and f.kind == box.kind for f in (*other.map.fixtures, *other.map.steps)) or box.kind in ("shaft_wall", "open_sky", "front_slab")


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
    assert {"stair_parapet", "roof_guard"} <= kinds
    with pytest.raises(ValueError):
        floor_plan(ROOF + 1)


@pytest.mark.parametrize("gender", ["male", "female"])
def test_every_stall_door_can_be_reached_from_the_desk(plan, gender) -> None:
    data = plan.map
    walls = [pygame.Rect(r) for r in (*data.walls, *data.partitions, *(f.rect for f in data.fixtures))]
    grid = WalkGrid(pygame.Rect(data.walkable_bounds), BODIES[gender], walls)
    class_number = 4 if gender == "male" else 3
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
    manager = SceneManager(MapRenderer(), floor_plan=floor_plan(2))
    manager.first_person = True
    manager.urgency_frozen = True
    manager.start_game(gender)
    return manager


@pytest.mark.parametrize("gender, class_number", [("male", 4), ("female", 3)])
def test_the_big_map_starts_at_the_desk_facing_the_blackboard(plan, gender, class_number) -> None:
    manager = _game(gender)
    player = manager.player

    assert isinstance(manager.current_scene, FloorScene)
    assert manager.player_location() == plan.location_id
    assert player.rect.center == pytest.approx(plan.player_seat(class_number), abs=1)
    assert player.yaw_deg == FLOOR_START_YAW_DEG == 0  # M1b.1: the board is to the east
    assert player.body == BODIES[gender]
    assert manager.first_person_controls
    # The top-down map follows the player: they are in its middle.
    offset = manager.current_scene.view_offset()
    assert (player.rect.centerx + offset[0], player.rect.centery + offset[1]) == (640, 360)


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
    for key in (pygame.K_l, pygame.K_e):
        manager.handle_event(pygame.event.Event(pygame.KEYDOWN, key=key))

    assert manager.state is GameState.SUCCESS


# --- The first-person view ---------------------------------------------------------


def _view(game_map: GameMap, camera, monkeypatch=None) -> bytes:
    renderer = FirstPersonRenderer()
    renderer.draw(pygame.Surface((320, 180)), game_map, camera)
    return pygame.image.tobytes(renderer.view, "RGB")


def test_leaving_faces_out_never_changes_a_restroom_view(monkeypatch) -> None:
    from fp_camera import FirstPersonCamera

    layout = LAYOUTS_BY_NAME["V5"]
    game_map = GameMap(layout.map, StallManager.from_map_data(layout.map))
    room = pygame.Rect(layout.room)
    for x, y, yaw in [(room.centerx, room.bottom - 40, -90), (room.left + 30, room.top + 200, 0),
                      (room.right - 40, room.centery, 180), (room.centerx, room.top + 150, 90)]:
        camera = FirstPersonCamera((x, y), yaw)
        culled = _view(game_map, camera)
        with monkeypatch.context() as patched:
            patched.setattr(_FaceIndex, "near", lambda self, cam: [s for _, s in sorted([*self.long, *(f for faces in self.cells.values() for f in faces)], key=lambda e: e[0])])
            everything = _view(game_map, camera)
        assert culled == everything


def test_on_a_floor_far_and_unseen_faces_are_left_out(plan) -> None:
    from fp_camera import FirstPersonCamera

    game_map = GameMap(plan.map, StallManager(plan.location_id, plan.map.stalls, any_restroom=True))
    index = _FaceIndex(game_map.static_render_segments)
    every = len(index.long) + sum(len(faces) for faces in index.cells.values())
    seat = plan.player_seat(4)
    ahead = index.near(FirstPersonCamera(seat, 180))
    behind = index.near(FirstPersonCamera(seat, 0))
    assert len(ahead) < every / 2 and len(behind) < every / 2
    reach = CULL_DISTANCE + 1.5 * CULL_CELL * math.sqrt(2)
    for faces, yaw in ((ahead, 180), (behind, 0)):
        for segment in faces:
            if segment.length <= CULL_CELL:
                assert math.dist(segment.a, seat) < reach
                # Nothing well behind the player (beyond the cell margin).
                assert (segment.a[0] - seat[0]) * math.cos(math.radians(yaw)) > -1.5 * CULL_CELL * math.sqrt(2)
    # Not the desks right in front.
    desks_ahead = [s for s in ahead if s.fixture == "desk" and s.a[0] < seat[0] and abs(s.a[1] - seat[1]) < 100]
    assert desks_ahead


# --- Starting it -------------------------------------------------------------------


def test_main_map_starts_the_big_map() -> None:
    assert parse_args(["--map"]).map == "male"
    assert parse_args(["--map", "female"]).map == "female"
    assert parse_args(["--map"]).debug
    assert parse_args([]).map is None
    with pytest.raises(SystemExit):
        parse_args(["--map", "--layout", "V5"])


def test_the_hallway_ceiling_is_3_2_m_and_the_sky_shows_over_the_parapet(plan) -> None:
    from dataclasses import replace

    from fp_camera import FirstPersonCamera
    from fp_renderer import WALL_COLORS

    hallway_y = plan.classrooms[0][1] + plan.classrooms[0][3] + 14 + HALLWAY_WIDTH // 2
    stalls = StallManager(plan.location_id, plan.map.stalls, any_restroom=True)
    looking_out = FirstPersonCamera((2000, hallway_y), 90)  # at the parapet
    view = FirstPersonRenderer()
    view.draw(pygame.Surface((320, 180)), GameMap(plan.map, stalls), looking_out)
    # Over the parapet (1.3 m, under the eyes), up to the ceiling: sky.
    assert view.view.get_at((160, 60))[:3] == WALL_COLORS["sky"]
    looking_in = FirstPersonCamera((2000, hallway_y), -90)  # at the classroom wall
    higher = _view(GameMap(plan.map, stalls), looking_in)
    lower = _view(GameMap(replace(plan.map, ceiling_height=None), stalls), looking_in)
    assert higher != lower


def test_a_floor_moved_moves_its_sky_and_keeps_its_ceiling(plan) -> None:
    moved = plan.map.translated(30, 40)
    assert moved.sky == tuple((x + 30, y + 40, w, h) for x, y, w, h in plan.map.sky)
    assert moved.scenery == tuple(f.translated(30, 40) for f in plan.map.scenery) != ()
    assert moved.steps == tuple(s.translated(30, 40) for s in plan.map.steps) != ()
    assert moved.lifted == tuple(b.translated(30, 40) for b in plan.map.lifted) != ()  # M2b
    assert moved.ceiling_height == plan.map.ceiling_height


def test_leaving_faces_out_never_changes_what_is_seen_on_a_floor(plan, monkeypatch) -> None:
    # Wherever all that can be seen is nearer than CULL_DISTANCE: in the
    # classroom, looking out of its door, in the restroom.
    from fp_camera import FirstPersonCamera

    game_map = GameMap(plan.map, StallManager(plan.location_id, plan.map.stalls, any_restroom=True))
    seat = plan.player_seat(4)
    room = plan.classrooms[3]
    hallway_y = room[1] + room[3] + 14 + HALLWAY_WIDTH // 2
    mens = plan.restrooms[0]
    cameras = [
        FirstPersonCamera(seat, yaw) for yaw in (180, 0, 90, -90, 135, -45)
    ] + [
        FirstPersonCamera((room[0] + 60, hallway_y), -100),  # into the front door
        FirstPersonCamera((mens[0] + 200, mens[1] + 250), -90),
        FirstPersonCamera((mens[0] + 200, mens[1] + 250), 170),
    ]
    every = lambda self, camera: [
        s for _, s in sorted([*self.long, *(f for faces in self.cells.values() for f in faces)], key=lambda e: e[0])
    ]
    for camera in cameras:
        culled = _view(game_map, camera)
        with monkeypatch.context() as patched:
            patched.setattr(_FaceIndex, "near", every)
            everything = _view(game_map, camera)
        assert culled == everything, (camera.position, camera.yaw_deg)


def test_a_face_partly_in_view_and_near_enough_is_never_left_out(plan) -> None:
    # Whatever hides it: the index only leaves out what is surely not seen.
    import random
    from math import hypot, radians, tan

    from fp_camera import FirstPersonCamera
    from fp_renderer import CULL_DISTANCE

    game_map = GameMap(plan.map, StallManager(plan.location_id, plan.map.stalls, any_restroom=True))
    index = _FaceIndex(game_map.static_render_segments)
    faces = [face for _, face in index.long] + [
        face for cell in index.cells.values() for _, face in cell
    ]
    width, height = plan.map.walkable_bounds[2], plan.map.walkable_bounds[3]
    rng = random.Random(7)
    checked = 0
    for _ in range(120):
        camera = FirstPersonCamera(
            (rng.uniform(0, width), rng.uniform(0, height)), rng.uniform(-180, 180)
        )
        half = tan(radians(camera.fov_deg) / 2)
        kept = {id(face) for face in index.near(camera)}
        for face in faces:
            points = [
                (face.a[0] + (face.b[0] - face.a[0]) * t, face.a[1] + (face.b[1] - face.a[1]) * t)
                for t in (0.0, 0.25, 0.5, 0.75, 1.0)
            ]
            seen = False
            for point in points:
                lateral, depth = camera.to_camera(point)
                near = hypot(point[0] - camera.position[0], point[1] - camera.position[1])
                if depth > 1.0 and abs(lateral) <= depth * half and near <= CULL_DISTANCE:
                    seen = True
                    break
            if seen:
                checked += 1
                assert id(face) in kept, (camera.position, camera.yaw_deg, face)
    assert checked > 10_000
