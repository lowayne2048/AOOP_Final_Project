"""R1d-1 to R1d-1.4: candidate men's restroom layouts (layout_prototypes)."""

from collections import deque
from dataclasses import replace

import pygame
import pytest

import map_data
from fp_renderer import FIXTURE_COLORS
from game_map import GameMap
from layout_prototypes import (
    BODIES,
    LAYOUTS,
    LAYOUTS_BY_NAME,
    DOOR_MARGIN,
    PASSAGE,
    RUN_SPEED,
    SINK_CLEARANCE,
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
    WOMENS_RESTROOM_MAP,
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


def _assert_at_spawn(player, spawn) -> None:
    """A spawn is the top-left of the 24 px square; a person-shaped body
    (R1d-1.4) stands centred where that square would."""
    x, y = spawn
    assert abs(player.rect.centerx - (x + 12)) <= 1
    assert abs(player.rect.centery - (y + 12)) <= 1


@pytest.mark.parametrize("layout", LAYOUTS, ids=LAYOUT_IDS)
def test_the_player_starts_inside_the_layout_at_its_entrance(layout) -> None:
    manager, scene = _start(layout)

    assert scene.game_map.data is layout.map
    _assert_at_spawn(manager.player, layout.map.spawn)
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

    _assert_at_spawn(manager.player, layout.map.spawn)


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
    assert _gap(_sink_users(layout), way_in) >= SINK_CLEARANCE  # M1b.1: 0.2 m (was 16 px)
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
        assert len(close) == 2, screen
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
    # Wider than tall, 4:3, just big enough for an adult to climb through
    # (R1d-1.2: at least 0.6 x 0.45 m, no more than 0.7 m wide), its top
    # just under the stall partitions'.
    assert all(window.width * 3 == (high - low) * 4 for window in windows)
    assert all(30 <= window.width <= 35 for window in windows)
    assert FP_PARTITION_HEIGHTS[1] - 10 <= high < FP_PARTITION_HEIGHTS[1]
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
    player = manager.player
    # Facing the way in (R1d-1.4: the body turns with the player), in the
    # middle of the opening the door leaves when fully open (its panel
    # takes 2 px on the hinge side).
    player.yaw_deg = -90.0 if facing_north else 0.0
    _run(manager, 1 / 60)
    x, y = stall.interaction_point
    x, y = (x + 2, y) if facing_north else (x, y + 2)
    player.position.update(x - player.width / 2, y - player.height / 2)

    # Pushes the door open and walks straight in, up against the toilet in
    # the middle of the stall (R1d-1.3); the door shuts behind.
    _run(manager, 3.0, inward)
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

    column = [manager.fp_renderer.view.get_at((160, row))[:3] for row in range(90)]
    assert FIXTURE_COLORS["window"] in column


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
    """Real speeds (1.4 m/s walking, 5 m/s running), sped up twice with the
    game's time (R1d-3b)."""
    manager, _ = _start(LAYOUTS_BY_NAME["V4"])
    player = manager.player
    assert (player.speed, player.run_speed) == (WALK_SPEED, RUN_SPEED) == (140.0, 500.0)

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


# --- R1d-1.2 ----------------------------------------------------------------------------


@pytest.mark.parametrize("layout", LAYOUTS, ids=LAYOUT_IDS)
def test_the_urinal_wall_runs_as_sketched_from_the_sink_up(layout) -> None:
    """V.jpg: on one side wall, from the hallway end, the sink, the
    accessible urinal, then the urinals; a screen (or a wall) stands
    between the sink and the accessible urinal."""
    room = pygame.Rect(layout.room)
    (sink,) = _fixtures(layout, "sink")
    (accessible,) = _fixtures(layout, "urinal_accessible")
    urinals = _fixtures(layout, "urinal")
    on_wall = [sink, accessible, *urinals]
    if sink.left == room.left:
        assert all(rect.left == room.left for rect in on_wall)
    else:
        assert all(rect.right == room.right for rect in on_wall)
    assert room.bottom - sink.bottom <= 8
    assert sink.top >= accessible.bottom
    assert all(accessible.top >= urinal.bottom for urinal in urinals)

    between = pygame.Rect(sink.left, accessible.bottom, sink.width, sink.top - accessible.bottom)
    dividers = _fixtures(layout, "sink_screen") + _fixtures(layout, "screen_wall")
    divider = next(rect for rect in dividers if rect.colliderect(between))
    # It shields the whole sink, from the wall out.
    assert divider.left <= sink.left and divider.right >= sink.right


@pytest.mark.parametrize("layout", LAYOUTS, ids=LAYOUT_IDS)
def test_a_mirror_hangs_over_the_sink(layout) -> None:
    (sink,) = _fixtures(layout, "sink")
    (mirror,) = _fixtures(layout, "mirror")
    low, high = FP_FIXTURE_HEIGHTS["mirror"]

    assert sink.contains(mirror)
    # Flat on the wall, along the whole counter.
    assert min(mirror.size) <= 2 and max(mirror.size) >= max(sink.size) - 4
    assert low > FP_FIXTURE_HEIGHTS["sink"][1]
    assert low < map_data.FP_EYE_HEIGHT < high


def _feet(map_data_) -> list[pygame.Rect]:
    return [pygame.Rect(f.rect) for f in map_data_.fixtures if f.kind == "partition_foot"]


@pytest.mark.parametrize("layout", LAYOUTS, ids=LAYOUT_IDS)
def test_partitions_stand_on_one_foot_per_divider(layout) -> None:
    feet = _feet(layout.map)
    cubicles = len(layout.map.stalls) + len(_fixtures(layout, "closet_door"))
    partitions = [pygame.Rect(rect) for rect in layout.map.partitions]

    # 0.16 to 2.2 m (R1d-1.2), a foot filling the gap under each.
    assert FP_PARTITION_HEIGHTS == (8, 110)
    assert FP_FIXTURE_HEIGHTS["partition_foot"] == (0, FP_PARTITION_HEIGHTS[0])
    # Stalls side by side share the partition between them and its foot.
    assert len(feet) == len(set(map(tuple, feet))) == cubicles + 1
    for foot in feet:
        assert any(partition.contains(foot) for partition in partitions)
        # At the front end, where the door side is.
        doors = [pygame.Rect(stall.door_rect) for stall in layout.map.stalls]
        doors += _fixtures(layout, "closet_door")
        assert any(_gap(foot, door) <= DOOR_MARGIN for door in doors)


@pytest.mark.parametrize("map_data_", [MENS_RESTROOM_MAP, WOMENS_RESTROOM_MAP], ids=["mens", "womens"])
def test_the_real_restrooms_partitions_stand_on_feet_too(map_data_) -> None:
    feet = _feet(map_data_)
    partitions = [pygame.Rect(rect) for rect in map_data_.partitions]
    game_map = GameMap(map_data_)

    assert len(feet) == len(map_data_.stalls) - 1
    for foot in feet:
        # Where a partition between two stalls meets the stall fronts.
        assert sum(partition.contains(foot) for partition in partitions) == 2
    # Inside the partitions, so nothing blocks anywhere new.
    plain = GameMap(
        replace(
            map_data_,
            fixtures=tuple(f for f in map_data_.fixtures if f.kind != "partition_foot"),
        )
    )
    for x in range(60, 740, 6):
        for y in range(60, 540, 6):
            body = pygame.Rect(x, y, 24, 24)
            assert game_map.blocks(body) == plain.blocks(body)


def test_v5s_screen_wall_stops_short_of_the_ceiling_and_meets_the_wall() -> None:
    layout = LAYOUTS_BY_NAME["V5"]
    (screen,) = _fixtures(layout, "screen_wall")
    room = pygame.Rect(layout.room)
    low, high = FP_FIXTURE_HEIGHTS["screen_wall"]

    assert (low, high) == (0, 120)
    assert high < map_data.FP_CEILING_HEIGHT
    assert screen.left == room.left
    assert GameMap(layout.map).blocks(screen)
    kinds = {
        segment.kind
        for segment in GameMap(layout.map).render_segments()
        if pygame.Rect(screen).inflate(2, 2).collidepoint(segment.a)
        and pygame.Rect(screen).inflate(2, 2).collidepoint(segment.b)
    }
    assert kinds == {"fixture"}



# --- R1d-1.3 ----------------------------------------------------------------------------


def _facing_the_door(config) -> float:
    """The yaw of someone in the stall looking at its door."""
    return 90.0 if config.inward_direction == (0, -1) else 180.0


def _against_the_toilet(config, body) -> list[pygame.Rect]:
    """Every place a ``body`` (across, front to back) facing the door can
    stand against the toilet's front, inside the stall, from one side of
    the toilet to the other."""
    across, depth = body
    toilet = pygame.Rect(config.toilet_rect)
    interior = pygame.Rect(config.interior_rect)
    bodies = []
    if config.inward_direction == (0, -1):  # against the top wall
        for x in range(toilet.left - across + 1, toilet.right):
            bodies.append(pygame.Rect(x, toilet.bottom, across, depth))
    else:  # against the right wall
        for y in range(toilet.top - across + 1, toilet.bottom):
            bodies.append(pygame.Rect(toilet.left - depth, y, depth, across))
    return [rect for rect in bodies if interior.contains(rect)]


def _person_at_the_toilet(config, body) -> pygame.Rect:
    """A person's ``body`` facing the door, centred on the NPC's use point."""
    across, depth = body
    size = (across, depth) if config.inward_direction == (0, -1) else (depth, across)
    rect = pygame.Rect((0, 0), size)
    rect.center = config.npc_use_point
    return rect


def _door_hits(layout_map, config, body) -> bool:
    stall = StallManager.from_map_data(layout_map).stalls[config.stall_id]
    return any(stall.door.intersects_rect(body, angle_deg=angle) for angle in range(91))


@pytest.mark.parametrize("layout", LAYOUTS, ids=LAYOUT_IDS)
def test_the_toilet_stands_in_the_middle_of_its_stall(layout) -> None:
    for config in layout.map.stalls:
        toilet = pygame.Rect(config.toilet_rect)
        interior = pygame.Rect(config.interior_rect)
        if config.inward_direction == (0, -1):
            assert abs(toilet.centerx - interior.centerx) <= 1
            assert toilet.top == interior.top
        else:
            assert abs(toilet.centery - interior.centery) <= 1
            assert toilet.right == interior.right
        # Whoever uses it stands right in front of it (R1d-3a: an NPC with
        # a person's body, boy or girl, facing the door).
        for body in BODIES.values():
            use = _person_at_the_toilet(config, body)
            assert not use.colliderect(toilet) and _gap(use, toilet) <= 2


@pytest.mark.parametrize("gender", ["male", "female"])
@pytest.mark.parametrize("layout", LAYOUTS, ids=LAYOUT_IDS)
def test_standing_against_the_toilet_is_clear_of_the_door(layout, gender) -> None:
    """Boys and girls alike (the stalls are the same depth for both)."""
    for config in layout.map.stalls:
        bodies = _against_the_toilet(config, BODIES[gender])
        assert len(bodies) >= 20
        for body in bodies:
            assert not _door_hits(layout.map, config, body), (config.stall_id, body)


def test_the_stalls_are_no_deeper_than_that_needs(monkeypatch) -> None:
    """2 px (4 cm) shallower, the door would hit someone at the toilet
    (a girl: her body is the deeper one)."""
    import layout_prototypes

    depth = layout_prototypes.STALL_DEPTH - 2
    monkeypatch.setattr(layout_prototypes, "STALL_DEPTH", depth)
    monkeypatch.setattr(layout_prototypes, "STALL_ZONE", depth + layout_prototypes.PARTITION)
    for build in (layout_prototypes._v1, layout_prototypes._v4):
        shallow = build()
        config = shallow.map.stalls[0]
        assert any(
            _door_hits(shallow.map, config, body)
            for body in _against_the_toilet(config, BODIES["female"])
        )


@pytest.mark.parametrize("gender", ["male", "female"])
@pytest.mark.parametrize("layout", LAYOUTS, ids=LAYOUT_IDS)
def test_the_door_shuts_with_the_player_at_either_end_of_the_toilet(layout, gender) -> None:
    manager, scene = _start(layout)
    player = manager.player
    for config in layout.map.stalls:
        stall = scene.stall_manager.stalls[config.stall_id]
        places = _against_the_toilet(config, BODIES[gender])
        for body in (places[0], places[-1]):
            stall.door.snap_open()
            player.yaw_deg = _facing_the_door(config)
            player.set_body(BODIES[gender])
            player.position.update(body.x, body.y)
            _run(manager, 3.0)
            assert player.rect == body
            assert stall.door.is_fully_closed, (config.stall_id, body)


# --- R1d-1.4: a body the shape of a person ---------------------------------------------


@pytest.mark.parametrize("gender", ["male", "female"])
def test_in_a_layout_the_player_has_a_persons_body_turned_the_way_they_face(gender) -> None:
    manager, scene = _start(LAYOUTS_BY_NAME["V4"])
    manager.start_game(gender)
    player = manager.player
    across, depth = BODIES[gender]
    assert player.yaw_deg == -90.0
    assert player.rect.size == (across, depth)

    centre = player.rect.center
    for yaw, size in ((0.0, (depth, across)), (90.0, (across, depth)), (180.0, (depth, across))):
        player.yaw_deg = yaw
        _run(manager, 1 / 60)
        assert player.rect.size == size, yaw
        # It turns about its centre.
        assert abs(player.rect.centerx - centre[0]) <= 1
        assert abs(player.rect.centery - centre[1]) <= 1


def test_the_body_does_not_flip_back_and_forth_near_a_diagonal() -> None:
    manager, _ = _start(LAYOUTS_BY_NAME["V4"])
    player = manager.player
    across, depth = BODIES["male"]
    player.yaw_deg = -50.0  # past the diagonal, within the margin
    _run(manager, 1 / 60)
    assert player.rect.size == (across, depth)
    player.yaw_deg = -30.0
    _run(manager, 1 / 60)
    assert player.rect.size == (depth, across)
    player.yaw_deg = -50.0
    _run(manager, 1 / 60)
    assert player.rect.size == (depth, across)


def test_the_body_waits_to_turn_where_it_would_hit_a_wall() -> None:
    layout = LAYOUTS_BY_NAME["V4"]
    manager, scene = _start(layout)
    player = manager.player
    across, depth = BODIES["male"]
    left, top, _, _ = layout.room
    # Facing up, against the top wall in the open corner (M1b.1: whatever
    # stands there, a window just off the wall or the wall itself).
    player.position.update(left + 80, top + 3)
    while not scene.game_map.blocks(player.rect.move(0, -1)):
        player.position.y -= 1
    _run(manager, 1 / 60)
    assert scene.game_map.blocks(player.rect.move(0, -1))
    player.yaw_deg = 0.0  # turned right: the body would reach into the wall
    _run(manager, 0.2)
    assert player.rect.size == (across, depth)
    # A step away from the wall, and it turns.
    player.position.y += 20
    _run(manager, 1 / 60)
    assert player.rect.size == (depth, across)


def test_the_square_body_comes_back_outside_the_layout() -> None:
    manager, _ = _start(LAYOUTS_BY_NAME["V4"])
    assert manager.player.rect.size == BODIES["male"]
    manager.return_to_hallway()
    assert manager.player.rect.size == (24, 24)

    plain = SceneManager(MapRenderer())
    plain.start_game("male")
    plain.enter_restroom_directly("mens")
    assert plain.player.rect.size == (24, 24)
    plain.player.yaw_deg = 0.0
    _run(plain, 1 / 60)
    assert plain.player.rect.size == (24, 24)



@pytest.mark.parametrize("layout", LAYOUTS, ids=LAYOUT_IDS)
def test_toilets_stand_on_the_floor_with_a_tank_behind(layout) -> None:
    """R1d-1.4: as usual in Taiwan, 0.7 m deep in all with its tank."""
    tanks = _fixtures(layout, "toilet_tank")
    assert len(tanks) == len(layout.map.stalls)
    for config in layout.map.stalls:
        toilet = pygame.Rect(config.toilet_rect)
        assert max(toilet.size) == 35  # 0.7 m out from the wall
        (tank,) = [rect for rect in tanks if toilet.contains(rect)]
        if config.inward_direction == (0, -1):
            assert tank.top == toilet.top and tank.width == toilet.width
        else:
            assert tank.right == toilet.right and tank.height == toilet.height
    assert FP_FIXTURE_HEIGHTS["toilet_tank"][1] > FP_FIXTURE_HEIGHTS["stall"][1]
