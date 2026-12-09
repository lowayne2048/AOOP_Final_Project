import pygame
import pytest

from camera import Camera
from game import Game
from game_session import FailureReason
from game_map import GameMap
from hud import (
    GameOverAction,
    GiveUpAction,
    PauseMenuAction,
)
from map_data import HALLWAY_MAP
from map_renderer import MapRenderer
from player import Player
from scenes import GameState, HallwayScene, RestroomScene, SceneManager, StartScene
from urgency import UrgencySystem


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
    assert manager.player.class_number == 4
    assert manager.player.classroom == "4班"
    assert isinstance(manager.current_scene, HallwayScene)

    manager.start_game("female")
    assert manager.player is not None
    assert manager.player.gender == "female"
    assert manager.player.class_number == 3
    assert manager.player.classroom == "3班"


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
    assert manager.player.class_number == 3


def test_classroom_spawn_positions_match_selected_classes() -> None:
    manager = create_scene_manager()

    manager.start_game("male")
    assert manager.player is not None
    # 07C-1: out of the back door (the right one).
    assert manager.player.position.x == 1916

    manager.start_game("female")
    assert manager.player is not None
    assert manager.player.position.x == 1500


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


def test_hallway_controls_move_on_the_floor_and_support_running() -> None:
    # 06A: replaces "hallway controls ignore vertical input"; W/S now move
    # across the width of the hallway floor.
    player = Player(x=100, y=526)
    keys = {
        pygame.K_d: True,
        pygame.K_a: False,
        pygame.K_w: False,
        pygame.K_s: False,
        pygame.K_LSHIFT: False,
        pygame.K_RSHIFT: False,
    }

    player.update(0.5, keys, GameMap(HALLWAY_MAP))
    assert player.position.x == pytest.approx(210)
    assert player.position.y == 526

    keys[pygame.K_LSHIFT] = True
    player.update(0.5, keys, GameMap(HALLWAY_MAP), running=True)
    assert player.position.x == pytest.approx(390)
    assert player.position.y == 526

    keys[pygame.K_d] = False
    keys[pygame.K_LSHIFT] = False
    keys[pygame.K_s] = True
    player.update(0.25, keys, GameMap(HALLWAY_MAP))
    assert player.position.x == pytest.approx(390)
    assert player.position.y == pytest.approx(581)


@pytest.mark.parametrize(("gender", "class_number"), [("male", 4), ("female", 3)])
def test_restroom_transition_preserves_player_identity_and_return_position(
    gender: str,
    class_number: int,
) -> None:
    manager = create_scene_manager()
    manager.start_game(gender)
    assert manager.player is not None
    door = HALLWAY_MAP.doors[0]

    manager.enter_restroom(door)

    assert isinstance(manager.current_scene, RestroomScene)
    assert manager.player.gender == gender
    assert manager.player.class_number == class_number
    # 06B: E no longer leaves; the player walks out through the exit.
    manager.handle_event(pygame.event.Event(pygame.KEYDOWN, {"key": pygame.K_e}))
    assert isinstance(manager.current_scene, RestroomScene)
    manager.return_to_hallway()

    assert isinstance(manager.current_scene, HallwayScene)
    # Back in the hallway the player stands just right of the men's door.
    assert manager.player.rect.left == door.rect[0] + door.rect[2] + 24
    assert not manager.player.rect.colliderect(door.rect)
    assert manager.player.gender == gender
    assert manager.player.class_number == class_number


def _empty_keys() -> dict[int, bool]:
    return {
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


def test_start_scene_does_not_create_or_update_urgency() -> None:
    manager = create_scene_manager()

    manager.update(100, _empty_keys())
    start_scene = manager.current_scene
    manager.handle_event(pygame.event.Event(pygame.KEYDOWN, {"key": pygame.K_r}))

    assert manager.state is GameState.START
    assert manager.urgency is None
    assert manager.current_scene is start_scene


def test_hallway_and_restroom_share_urgency_without_counting_teleports() -> None:
    manager = create_scene_manager()
    manager.start_game("female")
    urgency = manager.urgency
    assert urgency is not None

    manager.enter_restroom(HALLWAY_MAP.doors[0])
    manager.update(1, _empty_keys())
    assert manager.urgency is urgency
    assert urgency.temporary_urgency == 0

    manager.return_to_hallway()
    manager.update(1, _empty_keys())
    assert manager.urgency is urgency
    assert urgency.temporary_urgency == 0


def test_blocked_running_does_not_apply_running_urgency_rates() -> None:
    manager = create_scene_manager()
    manager.start_game("female")
    assert manager.player is not None
    assert manager.urgency is not None
    manager.player.position.update(3176, 526)

    keys = _empty_keys()
    keys[pygame.K_d] = True
    keys[pygame.K_LSHIFT] = True
    manager.update(1, keys)

    assert manager.player.position.x == 3176
    assert manager.urgency.base_urgency == pytest.approx(30.15)
    assert manager.urgency.temporary_urgency == 0


def test_actual_hallway_walking_and_running_set_matching_rates() -> None:
    walking_manager = create_scene_manager()
    walking_manager.start_game("female")
    running_manager = create_scene_manager()
    running_manager.start_game("female")
    assert walking_manager.urgency is not None
    assert running_manager.urgency is not None

    walking_keys = _empty_keys()
    walking_keys[pygame.K_d] = True
    running_keys = _empty_keys()
    running_keys[pygame.K_d] = True
    running_keys[pygame.K_LSHIFT] = True
    walking_manager.update(1, walking_keys)
    running_manager.update(1, running_keys)

    assert walking_manager.urgency.base_urgency == pytest.approx(30.165)
    assert running_manager.urgency.base_urgency == pytest.approx(30.18)
    assert walking_manager.urgency.temporary_urgency == pytest.approx(0.25)
    assert running_manager.urgency.temporary_urgency == pytest.approx(0.9)


def test_pause_freezes_player_and_urgency_and_blocks_interaction() -> None:
    manager = create_scene_manager()
    manager.start_game("female")
    assert manager.player is not None
    assert manager.urgency is not None
    # Away from the restroom doors, which 06B enters on touch.
    manager.player.position.update(400, 526)
    position = manager.player.position.copy()
    urgency = manager.urgency

    manager.handle_event(pygame.event.Event(pygame.KEYDOWN, {"key": pygame.K_ESCAPE}))
    manager.update(30, _empty_keys())
    manager.handle_event(pygame.event.Event(pygame.KEYDOWN, {"key": pygame.K_e}))

    assert manager.state is GameState.PAUSED
    assert manager.player.position == position
    assert urgency.base_urgency == 30
    assert isinstance(manager.current_scene, HallwayScene)

    manager.handle_event(pygame.event.Event(pygame.KEYDOWN, {"key": pygame.K_ESCAPE}))
    manager.update(0.1, _empty_keys())
    assert manager.state is GameState.PLAYING
    assert urgency.base_urgency == pytest.approx(30.015)


def test_start_scene_keyboard_selection_waits_for_enter() -> None:
    manager = create_scene_manager()
    start_scene = manager.current_scene

    manager.handle_event(pygame.event.Event(pygame.KEYDOWN, {"key": pygame.K_d}))
    assert manager.player is None
    assert start_scene.selected_gender == "female"
    manager.handle_event(pygame.event.Event(pygame.KEYDOWN, {"key": pygame.K_a}))
    assert start_scene.selected_gender == "male"
    manager.handle_event(pygame.event.Event(pygame.KEYDOWN, {"key": pygame.K_RIGHT}))
    assert start_scene.selected_gender == "female"

    manager.handle_event(pygame.event.Event(pygame.KEYDOWN, {"key": pygame.K_RETURN}))

    assert manager.player is not None
    assert manager.player.gender == "female"
    assert manager.player.class_number == 3
    assert manager.character_session is not None
    assert manager.character_session.failures == 0


def test_pause_menu_resume_uses_logical_position_and_does_not_forward_click(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    manager = create_scene_manager()
    manager.start_game("female")
    scene = manager.current_scene
    delivered_events: list[pygame.event.Event] = []
    monkeypatch.setattr(
        scene,
        "handle_event",
        lambda event, logical_mouse_position=None: delivered_events.append(event),
    )
    manager.handle_event(pygame.event.Event(pygame.KEYDOWN, {"key": pygame.K_ESCAPE}))
    resume_button = manager.pause_menu.buttons[PauseMenuAction.RESUME]

    manager.handle_event(
        pygame.event.Event(
            pygame.MOUSEBUTTONDOWN,
            {"button": 1, "pos": (1, 1)},
        ),
        resume_button.center,
    )

    assert manager.state is GameState.PLAYING
    assert delivered_events == []


def test_windowed_mouse_position_is_converted_to_logical_canvas_coordinates() -> None:
    game = Game.__new__(Game)
    game.screen = pygame.Surface((1920, 1200))

    assert game._logical_mouse_position((960, 600)) == (640, 360)


def test_playing_r_does_nothing() -> None:
    manager = create_scene_manager()
    manager.start_game("male")
    player = manager.player
    session = manager.character_session

    manager.handle_event(pygame.event.Event(pygame.KEYDOWN, {"key": pygame.K_r}))

    assert manager.state is GameState.PLAYING
    assert manager.player is player
    assert manager.character_session is session
    assert session is not None
    assert session.failures == 0


def test_pause_restart_opens_confirmation_and_cancel_does_not_count_failure() -> None:
    manager = create_scene_manager()
    manager.start_game("male")
    assert manager.character_session is not None
    manager.handle_event(pygame.event.Event(pygame.KEYDOWN, {"key": pygame.K_ESCAPE}))
    restart_button = manager.pause_menu.buttons[PauseMenuAction.RESTART]

    manager.handle_event(
        pygame.event.Event(
            pygame.MOUSEBUTTONDOWN,
            {"button": 1, "pos": restart_button.center},
        ),
        restart_button.center,
    )

    assert manager.state is GameState.RESTART_CONFIRM
    assert manager.character_session.failures == 0

    manager.handle_event(pygame.event.Event(pygame.KEYDOWN, {"key": pygame.K_ESCAPE}))

    assert manager.state is GameState.PAUSED
    assert manager.character_session.failures == 0
    assert manager.attempt is not None and manager.attempt.active


def test_give_up_confirmation_counts_once_and_sets_reason() -> None:
    manager = create_scene_manager()
    manager.start_game("male")
    assert manager.character_session is not None
    manager.handle_event(pygame.event.Event(pygame.KEYDOWN, {"key": pygame.K_ESCAPE}))
    restart_button = manager.pause_menu.buttons[PauseMenuAction.RESTART]
    manager.handle_event(
        pygame.event.Event(
            pygame.MOUSEBUTTONDOWN,
            {"button": 1, "pos": restart_button.center},
        ),
        restart_button.center,
    )
    manager.handle_event(
        pygame.event.Event(pygame.KEYDOWN, {"key": pygame.K_RETURN})
    )

    assert manager.state is GameState.GAME_OVER
    assert manager.failure_reason is FailureReason.GIVE_UP
    assert manager.character_session.failures == 1
    assert manager.attempt is not None
    assert manager.attempt.active is False
    assert manager.finish_attempt(FailureReason.GIVE_UP) is False
    assert manager.character_session.failures == 1


def test_give_up_dialog_mouse_cancel_and_confirm() -> None:
    manager = create_scene_manager()
    manager.start_game("male")
    manager.handle_event(pygame.event.Event(pygame.KEYDOWN, {"key": pygame.K_ESCAPE}))
    restart = manager.pause_menu.buttons[PauseMenuAction.RESTART]
    manager.handle_event(
        pygame.event.Event(
            pygame.MOUSEBUTTONDOWN,
            {"button": 1, "pos": restart.center},
        ),
        restart.center,
    )
    cancel = manager.pause_menu.give_up_buttons[GiveUpAction.CANCEL]
    manager.handle_event(
        pygame.event.Event(
            pygame.MOUSEBUTTONDOWN,
            {"button": 1, "pos": cancel.center},
        ),
        cancel.center,
    )
    assert manager.state is GameState.PAUSED
    assert manager.character_session is not None
    assert manager.character_session.failures == 0

    manager.handle_event(
        pygame.event.Event(
            pygame.MOUSEBUTTONDOWN,
            {"button": 1, "pos": restart.center},
        ),
        restart.center,
    )
    give_up = manager.pause_menu.give_up_buttons[GiveUpAction.GIVE_UP]
    manager.handle_event(
        pygame.event.Event(
            pygame.MOUSEBUTTONDOWN,
            {"button": 1, "pos": give_up.center},
        ),
        give_up.center,
    )
    assert manager.state is GameState.GAME_OVER
    assert manager.failure_reason is FailureReason.GIVE_UP
    assert manager.character_session.failures == 1


def test_urgency_failure_counts_once_and_game_over_is_frozen() -> None:
    manager = create_scene_manager()
    manager.start_game("female")
    assert manager.player is not None
    assert manager.urgency is not None
    assert manager.character_session is not None
    player = manager.player
    position = player.position.copy()
    manager.urgency.base_urgency = 100

    manager.update(0.1, _empty_keys())
    assert manager.game_over_remaining == 5.0
    base_after_failure = manager.urgency.base_urgency
    manager.update(1, _empty_keys())

    assert manager.state is GameState.GAME_OVER
    assert manager.failure_reason is FailureReason.URGENCY
    assert manager.character_session.failures == 1
    assert manager.game_over_remaining == 4.0
    assert manager.player.position == position
    assert manager.urgency.base_urgency == base_after_failure


def test_retry_preserves_character_class_and_failures_but_resets_attempt() -> None:
    manager = create_scene_manager()
    manager.start_game("male")
    session = manager.character_session
    assert session is not None
    assert manager.player is not None
    original_player = manager.player
    original_hallway = manager.hallway_scene
    manager.finish_attempt(FailureReason.URGENCY)
    original_urgency = manager.urgency

    manager.handle_event(pygame.event.Event(pygame.KEYDOWN, {"key": pygame.K_r}))

    assert manager.state is GameState.PLAYING
    assert manager.character_session is session
    assert session.gender == "male"
    assert session.class_number == 4
    assert session.failures == 1
    assert session.attempts_started == 2
    assert manager.attempt is not None
    assert manager.attempt.number == 2
    assert manager.attempt.active
    assert manager.player is not original_player
    assert manager.hallway_scene is not original_hallway
    assert manager.player is not None
    assert manager.player.class_number == 4
    assert manager.player.position.x == 1916
    assert manager.hallway_scene is not None
    assert manager.hallway_scene.camera.x == 1288
    assert manager.urgency is not original_urgency
    assert manager.urgency is not None
    assert manager.urgency.base_urgency == 30
    assert manager.urgency.temporary_urgency == 0
    assert manager.failure_reason is None
    assert manager.game_over_remaining == 0


@pytest.mark.parametrize(("gender", "new_gender"), [("male", "male"), ("male", "female")])
def test_change_character_clears_session_and_failure_count(
    gender: str,
    new_gender: str,
) -> None:
    manager = create_scene_manager()
    manager.start_game(gender)
    old_session = manager.character_session
    assert old_session is not None
    manager.finish_attempt(FailureReason.GIVE_UP)

    manager.handle_event(pygame.event.Event(pygame.KEYDOWN, {"key": pygame.K_ESCAPE}))

    assert manager.state is GameState.START
    assert manager.character_session is None
    assert manager.attempt is None
    assert manager.player is None
    assert manager.urgency is None
    start_scene = manager.current_scene
    if new_gender == "female":
        manager.handle_event(pygame.event.Event(pygame.KEYDOWN, {"key": pygame.K_d}))
    manager.handle_event(
        pygame.event.Event(pygame.KEYDOWN, {"key": pygame.K_RETURN})
    )

    assert manager.character_session is not old_session
    assert manager.character_session is not None
    assert manager.character_session.gender == new_gender
    assert manager.character_session.failures == 0
    assert manager.character_session.class_number == (
        4 if new_gender == "male" else 3
    )


def test_game_over_mouse_retry_and_change_character_use_logical_positions() -> None:
    manager = create_scene_manager()
    manager.start_game("female")
    session = manager.character_session
    assert session is not None
    manager.finish_attempt(FailureReason.URGENCY)
    retry_button = manager.game_over_panel.buttons[GameOverAction.RETRY]
    manager.handle_event(
        pygame.event.Event(
            pygame.MOUSEBUTTONDOWN,
            {"button": 1, "pos": (1, 1)},
        ),
        retry_button.center,
    )

    assert manager.state is GameState.PLAYING
    assert manager.character_session is session
    assert session.failures == 1
    assert session.attempts_started == 2

    manager.finish_attempt(FailureReason.URGENCY)
    change_button = manager.game_over_panel.buttons[GameOverAction.CHANGE_CHARACTER]
    manager.handle_event(
        pygame.event.Event(
            pygame.MOUSEBUTTONDOWN,
            {"button": 1, "pos": (1, 1)},
        ),
        change_button.center,
    )

    assert manager.state is GameState.START
    assert manager.character_session is None
    assert manager.player is None


def test_game_over_countdown_retries_after_five_seconds_with_one_failure() -> None:
    manager = create_scene_manager()
    manager.start_game("female")
    session = manager.character_session
    assert session is not None
    manager.finish_attempt(FailureReason.URGENCY)
    keys = _empty_keys()

    manager.update(2.0, keys)
    assert manager.game_over_remaining == pytest.approx(3.0)
    manager.update(2.9, keys)
    assert manager.game_over_remaining == pytest.approx(0.1)
    manager.update(0.1, keys)

    assert manager.state is GameState.PLAYING
    assert manager.character_session is session
    assert session.failures == 1
    assert session.attempts_started == 2
    assert manager.urgency is not None
    assert manager.urgency.base_urgency == 30
    assert manager.game_over_remaining == 0


def test_game_over_countdown_pauses_over_buttons_and_resumes_remainder() -> None:
    manager = create_scene_manager()
    manager.start_game("female")
    manager.finish_attempt(FailureReason.URGENCY)
    keys = _empty_keys()
    retry_center = manager.game_over_panel.buttons[GameOverAction.RETRY].center

    manager.update(2, keys, retry_center)
    assert manager.game_over_remaining == 5
    manager.update(1, keys, retry_center)
    assert manager.game_over_remaining == 5
    manager.update(2, keys, (-10, -10))
    assert manager.game_over_remaining == 3


def test_game_over_escape_changes_character_and_r_retries() -> None:
    manager = create_scene_manager()
    manager.start_game("male")
    manager.finish_attempt(FailureReason.URGENCY)

    manager.handle_event(pygame.event.Event(pygame.KEYDOWN, {"key": pygame.K_ESCAPE}))

    assert manager.state is GameState.START
    assert manager.character_session is None

    manager.start_game("male")
    session = manager.character_session
    manager.finish_attempt(FailureReason.GIVE_UP)
    manager.handle_event(pygame.event.Event(pygame.KEYDOWN, {"key": pygame.K_r}))

    assert manager.state is GameState.PLAYING
    assert manager.character_session is session
    assert session is not None
    assert session.failures == 1
