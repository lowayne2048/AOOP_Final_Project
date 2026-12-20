"""Task 04E: the player using a toilet, and the success flow."""

import pygame
import pytest

from floor_plan import floor_plan
from game_session import FailureReason
from map_data import HOME_FLOOR, MENS_RESTROOM_MAP, WOMENS_RESTROOM_MAP
from npc import MaleDelinquentStudent, MaleNormalStudent
from floor_scene import PlayScene
from scenes import RESULTS_S, GameState, SceneManager
from stall import Availability, LockState, ResultCode
from stall_manager import StallManager
from behavior import LongUseBehavior
from tests.big_map import get_it_out, go_into, start_in_restroom


@pytest.fixture(autouse=True)
def initialize_pygame_font() -> None:
    pygame.font.init()


# RF-2b: 2F's restrooms of the big map (the old ones' stalls opened to the
# side, these to the north: IN is walking into a stall, OUT out of it).
ALL_STALLS = [
    ("mens" if config.stall_id.startswith("mens") else "womens",
     "male" if config.stall_id.startswith("mens") else "female", config.stall_id)
    for config in floor_plan(HOME_FLOOR).map.stalls
]
IN, OUT = pygame.K_w, pygame.K_s


def _keys() -> dict[int, bool]:
    return {key: False for key in (pygame.K_a, pygame.K_d, pygame.K_w, pygame.K_s)}


def _press(target, key: int) -> None:
    target.handle_event(pygame.event.Event(pygame.KEYDOWN, {"key": key}))


def _start_in_restroom(restroom_id: str, gender: str) -> tuple[SceneManager, PlayScene]:
    return start_in_restroom(restroom_id, gender)


def _step_in(manager: SceneManager, stall) -> None:
    """Push the door open from the aisle and walk on just into the stall
    (the door still open behind)."""
    _stand_at(manager, _in_the_doorway(stall))
    for _ in range(180):
        if stall.is_inside(manager.player.rect.center) and stall.is_near_toilet(manager.player.rect.center):
            break
        _walk(manager, IN, 1 / 60)
    assert stall.is_inside(manager.player.rect.center)


def _in_the_doorway(stall) -> tuple[float, float]:
    """In the middle of the opening the door leaves when fully open (its
    panel takes 2 px on the hinge side)."""
    x, y = stall.interaction_point
    return (x + 2, y) if stall.door.hinge[0] < x else (x - 2, y)


def _stand_at(manager: SceneManager, point: tuple[int, int]) -> None:
    player = manager.player
    player.position.update(point[0] - player.width // 2, point[1] - player.height // 2)


def _walk(manager: SceneManager, key: int, seconds: float) -> None:
    keys = _keys()
    keys[key] = True
    for _ in range(round(seconds * 60)):
        manager.update(1 / 60, keys)


def _wait(manager: SceneManager, seconds: float) -> None:
    for _ in range(round(seconds * 60)):
        manager.update(1 / 60, _keys())


def _walk_to_toilet(manager: SceneManager, scene: PlayScene, stall_id: str):
    """Push the stall's door open from the aisle, walk in up to the toilet,
    let the door shut."""
    stall = scene.stall_manager.get_stall(stall_id)
    _stand_at(manager, _in_the_doorway(stall))
    _walk(manager, IN, 3.0)
    assert scene.current_stall() is stall
    assert stall.is_near_toilet(manager.player.rect.center)
    _wait(manager, 3.0)
    assert stall.door.is_fully_closed
    return stall


# --- Stall.check_player_use -------------------------------------------------


def _ready_stall():
    manager = StallManager.from_map_data(MENS_RESTROOM_MAP)
    stall = manager.get_stall("mens-1")
    x, y, _, height = stall.toilet_rect
    by_toilet = (x - 14, y + height // 2)
    assert stall.is_inside(by_toilet)
    return stall, by_toilet


def test_player_can_use_when_every_condition_holds_and_check_changes_nothing() -> None:
    stall, by_toilet = _ready_stall()
    stall.lock_door()

    result = stall.check_player_use(by_toilet)

    assert result.success
    assert result.result_code is ResultCode.PLAYER_CAN_USE
    assert result.state_changed is False
    assert stall.lock_state is LockState.LOCKED
    assert stall.occupant is None


def test_use_requires_being_inside_the_stall() -> None:
    stall, _ = _ready_stall()
    stall.lock_door()

    result = stall.check_player_use(stall.interaction_point)

    assert not result.success
    assert result.result_code is ResultCode.NOT_INSIDE_STALL


@pytest.mark.parametrize("availability", [Availability.OUT_OF_ORDER])
def test_use_requires_an_available_stall(availability: Availability) -> None:
    stall, by_toilet = _ready_stall()
    stall.set_availability(availability)

    result = stall.check_player_use(by_toilet)

    assert not result.success
    assert result.result_code is ResultCode.STALL_UNAVAILABLE


def test_use_requires_no_one_else_inside() -> None:
    stall, by_toilet = _ready_stall()
    stall.set_occupant(MaleNormalStudent("npc-in", "Already here"))
    stall.lock_door()

    result = stall.check_player_use(by_toilet)

    assert not result.success
    assert result.result_code is ResultCode.STALL_OCCUPIED


def test_use_requires_being_next_to_the_toilet() -> None:
    stall, _ = _ready_stall()
    stall.lock_door()

    result = stall.check_player_use(stall.inside_interaction_point)

    assert not result.success
    assert result.result_code is ResultCode.TOO_FAR_FROM_TOILET


def test_use_requires_the_door_fully_closed() -> None:
    stall, by_toilet = _ready_stall()
    stall.pull_door()
    stall.update_door(0.1)

    result = stall.check_player_use(by_toilet)

    assert not result.success
    assert result.result_code is ResultCode.DOOR_MUST_BE_CLOSED


def test_use_needs_the_door_shut_not_locked() -> None:
    """G4-5a (the user): shut is enough (it was: locked too)."""
    stall, by_toilet = _ready_stall()
    assert stall.lock_state is not LockState.LOCKED

    result = stall.check_player_use(by_toilet)

    assert result.success


@pytest.mark.parametrize("map_data", [MENS_RESTROOM_MAP, WOMENS_RESTROOM_MAP])
def test_each_stall_knows_its_own_toilet(map_data) -> None:
    toilets = [fixture.rect for fixture in map_data.fixtures if fixture.kind == "stall"]

    assert [config.toilet_rect for config in map_data.stalls] == toilets
    for config in map_data.stalls:
        interior = pygame.Rect(config.interior_rect)
        assert interior.contains(pygame.Rect(config.toilet_rect))


# --- Using a toilet in the restroom ----------------------------------------


@pytest.mark.parametrize(("restroom_id", "gender", "stall_id"), ALL_STALLS)
def test_every_stall_can_be_used_to_win(restroom_id: str, gender: str, stall_id: str) -> None:
    manager, scene = _start_in_restroom(restroom_id, gender)
    stall = _walk_to_toilet(manager, scene, stall_id)

    _press(manager, pygame.K_l)
    assert stall.lock_state is LockState.LOCKED
    get_it_out(manager)  # (G4-5a: sit down, push it all out)

    assert manager.state is GameState.SUCCESS
    assert manager.attempt.succeeded
    assert not manager.attempt.active
    assert manager.character_session.successes == 1
    assert manager.character_session.failures == 0


def test_k_outside_a_stall_knocks_and_never_wins() -> None:
    manager, scene = _start_in_restroom("mens", "male")
    stall = scene.stall_manager.get_stall("mens-1")
    stall.lock_door()
    _stand_at(manager, stall.interaction_point)

    _press(manager, pygame.K_k)  # B6 (the user): K knocks

    assert manager.state is GameState.PLAYING
    assert scene.interaction_message == "No response."


def test_e_no_longer_knocks_nor_f_opens_the_door() -> None:
    """B6 (the user): K knocks, P opens; E is the toilet only."""
    manager, scene = _start_in_restroom("mens", "male")
    stall = scene.stall_manager.get_stall("mens-1")
    _stand_at(manager, stall.interaction_point)
    _press(manager, pygame.K_e)
    assert scene.interaction_message is None
    stall = _walk_to_toilet(manager, scene, "mens-2")
    assert stall.door.is_fully_closed
    _press(manager, pygame.K_f)
    _press(manager, pygame.K_k)  # (inside: no knocking either)
    _wait(manager, 0.5)
    assert stall.door.is_fully_closed and scene.interaction_message is None


def test_e_inside_with_door_still_open_asks_to_close_it() -> None:
    manager, scene = _start_in_restroom("mens", "male")
    stall = scene.stall_manager.get_stall("mens-1")
    _step_in(manager, stall)
    assert not stall.door.is_fully_closed

    _press(manager, pygame.K_e)

    assert manager.state is GameState.PLAYING
    assert scene.interaction_message == "Close the door first."


def test_e_with_the_door_shut_but_unlocked_sits_down() -> None:
    """G4-5a (the user): shut is enough (it was: lock it first)."""
    manager, scene = _start_in_restroom("mens", "male")
    stall = _walk_to_toilet(manager, scene, "mens-1")

    _press(manager, pygame.K_e)

    assert manager.state is GameState.PLAYING and stall.lock_state is not LockState.LOCKED
    assert manager.defecation is not None and manager.defecation.stall is stall


def test_e_inside_but_away_from_the_toilet_does_nothing() -> None:
    manager, scene = _start_in_restroom("mens", "male")
    stall = _walk_to_toilet(manager, scene, "mens-1")
    _press(manager, pygame.K_l)
    x, y = stall.inside_interaction_point
    away = (x, y + 15)  # by the door, at the far end from the toilet
    assert stall.is_inside(away) and not stall.is_near_toilet(away)
    _stand_at(manager, away)
    scene.interaction_message = None

    _press(manager, pygame.K_e)

    assert manager.state is GameState.PLAYING
    assert scene.interaction_message is None
    assert stall.lock_state is LockState.LOCKED


def test_standing_inside_an_out_of_order_stall_never_wins() -> None:
    manager, scene = _start_in_restroom("womens", "female")
    stall = scene.stall_manager.get_stall("womens-3")
    _step_in(manager, stall)
    stall.set_availability(Availability.OUT_OF_ORDER)  # (B3-3: in place of cleaning)
    assert scene.current_stall() is stall
    assert stall.is_near_toilet(manager.player.rect.center)

    _press(manager, pygame.K_l)
    assert stall.lock_state is LockState.UNLOCKED
    _press(manager, pygame.K_e)

    assert manager.state is GameState.PLAYING
    assert scene.interaction_message == "This stall can't be used now."


def test_a_clogged_toilet_never_wins_however_the_stall_is_shut() -> None:
    """B3-1: one may go in, lock the door, and not use it."""
    manager, scene = _start_in_restroom("mens", "male")
    stall = scene.stall_manager.get_stall("mens-2")
    stall.clog()
    _walk_to_toilet(manager, scene, "mens-2")
    _press(manager, pygame.K_l)
    assert stall.lock_state is LockState.LOCKED
    _press(manager, pygame.K_e)

    assert manager.state is GameState.PLAYING
    assert scene.interaction_message == "The toilet is clogged."


def test_stall_with_an_npc_inside_never_wins() -> None:
    # 05C: the player can no longer follow anyone into an occupied stall, so
    # opening it and walking in leaves them outside, and E cannot win.
    # (Stall.check_player_use still refuses an occupied stall on its own.)
    manager, scene = _start_in_restroom("mens", "male")
    stall = scene.stall_manager.get_stall("mens-3")
    smoker = MaleDelinquentStudent(
        "long", "Long stayer", behavior=LongUseBehavior(), behavior_context={"long_use_allowed": True}
    )
    scene.stall_manager.enter_stall(smoker, stall)  # unlocked (was debug_stalls')
    assert stall.occupant is not None
    _stand_at(manager, _in_the_doorway(stall))
    _walk(manager, IN, 3.0)

    assert scene.current_stall() is None
    assert not stall.is_inside(manager.player.rect.center)

    _press(manager, pygame.K_e)

    assert manager.state is GameState.PLAYING


def test_using_the_other_restroom_still_counts() -> None:
    manager, scene = _start_in_restroom("womens", "male")
    _walk_to_toilet(manager, scene, "womens-1")
    _press(manager, pygame.K_l)

    get_it_out(manager)
    # G4-5b: done in the other's restroom, a success once out of it
    assert manager.state is GameState.PLAYING
    _stand_at(manager, (3925, 560))
    manager.update(1 / 60, _keys())

    assert manager.state is GameState.SUCCESS


# --- Lock key -----------------------------------------------------------------


def test_l_outside_a_stall_does_nothing() -> None:
    manager, scene = _start_in_restroom("mens", "male")
    stall = scene.stall_manager.get_stall("mens-1")
    _stand_at(manager, stall.interaction_point)

    _press(manager, pygame.K_l)

    assert stall.lock_state is LockState.UNLOCKED
    assert scene.interaction_message is None


def test_l_needs_the_door_closed_then_toggles_the_lock() -> None:
    manager, scene = _start_in_restroom("mens", "male")
    stall = scene.stall_manager.get_stall("mens-1")
    _step_in(manager, stall)

    _press(manager, pygame.K_l)
    assert stall.lock_state is LockState.UNLOCKED
    assert scene.interaction_message == "Close the door first."

    _walk(manager, IN, 2.0)  # up to the toilet, clear of the door
    _wait(manager, 3.0)
    _press(manager, pygame.K_l)
    assert stall.lock_state is LockState.LOCKED
    _press(manager, pygame.K_l)
    assert stall.lock_state is LockState.UNLOCKED


def test_locked_door_cannot_be_opened_from_inside_until_unlocked() -> None:
    manager, scene = _start_in_restroom("mens", "male")
    stall = _walk_to_toilet(manager, scene, "mens-1")
    _press(manager, pygame.K_l)
    _stand_at(manager, stall.inside_interaction_point)

    _press(manager, pygame.K_p)
    assert scene.interaction_message == "Unlock the door first (L)."
    assert stall.door.is_fully_closed

    _press(manager, pygame.K_l)
    _press(manager, pygame.K_p)
    _walk(manager, OUT, 1.0)
    assert scene.current_stall() is None


# --- Success state ----------------------------------------------------------


def _win(manager: SceneManager, scene: PlayScene) -> None:
    _walk_to_toilet(manager, scene, "mens-1")
    _press(manager, pygame.K_l)
    get_it_out(manager)
    assert manager.state is GameState.SUCCESS


def test_success_freezes_the_game_and_records_the_attempt() -> None:
    manager, scene = _start_in_restroom("mens", "male")
    _win(manager, scene)
    attempt = manager.attempt
    urgency = manager.urgency.total_urgency
    position = manager.player.position.copy()

    assert attempt.elapsed_s == pytest.approx(6.1, abs=0.05)  # (G4-5a: and a push)
    assert attempt.final_urgency == pytest.approx(urgency) == 0  # (all out)

    _walk(manager, pygame.K_a, RESULTS_S - 0.5)  # (G1: then choosing again)

    assert manager.state is GameState.SUCCESS
    assert manager.attempt is attempt
    assert manager.urgency.total_urgency == urgency
    assert manager.player.position == position
    assert attempt.elapsed_s == pytest.approx(6.1, abs=0.05)


def test_success_cannot_be_counted_twice_or_after_game_over() -> None:
    manager, scene = _start_in_restroom("mens", "male")
    _win(manager, scene)

    assert manager.complete_attempt() is False
    assert manager.finish_attempt(FailureReason.URGENCY) is False
    assert manager.character_session.successes == 1
    assert manager.character_session.failures == 0

    other, _ = _start_in_restroom("mens", "male")
    other.finish_attempt(FailureReason.URGENCY)
    assert other.complete_attempt() is False
    assert other.character_session.successes == 0


def test_a_success_is_kept_on_the_leaderboard_and_the_results_shown() -> None:
    """G1: at which second of which break it was done."""
    manager, scene = _start_in_restroom("mens", "male")
    manager.break_s = 42.0
    _win(manager, scene)

    assert manager.state is GameState.SUCCESS
    record = manager.leaderboard.records[-1]
    assert record.succeeded and record.break_number == 1 and record.gender == "male"
    assert record.second == pytest.approx(manager.attempt.break_s, abs=0.05)
    assert record.second >= 42.0
    assert manager.last_place == 1


def test_escape_after_success_returns_to_character_select() -> None:
    manager, scene = _start_in_restroom("mens", "male")
    _win(manager, scene)

    _press(manager, pygame.K_ESCAPE)

    assert manager.state is GameState.START
    assert manager.character_session is None


def test_a_click_on_the_results_goes_to_choosing_and_so_does_waiting() -> None:
    """G1: no retrying from the results."""
    for click in (True, False):
        manager, scene = _start_in_restroom("mens", "male")
        _win(manager, scene)
        if click:
            manager.handle_event(pygame.event.Event(pygame.MOUSEBUTTONDOWN, {"button": 1, "pos": (1, 1)}), (640, 360))
        else:
            manager.update(RESULTS_S - 0.1, {})
            assert manager.state is GameState.SUCCESS
            manager.update(0.2, {})
        assert manager.state is GameState.START
        assert manager.character_session is None
