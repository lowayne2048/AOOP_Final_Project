"""G2: the loading screen and the fly-in, as the game sees them."""

from collections import defaultdict

import pygame

from scenes import FLY_IN_S, INTRO_S, GameState, SceneManager

FRAME_S = 1 / 60


def _run(manager: SceneManager, seconds: float) -> None:
    for _ in range(round(seconds / FRAME_S)):
        manager.update(FRAME_S, defaultdict(bool))


def _key(manager: SceneManager) -> None:
    manager.handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_SPACE))


def test_the_game_waits_for_its_world_and_is_skipped_only_once_it_is_built() -> None:
    manager = SceneManager()
    manager.intro = True
    manager.start_game("male")
    assert manager.state is GameState.LOADING
    _key(manager)  # (not built yet: not skipped)
    _run(manager, INTRO_S + 1.0)
    assert manager.state is GameState.LOADING and manager.break_s == 0  # nobody moves yet

    manager.world_ready = True
    _key(manager)
    _run(manager, FRAME_S)
    assert manager.state is GameState.FLY_IN
    _run(manager, FLY_IN_S - 0.1)
    assert manager.state is GameState.FLY_IN and manager.break_s == 0
    _run(manager, 0.2)
    assert manager.state is GameState.PLAYING


def test_unskipped_the_photos_are_all_seen_first() -> None:
    manager = SceneManager()
    manager.intro = True
    manager.world_ready = True
    manager.start_game("female")
    _run(manager, INTRO_S - 0.1)
    assert manager.state is GameState.LOADING
    _run(manager, 0.2)
    assert manager.state is GameState.FLY_IN


def test_with_no_intro_the_game_starts_at_once() -> None:
    manager = SceneManager()
    manager.start_game("male")
    assert manager.state is GameState.PLAYING


def test_the_fly_in_is_skipped_by_a_key_or_a_click_straight_to_the_desk() -> None:
    """B6 (the user)."""
    for press in (_key, lambda manager: manager.handle_event(pygame.event.Event(pygame.MOUSEBUTTONDOWN, button=1, pos=(0, 0)))):
        manager = SceneManager()
        manager.intro = True
        manager.world_ready = True
        manager.start_game("male")
        press(manager)
        _run(manager, FRAME_S)
        assert manager.state is GameState.FLY_IN
        _run(manager, 0.5)
        press(manager)
        assert manager.state is GameState.PLAYING and manager.break_s == 0
