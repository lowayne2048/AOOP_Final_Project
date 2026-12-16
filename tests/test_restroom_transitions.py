"""Tasks 06B and 06B-1: restrooms are entered and left by walking through
the door, behind a short fade."""

import pygame
import pytest

from map_data import HALLWAY_MAP
from map_data import MENS_RESTROOM_MAP
from scenes import HALLWAY_ARRIVAL_GAP, HallwayScene, RestroomScene, SceneManager


@pytest.fixture(autouse=True)
def initialize_pygame_font() -> None:
    pygame.font.init()


def _keys(**held) -> dict[int, bool]:
    keys = {
        key: False
        for key in (
            pygame.K_a,
            pygame.K_d,
            pygame.K_w,
            pygame.K_s,
            pygame.K_LSHIFT,
            pygame.K_RSHIFT,
        )
    }
    for name in held:
        keys[getattr(pygame, f"K_{name}")] = True
    return keys


def _game(gender: str = "male") -> SceneManager:
    manager = SceneManager()
    manager.start_game(gender)
    return manager


def _door(destination: str):
    return next(door for door in HALLWAY_MAP.doors if door.destination == destination)


def _walk(manager: SceneManager, key: str, seconds: float) -> None:
    """Hold a key, stopping as soon as a scene change starts."""
    for _ in range(round(seconds * 60)):
        manager.urgency.base_urgency = 0
        manager.update(1 / 60, _keys(**{key: True}))
        if manager.in_transition:
            return


def _finish_transition(manager: SceneManager) -> None:
    for _ in range(60):
        if not manager.in_transition:
            return
        manager.urgency.base_urgency = 0
        manager.update(1 / 60, _keys())
    raise AssertionError("transition did not finish")


def _press_e(manager: SceneManager) -> None:
    manager.handle_event(pygame.event.Event(pygame.KEYDOWN, {"key": pygame.K_e}))


@pytest.mark.parametrize(
    ("gender", "destination", "key"),
    [("male", "mens", "a"), ("female", "womens", "d")],
)
def test_walking_into_a_restroom_door_enters_it_after_the_fade(
    gender, destination, key
) -> None:
    manager = _game(gender)
    hallway = manager.current_scene
    door = _door(destination)
    left, top, width, height = door.rect
    y = top + height // 2 - 12
    start_x = left + width + 40 if destination == "mens" else left - 24 - 40
    manager.player.position.update(start_x, y)

    _walk(manager, key, 0.5)
    assert manager.in_transition
    assert manager.current_scene is hallway

    _finish_transition(manager)

    assert isinstance(manager.current_scene, RestroomScene)
    assert manager.current_scene.stall_manager.restroom_id == destination
    assert manager.player.position == pygame.Vector2(door.spawn)


def test_the_scene_changes_halfway_through_the_fade() -> None:
    manager = _game()
    door = _door("mens")
    left, top, width, height = door.rect
    manager.player.position.update(left + 10, top + height // 2 - 12)

    manager.update(1 / 60, _keys())
    assert manager.in_transition
    for _ in range(14):
        manager.update(1 / 60, _keys())
    assert isinstance(manager.current_scene, HallwayScene)
    for _ in range(2):
        manager.update(1 / 60, _keys())
    assert isinstance(manager.current_scene, RestroomScene)
    assert manager.in_transition

    _finish_transition(manager)
    assert not manager.in_transition


def test_e_by_a_hallway_door_does_nothing() -> None:
    manager = _game()
    door = _door("mens")
    left, top, width, height = door.rect
    manager.player.position.update(left + width + 6, top + height // 2 - 12)

    _press_e(manager)

    assert isinstance(manager.current_scene, HallwayScene)
    assert not manager.in_transition


@pytest.mark.parametrize("destination", ["mens", "womens"])
def test_leaving_puts_the_player_a_little_away_from_the_door(destination) -> None:
    manager = _game("male" if destination == "mens" else "female")
    door = _door(destination)
    manager.enter_restroom(door)

    manager.return_to_hallway()

    rect = manager.player.rect
    door_rect = pygame.Rect(door.rect)
    assert HALLWAY_ARRIVAL_GAP == 24
    assert rect.centery == door_rect.centery
    if destination == "mens":
        assert rect.left == door_rect.right + 24
    else:
        assert rect.right == door_rect.left - 24
    assert HALLWAY_MAP.walkable_bounds[1] <= rect.top


def test_restroom_spawn_is_a_little_away_from_the_exit() -> None:
    exit_rect = pygame.Rect(MENS_RESTROOM_MAP.doors[0].rect)
    spawn = pygame.Rect(MENS_RESTROOM_MAP.spawn, (24, 24))

    assert exit_rect.top - spawn.bottom == 24


def test_turning_straight_back_after_arriving_does_not_bounce() -> None:
    manager = _game()
    door = _door("mens")
    manager.enter_restroom(door)
    manager.return_to_hallway()
    hallway = manager.current_scene

    # A few steps back towards the door stop short of it.
    _walk(manager, "a", 0.05)
    assert manager.current_scene is hallway
    assert not manager.in_transition
    assert not manager.player.rect.colliderect(door.rect)

    manager.enter_restroom(door)
    restroom = manager.current_scene
    _walk(manager, "s", 0.05)
    assert manager.current_scene is restroom
    assert not manager.in_transition


def test_walking_into_the_restroom_exit_returns_to_the_hallway() -> None:
    manager = _game()
    door = _door("mens")
    manager.enter_restroom(door)
    restroom = manager.current_scene

    _walk(manager, "s", 0.5)
    assert manager.in_transition
    assert manager.current_scene is restroom
    _finish_transition(manager)

    assert isinstance(manager.current_scene, HallwayScene)
    assert manager.player.rect.left == door.rect[0] + door.rect[2] + 24


def test_e_by_the_exit_does_not_leave() -> None:
    manager = _game()
    manager.enter_restroom(_door("mens"))
    restroom = manager.current_scene
    exit_x, exit_y = restroom.game_map.data.doors[0].rect_center
    manager.player.position.update(exit_x - 12, exit_y - 30)

    _press_e(manager)

    assert manager.current_scene is restroom
    assert not manager.in_transition


def test_no_exit_prompt() -> None:
    """(RF-2a: the hallway has no prompts at all; a restroom's are its
    key_hint, as the 3D view shows them.)"""
    manager = _game()
    door = _door("mens")

    manager.enter_restroom(door)
    hint = manager.current_scene.key_hint()

    assert hint is None or "Exit" not in hint
