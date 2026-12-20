import pygame
import pytest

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


# --- B8: knocked back -------------------------------------------------------------


def _held(**keys) -> dict[int, bool]:
    held = {key: False for key in (pygame.K_w, pygame.K_a, pygame.K_s, pygame.K_d)}
    held.update({getattr(pygame, f"K_{name}"): value for name, value in keys.items()})
    return held


def test_knocked_back_the_player_slides_back_the_way_they_came_and_the_keys_wait() -> None:
    from player import RECOIL_S

    game_map = GameMap()
    player = Player(x=100, y=100)
    player.move(pygame.Vector2(1, 0), 0.1, game_map)  # (walking right)
    start = player.position.copy()
    player.knock_back(10.0, 0.5)
    player.update(1 / 60, _held(d=True), game_map)
    first = start.x - player.position.x
    assert 0 < first < 10 / 3  # a slide, not there at once (more at first: eased out)
    for _ in range(round(RECOIL_S * 60)):
        player.update(1 / 60, _held(d=True), game_map)
    assert player.position.x == pytest.approx(start.x - 10) and player.position.y == start.y
    back = player.position.copy()
    while player.stagger_s > 0:  # the keys do not move the player meanwhile
        player.update(1 / 60, _held(d=True), game_map)
        assert player.position == back
    player.update(1 / 60, _held(d=True), game_map)
    assert player.position.x > back.x


def test_knocked_back_against_a_wall_the_player_stops_there() -> None:
    game_map = GameMap()
    bounds = game_map.walkable_bounds
    player = Player(x=bounds.left + 40, y=bounds.centery)
    player.move(pygame.Vector2(1, 0), 0.01, game_map)  # (walking right)
    player.position.x = bounds.left + 3  # (the edge 3 px behind)
    player.knock_back(20.0, 1.0)
    for _ in range(30):
        player.update(1 / 60, _held(), game_map)
    assert bounds.left <= player.rect.left < bounds.left + 3 and not game_map.blocks_player(player.rect)
