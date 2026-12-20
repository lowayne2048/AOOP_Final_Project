import pygame

from game_map import GameMap
from map_data import MENS_RESTROOM_MAP
from player import Player


def test_diagonal_movement_is_not_faster_than_straight_movement() -> None:
    game_map = GameMap()
    straight = Player(x=100, y=100)
    diagonal = Player(x=100, y=100)

    straight.move(pygame.Vector2(1, 0), 0.5, game_map)
    diagonal.move(pygame.Vector2(1, 1), 0.5, game_map)

    straight_distance = (straight.position - pygame.Vector2(100, 100)).length()
    diagonal_distance = (diagonal.position - pygame.Vector2(100, 100)).length()
    assert abs(straight_distance - diagonal_distance) < 1


def test_player_cannot_cross_wall_or_map_boundary() -> None:
    game_map = GameMap(MENS_RESTROOM_MAP)
    player = Player(x=400, y=100)

    player.move(pygame.Vector2(1, 0), 1, game_map)
    assert player.rect.right <= 450

    player.position.update(100, 70)
    player.move(pygame.Vector2(0, -1), 1, game_map)
    assert player.rect.top >= game_map.walkable_bounds.top
