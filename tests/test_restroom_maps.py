import pygame
import pytest

from game import Game
from game_map import GameMap
from map_data import MAPS, MENS_RESTROOM_MAP, STALL_DOOR_WIDTH, WOMENS_RESTROOM_MAP
from player import Player
from stall_manager import StallManager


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


# --- Task 04D-1.2: doorway geometry ---------------------------------------


@pytest.mark.parametrize("map_data", [MENS_RESTROOM_MAP, WOMENS_RESTROOM_MAP])
def test_doorway_gap_matches_door_and_leaves_room_for_player(map_data) -> None:
    game_map = GameMap(map_data)
    player_size = Player().width

    for config in map_data.stalls:
        door = pygame.Rect(config.door_rect)
        assert door.height == STALL_DOOR_WIDTH
        assert door.height - player_size >= 40
        # The wall gap is exactly the door: no wall inside it, walls on both ends.
        assert not any(door.colliderect(wall) for wall in game_map.walls)
        above = pygame.Rect(door.x, door.top - 1, door.width, 1)
        below = pygame.Rect(door.x, door.bottom, door.width, 1)
        assert any(above.colliderect(wall) for wall in game_map.walls)
        assert any(below.colliderect(wall) for wall in game_map.walls)


@pytest.mark.parametrize("map_data", [MENS_RESTROOM_MAP, WOMENS_RESTROOM_MAP])
def test_fully_open_door_does_not_reach_the_toilet(map_data) -> None:
    manager = StallManager.from_map_data(map_data)
    toilets = [
        pygame.Rect(fixture.rect)
        for fixture in map_data.fixtures
        if fixture.kind == "stall"
    ]

    for stall in manager.stalls.values():
        stall.door.snap_open()
        xs = [x for x, _ in stall.door.corners]
        ys = [y for _, y in stall.door.corners]
        swept = pygame.Rect(
            min(xs), min(ys), max(xs) - min(xs) + 1, max(ys) - min(ys) + 1
        )
        assert not any(swept.colliderect(toilet) for toilet in toilets)


@pytest.mark.parametrize("map_data", [MENS_RESTROOM_MAP, WOMENS_RESTROOM_MAP])
def test_stall_interiors_do_not_overlap_and_hold_their_inside_points(map_data) -> None:
    interiors = [pygame.Rect(config.interior_rect) for config in map_data.stalls]

    for index, interior in enumerate(interiors):
        assert interior.collidepoint(map_data.stalls[index].inside_interaction_point)
        assert interior.collidelist(interiors[:index] + interiors[index + 1:]) == -1


# --- Task 04D-1.3: stalls are only reachable through their doors ----------


def _reachable_player_positions(game_map: GameMap, start: tuple[int, int]) -> set:
    """Flood-fill every top-left position a player can stand on, 4 px grid."""
    size = Player().width
    step = 4
    seen = {start}
    frontier = [start]
    while frontier:
        x, y = frontier.pop()
        for dx, dy in ((step, 0), (-step, 0), (0, step), (0, -step)):
            nxt = (x + dx, y + dy)
            if nxt in seen:
                continue
            if game_map.blocks(pygame.Rect(nxt[0], nxt[1], size, size)):
                continue
            seen.add(nxt)
            frontier.append(nxt)
    return seen


@pytest.mark.parametrize("map_data", [MENS_RESTROOM_MAP, WOMENS_RESTROOM_MAP])
def test_closed_stalls_cannot_be_entered_from_anywhere_in_the_restroom(map_data) -> None:
    # Doors closed (stall manager present, nothing opened).
    game_map = GameMap(map_data, StallManager.from_map_data(map_data))
    size = Player().width

    reachable = _reachable_player_positions(game_map, map_data.spawn)

    assert len(reachable) > 1000
    for config in map_data.stalls:
        interior = pygame.Rect(config.interior_rect)
        entered = [
            position
            for position in reachable
            if interior.collidepoint(position[0] + size // 2, position[1] + size // 2)
        ]
        assert entered == [], f"{config.stall_id} reachable without its door"


@pytest.mark.parametrize("map_data", [MENS_RESTROOM_MAP, WOMENS_RESTROOM_MAP])
def test_last_stall_is_closed_off_down_to_the_outer_wall(map_data) -> None:
    game_map = GameMap(map_data)
    last = map_data.stalls[-1]
    _, top, _, height = last.interior_rect
    below_last_stall = pygame.Rect(470, top + height + 1, 24, 24)

    assert game_map.blocks(below_last_stall)
