"""07T-2a: developer tools (time control, overlay, start options)."""

import pygame
import pytest

from debug_tools import FRAME_S, MAX_CATCH_UP, SPEEDS, DebugClock, DebugTools
from main import parse_args
from map_data import HALLWAY_MAP
from map_renderer import MapRenderer
from scenes import SceneManager


@pytest.fixture(autouse=True)
def initialize_pygame_font() -> None:
    pygame.font.init()


def _keys() -> dict[int, bool]:
    return {key: False for key in (pygame.K_a, pygame.K_d, pygame.K_w, pygame.K_s,
                                   pygame.K_LSHIFT, pygame.K_RSHIFT)}


def _game(seed: int = 3) -> SceneManager:
    manager = SceneManager(MapRenderer(), npc_traffic=True, rng_seed=seed)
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


def test_number_keys_work_the_tools_and_other_keys_go_to_the_game() -> None:
    manager = _game()
    tools = DebugTools()

    assert tools.handle_key(pygame.K_1, manager) and not tools.overlay
    assert tools.handle_key(pygame.K_2, manager) and tools.clock.paused
    assert tools.handle_key(pygame.K_3, manager)
    assert tools.clock.frames(FRAME_S) == 1
    assert tools.handle_key(pygame.K_5, manager) and tools.clock.speed == 2
    assert tools.handle_key(pygame.K_4, manager) and tools.clock.speed == 1
    assert tools.handle_key(pygame.K_6, manager) and manager.urgency_frozen
    assert tools.handle_key(pygame.K_6, manager) and not manager.urgency_frozen
    # R1b, R1c: 7 to 9 work the first-person view (tests/test_fp_view.py).
    for key in (pygame.K_w, pygame.K_e, pygame.K_ESCAPE, pygame.K_0):
        assert not tools.handle_key(key, manager)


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


# --- Overlay ----------------------------------------------------------------


def _snapshot(manager: SceneManager):
    return [
        (trip.npc.npc_id, tuple(trip.npc.position), trip.phase, list(trip.walker.waypoints))
        for traffic in manager.traffic.values()
        for trip in traffic.trips
    ], manager.rng.getstate()


@pytest.mark.parametrize("where", ["hallway", "mens"])
def test_overlay_draws_without_changing_the_game(where) -> None:
    manager = _game()
    if where != "hallway":
        door = next(d for d in HALLWAY_MAP.doors if d.destination == where)
        manager.enter_restroom(door)
    for _ in range(60 * 60):
        manager.urgency.base_urgency = 0
        manager.update(FRAME_S, _keys())
    surface = pygame.Surface((1280, 720))
    manager.render(surface)
    before_pixels = pygame.image.tobytes(surface, "RGB")
    before = _snapshot(manager)

    DebugTools(seed=3).draw(surface, manager)

    assert _snapshot(manager) == before
    assert pygame.image.tobytes(surface, "RGB") != before_pixels


def test_overlay_off_draws_nothing() -> None:
    manager = _game()
    surface = pygame.Surface((1280, 720))
    manager.render(surface)
    before = pygame.image.tobytes(surface, "RGB")
    tools = DebugTools()
    tools.overlay = False

    tools.draw(surface, manager)

    assert pygame.image.tobytes(surface, "RGB") == before


def test_overlay_draws_on_the_start_screen_too() -> None:
    manager = SceneManager(MapRenderer(), npc_traffic=True, rng_seed=1)
    surface = pygame.Surface((1280, 720))
    DebugTools().draw(surface, manager)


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
