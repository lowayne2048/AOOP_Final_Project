import pygame
import pytest

from camera import Camera
from game_map import GameMap
from map_data import HALLWAY_MAP
from map_renderer import MapRenderer
from player import Player
from scenes import HallwayScene, RestroomScene, SceneManager, StartScene


@pytest.fixture(autouse=True)
def initialize_pygame_font() -> None:
    pygame.font.init()


def create_scene_manager() -> SceneManager:
    return SceneManager(MapRenderer())


def test_character_selection_sets_gender_and_starting_class() -> None:
    manager = create_scene_manager()

    manager.start_game("male")
    assert manager.player is not None
    assert manager.player.gender == "male"
    assert manager.player.class_number == 6
    assert manager.player.classroom == "6班"
    assert isinstance(manager.current_scene, HallwayScene)

    manager.start_game("female")
    assert manager.player is not None
    assert manager.player.gender == "female"
    assert manager.player.class_number == 1
    assert manager.player.classroom == "1班"


def test_start_scene_buttons_select_the_matching_character() -> None:
    manager = create_scene_manager()
    start_scene = manager.current_scene
    assert isinstance(start_scene, StartScene)

    button = start_scene.buttons["female"]
    event = pygame.event.Event(
        pygame.MOUSEBUTTONDOWN,
        {"button": 1, "pos": button.center},
    )
    manager.handle_event(event)

    assert manager.player is not None
    assert manager.player.gender == "female"
    assert manager.player.class_number == 1


def test_classroom_spawn_positions_match_selected_classes() -> None:
    manager = create_scene_manager()

    manager.start_game("male")
    assert manager.player is not None
    assert manager.player.position.x == 2628

    manager.start_game("female")
    assert manager.player is not None
    assert manager.player.position.x == 548


def test_camera_stays_inside_world_at_both_ends() -> None:
    camera = Camera(world_width=3200, viewport_width=1280)

    camera.center_on(-500)
    assert camera.x == 0

    camera.follow(3200, 1)
    assert camera.x == camera.max_x == 1920


def test_player_cannot_leave_hallway_world_bounds() -> None:
    player = Player(x=0, y=526)
    game_map = GameMap(HALLWAY_MAP)

    player.move(pygame.Vector2(-1, 0), 2, game_map)

    assert player.rect.left == 0
    assert HALLWAY_MAP.walkable_bounds[0] <= player.rect.left


def test_hallway_controls_ignore_vertical_input_and_support_running() -> None:
    player = Player(x=100, y=526)
    keys = {
        pygame.K_d: True,
        pygame.K_a: False,
        pygame.K_w: True,
        pygame.K_s: False,
        pygame.K_LSHIFT: False,
        pygame.K_RSHIFT: False,
    }

    player.update(0.5, keys, GameMap(HALLWAY_MAP), horizontal_only=True)
    assert player.position.x == pytest.approx(210)
    assert player.position.y == 526

    keys[pygame.K_LSHIFT] = True
    player.update(0.5, keys, GameMap(HALLWAY_MAP), horizontal_only=True, running=True)
    assert player.position.x == pytest.approx(390)
    assert player.position.y == 526


@pytest.mark.parametrize(("gender", "class_number"), [("male", 6), ("female", 1)])
def test_restroom_transition_preserves_player_identity_and_return_position(
    gender: str,
    class_number: int,
) -> None:
    manager = create_scene_manager()
    manager.start_game(gender)
    assert manager.player is not None
    hallway_position = manager.player.position.copy()

    manager.enter_restroom(HALLWAY_MAP.doors[0])

    assert isinstance(manager.current_scene, RestroomScene)
    assert manager.player.gender == gender
    assert manager.player.class_number == class_number
    manager.handle_event(pygame.event.Event(pygame.KEYDOWN, {"key": pygame.K_e}))

    assert isinstance(manager.current_scene, HallwayScene)
    assert manager.player.position == hallway_position
    assert manager.player.gender == gender
    assert manager.player.class_number == class_number
