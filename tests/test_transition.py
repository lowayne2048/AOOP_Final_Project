"""Task 06B-1: the scene-change transition."""

import pygame
import pytest

from map_data import HALLWAY_MAP
from map_renderer import MapRenderer
from scenes import GameState, HallwayScene, RestroomScene, SceneManager
from transition import FadeTransition, Transition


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


def _manager_in_transition() -> SceneManager:
    manager = SceneManager(MapRenderer())
    manager.start_game("male")
    door = next(door for door in HALLWAY_MAP.doors if door.destination == "mens")
    manager.walk_into_restroom(door)
    return manager


def test_switch_happens_once_at_the_midpoint() -> None:
    calls = []
    transition = FadeTransition(lambda: calls.append(transition.elapsed_s))

    transition.update(0.24)
    assert calls == []
    transition.update(0.02)
    assert len(calls) == 1
    transition.update(0.3)
    assert len(calls) == 1
    assert transition.done


def test_default_duration_is_half_a_second() -> None:
    transition = FadeTransition(lambda: None)

    assert transition.duration_s == 0.5
    transition.update(0.49)
    assert not transition.done
    transition.update(0.01)
    assert transition.done


def test_one_long_frame_still_switches() -> None:
    calls = []
    transition = FadeTransition(lambda: calls.append(1))

    transition.update(2.0)

    assert calls == [1]
    assert transition.done


def test_fade_darkens_then_clears() -> None:
    transition = FadeTransition(lambda: None)
    alphas = [transition.alpha]
    for _ in range(10):
        transition.update(0.05)
        alphas.append(transition.alpha)

    assert alphas[0] == 0
    assert alphas[5] == 255
    assert alphas[-1] == 0
    assert alphas[:6] == sorted(alphas[:6])
    assert alphas[5:] == sorted(alphas[5:], reverse=True)


def test_fade_draws_its_colour_over_the_screen() -> None:
    transition = FadeTransition(lambda: None, color=(0, 0, 0))
    transition.update(0.25)
    surface = pygame.Surface((40, 30))
    surface.fill((200, 200, 200))

    transition.draw(surface)

    assert surface.get_at((20, 15))[:3] == (0, 0, 0)


def test_base_transition_needs_a_subclass_to_draw() -> None:
    transition = Transition(lambda: None)

    with pytest.raises(NotImplementedError):
        transition.draw(pygame.Surface((10, 10)))
    with pytest.raises(ValueError):
        Transition(lambda: None, duration_s=0)


def test_only_one_transition_at_a_time() -> None:
    manager = _manager_in_transition()
    first = manager.transition

    manager.walk_out_of_restroom()

    assert manager.transition is first


def test_player_cannot_move_or_act_during_the_transition() -> None:
    manager = _manager_in_transition()
    start = manager.player.position.copy()

    manager.update(0.1, _keys(d=True, s=True))
    manager.handle_event(pygame.event.Event(pygame.KEYDOWN, {"key": pygame.K_e}))

    assert manager.player.position == start
    assert isinstance(manager.current_scene, HallwayScene)

    manager.update(0.2, _keys(w=True))
    assert isinstance(manager.current_scene, RestroomScene)
    arrived = manager.player.position.copy()
    manager.update(0.1, _keys(w=True))
    assert manager.player.position == arrived


def test_urgency_keeps_rising_during_the_transition() -> None:
    manager = _manager_in_transition()
    before = manager.urgency.base_urgency

    manager.update(0.2, _keys())

    assert manager.urgency.base_urgency > before


def test_pause_freezes_the_transition() -> None:
    manager = _manager_in_transition()
    manager.update(0.1, _keys())
    elapsed = manager.transition.elapsed_s

    manager.handle_event(pygame.event.Event(pygame.KEYDOWN, {"key": pygame.K_ESCAPE}))
    assert manager.state is GameState.PAUSED
    manager.update(1.0, _keys())

    assert manager.transition.elapsed_s == elapsed
    assert isinstance(manager.current_scene, HallwayScene)


def test_starting_over_drops_an_unfinished_transition() -> None:
    manager = _manager_in_transition()

    manager.change_character()
    assert manager.transition is None

    manager = _manager_in_transition()
    manager.change_character()
    manager.start_game("male")
    assert manager.transition is None


def test_fade_is_drawn_while_transitioning() -> None:
    manager = _manager_in_transition()
    manager.update(0.25, _keys())
    surface = pygame.Surface((1280, 720))

    manager.render(surface)

    # The middle of the screen is fully dark at the midpoint.
    assert surface.get_at((640, 360))[:3] == (0, 0, 0)
