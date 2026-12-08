import pygame
import pytest

from behavior import SmokingBehavior
from game_map import GameMap
from game_session import FailureReason
from map_data import (
    HALLWAY_MAP,
    MENS_RESTROOM_MAP,
    WOMENS_RESTROOM_MAP,
)
from map_renderer import MapRenderer
from npc import FemaleNormalStudent, MaleDelinquentStudent, MaleNormalStudent
from player import Player
from scenes import GameState, RestroomScene, SceneManager
from stall import Availability, DoorState, EventCode, LockState
from stall_door import DoorMotionState
from stall_manager import StallManager


@pytest.fixture(autouse=True)
def initialize_pygame_font() -> None:
    pygame.font.init()


def _keys() -> dict[int, bool]:
    return {
        key: False
        for key in (pygame.K_a, pygame.K_d, pygame.K_w, pygame.K_s)
    }


def _create_manager(*, debug_stalls: bool = False) -> SceneManager:
    return SceneManager(MapRenderer(), debug_stalls=debug_stalls)


def _enter_restroom(manager: SceneManager, restroom_id: str) -> RestroomScene:
    door = next(
        door for door in HALLWAY_MAP.doors if door.destination == restroom_id
    )
    manager.enter_restroom(door)
    assert isinstance(manager.current_scene, RestroomScene)
    return manager.current_scene


def _doorway_body(stall) -> pygame.Rect:
    """A 24 px body centred in the doorway, straddling the door line."""
    x, y, width, height = stall.door_rect
    return pygame.Rect(x + width // 2 - 12, y + height // 2 - 12, 24, 24)


def _deep_inside(stall) -> tuple[int, int]:
    """A spot inside the stall, beyond the reach of its swinging door."""
    x, _, width, height = stall.door_rect
    return (x + width + 96, stall.door_rect[1] + height // 2)


def _move_player_away_from_doorways(player: Player) -> None:
    """Stand in the aisle, clear of every stall's door hold zone."""
    player.position.update(300, 300)


def _push_door(scene: RestroomScene, stall) -> None:
    """05D: walk from the stall's door point into the door until it is hit.

    There is no F from the aisle any more; walking into a door pushes it.
    """
    _position_at_interaction_point(scene.player, stall.interaction_point)
    keys = _keys()
    keys[pygame.K_d] = True
    for _ in range(30):
        scene.update(1 / 60, keys)
        if scene.player.door_contacts:
            return
    raise AssertionError("never reached the door")


def _position_at_interaction_point(player: Player, point: tuple[int, int]) -> None:
    player.position.update(
        point[0] - player.width // 2,
        point[1] - player.height // 2,
    )


@pytest.mark.parametrize(
    ("map_data", "restroom_id", "gender"),
    [
        (MENS_RESTROOM_MAP, "mens", "male"),
        (WOMENS_RESTROOM_MAP, "womens", "female"),
    ],
)
def test_player_can_reach_and_select_every_stall(
    map_data,
    restroom_id: str,
    gender: str,
) -> None:
    manager = _create_manager()
    manager.start_game(gender)
    scene = _enter_restroom(manager, restroom_id)
    player = manager.player
    assert player is not None

    for config in map_data.stalls:
        stall = scene.stall_manager.get_stall(config.stall_id)
        target_x = config.interaction_point[0] - player.width // 2
        target_y = config.interaction_point[1] - player.height // 2
        player.position.update(map_data.spawn)
        player.move(
            pygame.Vector2(0, -1),
            (player.position.y - target_y) / player.speed,
            scene.game_map,
        )
        player.move(
            pygame.Vector2(1, 0),
            (target_x - player.position.x) / player.speed,
            scene.game_map,
        )

        assert not scene.game_map.blocks(player.rect)
        assert player.rect.center == config.interaction_point
        assert scene.nearby_stall() is stall


def test_womens_overlapping_interaction_radii_have_stable_id_tie_break() -> None:
    manager = StallManager.from_map_data(WOMENS_RESTROOM_MAP)

    nearby = manager.nearby_stalls((430, 175.5))

    assert [stall.stall_id for stall in nearby[:2]] == ["womens-1", "womens-2"]


def test_e_knocks_only_the_nearest_stall() -> None:
    manager = _create_manager()
    manager.start_game("female")
    scene = _enter_restroom(manager, "womens")
    npc1 = FemaleNormalStudent("npc-w1", "First")
    npc2 = FemaleNormalStudent("npc-w2", "Second")
    first = scene.stall_manager.get_stall("womens-1")
    second = scene.stall_manager.get_stall("womens-2")
    scene.stall_manager.enter_stall(npc1, first)
    scene.stall_manager.enter_stall(npc2, second)
    _position_at_interaction_point(manager.player, (430, 176))

    scene.handle_event(pygame.event.Event(pygame.KEYDOWN, {"key": pygame.K_e}))

    assert npc1.patience == 100
    assert npc2.patience == 95
    assert scene.interaction_message == "有人，等一下！"


def test_walking_into_a_door_pushes_only_that_door() -> None:
    # 05D: replaces "F pulls only the nearest stall"; doors are pushed now.
    manager = _create_manager()
    manager.start_game("female")
    scene = _enter_restroom(manager, "womens")
    first = scene.stall_manager.get_stall("womens-1")
    second = scene.stall_manager.get_stall("womens-2")

    _push_door(scene, second)

    assert first.door_state is DoorState.CLOSED
    assert second.door_state is DoorState.OPENING


def test_f_outside_does_nothing_and_pushing_never_closes_or_opens_wrongly() -> None:
    # 05D: F no longer works from the aisle; pushing an opening door keeps
    # it opening, and a cleaning stall's door stays fully open.
    manager = _create_manager()
    manager.start_game("male")
    scene = _enter_restroom(manager, "mens")
    stall = scene.stall_manager.get_stall("mens-1")
    _position_at_interaction_point(manager.player, stall.interaction_point)

    scene.handle_event(pygame.event.Event(pygame.KEYDOWN, {"key": pygame.K_f}))
    assert stall.door_state is DoorState.CLOSED

    _push_door(scene, stall)
    scene.update(0.05, _keys())
    angle = stall.door_angle_deg
    _position_at_interaction_point(manager.player, stall.interaction_point)
    scene.handle_event(pygame.event.Event(pygame.KEYDOWN, {"key": pygame.K_f}))

    assert angle > 0
    assert stall.door_angle_deg == angle
    assert stall.door_state is DoorState.OPENING

    # Task 04D-1.2: cleaning snaps the door fully open; nothing moves it.
    stall.set_availability(Availability.CLEANING)
    scene.handle_event(pygame.event.Event(pygame.KEYDOWN, {"key": pygame.K_f}))
    _walk(scene, pygame.K_d, 0.3)
    assert stall.door.is_fully_open


def test_knocking_empty_stall_does_not_open_door() -> None:
    manager = _create_manager()
    manager.start_game("male")
    scene = _enter_restroom(manager, "mens")
    stall = scene.stall_manager.get_stall("mens-1")
    _position_at_interaction_point(manager.player, stall.interaction_point)

    scene.handle_event(pygame.event.Event(pygame.KEYDOWN, {"key": pygame.K_e}))

    assert scene.interaction_message == "No response."
    assert stall.door_state is DoorState.CLOSED
    assert stall.occupant is None


def test_pushing_locked_door_displays_locked_message_and_keeps_door_closed() -> None:
    manager = _create_manager()
    manager.start_game("male")
    scene = _enter_restroom(manager, "mens")
    stall = scene.stall_manager.get_stall("mens-1")
    stall.lock_door()

    _push_door(scene, stall)
    _walk(scene, pygame.K_d, 0.5)

    assert scene.interaction_message == "It's locked."
    assert stall.door_state is DoorState.CLOSED
    assert manager.player.rect.right <= stall.door_rect[0]


def test_pushing_empty_unlocked_door_opens_it_without_using_stall() -> None:
    manager = _create_manager()
    manager.start_game("male")
    scene = _enter_restroom(manager, "mens")
    stall = scene.stall_manager.get_stall("mens-1")

    _push_door(scene, stall)

    # Pushing an empty stall's door is silent: it just opens.
    assert scene.interaction_message is None
    assert stall.door_state is DoorState.OPENING
    scene.update(0.4, _keys())
    assert stall.door_state is DoorState.OPEN
    assert stall.can_use()
    assert manager.state is GameState.PLAYING


def test_occupied_door_notifies_npc_then_closes_without_clearing_occupant() -> None:
    manager = _create_manager()
    manager.start_game("male")
    scene = _enter_restroom(manager, "mens")
    stall = scene.stall_manager.get_stall("mens-1")
    npc = MaleDelinquentStudent(
        "npc-smoker",
        "Smoker",
        behavior=SmokingBehavior(),
        behavior_context={"smoking_allowed": True},
    )
    scene.stall_manager.enter_stall(npc, stall)

    _push_door(scene, stall)

    assert scene.interaction_message == "突然開門了！"
    assert stall.door_state is DoorState.OPENING
    assert stall.occupant is npc
    scene.update(0.4, _keys())
    assert stall.door_state is DoorState.OPEN
    # Task 04D-1.2: the door stays open while the player is at the doorway,
    # so step away before expecting it to close.
    _move_player_away_from_doorways(manager.player)
    scene.update(2.0, _keys())

    assert stall.door_state is DoorState.CLOSED
    assert stall.occupant is npc
    assert npc.current_stall is stall


def test_occupied_door_close_waits_until_player_clears_doorway() -> None:
    manager = _create_manager()
    manager.start_game("male")
    scene = _enter_restroom(manager, "mens")
    stall = scene.stall_manager.get_stall("mens-1")
    npc = MaleNormalStudent("npc-doorway", "Occupant")
    scene.stall_manager.enter_stall(npc, stall)
    _push_door(scene, stall)

    door_x, door_y, _, _ = stall.door_rect
    manager.player.position.update(door_x, door_y + 10)
    scene.update(0.5, _keys())
    # Task 04D-2: standing in the doorway holds the door fully open; BLOCKED
    # now means the moving panel itself touched someone (tested below).
    assert stall.door_state is DoorState.OPEN
    assert stall.door.is_fully_open

    _move_player_away_from_doorways(manager.player)
    scene.update(2.0, _keys())
    assert stall.door_state is DoorState.CLOSED


def test_closed_open_and_independent_door_collisions_match_stall_state() -> None:
    stall_manager = StallManager.from_map_data(MENS_RESTROOM_MAP)
    first, second = list(stall_manager.stalls.values())[:2]
    game_map = GameMap(MENS_RESTROOM_MAP, stall_manager)
    # Task 04D-2: a player-sized body standing in the doorway. The open
    # panel itself still collides, so test passage, not the whole door rect.
    first_door = _doorway_body(first)
    second_door = _doorway_body(second)

    assert game_map.blocks(first_door)
    assert game_map.blocks(second_door)
    first.pull_door()
    first.update_door(0.1)
    assert first.door_state is DoorState.OPENING
    assert game_map.blocks(first_door)
    first.update_door(0.45)

    assert not game_map.blocks(first_door)
    assert game_map.blocks(second_door)


def test_player_can_pass_through_open_door_but_not_closed_door() -> None:
    stall_manager = StallManager.from_map_data(MENS_RESTROOM_MAP)
    stall = stall_manager.get_stall("mens-1")
    game_map = GameMap(MENS_RESTROOM_MAP, stall_manager)
    player = Player(stall.door_rect[0] - player_width(), stall.door_rect[1] + 12)

    player.move(pygame.Vector2(1, 0), 0.3, game_map)
    assert player.rect.right <= stall.door_rect[0]

    stall.pull_door()
    stall.update_door(0.55)
    player.move(pygame.Vector2(1, 0), 0.3, game_map)
    assert player.rect.left > stall.door_rect[0] + stall.door_rect[2]


def player_width() -> int:
    return 24


@pytest.mark.parametrize(
    ("availability", "door_state"),
    [
        (Availability.OUT_OF_ORDER, DoorState.CLOSED),
        (Availability.CLEANING, DoorState.OPEN),
    ],
)
def test_status_markers_are_visible_and_driven_by_stall_model(
    availability: Availability,
    door_state: DoorState,
) -> None:
    stall_manager = StallManager.from_map_data(MENS_RESTROOM_MAP)
    stall = stall_manager.get_stall("mens-1")
    stall.set_availability(availability)
    if door_state is DoorState.OPEN:
        stall.pull_door()
        stall.update_door(0.4)
    game_map = GameMap(MENS_RESTROOM_MAP, stall_manager)
    renderer = MapRenderer()
    surface = pygame.Surface((800, 600))

    renderer.draw(surface, game_map)

    door = pygame.Rect(stall.door_rect)
    text = "OUT OF ORDER" if availability is Availability.OUT_OF_ORDER else "CLEANING"
    label = renderer.small_font.render(text, True, (255, 255, 255))
    badge = label.get_rect(center=(door.right + 92, door.centery)).inflate(10, 6)
    expected_color = (
        (165, 58, 52)
        if availability is Availability.OUT_OF_ORDER
        else (190, 137, 40)
    )
    assert surface.get_at((badge.left + 2, badge.top + 2))[:3] == expected_color
    assert stall.door_state is door_state


def test_renderer_draws_behavior_clues_from_occupant() -> None:
    stall_manager = StallManager.from_map_data(MENS_RESTROOM_MAP)
    stall = stall_manager.get_stall("mens-1")
    npc = MaleDelinquentStudent(
        "npc-smoke",
        "Smoker",
        behavior=SmokingBehavior(),
        behavior_context={"smoking_allowed": True},
    )
    stall_manager.enter_stall(npc, stall)
    game_map = GameMap(MENS_RESTROOM_MAP, stall_manager)
    surface = pygame.Surface((800, 600))

    MapRenderer().draw(surface, game_map)

    x, y, _, _ = stall.door_rect
    assert surface.get_at((x + 14 + 22, y + 10))[:3] == (145, 148, 151)
    assert npc.visible_clues == (EventCode.SMOKE,)


def test_walking_out_of_the_restroom_does_not_reset_stall_manager() -> None:
    manager = _create_manager()
    manager.start_game("male")
    scene = _enter_restroom(manager, "mens")
    stall_manager = scene.stall_manager
    stall_manager.get_stall("mens-1").set_availability(Availability.CLEANING)
    _position_at_interaction_point(manager.player, (400, 498))

    # 06B: E by the exit does not leave any more.
    scene.handle_event(pygame.event.Event(pygame.KEYDOWN, {"key": pygame.K_e}))
    assert manager.current_scene is scene

    # Walking into the exit fades out and back into the hallway.
    keys = {**_keys(), pygame.K_LSHIFT: False, pygame.K_RSHIFT: False}
    keys[pygame.K_s] = True
    for _ in range(60):
        manager.update(1 / 60, keys)
        if manager.current_scene is manager.hallway_scene:
            break
    assert manager.current_scene is manager.hallway_scene

    scene = _enter_restroom(manager, "mens")
    assert scene.stall_manager is stall_manager
    assert scene.stall_manager.get_stall("mens-1").availability is Availability.CLEANING


def test_retry_rebuilds_stalls_and_change_character_clears_them() -> None:
    manager = _create_manager()
    manager.start_game("male")
    old_scene = _enter_restroom(manager, "mens")
    old_stalls = old_scene.stall_manager
    old_stalls.get_stall("mens-1").set_availability(Availability.CLEANING)
    manager.finish_attempt(FailureReason.URGENCY)

    manager.retry_current_character()

    assert manager.stall_managers == {}
    new_scene = _enter_restroom(manager, "mens")
    assert new_scene.stall_manager is not old_stalls
    assert new_scene.stall_manager.get_stall("mens-1").availability is Availability.AVAILABLE

    manager.finish_attempt(FailureReason.URGENCY)
    manager.change_character()
    assert manager.stall_managers == {}


def test_mens_and_womens_restrooms_keep_separate_managers() -> None:
    manager = _create_manager()
    manager.start_game("female")
    mens_scene = _enter_restroom(manager, "mens")
    womens_scene = _enter_restroom(manager, "womens")

    assert mens_scene.stall_manager is not womens_scene.stall_manager
    assert set(manager.stall_managers) == {"mens", "womens"}


def test_debug_stall_scenarios_are_opt_in_and_reproducible() -> None:
    regular_manager = _create_manager()
    regular_manager.start_game("male")
    regular_scene = _enter_restroom(regular_manager, "mens")
    assert all(
        stall.occupant is None
        for stall in regular_scene.stall_manager.stalls.values()
    )

    debug_manager = _create_manager(debug_stalls=True)
    debug_manager.start_game("male")
    mens_scene = _enter_restroom(debug_manager, "mens")
    locked_stall = mens_scene.stall_manager.get_stall("mens-2")
    smoking_stall = mens_scene.stall_manager.get_stall("mens-3")
    assert locked_stall.occupant is not None
    assert locked_stall.lock_state is LockState.LOCKED
    assert smoking_stall.occupant is not None
    assert smoking_stall.lock_state is LockState.UNLOCKED
    assert smoking_stall.occupant.visible_clues == (EventCode.SMOKE,)

    womens_scene = _enter_restroom(debug_manager, "womens")
    assert (
        womens_scene.stall_manager.get_stall("womens-2").availability
        is Availability.OUT_OF_ORDER
    )
    cleaning_stall = womens_scene.stall_manager.get_stall("womens-3")
    assert cleaning_stall.availability is Availability.CLEANING
    assert cleaning_stall.door_state is DoorState.OPEN
    assert cleaning_stall.door.is_fully_open


def test_pause_and_game_over_block_restroom_interactions_and_freeze_messages() -> None:
    manager = _create_manager()
    manager.start_game("male")
    scene = _enter_restroom(manager, "mens")
    stall = scene.stall_manager.get_stall("mens-1")
    npc = MaleNormalStudent("npc-state", "State")
    scene.stall_manager.enter_stall(npc, stall)
    _push_door(scene, stall)
    _position_at_interaction_point(manager.player, stall.interaction_point)
    manager.update(0.1, _keys())
    opening_angle = stall.door_angle_deg
    assert opening_angle > 0

    manager.handle_event(pygame.event.Event(pygame.KEYDOWN, {"key": pygame.K_e}))
    patience = npc.patience
    message_remaining = scene.message_remaining

    manager.handle_event(pygame.event.Event(pygame.KEYDOWN, {"key": pygame.K_ESCAPE}))
    manager.update(1, _keys())
    manager.handle_event(pygame.event.Event(pygame.KEYDOWN, {"key": pygame.K_e}))

    assert manager.state is GameState.PAUSED
    assert npc.patience == patience
    assert scene.message_remaining == message_remaining
    assert stall.door_angle_deg == opening_angle

    manager.handle_event(pygame.event.Event(pygame.KEYDOWN, {"key": pygame.K_ESCAPE}))
    manager.finish_attempt(FailureReason.URGENCY)
    manager.handle_event(pygame.event.Event(pygame.KEYDOWN, {"key": pygame.K_e}))
    manager.update(1, _keys())

    assert manager.state is GameState.GAME_OVER
    assert npc.patience == patience
    assert stall.door_angle_deg == opening_angle


# --- Task 04D-1.2: doorway access, inside F, cleaning doors --------------


def _walk(scene: RestroomScene, key: int, seconds: float) -> None:
    keys = _keys()
    keys[key] = True
    for _ in range(round(seconds * 60)):
        scene.update(1 / 60, keys)


def _press(scene: RestroomScene, key: int) -> None:
    scene.handle_event(pygame.event.Event(pygame.KEYDOWN, {"key": key}))


@pytest.mark.parametrize(
    ("restroom_id", "gender", "stall_id"),
    [("mens", "male", "mens-1"), ("womens", "female", "womens-2")],
)
def test_player_can_walk_in_and_out_of_a_stall_through_its_door(
    restroom_id: str,
    gender: str,
    stall_id: str,
) -> None:
    manager = _create_manager()
    manager.start_game(gender)
    scene = _enter_restroom(manager, restroom_id)
    stall = scene.stall_manager.get_stall(stall_id)
    player = manager.player
    # Far edge of the F range, outside the door hold zone.
    _position_at_interaction_point(
        player,
        (stall.interaction_point[0] - 50, stall.interaction_point[1]),
    )
    assert scene.nearby_stall() is stall

    # 05D: no F from the aisle; walking in pushes the door open.
    _walk(scene, pygame.K_d, 1.0)
    assert stall.is_inside(player.rect.center)

    # Task 04D-2: the inward door cannot close through the player, so step
    # deeper into the stall, out of its swing, and let it close.
    _position_at_interaction_point(player, _deep_inside(stall))
    scene.update(3.0, _keys())
    assert stall.door.is_fully_closed

    _position_at_interaction_point(player, stall.inside_interaction_point)

    assert scene.nearby_stall() is stall
    _press(scene, pygame.K_f)
    _walk(scene, pygame.K_a, 1.0)
    assert not stall.is_inside(player.rect.center)
    assert player.rect.right <= stall.door_rect[0]


def test_door_closes_until_it_touches_a_player_waiting_in_the_doorway() -> None:
    # 05D: replaces "door stays fully open while the player waits at the
    # doorway". The player no longer holds doors open: the door swings shut
    # until it touches them, never through them, and they can push it back.
    manager = _create_manager()
    manager.start_game("male")
    scene = _enter_restroom(manager, "mens")
    stall = scene.stall_manager.get_stall("mens-1")
    _push_door(scene, stall)
    scene.update(0.5, _keys())
    assert stall.door.is_fully_open
    body = _doorway_body(stall)
    manager.player.position.update(body.x, body.y)
    for _ in range(600):
        scene.update(1 / 60, _keys())
        assert not stall.door.intersects_rect(manager.player.rect)

    assert stall.door_state is DoorState.BLOCKED
    assert not stall.door.is_fully_open
    assert not stall.door.is_fully_closed

    _move_player_away_from_doorways(manager.player)
    scene.update(3.0, _keys())
    assert stall.door.is_fully_closed
    assert scene.game_map.blocks(_doorway_body(stall))


def test_door_still_collides_when_closed_even_with_player_nearby() -> None:
    # 05D: an unlocked door gives when walked into, so use a locked one to
    # check the closed panel still stops the player.
    manager = _create_manager()
    manager.start_game("male")
    scene = _enter_restroom(manager, "mens")
    stall = scene.stall_manager.get_stall("mens-1")
    stall.lock_door()
    _position_at_interaction_point(manager.player, stall.interaction_point)

    scene.update(1.0, _keys())
    _walk(scene, pygame.K_d, 0.5)

    assert stall.door.is_fully_closed
    assert manager.player.rect.right <= stall.door_rect[0]


def test_f_from_inside_opens_without_message_and_outside_f_does_nothing() -> None:
    manager = _create_manager()
    manager.start_game("male")
    scene = _enter_restroom(manager, "mens")
    stall = scene.stall_manager.get_stall("mens-1")

    _position_at_interaction_point(manager.player, stall.inside_interaction_point)
    _press(scene, pygame.K_f)
    assert stall.door_state is DoorState.OPENING
    assert scene.interaction_message is None
    _press(scene, pygame.K_f)
    assert scene.interaction_message is None

    _move_player_away_from_doorways(manager.player)
    scene.update(3.0, _keys())
    assert stall.door.is_fully_closed

    # 05D: from the aisle, F no longer opens the door or says anything.
    _position_at_interaction_point(manager.player, stall.interaction_point)
    _press(scene, pygame.K_f)
    assert scene.interaction_message is None
    assert stall.door.is_fully_closed


def test_debug_cleaning_door_stays_open_whatever_the_player_does() -> None:
    manager = _create_manager(debug_stalls=True)
    manager.start_game("female")
    scene = _enter_restroom(manager, "womens")
    stall = scene.stall_manager.get_stall("womens-3")

    _move_player_away_from_doorways(manager.player)
    scene.update(5.0, _keys())
    assert stall.door.is_fully_open

    _position_at_interaction_point(manager.player, stall.interaction_point)
    _press(scene, pygame.K_f)
    _walk(scene, pygame.K_d, 1.0)
    assert stall.is_inside(manager.player.rect.center)
    scene.update(5.0, _keys())

    assert stall.door.is_fully_open
    assert stall.availability is Availability.CLEANING


# --- Task 04D-2: rotating door collision in the restroom ------------------

ALL_STALLS = [
    *(("mens", "male", config.stall_id) for config in MENS_RESTROOM_MAP.stalls),
    *(("womens", "female", config.stall_id) for config in WOMENS_RESTROOM_MAP.stalls),
]


@pytest.mark.parametrize(("restroom_id", "gender", "stall_id"), ALL_STALLS)
def test_every_stall_can_be_entered_and_left_through_its_rotating_door(
    restroom_id: str,
    gender: str,
    stall_id: str,
) -> None:
    manager = _create_manager()
    manager.start_game(gender)
    scene = _enter_restroom(manager, restroom_id)
    stall = scene.stall_manager.get_stall(stall_id)
    player = manager.player
    _position_at_interaction_point(player, stall.interaction_point)

    # Closed and locked: cannot walk through.
    stall.lock_door()
    _walk(scene, pygame.K_d, 0.5)
    assert not stall.is_inside(player.rect.center)
    stall.unlock_door()

    # 05D: unlocked, walking in pushes it open; the door never overlaps
    # the player on the way.
    keys = _keys()
    keys[pygame.K_d] = True
    for _ in range(60):
        scene.update(1 / 60, keys)
        assert not stall.door.intersects_rect(player.rect)
    assert stall.is_inside(player.rect.center)

    # Let it close behind, then open from inside and walk out.
    _position_at_interaction_point(player, _deep_inside(stall))
    scene.update(3.0, _keys())
    assert stall.door.is_fully_closed
    _position_at_interaction_point(player, stall.inside_interaction_point)
    _press(scene, pygame.K_f)
    _walk(scene, pygame.K_a, 1.0)
    assert not stall.is_inside(player.rect.center)
    assert player.rect.right <= stall.door_rect[0]

    # Once the player is gone, the door shuts again.
    _move_player_away_from_doorways(player)
    scene.update(3.0, _keys())
    assert stall.door.is_fully_closed


@pytest.mark.parametrize(("restroom_id", "gender", "stall_id"), ALL_STALLS)
def test_closing_door_stops_at_the_player_then_finishes_closing(
    restroom_id: str,
    gender: str,
    stall_id: str,
) -> None:
    manager = _create_manager()
    manager.start_game(gender)
    scene = _enter_restroom(manager, restroom_id)
    stall = scene.stall_manager.get_stall(stall_id)
    player = manager.player
    stall.pull_door()
    _move_player_away_from_doorways(player)
    scene.update(0.6, _keys())
    assert stall.door_state is DoorState.CLOSING

    # Stand inside the stall, in the panel's path but outside the hold zone.
    hinge_x, hinge_y = stall.door.hinge
    player.position.update(hinge_x + 40, hinge_y + 20)
    assert not stall.door.intersects_rect(player.rect)
    for _ in range(180):
        scene.update(1 / 60, _keys())
        assert not stall.door.intersects_rect(player.rect)
    assert stall.door_state is DoorState.BLOCKED
    assert stall.door_angle_deg > 0

    _move_player_away_from_doorways(player)
    scene.update(3.0, _keys())
    assert stall.door_state is DoorState.CLOSED


def test_partially_open_door_blocks_only_where_the_panel_is() -> None:
    stall_manager = StallManager.from_map_data(MENS_RESTROOM_MAP)
    stall = stall_manager.get_stall("mens-1")
    game_map = GameMap(MENS_RESTROOM_MAP, stall_manager)
    stall.pull_door()
    stall.update_door(0.1875)  # about half way
    assert 30 < stall.door_angle_deg < 60
    hinge_x, hinge_y = stall.door.hinge
    door_bottom = stall.door_rect[1] + stall.door_rect[3]

    on_panel = pygame.Rect(hinge_x - 4, hinge_y + 4, 8, 8)
    far_gap = pygame.Rect(stall.door_rect[0] - 2, door_bottom - 10, 8, 8)

    assert game_map.blocks(on_panel)
    assert not game_map.blocks(far_gap)


def test_open_panel_still_collides_but_doorway_is_clear() -> None:
    stall_manager = StallManager.from_map_data(MENS_RESTROOM_MAP)
    stall = stall_manager.get_stall("mens-1")
    game_map = GameMap(MENS_RESTROOM_MAP, stall_manager)
    stall.pull_door()
    stall.update_door(0.5, hold_open=True)
    assert stall.door.is_fully_open
    hinge_x, hinge_y = stall.door.hinge

    along_open_panel = pygame.Rect(hinge_x + 30, hinge_y - 4, 8, 8)

    assert game_map.blocks(along_open_panel)
    assert not game_map.blocks(_doorway_body(stall))


def test_player_overlapping_a_door_opened_onto_them_can_step_out() -> None:
    stall_manager = StallManager.from_map_data(MENS_RESTROOM_MAP)
    stall = stall_manager.get_stall("mens-1")
    game_map = GameMap(MENS_RESTROOM_MAP, stall_manager)
    hinge_x, hinge_y = stall.door.hinge
    player = Player(hinge_x + 20, hinge_y - 6)
    stall.door.snap_open()
    assert stall.door.intersects_rect(player.rect)

    player.move(pygame.Vector2(0, 1), 0.3, game_map)

    assert not stall.door.intersects_rect(player.rect)


def test_player_cannot_walk_into_a_door_they_are_not_already_touching() -> None:
    stall_manager = StallManager.from_map_data(MENS_RESTROOM_MAP)
    stall = stall_manager.get_stall("mens-1")
    game_map = GameMap(MENS_RESTROOM_MAP, stall_manager)
    stall.door.snap_open()
    hinge_x, hinge_y = stall.door.hinge
    player = Player(hinge_x + 20, hinge_y + 30)

    player.move(pygame.Vector2(0, -1), 0.3, game_map)

    assert not stall.door.intersects_rect(player.rect)
    assert player.rect.top >= hinge_y + 7


def test_cleaning_door_stays_open_with_a_solid_panel() -> None:
    manager = _create_manager(debug_stalls=True)
    manager.start_game("female")
    scene = _enter_restroom(manager, "womens")
    stall = scene.stall_manager.get_stall("womens-3")
    hinge_x, hinge_y = stall.door.hinge
    manager.player.position.update(hinge_x + 20, hinge_y + 10)

    scene.update(5.0, _keys())

    assert stall.door.is_fully_open
    assert scene.game_map.blocks(pygame.Rect(hinge_x + 30, hinge_y - 4, 8, 8))
