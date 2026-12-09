"""Task 07A-1: three floors joined by stairs. The player starts on the home
floor (2F); every floor has its own hallway, restrooms and NPCs, and taking
the stairs is a timed transition during which urgency rises faster.

Task 07A-2: the restrooms alternate sides from floor to floor, each floor's
students differ, and the men's restrooms are busiest just after the bell
and just before the next class."""

from random import Random

import pygame
import pytest

from game_map import GameMap
from game_session import FailureReason
from map_data import (
    FLOORS,
    HALLWAY_LEFT_RESTROOM_DOOR,
    HALLWAY_MAPS,
    LEFT_RESTROOM,
    HOME_FLOOR,
    RESTROOM_KINDS,
    RESTROOM_MAPS,
    PLAYER_SIZE,
    StairEntrance,
    floor_of,
    hallway_id,
    restroom_id,
)
from behavior import EatingBehavior, SmokingBehavior
from map_renderer import MapRenderer
from npc_trip import TripPhase
from restroom_traffic import RestroomTraffic
from traffic_settings import (
    BREAK_LENGTH_S,
    DEFAULT_TRAFFIC_SETTINGS,
    MENS_ARRIVAL_CURVE,
    traffic_settings,
)
from stall_manager import StallManager
from scenes import HallwayScene, RestroomScene, SceneManager, update_stall_doors
from transition import StairTransition
from urgency import Activity, UrgencySystem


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


def _game(**options) -> SceneManager:
    manager = SceneManager(MapRenderer(), **options)
    manager.start_game("male")
    return manager


def _step(manager: SceneManager, keys: dict[int, bool] | None = None) -> None:
    manager.urgency.base_urgency = 0
    manager.update(1 / 60, keys or _keys())


def _finish_transition(manager: SceneManager) -> None:
    for _ in range(round(4 * 60)):
        if not manager.in_transition:
            return
        _step(manager)
    raise AssertionError("transition did not finish")


def _entrance(floor: int, to_floor: int, index: int = 0):
    return [
        entrance
        for entrance in HALLWAY_MAPS[floor].stairs
        if entrance.to_floor == to_floor
    ][index]


def _stand_below(manager: SceneManager, entrance) -> None:
    """Put the player just under a way onto the stairs, facing it."""
    x, y, width, height = entrance.rect
    manager.player.position.update(x + (width - PLAYER_SIZE) / 2, y + height + 2)


def _climb(manager: SceneManager, entrance) -> None:
    _stand_below(manager, entrance)
    for _ in range(30):
        _step(manager, _keys(w=True))
        if manager.in_transition:
            break
    assert isinstance(manager.transition, StairTransition)
    _finish_transition(manager)


# --- Map data ---------------------------------------------------------------


def test_home_floor_keeps_the_plain_ids_and_other_floors_add_theirs() -> None:
    assert hallway_id(HOME_FLOOR) == "hallway"
    assert restroom_id("mens", HOME_FLOOR) == "mens"
    assert hallway_id(3) == "hallway-3F"
    assert restroom_id("womens", 1) == "womens-1F"
    for floor in FLOORS:
        assert floor_of(hallway_id(floor)) == floor
        for kind in RESTROOM_KINDS:
            assert floor_of(restroom_id(kind, floor)) == floor


def test_every_floor_has_both_restrooms_with_unique_stall_ids() -> None:
    assert len(RESTROOM_MAPS) == 2 * len(FLOORS)
    stall_ids = [
        stall.stall_id for room in RESTROOM_MAPS.values() for stall in room.stalls
    ]
    assert len(stall_ids) == len(set(stall_ids))
    for floor in FLOORS:
        destinations = {door.destination for door in HALLWAY_MAPS[floor].doors}
        assert destinations == {restroom_id(kind, floor) for kind in RESTROOM_KINDS}
        for kind in RESTROOM_KINDS:
            exit_door = RESTROOM_MAPS[restroom_id(kind, floor)].doors[0]
            assert exit_door.destination == hallway_id(floor)


def test_stairs_go_up_and_down_except_past_the_ends() -> None:
    for floor in FLOORS:
        targets = {entrance.to_floor for entrance in HALLWAY_MAPS[floor].stairs}
        expected = {f for f in (floor - 1, floor + 1) if f in FLOORS}
        assert targets == expected
        # Both staircases lead the same ways.
        assert len(HALLWAY_MAPS[floor].stairs) == 2 * len(expected)


def test_arrival_is_on_the_floor_below_the_way_back() -> None:
    for floor in FLOORS:
        for entrance in HALLWAY_MAPS[floor].stairs:
            target = HALLWAY_MAPS[entrance.to_floor]
            arrival = pygame.Rect(entrance.arrival, (PLAYER_SIZE, PLAYER_SIZE))
            assert not GameMap(target).blocks(arrival)
            assert not any(arrival.colliderect(e.rect) for e in target.stairs)
            assert not any(arrival.colliderect(d.rect) for d in target.doors)
            way_back = next(
                e
                for e in target.stairs
                if e.to_floor == floor
                and abs(e.rect[0] - entrance.rect[0]) < 100
            )
            assert way_back.rect[0] <= arrival.centerx <= way_back.rect[0] + way_back.rect[2]
            assert arrival.top > way_back.rect[1] + way_back.rect[3]


# --- Taking the stairs ------------------------------------------------------


def test_player_starts_on_the_home_floor() -> None:
    manager = _game()

    assert manager.floor == HOME_FLOOR
    assert set(manager.hallway_scenes) == set(FLOORS)
    assert manager.current_scene is manager.hallway_scenes[HOME_FLOOR]
    assert manager.player_location() == "hallway"


def test_walking_along_the_hallway_past_the_stairs_does_not_take_them() -> None:
    manager = _game()
    stair = _entrance(HOME_FLOOR, HOME_FLOOR + 1)
    manager.player.position.update(stair.rect[0] + 150, 526)

    for _ in range(60):
        _step(manager, _keys(a=True))

    assert manager.player.rect.right < stair.rect[0]
    assert not manager.in_transition
    assert manager.floor == HOME_FLOOR


@pytest.mark.parametrize("to_floor", [HOME_FLOOR + 1, HOME_FLOOR - 1])
def test_walking_into_the_stairs_changes_floor(to_floor: int) -> None:
    manager = _game()
    entrance = _entrance(HOME_FLOOR, to_floor)

    _climb(manager, entrance)

    assert manager.floor == to_floor
    scene = manager.hallway_scenes[to_floor]
    assert manager.current_scene is scene
    assert manager.hallway_scene is scene
    assert manager.player_location() == hallway_id(to_floor)
    assert tuple(manager.player.position) == entrance.arrival


def test_player_cannot_move_while_on_the_stairs() -> None:
    manager = _game()
    entrance = _entrance(HOME_FLOOR, HOME_FLOOR + 1)
    manager.walk_onto_stairs(entrance)
    start = manager.player.position.copy()

    for _ in range(20):  # before the switch at the midpoint
        _step(manager, _keys(a=True))

    assert manager.player.position == start


def test_stairs_take_longer_than_a_door() -> None:
    manager = _game()
    manager.walk_onto_stairs(_entrance(HOME_FLOOR, HOME_FLOOR + 1))

    assert manager.transition.duration_s == StairTransition.DURATION_S
    assert StairTransition.DURATION_S > 0.5
    assert manager.transition.text == "2F -> 3F"


def test_climbing_raises_urgency_like_walking_up_stairs() -> None:
    manager = _game()
    reference = UrgencySystem()
    manager.urgency.temporary_urgency = 0
    manager.walk_onto_stairs(_entrance(HOME_FLOOR, HOME_FLOOR + 1))
    steps = 0
    while manager.in_transition:
        manager.update(1 / 60, _keys())
        reference.update_values(1 / 60, Activity.STAIRS, reference.settings.walking_speed)
        steps += 1

    assert steps >= round(StairTransition.DURATION_S * 60) - 1
    # Standing still would have let it recover; climbing builds it up.
    assert manager.urgency.temporary_urgency > 0
    assert manager.urgency.temporary_urgency == pytest.approx(
        reference.temporary_urgency, abs=0.05
    )


def test_restrooms_on_another_floor_lead_back_to_that_floor() -> None:
    manager = _game()
    _climb(manager, _entrance(HOME_FLOOR, HOME_FLOOR + 1))
    door = next(
        door
        for door in manager.hallway_scene.game_map.data.doors
        if door.destination == restroom_id("mens", 3)
    )

    manager.enter_restroom(door)

    scene = manager.current_scene
    assert isinstance(scene, RestroomScene)
    assert scene.stall_manager.restroom_id == "mens-3F"
    assert manager.player_location() == "mens-3F"
    manager.return_to_hallway()
    assert manager.current_scene is manager.hallway_scenes[3]
    assert manager.floor == 3


def test_retry_starts_back_on_the_home_floor() -> None:
    manager = _game()
    _climb(manager, _entrance(HOME_FLOOR, HOME_FLOOR - 1))

    manager.finish_attempt(FailureReason.GIVE_UP)
    manager.retry_current_character()

    assert manager.floor == HOME_FLOOR
    assert manager.current_scene is manager.hallway_scenes[HOME_FLOOR]
    assert isinstance(manager.current_scene, HallwayScene)


def test_debug_stalls_only_on_the_home_floor() -> None:
    manager = _game(debug_stalls=True)
    _climb(manager, _entrance(HOME_FLOOR, HOME_FLOOR + 1))
    door = next(d for d in manager.hallway_scene.game_map.data.doors if d.destination == "mens-3F")

    manager.enter_restroom(door)

    stalls = manager.current_scene.stall_manager.stalls.values()
    assert all(stall.occupant is None for stall in stalls)


def test_every_floor_renders_with_its_floor_shown() -> None:
    manager = _game()
    surface = pygame.Surface((1280, 720))
    for floor in FLOORS:
        arrival = _entrance(floor, floor - 1 if floor > 1 else floor + 1).rect
        manager.change_floor(
            StairEntrance(arrival, manager.floor, floor, (arrival[0], arrival[1] + 40))
        )
        assert manager.floor == floor
        manager.render(surface)


# --- NPCs -------------------------------------------------------------------


def test_npcs_stay_on_their_own_floor() -> None:
    manager = _game(npc_traffic=True, rng_seed=3)

    for _ in range(60 * 60):
        manager.update(1 / 60, _keys())
        manager.urgency.base_urgency = 0

    seen = set()
    for room_id, traffic in manager.traffic.items():
        floor = floor_of(room_id)
        assert traffic.hallway == hallway_id(floor)
        for npc in traffic.npcs:
            if npc.location is not None:
                assert floor_of(npc.location) == floor
                seen.add(floor)
    assert seen == set(FLOORS)


def test_npcs_on_other_floors_do_not_block_the_player() -> None:
    manager = _game(npc_traffic=True, rng_seed=3)
    upstairs = manager.traffic[restroom_id("mens", 3)]
    while not upstairs.trips:
        _step(manager)
    trip = upstairs.trips[0]
    player = manager.player
    player.position.update(1000, 600)
    # Right in the player's way, but on the floor above.
    trip.npc.place(hallway_id(3), (player.rect.centerx - 30, player.rect.centery))

    start_x = player.position.x
    for _ in range(30):
        _step(manager, _keys(a=True))

    assert player.position.x < start_x - 60


# --- 07A-2: alternating restrooms ------------------------------------------


def _door_x(floor: int, kind: str) -> int:
    room = restroom_id(kind, floor)
    return next(d.rect[0] for d in HALLWAY_MAPS[floor].doors if d.destination == room)


def test_restrooms_alternate_sides_from_floor_to_floor() -> None:
    left = HALLWAY_LEFT_RESTROOM_DOOR[0]
    assert LEFT_RESTROOM[HOME_FLOOR] == "mens"
    for floor in FLOORS:
        mens_left = _door_x(floor, "mens") == left
        assert mens_left == (floor == HOME_FLOOR)
        assert (_door_x(floor, "womens") == left) == (not mens_left)
    for lower, upper in zip(FLOORS, FLOORS[1:]):
        assert LEFT_RESTROOM[lower] != LEFT_RESTROOM[upper]


def test_player_starts_in_a_middle_classroom() -> None:
    for gender, class_number in (("male", 4), ("female", 3)):
        manager = SceneManager(MapRenderer())
        manager.start_game(gender)
        assert manager.player.class_number == class_number
        assert manager.floor == HOME_FLOOR


def test_a_restroom_on_another_floor_is_entered_at_its_own_end() -> None:
    manager = _game()
    _climb(manager, _entrance(HOME_FLOOR, 3, index=1))  # the right staircase
    door = next(
        d for d in manager.hallway_scene.game_map.data.doors if d.destination == "mens-3F"
    )
    manager.enter_restroom(door)
    manager.return_to_hallway()

    # Back out on the left of the right-hand door.
    assert manager.player.rect.right <= door.rect[0]
    assert manager.floor == 3


# --- 07A-2: each floor's students ------------------------------------------


def test_home_floor_keeps_its_traffic_and_the_mens_rooms_get_the_rush() -> None:
    womens = traffic_settings("womens")
    assert womens == DEFAULT_TRAFFIC_SETTINGS
    assert womens.arrival_curve == ()
    for floor in FLOORS:
        mens = traffic_settings(restroom_id("mens", floor))
        assert mens.arrival_curve == MENS_ARRIVAL_CURVE
        assert traffic_settings(restroom_id("womens", floor)).arrival_curve == ()
    assert traffic_settings("mens").arrival_interval_s == DEFAULT_TRAFFIC_SETTINGS.arrival_interval_s


def test_first_floor_is_busy_and_nobody_smokes_there() -> None:
    first, home = traffic_settings("womens-1F"), traffic_settings("womens")
    assert first.arrival_interval_s[1] < home.arrival_interval_s[0] + 3
    assert first.behavior_context["smoking_allowed"] is False


@pytest.mark.parametrize(
    ("elapsed", "factor"),
    [
        (0, 0.4),
        (BREAK_LENGTH_S * 0.1, 0.4),
        (BREAK_LENGTH_S * 0.15, 0.7),
        (BREAK_LENGTH_S * 0.5, 1.0),
        (BREAK_LENGTH_S * 0.9, 0.75),
        (BREAK_LENGTH_S, 3.0),
        (BREAK_LENGTH_S * 3, 3.0),
    ],
)
def test_mens_arrivals_peak_after_the_bell_and_before_class(elapsed, factor) -> None:
    assert traffic_settings("mens").arrival_factor(elapsed) == pytest.approx(factor)
    assert traffic_settings("womens").arrival_factor(elapsed) == 1.0


def test_break_is_three_minutes() -> None:
    assert BREAK_LENGTH_S == 180


def test_drawn_interval_is_scaled_by_the_time_of_the_break() -> None:
    room = RESTROOM_MAPS["mens"]
    plain = RestroomTraffic(StallManager.from_map_data(room), Random(5), DEFAULT_TRAFFIC_SETTINGS)
    rush = RestroomTraffic(StallManager.from_map_data(room), Random(5), traffic_settings("mens"))

    assert rush.next_arrival_s == pytest.approx(plain.next_arrival_s * 0.4)
    rush.update(1.0)
    assert rush.elapsed_s == pytest.approx(1.0)


def _stall_behaviors(room_id: str, seeds: range) -> list[type]:
    """What each NPC that used a stall did there, over a few breaks."""
    seen: dict[object, type] = {}
    for seed in seeds:
        traffic = RestroomTraffic(
            StallManager.from_map_data(RESTROOM_MAPS[room_id]),
            Random(seed),
            traffic_settings(room_id),
        )
        traffic.populate_initial()
        game_map = GameMap(RESTROOM_MAPS[room_id], traffic.stall_manager)
        for _ in range(round(BREAK_LENGTH_S * 20)):
            traffic.update(0.05)
            update_stall_doors(
                game_map, 0.05, (traffic.restroom_rects(), traffic.doors_held_open())
            )
            for trip in traffic.trips:
                if trip.phase is TripPhase.USING:
                    seen.setdefault((seed, id(trip.npc)), type(trip.npc.behavior))
    return list(seen.values())


def test_nobody_smokes_on_the_first_floor() -> None:
    behaviors = _stall_behaviors("mens-1F", range(5))
    assert len(behaviors) > 20
    assert SmokingBehavior not in behaviors


def test_third_floor_has_more_long_stays_than_the_first() -> None:
    def long_share(room_id: str) -> float:
        behaviors = _stall_behaviors(room_id, range(8))
        return sum(b in (SmokingBehavior, EatingBehavior) for b in behaviors) / len(behaviors)

    assert long_share("mens-3F") > 2 * long_share("mens-1F")
