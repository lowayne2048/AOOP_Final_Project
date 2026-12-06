import pygame

from game import Game
from game_map import GameMap
from map_data import MAPS, MENS_RESTROOM_MAP, WOMENS_RESTROOM_MAP
from player import Player


def test_restroom_fixture_counts_match_the_layout() -> None:
    mens_kinds = [fixture.kind for fixture in MENS_RESTROOM_MAP.fixtures]
    womens_kinds = [fixture.kind for fixture in WOMENS_RESTROOM_MAP.fixtures]

    assert mens_kinds.count("stall") == 3
    assert mens_kinds.count("urinal") == 4
    assert mens_kinds.count("sink") == 3
    assert womens_kinds.count("stall") == 4
    assert womens_kinds.count("sink") == 3


def test_fixture_collision_is_part_of_map_geometry() -> None:
    game_map = GameMap(MENS_RESTROOM_MAP)
    urinal = MENS_RESTROOM_MAP.fixtures[3].rect

    assert game_map.blocks(pygame.Rect(urinal))


def test_interaction_enters_and_exits_the_selected_restroom() -> None:
    game = Game.__new__(Game)
    game.scene_name = "exterior"
    game.game_map = GameMap(MAPS["exterior"])
    game.player = Player(x=458, y=286)

    game._interact()
    assert game.scene_name == "mens"
    assert game.player.position == pygame.Vector2(MENS_RESTROOM_MAP.spawn)

    game._interact()
    assert game.scene_name == "exterior"
    assert game.player.position == pygame.Vector2(458, 286)


def test_interaction_does_nothing_away_from_an_entrance() -> None:
    game = Game.__new__(Game)
    game.scene_name = "exterior"
    game.game_map = GameMap(MAPS["exterior"])
    game.player = Player(x=100, y=300)

    game._interact()

    assert game.scene_name == "exterior"


def test_womens_restroom_returns_to_its_own_entrance() -> None:
    game = Game.__new__(Game)
    game.scene_name = "exterior"
    game.game_map = GameMap(MAPS["exterior"])
    game.player = Player(x=628, y=286)

    game._interact()
    assert game.scene_name == "womens"

    game._interact()
    assert game.scene_name == "exterior"
    assert game.player.position == pygame.Vector2(628, 286)
