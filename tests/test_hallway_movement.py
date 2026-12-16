"""Task 06A: the hallway has width; the player walks it with WASD.

RF-2b: the old hallway is no longer played (its walking tests went with it;
the big map's is FloorScene's). Left: where its classrooms' spawns are (the
player is still made there before going to the desk), and walking counting
towards urgency, now in 2F's hallway of the big map.
"""

import pygame
import pytest

from game_map import GameMap
from map_data import HALLWAY_MAP, classroom_spawn
from player import Player
from scenes import SceneManager
from tests.big_map import stand_at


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


def test_walking_along_the_hallway_counts_towards_urgency() -> None:
    manager = SceneManager()
    manager.start_game("male")
    stand_at(manager, (1000, 553))  # in 2F's hallway
    manager.urgency.base_urgency = 30
    manager.update(1, _keys(d=True))

    assert manager.urgency.temporary_urgency > 0


def test_classroom_spawn_is_on_the_floor() -> None:
    for class_number in range(1, 7):
        x, y = classroom_spawn(class_number)
        player = Player(x, y)
        assert pygame.Rect(HALLWAY_MAP.walkable_bounds).contains(player.rect)
        assert not GameMap(HALLWAY_MAP).blocks(player.rect)
