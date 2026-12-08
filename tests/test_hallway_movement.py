"""Task 06A: the hallway has width; the player walks it with WASD."""

import pygame
import pytest

from game_map import GameMap
from map_data import (
    HALLWAY_FLOOR_BOTTOM,
    HALLWAY_FLOOR_TOP,
    HALLWAY_MAP,
    classroom_spawn,
)
from map_renderer import MapRenderer
from npc_traffic import HALLWAY
from player import Player
from scenes import HallwayScene, RestroomScene, SceneManager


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


def _game(**kwargs) -> SceneManager:
    manager = SceneManager(MapRenderer(), **kwargs)
    manager.start_game("male")
    manager.urgency.base_urgency = 0
    return manager


def _hold(manager: SceneManager, seconds: float, **held) -> None:
    for _ in range(round(seconds * 60)):
        manager.urgency.base_urgency = 0
        manager.update(1 / 60, _keys(**held))


def test_player_starts_on_the_hallway_floor() -> None:
    manager = _game()
    rect = manager.player.rect

    assert isinstance(manager.current_scene, HallwayScene)
    assert HALLWAY_FLOOR_TOP <= rect.top and rect.bottom <= HALLWAY_FLOOR_BOTTOM
    assert pygame.Rect(HALLWAY_MAP.walkable_bounds).contains(rect)


@pytest.mark.parametrize(("key", "sign"), [("s", 1), ("w", -1)])
def test_w_and_s_move_across_the_hallway(key: str, sign: int) -> None:
    manager = _game()
    manager.player.position.y = 600
    start = manager.player.position.copy()

    _hold(manager, 0.2, **{key: True})

    assert manager.player.position.x == start.x
    assert (manager.player.position.y - start.y) * sign == pytest.approx(44, abs=1)


def test_player_cannot_walk_into_the_wall_or_off_the_bottom() -> None:
    manager = _game()

    # Movement is checked in steps of up to 4 px, so the player stops within
    # one step of the edge, never past it.
    _hold(manager, 2, w=True)
    assert HALLWAY_FLOOR_TOP <= manager.player.rect.top <= HALLWAY_FLOOR_TOP + 4

    _hold(manager, 3, s=True)
    assert HALLWAY_FLOOR_BOTTOM - 4 <= manager.player.rect.bottom <= HALLWAY_FLOOR_BOTTOM


def test_diagonal_walking_is_not_faster() -> None:
    manager = _game()
    manager.player.position.update(1000, 560)
    start = manager.player.position.copy()

    _hold(manager, 0.25, d=True, s=True)

    moved = manager.player.position.distance_to(start)
    assert moved == pytest.approx(manager.player.speed * 0.25, rel=0.03)


def test_running_works_across_the_hallway_too() -> None:
    manager = _game()
    manager.player.position.y = 520
    start_y = manager.player.position.y

    _hold(manager, 0.25, s=True, LSHIFT=True)

    assert manager.player.position.y - start_y == pytest.approx(
        manager.player.run_speed * 0.25, abs=2
    )


def test_walking_across_counts_towards_urgency() -> None:
    manager = _game()
    manager.player.position.y = 560
    manager.urgency.base_urgency = 30
    manager.update(1, _keys(s=True))

    assert manager.urgency.temporary_urgency > 0


def test_restroom_door_needs_the_player_near_it_and_return_keeps_the_spot() -> None:
    manager = _game()
    scene = manager.current_scene
    door = next(door for door in HALLWAY_MAP.doors if door.destination == "mens")
    door_x, door_y = door.rect_center

    manager.player.position.update(door_x - 12, HALLWAY_FLOOR_BOTTOM - 24)
    assert scene.nearby_door() is None

    manager.player.position.update(door_x - 12, door_y - 12)
    assert scene.nearby_door() is door
    spot = manager.player.position.copy()
    scene.handle_event(pygame.event.Event(pygame.KEYDOWN, {"key": pygame.K_e}))
    assert isinstance(manager.current_scene, RestroomScene)

    manager.return_to_hallway()
    assert manager.player.position == spot


def test_hallway_draws_whoever_is_lower_on_the_floor_in_front() -> None:
    manager = _game(npc_traffic=True, rng_seed=3)
    traffic = manager.traffic["mens"]
    near = traffic._set_off()
    far = traffic._set_off()
    near.npc.position.y = 650
    far.npc.position.y = 520
    manager.player.position.y = 560
    scene = manager.current_scene

    order = scene.draw_order()

    assert order.index(far.npc) < order.index(manager.player) < order.index(near.npc)
    manager.render(pygame.Surface((1280, 720)))


def test_classroom_spawn_is_on_the_floor() -> None:
    for class_number in range(1, 7):
        x, y = classroom_spawn(class_number)
        player = Player(x, y)
        assert pygame.Rect(HALLWAY_MAP.walkable_bounds).contains(player.rect)
        assert not GameMap(HALLWAY_MAP).blocks(player.rect)
