import pygame
import pytest

from game_session import FailureReason
from game_map import GameMap
from hud import PauseMenuAction
from layout_prototypes import RUN_SPEED, WALK_SPEED
from map_data import HALLWAY_MAP
from player import Player
from floor_scene import FloorScene
from scenes import FAILING_S, RESULTS_S, GameState, SceneManager, StartScene
from tests.big_map import go_into, stand_at

# RF-2b: out in 2F's hallway of the big map (the old hallway is gone).
IN_THE_HALLWAY = (1000, 553)
from urgency import UrgencySettings


@pytest.fixture(autouse=True)
def initialize_pygame_font() -> None:
    pygame.font.init()


def create_scene_manager() -> SceneManager:
    return SceneManager()


def _past_cover(manager: SceneManager) -> None:
    """G1: the cover first; a click goes on."""
    assert manager.state is GameState.COVER
    manager.handle_event(pygame.event.Event(pygame.MOUSEBUTTONDOWN, {"button": 1, "pos": (5, 5)}), (5, 5))
    assert manager.state is GameState.START


def _click(manager: SceneManager, place) -> None:
    manager.handle_event(pygame.event.Event(pygame.MOUSEBUTTONDOWN, {"button": 1, "pos": (1, 1)}), place)


def _to_results(manager: SceneManager) -> None:
    """G1: a failure is seen FAILING_S, then the results."""
    assert manager.state is GameState.FAILING
    manager.update(FAILING_S + 0.01, _empty_keys())
    assert manager.state is GameState.GAME_OVER


def test_character_selection_sets_gender_and_starting_class() -> None:
    manager = create_scene_manager()

    manager.start_game("male")
    assert manager.player is not None
    assert manager.player.gender == "male"
    assert manager.player.class_number == 3
    assert manager.player.classroom == "3班"
    assert isinstance(manager.current_scene, FloorScene)

    manager.start_game("female")
    assert manager.player is not None
    assert manager.player.gender == "female"
    assert manager.player.class_number == 4
    assert manager.player.classroom == "4班"


def test_start_scene_buttons_select_the_matching_character() -> None:
    manager = create_scene_manager()
    _past_cover(manager)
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
    assert manager.player.class_number == 4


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
    assert manager.state is GameState.COVER and manager.urgency is None
    start_scene = manager.current_scene
    manager.handle_event(pygame.event.Event(pygame.KEYDOWN, {"key": pygame.K_r}))
    manager.update(100, _empty_keys())

    assert manager.state is GameState.START
    assert manager.urgency is None
    assert manager.current_scene is start_scene


def test_blocked_running_does_not_apply_running_urgency_rates() -> None:
    manager = create_scene_manager()
    manager.start_game("female")
    assert manager.player is not None
    assert manager.urgency is not None
    go_into(manager, "mens")
    stand_at(manager, (560, 300))

    keys = _empty_keys()
    keys[pygame.K_d] = True
    keys[pygame.K_LSHIFT] = True
    manager.update(0.5, keys)  # up against the men's right-hand wall (B8: knocked back)
    x = manager.player.position.x
    manager.urgency.base_urgency, manager.urgency.temporary_urgency = 30, 0
    manager.update(1, keys)

    assert manager.player.position.x <= x  # (B8: only the slide back, no further on)
    rate = manager.urgency.settings.base_rate  # (G4-4: from the break's length)
    assert manager.urgency.base_urgency == pytest.approx(30 + rate)
    assert manager.urgency.temporary_urgency == 0


def test_actual_hallway_walking_and_running_set_matching_rates() -> None:
    walking_manager = create_scene_manager()
    walking_manager.start_game("female")
    running_manager = create_scene_manager()
    running_manager.start_game("female")
    for manager in (walking_manager, running_manager):
        stand_at(manager, IN_THE_HALLWAY)
    assert walking_manager.urgency is not None
    assert running_manager.urgency is not None

    walking_keys = _empty_keys()
    walking_keys[pygame.K_d] = True
    running_keys = _empty_keys()
    running_keys[pygame.K_d] = True
    running_keys[pygame.K_LSHIFT] = True
    walking_manager.update(1, walking_keys)
    running_manager.update(1, running_keys)

    # P3-24: the urgency settings' walking and running speeds are the big
    # map's (they were the old map's, faster walking and slower running).
    settings = walking_manager.urgency.settings
    assert (settings.walking_speed, settings.running_speed) == (WALK_SPEED, RUN_SPEED)
    assert UrgencySettings().walking_speed != WALK_SPEED  # (the defaults are not)
    walked = 1.0
    assert walking_manager.urgency.base_urgency == pytest.approx(
        settings.base_rate * settings.walking_base_multiplier
    )
    assert running_manager.urgency.base_urgency == pytest.approx(
        settings.base_rate * settings.running_base_multiplier
    )
    assert walking_manager.urgency.temporary_urgency == pytest.approx(
        settings.walking_rate * walked
    )
    assert running_manager.urgency.temporary_urgency == pytest.approx(
        settings.running_rate
    )


def test_pause_freezes_player_and_urgency_and_blocks_interaction() -> None:
    manager = create_scene_manager()
    manager.start_game("female")
    assert manager.player is not None
    assert manager.urgency is not None
    stand_at(manager, IN_THE_HALLWAY)
    position = manager.player.position.copy()
    urgency = manager.urgency

    manager.handle_event(pygame.event.Event(pygame.KEYDOWN, {"key": pygame.K_ESCAPE}))
    manager.update(30, _empty_keys())
    manager.handle_event(pygame.event.Event(pygame.KEYDOWN, {"key": pygame.K_e}))

    assert manager.state is GameState.PAUSED
    assert manager.player.position == position
    assert urgency.base_urgency == 0  # (G4-4: from nothing)
    assert isinstance(manager.current_scene, FloorScene)

    manager.handle_event(pygame.event.Event(pygame.KEYDOWN, {"key": pygame.K_ESCAPE}))
    manager.update(0.1, _empty_keys())
    assert manager.state is GameState.PLAYING
    assert urgency.base_urgency == pytest.approx(0.1 * urgency.settings.base_rate)


def test_start_scene_keyboard_selection_waits_for_enter() -> None:
    manager = create_scene_manager()
    _past_cover(manager)
    start_scene = manager.current_scene

    # G1: the way out, the men's, the women's, the leaderboard.
    manager.handle_event(pygame.event.Event(pygame.KEYDOWN, {"key": pygame.K_d}))
    assert manager.player is None
    assert start_scene.selected == "female"
    manager.handle_event(pygame.event.Event(pygame.KEYDOWN, {"key": pygame.K_d}))
    manager.handle_event(pygame.event.Event(pygame.KEYDOWN, {"key": pygame.K_d}))
    assert start_scene.selected == "board"
    for _ in range(4):
        manager.handle_event(pygame.event.Event(pygame.KEYDOWN, {"key": pygame.K_a}))
    assert start_scene.selected == "exit"
    manager.handle_event(pygame.event.Event(pygame.KEYDOWN, {"key": pygame.K_RIGHT}))
    manager.handle_event(pygame.event.Event(pygame.KEYDOWN, {"key": pygame.K_RIGHT}))
    assert start_scene.selected == "female"

    manager.handle_event(pygame.event.Event(pygame.KEYDOWN, {"key": pygame.K_RETURN}))

    assert manager.player is not None
    assert manager.player.gender == "female"
    assert manager.player.class_number == 4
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


def test_giving_up_fails_at_once_counts_once_and_shows_the_results() -> None:
    """G1: 兜不住洗, not asked again; the failure seen, then the results."""
    manager = create_scene_manager()
    manager.start_game("male")
    assert manager.character_session is not None
    manager.handle_event(pygame.event.Event(pygame.KEYDOWN, {"key": pygame.K_ESCAPE}))
    _click(manager, manager.pause_menu.buttons[PauseMenuAction.GIVE_UP].center)

    assert manager.state is GameState.FAILING
    assert manager.failure_reason is FailureReason.GIVE_UP
    assert manager.character_session.failures == 1
    assert manager.attempt is not None and manager.attempt.active is False
    assert manager.finish_attempt(FailureReason.GIVE_UP) is False
    assert manager.character_session.failures == 1
    record = manager.leaderboard.records[-1]
    assert (record.succeeded, record.reason, record.break_number) == (False, "give_up", 1)
    # Nothing but waiting while the failure is seen.
    manager.handle_event(pygame.event.Event(pygame.KEYDOWN, {"key": pygame.K_ESCAPE}))
    _click(manager, (640, 360))
    assert manager.state is GameState.FAILING
    _to_results(manager)


def test_urgency_failure_counts_once_and_the_game_stands_still() -> None:
    manager = create_scene_manager()
    manager.start_game("female")
    assert manager.player is not None
    assert manager.urgency is not None
    assert manager.character_session is not None
    player = manager.player
    position = player.position.copy()
    manager.urgency.base_urgency = 100

    manager.update(0.1, _empty_keys())
    assert manager.state is GameState.FAILING
    assert manager.ending_left_s == FAILING_S
    base_after_failure = manager.urgency.base_urgency
    keys = _empty_keys()
    keys[pygame.K_w] = True
    manager.update(1, keys)

    assert manager.failure_reason is FailureReason.URGENCY
    assert manager.character_session.failures == 1
    assert manager.ending_left_s == pytest.approx(FAILING_S - 1)
    assert manager.player.position == position
    assert manager.urgency.base_urgency == base_after_failure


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
    _to_results(manager)

    manager.handle_event(pygame.event.Event(pygame.KEYDOWN, {"key": pygame.K_ESCAPE}))

    assert manager.state is GameState.START
    assert manager.character_session is None
    assert manager.attempt is None
    assert manager.player is None
    assert manager.urgency is None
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
        3 if new_gender == "male" else 4
    )


def test_the_results_go_to_choosing_after_five_seconds_or_at_a_click() -> None:
    """G1: no retrying, no counting down paused over buttons."""
    for click in (False, True):
        manager = create_scene_manager()
        manager.start_game("female")
        manager.finish_attempt(FailureReason.URGENCY)
        _to_results(manager)
        if click:
            _click(manager, (5, 5))
        else:
            manager.update(RESULTS_S - 0.1, _empty_keys())
            assert manager.state is GameState.GAME_OVER
            manager.update(0.11, _empty_keys())
        assert manager.state is GameState.START
        assert manager.character_session is None and manager.player is None


def test_choosing_the_way_out_asks_to_close_and_the_board_opens_and_closes() -> None:
    """G1: the choosing screen's two others."""
    manager = create_scene_manager()
    _past_cover(manager)
    scene = manager.current_scene
    _click(manager, scene.buttons["board"].center)
    assert scene.board_open and manager.state is GameState.START
    manager.handle_event(pygame.event.Event(pygame.KEYDOWN, {"key": pygame.K_RETURN}))
    assert not scene.board_open and manager.player is None  # (Enter shut it, chose nothing)
    manager.update(0.1, _empty_keys(), scene.buttons["exit"].center)  # pointed at
    assert scene.selected == "exit" and not manager.quit_requested
    manager.handle_event(pygame.event.Event(pygame.KEYDOWN, {"key": pygame.K_RETURN}))
    assert manager.quit_requested and manager.player is None
