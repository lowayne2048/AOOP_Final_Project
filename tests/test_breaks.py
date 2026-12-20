"""M5-3b: the break ends, class is passed over (the screen dark) and the next
break begins, the player at their desk again, their urgency as it was."""

import pygame
import pytest

from class_roster import Whereabouts
from frontend3d.hud3d import FADE_S, SHADE_STEPS, break_clock, hud_of, shade_of
from game_session import FailureReason
from hud import PauseMenuAction
from scenes import CLASS_TIME_S, LAST_BREAK, GameState, SceneManager
from traffic_settings import BREAK_LENGTH_S

FRAME_S = 1 / 60
KEYS = {key: False for key in (pygame.K_w, pygame.K_a, pygame.K_s, pygame.K_d, pygame.K_LSHIFT, pygame.K_RSHIFT)}


@pytest.fixture(autouse=True)
def initialize_pygame_font() -> None:
    pygame.font.init()


def _game(npcs: bool = False, length_s: float = 2.0) -> SceneManager:
    manager = SceneManager(npc_traffic=npcs, rng_seed=3)
    manager.first_person = True
    manager.start_game("male")
    manager.break_length_s = length_s
    return manager


def _run(manager: SceneManager, seconds: float, keys=KEYS) -> None:
    for _ in range(round(seconds / FRAME_S)):
        manager.update(FRAME_S, keys)


def test_a_break_lasts_three_minutes_for_now() -> None:
    assert SceneManager().break_length_s == BREAK_LENGTH_S == 180


def test_at_the_bell_class_passes_over_to_the_next_break_at_the_desk() -> None:
    manager = _game()
    scene, player = manager.current_scene, manager.player
    seat = player.rect.center
    player.position.x += 300  # off down the room
    _run(manager, 1.9)
    assert manager.state is GameState.PLAYING and manager.break_number == 1
    _run(manager, 0.2)
    assert manager.state is GameState.IN_CLASS
    urgency = manager.urgency.total_urgency
    # In class the game stands still: urgency too.
    _run(manager, CLASS_TIME_S - 0.1)
    assert manager.state is GameState.IN_CLASS and manager.urgency.total_urgency == urgency
    _run(manager, 0.2)
    assert manager.state is GameState.PLAYING
    assert manager.break_number == 2 and manager.attempt.breaks == 2 and manager.break_s < 0.2
    assert manager.player is player and manager.current_scene is not scene
    assert player.rect.center == seat
    assert manager.urgency.total_urgency == pytest.approx(urgency, abs=0.5)
    # A new attempt starts at the first break again.
    manager.finish_attempt(FailureReason.GIVE_UP)
    manager.change_character()  # G1: no retrying; choosing again
    manager.start_game("male")
    assert manager.break_number == 1 and manager.break_s == 0


def test_skipping_a_break_passes_over_class_to_the_next() -> None:
    """G1: the pause menu's 略過這節下課."""
    manager = _game(length_s=60.0)
    _run(manager, 0.5)
    manager.handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_ESCAPE))
    manager.handle_event(pygame.event.Event(pygame.MOUSEBUTTONDOWN, button=1, pos=(0, 0)),
                         manager.pause_menu.buttons[PauseMenuAction.SKIP_BREAK].center)
    assert manager.state is GameState.IN_CLASS
    _run(manager, CLASS_TIME_S + 0.1)
    assert manager.state is GameState.PLAYING and manager.break_number == 2
    assert manager.attempt.active and manager.character_session.failures == 0


def test_the_last_break_over_is_a_failure() -> None:
    """G1: the day ends with break LAST_BREAK; skipping it too."""
    for skip in (False, True):
        manager = _game()
        manager.urgency_frozen = True
        manager.break_number = LAST_BREAK
        if skip:
            manager.skip_break()
        else:
            _run(manager, 2.1)
        assert manager.state is GameState.FAILING
        assert manager.failure_reason is FailureReason.URGENCY
        record = manager.leaderboard.records[-1]
        assert not record.succeeded and record.break_number == LAST_BREAK
        assert record.second == pytest.approx(0.0 if skip else 2.0, abs=0.05)


def test_in_class_the_keys_do_nothing() -> None:
    manager = _game(length_s=FRAME_S)
    _run(manager, 2 * FRAME_S)
    assert manager.state is GameState.IN_CLASS
    manager.handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_ESCAPE))
    assert manager.state is GameState.IN_CLASS
    before = manager.player.position.copy()
    _run(manager, 0.5, {**KEYS, pygame.K_w: True})
    assert manager.player.position == before


def test_the_same_people_sit_at_their_desks_again_and_the_restrooms_start_over() -> None:
    manager = _game(npcs=True, length_s=20.0)
    school = manager.school
    rosters = school.rosters()
    people = {floor: {n: dict(r.members) for n, r in classes.items()} for floor, classes in rosters.items()}
    at_desk = {floor: {n: set(r.seats(Whereabouts.AT_DESK)) for n, r in classes.items()} for floor, classes in rosters.items()}
    _run(manager, 20.0)
    assert any(r.left for classes in school.rosters().values() for r in classes.values())
    _run(manager, CLASS_TIME_S + FRAME_S)
    assert manager.break_number == 2
    again = school.rosters()
    for floor, classes in again.items():
        for number, roster in classes.items():
            assert roster.members == people[floor][number]
            # (M5-3c: those in a restroom at the bell left their desks for it.)
            assert roster.returned == 0 and roster.left == roster.count(Whereabouts.AWAY)
    for floor, classes in again.items():
        for number, roster in classes.items():
            # At their desks as at the first bell, but those in a restroom
            # at this bell.
            away = set(roster.seats(Whereabouts.AWAY))
            assert set(roster.seats(Whereabouts.AT_DESK)) | away >= at_desk[floor][number]
            assert not roster.seats(Whereabouts.BACK)
    assert all(traffic.elapsed_s < 0.1 for traffic in school.traffic.values())


def test_the_clock_and_the_dark_screen() -> None:
    assert break_clock(1, 180.0) == "第 1 節下課　3:00"
    assert break_clock(2, 59.2) == "第 2 節下課　1:00"
    assert break_clock(3, 0.0) == "第 3 節下課　0:00"
    manager = _game()
    # G4-4 (the user): the HUD says which break, not how long it has left
    assert shade_of(manager) == 0 and hud_of(manager).clock == "第 1 節下課"
    _run(manager, 2.0 + FRAME_S)
    assert manager.state is GameState.IN_CLASS and hud_of(manager).in_class
    _run(manager, FADE_S / 2)
    assert 0 < shade_of(manager) < SHADE_STEPS
    _run(manager, FADE_S / 2 + FRAME_S)
    assert shade_of(manager) == SHADE_STEPS
    _run(manager, CLASS_TIME_S - FADE_S)
    assert manager.state is GameState.PLAYING and shade_of(manager) == SHADE_STEPS
    _run(manager, FADE_S / 2)
    assert 0 < shade_of(manager) < SHADE_STEPS and not hud_of(manager).in_class
    _run(manager, FADE_S)
    assert shade_of(manager) == 0
