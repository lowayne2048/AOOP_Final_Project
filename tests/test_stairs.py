"""M2a: the big map's stairs, walked: the three floors' staircases one over
the other, the steps under the player setting how high they are, on to the
next floor halfway up (or down) without a scene change, the view tilting by
itself along the stairs, the eyes and the walls following the player up and
down, and the floor's edge hiding what is below it."""

import math

import pygame
import pytest

import walk_grid
from floor_plan import FLIGHT, LANDING, STAIR_WALL, TREAD, floor_plan
from fp_camera import FirstPersonCamera, project
import fp_renderer
from fp_renderer import WALL_COLORS, FirstPersonRenderer
from game_map import GameMap
from layout_prototypes import BODIES
from map_data import FLOORS, FP_EYE_HEIGHT, FP_FIXTURE_HEIGHTS, FP_FLOOR_HEIGHT, FP_RISER, restroom_id
from map_renderer import MapRenderer
from scenes import STAIR_PITCH_DEG, FloorScene, GameState, SceneManager
from stall_manager import StallManager
from walk_grid import Obstacles, WalkGrid, find_path, smooth

FRAME_S = 1 / 60
KEYS = {key: False for key in (pygame.K_w, pygame.K_a, pygame.K_s, pygame.K_d, pygame.K_LSHIFT, pygame.K_RSHIFT)}


@pytest.fixture(autouse=True)
def initialize_pygame_font() -> None:
    pygame.font.init()


def _game(gender: str = "male") -> SceneManager:
    manager = SceneManager(MapRenderer(), floor_plan=floor_plan(2))
    manager.first_person = True
    manager.urgency_frozen = True
    manager.start_game(gender)
    return manager


class _Stairs:
    """Where things are in the left staircase (the same on every floor)."""

    def __init__(self) -> None:
        x, top, width, depth = floor_plan(2).stairwells[0]
        self.up_x = x + FLIGHT / 2
        self.down_x = x + FLIGHT + STAIR_WALL + FLIGHT / 2
        self.back = top + LANDING / 2  # the landing at the back
        self.front = top + depth - LANDING / 2  # the landing at the hallway
        self.flights = (top + LANDING, top + depth - LANDING)
        self.hallway = top + depth + 14 + 75


STAIRS = _Stairs()


def _put(manager: SceneManager, point) -> None:
    player = manager.player
    player.position.update(point[0] - player.width / 2, point[1] - player.height / 2)


def _walk(manager: SceneManager, targets, eyes: list[float] | None = None) -> list[tuple[int, float]]:
    """Walk to each target in turn; each frame's (floor, elevation) (and,
    into ``eyes``, how high the eyes are over the ground floor's floor)."""
    scene = manager.current_scene
    player = manager.player
    seen = []
    for target in targets:
        for _ in range(60 * 30):
            towards = pygame.Vector2(target) - pygame.Vector2(player.rect.center)
            if towards.length() < 3:
                break
            player.yaw_deg = math.degrees(math.atan2(towards.y, towards.x))
            manager.update(FRAME_S, {**KEYS, pygame.K_w: True})
            seen.append((scene.floor, scene.elevation))
            if eyes is not None:
                eyes.append(scene.floor * FP_FLOOR_HEIGHT + scene.fp_camera().eye_height)
        else:
            pytest.fail(f"stuck on the way to {target} at {player.rect.center}")
    return seen


def _height(entry: tuple[int, float]) -> float:
    floor, elevation = entry
    return floor * FP_FLOOR_HEIGHT + elevation


# --- The staircases ------------------------------------------------------------------


def test_the_staircases_stand_one_over_the_other_and_have_no_gaps() -> None:
    plans = {floor: floor_plan(floor) for floor in FLOORS}
    assert len({plan.stairwells for plan in plans.values()}) == 1
    x, top, width, depth = plans[2].stairwells[0]
    flights_top, flights_bottom = STAIRS.flights
    for floor, plan in plans.items():
        rects = [pygame.Rect(step.rect) for step in plan.map.steps]
        game_map = GameMap(plan.map, StallManager(plan.location_id, plan.map.stalls, any_restroom=True))
        for py in range(top + 6, flights_bottom, 3):
            for px in (STAIRS.up_x, STAIRS.down_x):
                walled = (
                    flights_top <= py + 6
                    and ((px == STAIRS.up_x and floor == max(FLOORS)) or (px == STAIRS.down_x and floor == min(FLOORS)))
                )
                if walled:
                    continue
                assert any(rect.collidepoint(px, py) for rect in rects), (floor, px, py)
                body = pygame.Rect(0, 0, 20, 10)
                body.center = (px, py)
                assert not game_map.blocks(body), (floor, px, py)  # steps are walked on
    assert FP_RISER == 7.5 and round(TREAD, 1) == 13.5  # 15 cm risers, 27 cm treads


# --- Up and down ---------------------------------------------------------------------


def test_walking_up_the_stairs_goes_on_to_the_floor_above() -> None:
    manager = _game()
    scene = manager.current_scene
    assert isinstance(scene, FloorScene)
    _put(manager, (STAIRS.up_x, STAIRS.hallway))
    seen = _walk(manager, [
        (STAIRS.up_x, STAIRS.front),
        (STAIRS.up_x, STAIRS.back),  # up the left flight to the landing
        (STAIRS.down_x, STAIRS.back),  # across it
        (STAIRS.down_x, STAIRS.front),  # up the next floor's right flight
        (STAIRS.down_x, STAIRS.hallway),
    ])
    assert (scene.floor, scene.elevation) == (3, 0.0)
    assert manager.floor == 3 and manager.player_location() == "floor-3F"
    heights = [_height(entry) for entry in seen]
    assert max(heights) == 3 * FP_FLOOR_HEIGHT
    # Up a riser at a time, never down, never a jump.
    steps = [b - a for a, b in zip(heights, heights[1:])]
    assert all(0 <= step <= FP_RISER for step in steps)
    assert sum(1 for a, b in zip(seen, seen[1:]) if a[0] != b[0]) == 1
    # Halfway up, on the landing, on the left: still this floor.
    assert (2, FP_FLOOR_HEIGHT / 2) in seen


def test_walking_down_the_stairs_goes_on_to_the_floor_below() -> None:
    manager = _game()
    scene = manager.current_scene
    _put(manager, (STAIRS.down_x, STAIRS.hallway))
    seen = _walk(manager, [
        (STAIRS.down_x, STAIRS.front),
        (STAIRS.down_x, STAIRS.back),  # down the right flight
        (STAIRS.up_x, STAIRS.back),
        (STAIRS.up_x, STAIRS.front),  # down the floor below's left flight
        (STAIRS.up_x, STAIRS.hallway),
    ])
    assert (scene.floor, scene.elevation) == (1, 0.0)
    heights = [_height(entry) for entry in seen]
    steps = [b - a for a, b in zip(heights, heights[1:])]
    assert all(-FP_RISER <= step <= 0 for step in steps)
    assert min(heights) == FP_FLOOR_HEIGHT
    # On the landing: the right side is the upper floor's, the left side the lower one's.
    assert (2, -FP_FLOOR_HEIGHT / 2) in seen and (1, FP_FLOOR_HEIGHT / 2) in seen


def test_the_top_and_bottom_floors_have_no_stairs_beyond() -> None:
    manager = _game()
    scene = manager.current_scene
    _put(manager, (STAIRS.up_x, STAIRS.hallway))
    _walk(manager, [(STAIRS.up_x, STAIRS.front), (STAIRS.up_x, STAIRS.back), (STAIRS.down_x, STAIRS.back),
                    (STAIRS.down_x, STAIRS.front)])
    assert scene.floor == 3
    # 3F: the left flight up is walled.
    player = manager.player
    _walk(manager, [(STAIRS.up_x, STAIRS.front)])
    start = player.rect.center
    for _ in range(60):
        player.yaw_deg = -90.0
        manager.update(FRAME_S, {**KEYS, pygame.K_w: True})
    assert player.rect.bottom >= STAIRS.flights[1] - 1 and scene.elevation == 0.0
    assert player.rect.center[0] == start[0]


def test_going_up_a_floor_to_a_restroom_there_and_using_it_wins(monkeypatch) -> None:
    monkeypatch.setattr(walk_grid, "MAX_EXPANSIONS", 1_000_000)
    manager = _game("male")
    scene = manager.current_scene
    _put(manager, (STAIRS.up_x, STAIRS.hallway))
    _walk(manager, [(STAIRS.up_x, STAIRS.front), (STAIRS.up_x, STAIRS.back), (STAIRS.down_x, STAIRS.back),
                    (STAIRS.down_x, STAIRS.front), (STAIRS.down_x, STAIRS.hallway)])
    assert scene.floor == 3
    data = scene.plan.map
    walls = [pygame.Rect(r) for r in (*data.walls, *data.partitions, *(f.rect for f in data.fixtures))]
    grid = WalkGrid(pygame.Rect(data.walkable_bounds), BODIES["male"], walls)
    stall_id = f"{restroom_id('mens', 3)}-2"
    stall = next(s for s in data.stalls if s.stall_id == stall_id)
    start = manager.player.rect.center
    path = smooth(Obstacles(grid), start, find_path(Obstacles(grid), start, stall.interaction_point))
    _walk(manager, [*path, stall.inside_interaction_point, stall.npc_use_point])
    assert scene.current_stall() is scene.stall_manager.stalls[stall_id]
    for _ in range(3 * 60):
        manager.update(FRAME_S, KEYS)
    for key in (pygame.K_l, pygame.K_e):
        manager.handle_event(pygame.event.Event(pygame.KEYDOWN, key=key))
    assert manager.state is GameState.SUCCESS


# --- The view ------------------------------------------------------------------------


def _stand(manager: SceneManager, point, yaw: float, seconds: float) -> None:
    _put(manager, point)
    manager.player.yaw_deg = yaw
    for _ in range(round(seconds * 60)):
        manager.update(FRAME_S, KEYS)


def test_on_the_stairs_the_view_tilts_along_half_their_slope() -> None:
    # The user: on stairs of slope A, one looks along A / 2.
    assert math.tan(math.radians(STAIR_PITCH_DEG)) == pytest.approx(0.5 * 15 / 27)
    manager = _game()
    player = manager.player
    middle = sum(STAIRS.flights) / 2
    _stand(manager, (STAIRS.up_x, middle), -90.0, 1.0)  # facing up the flight
    assert player.pitch_deg == pytest.approx(STAIR_PITCH_DEG)
    _stand(manager, (STAIRS.up_x, middle), 90.0, 1.0)  # facing down it
    assert player.pitch_deg == pytest.approx(-STAIR_PITCH_DEG)
    _stand(manager, (STAIRS.up_x, middle), 0.0, 1.0)  # across it
    assert player.pitch_deg == pytest.approx(0.0, abs=1e-6)
    _stand(manager, (STAIRS.down_x, middle), -90.0, 1.0)  # down the right flight
    assert player.pitch_deg == pytest.approx(-STAIR_PITCH_DEG)
    _stand(manager, (STAIRS.up_x, STAIRS.hallway), -90.0, 1.0)  # off the stairs: level
    assert player.pitch_deg == 0.0


def test_a_tilt_by_the_player_holds_for_a_while() -> None:
    manager = _game()
    player = manager.player
    middle = sum(STAIRS.flights) / 2
    _stand(manager, (STAIRS.up_x, middle), -90.0, 1.0)
    manager._tilt(-20.0)
    tilted = player.pitch_deg
    for _ in range(60):
        manager.update(FRAME_S, KEYS)
    assert player.pitch_deg == tilted
    for _ in range(90):
        manager.update(FRAME_S, KEYS)
    assert player.pitch_deg == pytest.approx(STAIR_PITCH_DEG)
    # Off the stairs, a tilt of the player's own is left alone.
    _stand(manager, (STAIRS.up_x, STAIRS.hallway), -90.0, 2.0)
    manager._tilt(-10.0)
    for _ in range(4 * 60):
        manager.update(FRAME_S, KEYS)
    assert player.pitch_deg == -10.0


def test_the_eyes_follow_the_steps() -> None:
    manager = _game()
    scene = manager.current_scene
    _stand(manager, (STAIRS.up_x, STAIRS.back), -90.0, 1.0)
    assert scene.elevation == FP_FLOOR_HEIGHT / 2
    assert scene.fp_camera().eye_height == pytest.approx(FP_EYE_HEIGHT + FP_FLOOR_HEIGHT / 2)


def test_the_eyes_go_on_smoothly_to_the_next_floor() -> None:
    manager = _game()
    _put(manager, (STAIRS.up_x, STAIRS.hallway))
    eyes: list[float] = []
    _walk(manager, [
        (STAIRS.up_x, STAIRS.back),
        (STAIRS.down_x, STAIRS.back),  # on to the floor above here
        (STAIRS.down_x, STAIRS.hallway),
    ], eyes)
    assert max(eyes) == pytest.approx(3 * FP_FLOOR_HEIGHT + FP_EYE_HEIGHT, abs=0.5)
    assert all(abs(b - a) <= FP_RISER for a, b in zip(eyes, eyes[1:]))


def test_up_on_the_landing_the_walls_reach_over_the_eyes() -> None:
    # Halfway up the eyes are over the floor's ceiling: the walls go on up.
    plan = floor_plan(2)
    game_map = GameMap(plan.map, StallManager(plan.location_id, plan.map.stalls, any_restroom=True))
    camera = FirstPersonCamera(
        (STAIRS.up_x + 40, STAIRS.back + 10), -90, eye_height=FP_EYE_HEIGHT + FP_FLOOR_HEIGHT / 2
    )
    renderer = FirstPersonRenderer()
    renderer.draw(pygame.Surface((1280, 720)), game_map, camera)
    horizon = int(camera.horizon_row(180))
    for row in (horizon - 20, horizon, horizon + 20):
        r, g, b = tuple(renderer.view.get_at((160, row)))[:3]
        assert (r, g, b) != tuple(renderer._backgrounds[round(camera.horizon_row(180))].get_at((160, row)))[:3]


def test_the_floor_edge_hides_the_way_down() -> None:
    # From the hallway landing, looking down the way down: past the floor's
    # edge only what is above its line is seen; below it, the floor.
    plan = floor_plan(2)
    game_map = GameMap(plan.map, StallManager(plan.location_id, plan.map.stalls, any_restroom=True))
    camera = FirstPersonCamera((STAIRS.down_x, STAIRS.hallway), -90)
    renderer = FirstPersonRenderer()
    renderer.draw(pygame.Surface((1280, 720)), game_map, camera)
    view = renderer.view
    background = renderer._backgrounds[round(camera.horizon_row(180))]
    depth = camera.position[1] - STAIRS.flights[1]
    edge_row = camera.horizon_row(180) + FP_EYE_HEIGHT * camera.focal / depth
    below = range(int(edge_row) + 2, 180)
    assert len(below) >= 5  # the edge is in the view
    assert all(view.get_at((160, row)) == background.get_at((160, row)) for row in below)
    above = range(int(camera.horizon_row(180)) + 1, int(edge_row) - 1)
    assert any(view.get_at((160, row)) != background.get_at((160, row)) for row in above)


def test_looking_down_the_way_down_shows_no_floor_through_it() -> None:
    # Over the floor's edge, looking down: the steps, the landing's top and
    # the walls round the way down fill the view, with no seam by a wall
    # (no floor seen where there is none).
    plan = floor_plan(2)
    game_map = GameMap(plan.map, StallManager(plan.location_id, plan.map.stalls, any_restroom=True))
    camera = FirstPersonCamera((STAIRS.down_x - 10, STAIRS.flights[1] + 30), -90, pitch_deg=-25)
    renderer = FirstPersonRenderer()
    renderer.draw(pygame.Surface((1280, 720)), game_map, camera)
    view = renderer.view
    background = renderer._backgrounds[round(camera.horizon_row(180))]
    floor_seen = [
        (column, row)
        for column in range(view.get_width())
        for row in range(view.get_height())
        if view.get_at((column, row)) == background.get_at((column, row))
    ]
    assert floor_seen == []


@pytest.mark.parametrize("yaw", [-60.0, -81.1, -100.0, -120.0])
@pytest.mark.parametrize("pitch", [-10.0, -22.8])
def test_what_is_below_the_floor_is_seen_only_through_the_way_down(monkeypatch, yaw, pitch) -> None:
    # The user saw the landing below and a wall under it through the floor
    # by the flight up: from the hallway, a ray that meets anything below
    # the floor goes through the floor in the way down (its flight and the
    # landing at its end), nowhere else.
    below = [kind for kind, (_, high) in FP_FIXTURE_HEIGHTS.items() if high <= 0 and kind != "stair_edge"]
    assert {"pit_wall", "landing_down", "stair_down_1"} <= set(below)
    for kind in below:
        monkeypatch.setitem(fp_renderer.FIXTURE_COLORS, kind, (255, 0, 255))
    plan = floor_plan(2)
    game_map = GameMap(plan.map, StallManager(plan.location_id, plan.map.stalls, any_restroom=True))
    x, top, width, depth = plan.stairwells[0]
    flights_top, flights_bottom = STAIRS.flights
    ways_down = [
        pygame.Rect(x + FLIGHT + STAIR_WALL, top, FLIGHT, flights_bottom - top).inflate(4, 4),
        pygame.Rect(x, top, width, flights_top - top).inflate(4, 4),
    ]
    renderer = FirstPersonRenderer()
    seen = 0
    for spot in ((STAIRS.up_x, STAIRS.hallway), (STAIRS.up_x + 5, flights_bottom + 100), (STAIRS.down_x, STAIRS.hallway)):
        camera = FirstPersonCamera(spot, yaw, pitch_deg=pitch)
        renderer.draw(pygame.Surface((1280, 720)), game_map, camera)
        view = renderer.view
        horizon = camera.horizon_row(view.get_height())
        for column in range(view.get_width()):
            dx, dy = camera.column_direction(column)
            for row in range(view.get_height()):
                r, g, b, _ = view.get_at((column, row))
                if not (r > g + 40 and b > g + 40):
                    continue
                seen += 1
                # (The pixel's near edge: a pixel partly over the way down is.)
                ahead = camera.eye_height * camera.focal / (row + 1 - horizon)
                through = (spot[0] + dx * ahead, spot[1] + dy * ahead)
                assert any(rect.collidepoint(through) for rect in ways_down), (spot, column, row, through)
    assert seen or yaw == -120.0  # the way down is in sight


def test_the_steps_sides_against_the_walls_are_drawn() -> None:
    # A step's side lies on the wall's face: drawn all the same (else the
    # wall shows in bits along the flight).
    plan = floor_plan(2)
    stalls = StallManager(plan.location_id, plan.map.stalls, any_restroom=True)
    game_map = GameMap(plan.map, stalls)
    sideless = GameMap(plan.map, stalls)
    sideless._static_segments = tuple(
        segment
        for segment in game_map.static_render_segments
        if not ((segment.fixture or "").startswith("stair_up") and segment.a[0] == segment.b[0])
    )
    camera = FirstPersonCamera((STAIRS.up_x + 5, STAIRS.flights[1] + 100), -81.1, pitch_deg=-22.8)
    views = []
    for each in (game_map, sideless):
        renderer = FirstPersonRenderer()
        renderer.draw(pygame.Surface((1280, 720)), each, camera)
        views.append(renderer.view)
    sides = sum(
        1
        for column in range(views[0].get_width())
        for row in range(views[0].get_height())
        if views[0].get_at((column, row)) != views[1].get_at((column, row))
    )
    # All of them here, 375 pixels; in bits it was 107.
    assert sides >= 300


@pytest.mark.parametrize(
    "where, elevation, pitch",
    [("down", -FP_FLOOR_HEIGHT / 4, 8.1), ("up", FP_FLOOR_HEIGHT / 4, 5.0), ("up", FP_FLOOR_HEIGHT / 2 - 10, -10.0)],
)
def test_out_of_the_staircase_nothing_goes_past_the_floor_or_the_ceiling(where, elevation, pitch) -> None:
    # The user saw the sky under the parapet from down the stairs: only a
    # staircase's walls go on past the floor and the ceiling. Looking out to
    # the hallway, the sky in each column is between the two.
    plan = floor_plan(2)
    game_map = GameMap(plan.map, StallManager(plan.location_id, plan.map.stalls, any_restroom=True))
    x = STAIRS.down_x if where == "down" else STAIRS.up_x
    camera = FirstPersonCamera(
        (x, sum(STAIRS.flights) / 2), 90.0, pitch_deg=pitch, eye_height=FP_EYE_HEIGHT + elevation
    )
    renderer = FirstPersonRenderer()
    renderer.draw(pygame.Surface((1280, 720)), game_map, camera)
    view = renderer.view
    solid = [s for s in game_map.static_render_segments if s.kind in fp_renderer.FULL_HEIGHT_KINDS]
    projection = project(camera, solid)
    horizon = camera.horizon_row(view.get_height())
    sky = 0
    for column in range(view.get_width()):
        index = projection.segment[column]
        if index < 0 or solid[index].kind != "sky":
            continue
        depth = projection.depth[column]
        top = horizon - (plan.map.ceiling_height - camera.eye_height) * camera.focal / depth
        bottom = horizon + camera.eye_height * camera.focal / depth
        for row in range(view.get_height()):
            if tuple(view.get_at((column, row)))[:3] == WALL_COLORS["sky"]:
                sky += 1
                assert top - 1 <= row <= bottom + 1, (column, row, top, bottom)
    assert sky > 0
