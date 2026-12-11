"""R1c: first-person controls: the player's facing, WASD relative to it,
turning (left-button drag, arrow keys), the facing on arrival, running in a
restroom, the view settings (debug keys 8 and 9) and the window's shape."""

import pygame
import pytest

from debug_tools import FRAME_S, DebugTools
from fp_camera import FP_FOV_CHOICES, FP_HORIZON_CHOICES, FP_PITCH_LIMIT_DEG, FirstPersonCamera
from game import MIN_WINDOW_SIZE, aspect_locked_size
from game_map import GameMap
from map_data import HALLWAY_MAP, MENS_RESTROOM_MAP, STALL_WALL_X
from map_renderer import MapRenderer
from player import Player
from scenes import FP_DRAG_DEG_PER_PX, FP_DRAG_MAX_REL_PX, FP_PITCH_DEG_S, GameState, SceneManager


@pytest.fixture(autouse=True)
def initialize_pygame_font() -> None:
    pygame.font.init()


def _keys(**held) -> dict[int, bool]:
    keys = {
        key: False
        for key in (
            pygame.K_a, pygame.K_d, pygame.K_w, pygame.K_s,
            pygame.K_LSHIFT, pygame.K_RSHIFT, pygame.K_LEFT, pygame.K_RIGHT,
            pygame.K_UP, pygame.K_DOWN,
        )
    }
    for name, down in held.items():
        keys[getattr(pygame, f"K_{name}")] = down
    return keys


def _game(where: str = "mens", *, first_person: bool = True) -> SceneManager:
    manager = SceneManager(MapRenderer(), rng_seed=3)
    manager.start_game("male")
    manager.urgency.base_urgency = 0
    if where != "hallway":
        door = next(d for d in HALLWAY_MAP.doors if d.destination == where)
        manager.enter_restroom(door)
    manager.first_person = first_person
    return manager


def _drag(manager: SceneManager, rel_x: int, *, held: bool = True, rel_y: int = 0) -> None:
    manager.handle_event(
        pygame.event.Event(
            pygame.MOUSEMOTION, pos=(600, 300), rel=(rel_x, rel_y),
            buttons=(1 if held else 0, 0, 0),
        )
    )


# --- Moving relative to the facing ----------------------------------------------

COMBOS = ({"w": True}, {"s": True}, {"a": True}, {"d": True}, {"w": True, "d": True},
          {"s": True, "a": True}, {"w": True, "a": True, "s": True})


@pytest.mark.parametrize("held", COMBOS)
def test_facing_up_the_map_moves_exactly_like_the_map_keys(held) -> None:
    game_map = GameMap(MENS_RESTROOM_MAP)
    by_map, by_facing = Player(300, 300), Player(300, 300)

    by_map.update(0.1, _keys(**held), game_map)
    by_facing.update(0.1, _keys(**held), game_map, facing_deg=-90)

    assert by_facing.position == by_map.position


@pytest.mark.parametrize(
    "key, expected",
    [("w", (22, 0)), ("s", (-22, 0)), ("d", (0, 22)), ("a", (0, -22))],
)
def test_keys_move_relative_to_the_facing(key, expected) -> None:
    player = Player(300, 300)

    player.update(0.1, _keys(**{key: True}), GameMap(MENS_RESTROOM_MAP), facing_deg=0)

    assert tuple(player.position - pygame.Vector2(300, 300)) == pytest.approx(expected)


def test_moving_aslant_is_as_fast_as_straight_and_running_is_faster() -> None:
    game_map = GameMap(MENS_RESTROOM_MAP)
    walker, runner = Player(300, 300), Player(300, 300)

    walker.update(0.1, _keys(w=True, d=True), game_map, facing_deg=30)
    runner.update(0.1, _keys(w=True), game_map, running=True, facing_deg=30)

    assert walker.position.distance_to((300, 300)) == pytest.approx(22)
    assert runner.position.distance_to((300, 300)) == pytest.approx(36)


def test_walking_aslant_into_a_wall_slides_along_it() -> None:
    # Right against the stall wall, beside the first and second stalls.
    player = Player(STALL_WALL_X - 24, 213)

    player.update(0.2, _keys(w=True), GameMap(MENS_RESTROOM_MAP), facing_deg=-60)

    assert player.position.x == STALL_WALL_X - 24
    assert player.position.y < 213 - 30


def test_in_first_person_the_restroom_moves_by_the_facing() -> None:
    viewed = _game()
    top_down = _game(first_person=False)
    for manager in (viewed, top_down):
        manager.player.yaw_deg = 0
        start = manager.player.position.copy()
        for _ in range(15):
            manager.update(FRAME_S, _keys(w=True))
        manager.moved = manager.player.position - start

    assert viewed.moved.x > 20 and viewed.moved.y == 0
    assert top_down.moved.x == 0 and top_down.moved.y < -20


def test_the_hallway_moves_by_the_map_even_in_first_person() -> None:
    manager = _game("hallway")
    manager.player.yaw_deg = 0
    start = manager.player.position.copy()

    for _ in range(15):
        manager.update(FRAME_S, _keys(w=True))

    assert manager.player.position.x == start.x
    assert manager.player.position.y < start.y


def test_the_player_can_run_in_a_restroom() -> None:
    walking, running = _game(first_person=False), _game(first_person=False)
    for manager, shift in ((walking, False), (running, True)):
        start = manager.player.position.copy()
        for _ in range(10):
            manager.update(FRAME_S, _keys(w=True, LSHIFT=shift))
        manager.moved = manager.player.position.distance_to(start)

    assert running.moved > walking.moved * 1.5


# --- Turning ---------------------------------------------------------------------


def test_dragging_with_the_left_button_turns() -> None:
    manager = _game()

    _drag(manager, 40)
    assert manager.player.yaw_deg == pytest.approx(-90 + 40 * FP_DRAG_DEG_PER_PX)
    assert manager.player.yaw_deg > -90
    _drag(manager, -40)
    assert manager.player.yaw_deg == pytest.approx(-90)
    _drag(manager, 40, held=False)
    assert manager.player.yaw_deg == pytest.approx(-90)


def test_a_sudden_jump_of_the_pointer_is_ignored() -> None:
    manager = _game()

    # Seen under WSLg: the pointer leaps by hundreds of px in one event.
    _drag(manager, 400)
    _drag(manager, -400)
    _drag(manager, 400)
    assert manager.player.yaw_deg == -90
    _drag(manager, FP_DRAG_MAX_REL_PX)
    assert manager.player.yaw_deg > -90


def test_turning_wraps_round() -> None:
    manager = _game()
    for _ in range(13):
        _drag(manager, 100)  # 325 degrees in all

    assert manager.player.yaw_deg == pytest.approx(-90 + 325 - 360)
    assert -180 <= manager.player.yaw_deg < 180


@pytest.mark.parametrize("why", ["top-down", "hallway", "paused", "transition"])
def test_no_turning_when_not_playing_in_first_person(why) -> None:
    manager = _game(
        "hallway" if why == "hallway" else "mens", first_person=why != "top-down"
    )
    if why == "paused":
        manager.state = GameState.PAUSED
    if why == "transition":
        manager.transition = object()

    _drag(manager, 40)
    manager.turn_view(1.0, _keys(RIGHT=True))

    assert manager.player.yaw_deg == -90


def test_turning_alone_adds_no_urgency() -> None:
    still, turning = _game(), _game()
    for _ in range(3 * 60):
        turning.turn_view(FRAME_S, _keys(LEFT=True))
        _drag(turning, 20)
        for manager in (still, turning):
            manager.update(FRAME_S, _keys())

    assert turning.player.yaw_deg != still.player.yaw_deg
    assert turning.urgency.base_urgency == still.urgency.base_urgency
    assert turning.urgency.temporary_urgency == still.urgency.temporary_urgency


def test_arriving_in_a_restroom_faces_the_way_its_door_says() -> None:
    manager = _game()
    door = next(d for d in HALLWAY_MAP.doors if d.destination == "mens")
    _drag(manager, 100)
    assert manager.player.yaw_deg != door.arrival_yaw_deg

    manager.return_to_hallway()
    manager.enter_restroom(door)

    assert manager.player.yaw_deg == door.arrival_yaw_deg == -90


# --- Looking up and down (M1a) ----------------------------------------------------


def test_dragging_up_and_down_looks_up_and_down_as_far_as_the_limit() -> None:
    manager = _game()
    assert manager.player.pitch_deg == 0

    _drag(manager, 0, rel_y=-40)  # the pointer goes up: look up
    assert manager.player.pitch_deg == pytest.approx(40 * FP_DRAG_DEG_PER_PX)
    _drag(manager, 0, rel_y=80)
    assert manager.player.pitch_deg == pytest.approx(-40 * FP_DRAG_DEG_PER_PX)
    _drag(manager, 0, rel_y=40, held=False)
    assert manager.player.pitch_deg == pytest.approx(-40 * FP_DRAG_DEG_PER_PX)
    for _ in range(10):
        _drag(manager, 0, rel_y=100)
    assert manager.player.pitch_deg == -FP_PITCH_LIMIT_DEG
    for _ in range(20):
        _drag(manager, 0, rel_y=-100)
    assert manager.player.pitch_deg == FP_PITCH_LIMIT_DEG
    # A leap of the pointer up or down is a glitch too (and turns nothing).
    _drag(manager, 10, rel_y=400)
    assert manager.player.pitch_deg == FP_PITCH_LIMIT_DEG
    assert manager.player.yaw_deg == -90


def test_the_up_and_down_keys_look_up_and_down() -> None:
    manager = _game()

    manager.turn_view(0.1, _keys(UP=True))
    assert manager.player.pitch_deg == pytest.approx(0.1 * FP_PITCH_DEG_S)
    manager.turn_view(0.3, _keys(DOWN=True))
    assert manager.player.pitch_deg == pytest.approx(-0.2 * FP_PITCH_DEG_S)
    manager.turn_view(5.0, _keys(DOWN=True))
    assert manager.player.pitch_deg == -FP_PITCH_LIMIT_DEG


@pytest.mark.parametrize("why", ["top-down", "hallway", "paused", "transition"])
def test_no_looking_up_or_down_when_not_playing_in_first_person(why) -> None:
    manager = _game(
        "hallway" if why == "hallway" else "mens", first_person=why != "top-down"
    )
    if why == "paused":
        manager.state = GameState.PAUSED
    if why == "transition":
        manager.transition = object()

    _drag(manager, 0, rel_y=-40)
    manager.turn_view(1.0, _keys(UP=True))

    assert manager.player.pitch_deg == 0


def test_walking_into_a_restroom_looks_straight_ahead() -> None:
    manager = _game()
    door = next(d for d in HALLWAY_MAP.doors if d.destination == "mens")
    _drag(manager, 0, rel_y=60)
    assert manager.player.pitch_deg != 0

    manager.return_to_hallway()
    manager.enter_restroom(door)

    assert manager.player.pitch_deg == 0


def test_looking_up_lowers_the_horizon_and_looking_down_raises_it() -> None:
    level = FirstPersonCamera((0, 0), horizon=0.42)
    up = FirstPersonCamera((0, 0), horizon=0.42, pitch_deg=20)
    down = FirstPersonCamera((0, 0), horizon=0.42, pitch_deg=-20)

    assert level.horizon_row(180) == pytest.approx(180 * 0.42)
    assert up.horizon_row(180) - level.horizon_row(180) == pytest.approx(level.focal * 0.36397, rel=1e-4)
    assert level.horizon_row(180) - down.horizon_row(180) == pytest.approx(level.focal * 0.36397, rel=1e-4)


def test_looking_down_shows_the_floor_in_front() -> None:
    manager = _game()
    player = manager.player
    # As test_a_higher_horizon_shows_more_floor: facing the top wall, 226
    # px off, its foot about 81 rows under the horizon.
    player.position.update(300 - player.width // 2, 300 - player.height // 2)
    surface = pygame.Surface((1280, 720))
    manager.fp_fov_deg = 70.0
    manager.fp_horizon = 0.5
    seen = {}
    for pitch in (0.0, -20.0):
        player.pitch_deg = pitch
        manager.render(surface)
        renderer = manager.fp_renderer
        horizon = round(manager.current_scene.fp_camera().horizon_row(180))
        floor = renderer._backgrounds[horizon]
        seen[pitch] = renderer.view.get_at((160, 160)) == floor.get_at((160, 160))

    assert seen == {0.0: False, -20.0: True}


# --- View settings and the window ------------------------------------------------


def test_keys_8_and_9_go_round_the_view_settings() -> None:
    manager = _game()
    tools = DebugTools()

    # R1c.1: the user's choice is the default.
    assert (manager.fp_fov_deg, manager.fp_horizon) == (80.0, 0.42)
    fovs = [manager.fp_fov_deg]
    horizons = [manager.fp_horizon]
    for _ in range(3):
        assert tools.handle_key(pygame.K_8, manager)
        assert tools.handle_key(pygame.K_9, manager)
        fovs.append(manager.fp_fov_deg)
        horizons.append(manager.fp_horizon)

    def round_from(choices, first):
        start = choices.index(first)
        return [choices[(start + step) % len(choices)] for step in range(len(choices) + 1)]

    assert fovs == round_from(FP_FOV_CHOICES, 80.0)
    assert horizons == round_from(FP_HORIZON_CHOICES, 0.42)


def test_a_higher_horizon_shows_more_floor() -> None:
    manager = _game()
    player = manager.player
    # Facing the top wall, 226 px off: its foot is at about the horizon
    # row + 81 of the 180 rows.
    player.position.update(300 - player.width // 2, 300 - player.height // 2)
    surface = pygame.Surface((1280, 720))
    seen = {}
    manager.fp_fov_deg = 70.0  # the view the rows above were worked out for
    for horizon in (0.5, 0.35):
        manager.fp_horizon = horizon
        manager.render(surface)
        renderer = manager.fp_renderer
        floor = renderer._backgrounds[round(180 * horizon)]
        seen[horizon] = renderer.view.get_at((160, 160)) == floor.get_at((160, 160))

    assert seen == {0.5: False, 0.35: True}


@pytest.mark.parametrize(
    "size, before, expected",
    [
        ((1600, 720), (1280, 720), (1600, 900)),   # wider: height follows
        ((1280, 900), (1280, 720), (1600, 900)),   # taller: width follows
        ((1500, 1000), (1280, 720), (1778, 1000)), # height changed more
        ((1280, 720), (1280, 720), (1280, 720)),
        ((200, 100), (1280, 720), MIN_WINDOW_SIZE),
    ],
)
def test_the_window_is_brought_to_16_by_9(size, before, expected) -> None:
    assert aspect_locked_size(size, before) == expected
