"""R1d-1: candidate men's restroom layouts (layout_prototypes)."""

from collections import deque

import pygame
import pytest

import map_data
from fp_renderer import FIXTURE_COLORS
from game_map import GameMap
from layout_prototypes import (
    LAYOUTS,
    LAYOUTS_BY_NAME,
    PASSAGE,
    RUN_SPEED,
    SINK_USE_DEPTH,
    WALK_SPEED,
    list_layouts,
)
from main import parse_args
from map_data import (
    FP_FIXTURE_HEIGHTS,
    FP_PARTITION_HEIGHTS,
    MENS_RESTROOM_MAP,
    RESTROOM_BOTTOM_WALL_Y,
    RESTROOM_MAPS,
)
from map_renderer import MapRenderer
from render_geometry import cast_ray
from scenes import GameState, RestroomScene, SceneManager
from stall_manager import StallManager

LAYOUT_IDS = [layout.name for layout in LAYOUTS]
ALL_STALLS = [
    pytest.param(layout, index, id=f"{layout.name}-{index + 1}")
    for layout in LAYOUTS
    for index in range(len(layout.map.stalls))
]


@pytest.fixture(autouse=True)
def initialize_pygame_font() -> None:
    pygame.font.init()


def _start(layout, **kwargs) -> tuple[SceneManager, RestroomScene]:
    manager = SceneManager(MapRenderer(), layout=layout, **kwargs)
    manager.start_game("male")
    scene = manager.current_scene
    assert isinstance(scene, RestroomScene)
    return manager, scene


def _keys(*held: int) -> dict[int, bool]:
    keys = {key: False for key in (pygame.K_a, pygame.K_d, pygame.K_w, pygame.K_s)}
    for key in held:
        keys[key] = True
    return keys


def _run(manager: SceneManager, seconds: float, *held: int) -> None:
    for _ in range(round(seconds * 60)):
        manager.update(1 / 60, _keys(*held))


def _gap(a: pygame.Rect, b: pygame.Rect) -> int:
    """Distance between two rects (0 when they touch or overlap)."""
    dx = max(b.left - a.right, a.left - b.right, 0)
    dy = max(b.top - a.bottom, a.top - b.bottom, 0)
    return max(dx, dy)


def _fixtures(layout, kind: str) -> list[pygame.Rect]:
    return [pygame.Rect(f.rect) for f in layout.map.fixtures if f.kind == kind]


def _reachable(game_map: GameMap, start, obstacles=()) -> set[tuple[int, int]]:
    """Every top-left a player body can reach from ``start`` in 4 px steps."""
    blockers = [pygame.Rect(rect) for rect in obstacles]
    seen = {start}
    todo = deque([start])
    while todo:
        x, y = todo.popleft()
        for nx, ny in ((x + 4, y), (x - 4, y), (x, y + 4), (x, y - 4)):
            if (nx, ny) in seen:
                continue
            rect = pygame.Rect(nx, ny, 24, 24)
            if game_map.blocks(rect) or rect.collidelist(blockers) >= 0:
                continue
            seen.add((nx, ny))
            todo.append((nx, ny))
    return seen


def _reaches(seen, point, within: float = 6.0) -> bool:
    return any(
        abs(x + 12 - point[0]) <= within and abs(y + 12 - point[1]) <= within
        for x, y in seen
    )


# --- The real restrooms stay as they are ---------------------------------------


def test_a_layout_replaces_only_this_managers_mens_restroom() -> None:
    layout = LAYOUTS_BY_NAME["V4"]
    manager = SceneManager(MapRenderer(), layout=layout)

    assert manager.RESTROOM_MAPS["mens"] is layout.map
    assert manager.RESTROOM_MAPS["womens"] is RESTROOM_MAPS["womens"]
    assert RESTROOM_MAPS["mens"] is MENS_RESTROOM_MAP
    assert SceneManager.RESTROOM_MAPS["mens"] is MENS_RESTROOM_MAP
    assert SceneManager(MapRenderer()).RESTROOM_MAPS["mens"] is MENS_RESTROOM_MAP


@pytest.mark.parametrize("layout", LAYOUTS, ids=LAYOUT_IDS)
def test_the_player_starts_inside_the_layout_at_its_entrance(layout) -> None:
    manager, scene = _start(layout)

    assert scene.game_map.data is layout.map
    assert manager.player.rect.topleft == layout.map.spawn
    assert manager.player.yaw_deg == -90.0
    assert not scene._touches_exit()
    entrance = pygame.Rect(layout.entrance)
    assert entrance.left <= manager.player.rect.centerx <= entrance.right


def test_the_layout_has_no_npcs_and_leaves_other_restrooms_random_numbers() -> None:
    plain = SceneManager(MapRenderer(), npc_traffic=True, rng_seed=7)
    plain.start_game("male")
    manager, _ = _start(LAYOUTS_BY_NAME["V4"], npc_traffic=True, rng_seed=7)

    assert "mens" not in manager.traffic
    assert set(manager.traffic) == set(plain.traffic) - {"mens"}
    for room_id, traffic in manager.traffic.items():
        assert traffic._rng.getstate() == plain.traffic[room_id]._rng.getstate()
    _run(manager, 2.0)
    assert manager.npcs_at("mens") == []


def test_leaving_and_coming_back_uses_the_layouts_entrance() -> None:
    layout = LAYOUTS_BY_NAME["V2"]
    manager, _ = _start(layout)
    manager.return_to_hallway()

    manager.enter_restroom_directly("mens")

    assert manager.player.rect.topleft == layout.map.spawn


# --- Design rules from the user -----------------------------------------------------


@pytest.mark.parametrize("layout", LAYOUTS, ids=LAYOUT_IDS)
def test_the_entrance_does_not_look_straight_at_a_stall_door(layout) -> None:
    segments = GameMap(layout.map, StallManager.from_map_data(layout.map)).render_segments()
    left, top, width, _ = layout.entrance

    for x in range(left + 2, left + width - 1, 2):
        hit = cast_ray((x, top - 1), (0, -1), segments)
        assert hit is not None
        assert segments[hit.index].kind != "door", x


def _sink_users(layout) -> pygame.Rect:
    """The sink and the strip in front of it where people stand washing."""
    (sink,) = _fixtures(layout, "sink")
    left, top, width, height = layout.room
    room = pygame.Rect(layout.room)
    if sink.left == room.left:
        return pygame.Rect(sink.left, sink.top, sink.width + SINK_USE_DEPTH, sink.height)
    if sink.right == room.right:
        return pygame.Rect(sink.left - SINK_USE_DEPTH, sink.top, sink.width + SINK_USE_DEPTH, sink.height)
    assert sink.bottom == room.bottom
    return pygame.Rect(sink.left, sink.top - SINK_USE_DEPTH, sink.width, sink.height + SINK_USE_DEPTH)


@pytest.mark.parametrize("layout", LAYOUTS, ids=LAYOUT_IDS)
def test_the_sink_is_nearest_the_entrance_yet_clear_of_the_way_in(layout) -> None:
    (sink,) = _fixtures(layout, "sink")
    (accessible,) = _fixtures(layout, "urinal_accessible")
    entrance = pygame.Rect(layout.entrance)
    way_in = pygame.Rect(entrance.left, entrance.top - 60, entrance.width, 60)

    others = _fixtures(layout, "urinal") + [accessible]
    assert all(_gap(sink, entrance) < _gap(other, entrance) for other in others)
    assert not _sink_users(layout).colliderect(way_in)
    assert _gap(_sink_users(layout), way_in) >= 16
    assert _gap(accessible, sink) <= 32
    assert len(_fixtures(layout, "faucet")) == 2


@pytest.mark.parametrize("layout", LAYOUTS, ids=LAYOUT_IDS)
def test_urinals_fill_their_wall_with_screens_only_between_neighbours(layout) -> None:
    urinals = _fixtures(layout, "urinal")
    screens = _fixtures(layout, "urinal_screen")
    (accessible,) = _fixtures(layout, "urinal_accessible")
    neighbours = urinals + [accessible]

    assert len(urinals) >= 5
    for screen in screens:
        # Each screen stands between two urinals, never on a corner
        # urinal's wall side.
        close = [rect for rect in neighbours if _gap(rect, screen) <= 16]
        # (V3: the last one shields the accessible urinal round the corner.)
        assert len(close) == 2 or (len(close) == 1 and _gap(accessible, screen) <= 48), screen
    for index, urinal in enumerate(urinals[:-1]):
        following = urinals[index + 1]
        between = pygame.Rect(urinal).union(following)
        assert any(between.inflate(8, 8).contains(screen) for screen in screens), urinal


@pytest.mark.parametrize("layout", LAYOUTS, ids=LAYOUT_IDS)
def test_no_stall_stands_against_the_hallway_wall(layout) -> None:
    for stall in layout.map.stalls:
        assert stall.inward_direction != (0, 1)
        assert pygame.Rect(stall.interior_rect).bottom < RESTROOM_BOTTOM_WALL_Y - PASSAGE


@pytest.mark.parametrize("layout", LAYOUTS, ids=LAYOUT_IDS)
def test_windows_are_on_the_far_wall_and_in_stalls_against_it(layout) -> None:
    windows = _fixtures(layout, "window")
    room_top = layout.room[1]
    low, high = FP_FIXTURE_HEIGHTS["window"]

    assert windows
    assert all(window.top == room_top for window in windows)
    # Wider than tall, 4:3, and above the stall partitions.
    assert all(window.width * 3 == (high - low) * 4 for window in windows)
    assert low > FP_PARTITION_HEIGHTS[1]
    for stall in layout.map.stalls:
        interior = pygame.Rect(stall.interior_rect)
        if interior.top == room_top:
            assert any(interior.contains(window) for window in windows), stall.stall_id


@pytest.mark.parametrize("name", ["V1", "V3", "V4", "V5"])
def test_the_tool_closet_looks_like_a_stall_but_never_opens(name) -> None:
    layout = LAYOUTS_BY_NAME[name]
    (closet,) = _fixtures(layout, "closet_door")
    stall_door = pygame.Rect(layout.map.stalls[0].door_rect)
    game_map = GameMap(layout.map)

    assert len(layout.map.stalls) == 3
    assert closet.size == stall_door.size
    assert FP_FIXTURE_HEIGHTS["closet_door"] == FP_PARTITION_HEIGHTS
    assert game_map.blocks(closet)
    # Partitions either side, like a stall's.
    sides = [rect for rect in layout.map.partitions if _gap(pygame.Rect(rect), closet) <= 12]
    assert len(sides) >= 2


@pytest.mark.parametrize("layout", LAYOUTS, ids=LAYOUT_IDS)
def test_stall_walls_are_partitions_that_block_like_walls(layout) -> None:
    game_map = GameMap(layout.map)

    assert layout.map.partitions
    for partition in layout.map.partitions:
        assert game_map.blocks(pygame.Rect(partition))
    kinds = {segment.kind for segment in game_map.render_segments()}
    assert "partition" in kinds


def test_each_layout_fits_the_real_restrooms_footprint() -> None:
    bounds = pygame.Rect(MENS_RESTROOM_MAP.walkable_bounds)
    for layout in LAYOUTS:
        assert layout.map.walkable_bounds == MENS_RESTROOM_MAP.walkable_bounds
        assert bounds.contains(pygame.Rect(layout.room))
        assert layout.room[1] + layout.room[3] == RESTROOM_BOTTOM_WALL_Y


# --- Getting about -----------------------------------------------------------------


@pytest.mark.parametrize("layout", LAYOUTS, ids=LAYOUT_IDS)
def test_with_every_line_full_each_door_and_the_way_out_can_still_be_reached(layout) -> None:
    game_map = GameMap(layout.map, StallManager.from_map_data(layout.map))
    bodies = [
        pygame.Rect(0, 0, 24, 24).move(spot[0] - 12, spot[1] - 12)
        for line in layout.queue_spots
        for spot in line
    ]
    assert not any(game_map.blocks(body) for body in bodies)

    seen = _reachable(game_map, layout.map.spawn, bodies)

    for stall in layout.map.stalls:
        assert _reaches(seen, stall.interaction_point), stall.stall_id
    exit_rect = pygame.Rect(layout.map.doors[0].rect)
    assert any(pygame.Rect(x, y, 24, 24).colliderect(exit_rect) for x, y in seen)
    every_spot = _reachable(game_map, layout.map.spawn)
    for line in layout.queue_spots:
        for spot in line:
            assert _reaches(every_spot, spot), spot


@pytest.mark.parametrize("layout", LAYOUTS, ids=LAYOUT_IDS)
def test_open_doors_clear_partitions_and_toilets(layout) -> None:
    manager = StallManager.from_map_data(layout.map)
    solid = [pygame.Rect(rect) for rect in (*layout.map.walls, *layout.map.partitions)] + [
        pygame.Rect(fixture.rect) for fixture in layout.map.fixtures
    ]
    for stall in manager.stalls.values():
        hinge = pygame.Rect(0, 0, 6, 6)
        hinge.center = (round(stall.door.hinge[0]), round(stall.door.hinge[1]))
        for rect in solid:
            if rect.colliderect(hinge):
                continue  # the front panel the door hangs on
            assert not stall.door.intersects_rect(rect, angle_deg=90.0), (stall.stall_id, rect)


@pytest.mark.parametrize(("layout", "index"), ALL_STALLS)
def test_the_player_can_push_in_shut_lock_and_use_every_stall(layout, index) -> None:
    manager, scene = _start(layout)
    stall = scene.stall_manager.stalls[layout.map.stalls[index].stall_id]
    facing_north = stall.inward_direction == (0, -1)
    inward = pygame.K_w if facing_north else pygame.K_d
    along = pygame.K_d if facing_north else pygame.K_s
    player = manager.player
    player.position.update(
        stall.interaction_point[0] - 12, stall.interaction_point[1] - 12
    )

    _run(manager, 2.5, inward)  # pushes the door open, in up to the toilet
    _run(manager, 1.0, along)   # past the toilet's front
    _run(manager, 1.0, inward)  # to the back wall beside it
    _run(manager, 3.0)

    assert scene.current_stall() is stall
    assert stall.door.is_fully_closed
    manager.handle_event(pygame.event.Event(pygame.KEYDOWN, {"key": pygame.K_l}))
    manager.handle_event(pygame.event.Event(pygame.KEYDOWN, {"key": pygame.K_e}))
    assert manager.state is GameState.SUCCESS


# --- Seeing it -------------------------------------------------------------------------


def test_the_top_down_view_marks_where_the_lines_would_stand() -> None:
    layout = LAYOUTS_BY_NAME["V4"]
    manager, scene = _start(layout)
    spot = layout.queue_spots[1][2]

    scene.render(pygame.Surface(map_data.SCREEN_SIZE))

    ring = {scene.surface.get_at((spot[0] + dx, spot[1]))[:3] for dx in (10, 11, 12)}
    assert (90, 120, 150) in ring


def test_a_window_is_seen_in_daylight_however_far() -> None:
    layout = LAYOUTS_BY_NAME["V4"]
    manager, scene = _start(layout)
    manager.first_person = True
    manager.fp_fov_deg, manager.fp_horizon = 80.0, 0.42
    left, top, _, _ = layout.room
    # The one in the open corner, not inside a stall.
    window = min(_fixtures(layout, "window"), key=lambda rect: rect.x)
    manager.player.position.update(window.centerx - 12, top + 200 - 12)
    manager.player.yaw_deg = -90.0

    scene.render(pygame.Surface(map_data.SCREEN_SIZE))

    assert manager.fp_renderer.view.get_at((160, 40))[:3] == FIXTURE_COLORS["window"]


# --- main.py -----------------------------------------------------------------------------


def test_main_takes_a_layout_and_lists_them() -> None:
    args = parse_args(["--layout", "V4"])
    assert args.layout == "V4"
    assert args.debug
    assert parse_args([]).layout is None
    with pytest.raises(SystemExit):
        parse_args(["--layout", "V4", "--scenario", sorted(_scenario_names())[0]])
    listing = list_layouts()
    for layout in LAYOUTS:
        assert layout.name in listing


def _scenario_names():
    from scenarios import SCENARIOS_BY_NAME

    return SCENARIOS_BY_NAME


def test_the_debug_overlay_draws_no_npc_lanes_in_a_layout() -> None:
    from debug_tools import _LANE, DebugTools
    from map_data import RESTROOM_NPC_UP_X

    def lane_pixel(manager) -> tuple[int, int, int]:
        surface = pygame.Surface(map_data.SCREEN_SIZE)
        manager.current_scene.render(surface)
        DebugTools().draw(surface, manager)
        offset = manager.current_scene.view_offset()
        return surface.get_at((RESTROOM_NPC_UP_X + offset[0], 300 + offset[1]))[:3]

    plain = SceneManager(MapRenderer())
    plain.start_game("male")
    plain.enter_restroom_directly("mens")
    manager, _ = _start(LAYOUTS_BY_NAME["V4"])

    assert lane_pixel(plain) == _LANE
    assert lane_pixel(manager) != _LANE


def test_the_player_walks_at_real_speed_only_inside_a_layout() -> None:
    manager, _ = _start(LAYOUTS_BY_NAME["V4"])
    player = manager.player
    assert (player.speed, player.run_speed) == (WALK_SPEED, RUN_SPEED) == (70.0, 250.0)

    manager.return_to_hallway()
    assert (player.speed, player.run_speed) == (220, 360)

    plain = SceneManager(MapRenderer())
    plain.start_game("male")
    plain.enter_restroom_directly("mens")
    assert (plain.player.speed, plain.player.run_speed) == (220, 360)


def test_partitions_and_doors_leave_gaps_above_and_below() -> None:
    """Looking at a stall door from the aisle: door at eye level, the
    stall behind it seen above the door and under it."""
    layout = LAYOUTS_BY_NAME["V4"]
    manager, scene = _start(layout)
    manager.first_person = True
    manager.fp_fov_deg, manager.fp_horizon = 80.0, 0.42
    stall = layout.map.stalls[1]
    x, y = stall.interaction_point
    # 1.5 m from the door, so all of it is in view.
    manager.player.position.update(x - 12, y + 130 - 12)
    manager.player.yaw_deg = -90.0

    scene.render(pygame.Surface(map_data.SCREEN_SIZE))
    view = manager.fp_renderer.view
    column = [view.get_at((160, row))[:3] for row in range(180)]

    def brown(color) -> bool:  # a door, however it is shaded
        return color[0] > color[2] + 30

    door = [row for row, color in enumerate(column) if brown(color)]
    assert door
    assert min(door) > 0 and max(door) < 179
    assert door == list(range(min(door), max(door) + 1))
    assert not brown(column[min(door) - 2])
    assert not brown(column[max(door) + 2])
