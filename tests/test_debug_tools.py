"""07T-2a: developer tools (time control, start options; RF-2a: the top-down
overlay is gone, frontend3d/tests/test_debug3d.py has the 3D tools)."""

import pygame
import pytest

from debug_tools import FRAME_S, MAX_CATCH_UP, SPEEDS, DebugClock
from main import parse_args
from scenes import SceneManager


@pytest.fixture(autouse=True)
def initialize_pygame_font() -> None:
    pygame.font.init()


def _keys() -> dict[int, bool]:
    return {key: False for key in (pygame.K_a, pygame.K_d, pygame.K_w, pygame.K_s,
                                   pygame.K_LSHIFT, pygame.K_RSHIFT)}


def _game(seed: int = 3) -> SceneManager:
    manager = SceneManager(npc_traffic=True, rng_seed=seed)
    manager.start_game("male")
    return manager


# --- Time -------------------------------------------------------------------


@pytest.mark.parametrize("speed", SPEEDS)
def test_clock_runs_speed_frames_per_drawn_frame(speed) -> None:
    clock = DebugClock(speed)
    assert [clock.frames(FRAME_S) for _ in range(3)] == [speed] * 3


def test_clock_keeps_real_time_when_drawn_frames_come_unevenly() -> None:
    clock = DebugClock(1)
    # Two drawn frames at 120 fps make one game frame.
    assert clock.frames(FRAME_S / 2) == 0
    assert clock.frames(FRAME_S / 2) == 1


def test_clock_catches_up_only_a_little_and_then_runs_slower() -> None:
    clock = DebugClock(2)
    assert clock.frames(1.0) == 2 * MAX_CATCH_UP
    # The rest of the lag is dropped, not caught up later.
    assert clock.frames(FRAME_S) == 2


def test_paused_clock_runs_nothing_but_single_steps() -> None:
    clock = DebugClock(4)
    clock.toggle_pause()
    assert clock.frames(FRAME_S) == 0
    clock.step()
    assert clock.frames(FRAME_S) == 1
    assert clock.frames(FRAME_S) == 0
    clock.toggle_pause()
    assert clock.frames(FRAME_S) == 4


def test_step_does_nothing_while_running() -> None:
    clock = DebugClock(1)
    clock.step()
    assert clock.frames(FRAME_S) == 1


def test_speed_goes_up_and_down_within_its_steps() -> None:
    clock = DebugClock(1)
    clock.slower()
    assert clock.speed == 1
    for _ in range(len(SPEEDS) + 1):
        clock.faster()
    assert clock.speed == SPEEDS[-1]
    clock.slower()
    assert clock.speed == SPEEDS[-2]
    with pytest.raises(ValueError):
        DebugClock(3)


# --- Keys -------------------------------------------------------------------


def test_frozen_urgency_neither_rises_nor_fails() -> None:
    manager = _game()
    manager.urgency.base_urgency = 99.5
    manager.urgency_frozen = True
    keys = _keys()
    keys[pygame.K_a] = True
    keys[pygame.K_LSHIFT] = True

    for _ in range(10 * 60):
        manager.update(FRAME_S, keys)

    assert manager.urgency.base_urgency == 99.5
    assert manager.attempt.active


# --- Start options ------------------------------------------------------------


def test_plain_start_has_no_tools() -> None:
    args = parse_args([])
    assert not args.debug and args.seed is None and args.speed == 1


def test_seed_alone_keeps_normal_play() -> None:
    args = parse_args(["--seed", "7"])
    assert args.seed == 7 and not args.debug


def test_speed_turns_the_tools_on() -> None:
    assert parse_args(["--speed", "4"]).debug
    with pytest.raises(SystemExit):
        parse_args(["--speed", "3"])
