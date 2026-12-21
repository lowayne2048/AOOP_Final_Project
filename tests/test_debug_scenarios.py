"""G4-9 (the user): the developer tools put the game, at a letter, where a
mechanic can be tried (debug_scenarios)."""

from __future__ import annotations

import pytest

from debug_scenarios import BellSoon, OutOfTheAnus, Scenarios, TrueUrgency, every_scenario
from felt_urgency import SETTINGS
from scenes import GameState, SceneManager
from tests.big_map import keys

GAME_KEYS = set("wasdeklpmr")


def _game() -> SceneManager:
    manager = SceneManager(npc_traffic=False, rng_seed=0)
    manager.start_game("male")
    manager.felt.cramps.next_in_s = 999.0  # (no cramp of its own)
    return manager


def _run(manager: SceneManager, seconds: float) -> None:
    for _ in range(round(seconds * 60)):
        manager.update(1 / 60, keys())


def test_each_its_own_letter_none_the_games() -> None:
    letters = [scenario.key for scenario in every_scenario()]
    assert len(letters) == len(set(letters)) and all(len(key) == 1 and key.isalpha() for key in letters)
    assert not GAME_KEYS & set(letters)


def test_not_in_a_game_it_says_so_and_does_nothing() -> None:
    manager = SceneManager(npc_traffic=False, rng_seed=0)
    scenarios = Scenarios()
    assert scenarios.press("c", manager) is None
    assert scenarios.press("w", manager) == ""  # (not one of these)


def test_in_class_it_does_nothing_either() -> None:
    manager = _game()
    manager.break_s = manager.break_length_s - 0.1
    _run(manager, 0.5)
    assert manager.state is GameState.IN_CLASS and manager.felt is not None
    break_s = manager.break_s
    assert Scenarios().press("n", manager) is None and manager.break_s == break_s


def test_c_a_cramp_after_its_omen() -> None:
    manager = _game()
    felt = manager.felt
    assert Scenarios().press("c", manager) == "絞痛（先預兆）"
    _run(manager, 0.1)
    assert felt.omen and not felt.cramping
    _run(manager, SETTINGS.omen_s[1] + 0.2)
    assert felt.cramping


def test_c_even_in_a_cramps_cool_down() -> None:
    manager = _game()
    felt = manager.felt
    felt.cramps.cooling_s = 8.0
    Scenarios().press("c", manager)
    _run(manager, SETTINGS.omen_s[1] + 0.2)
    assert felt.cramping


def test_f_a_false_alarm_told_before() -> None:
    manager = _game()
    felt = manager.felt
    assert Scenarios().press("f", manager) == "假警報（有預兆）"
    assert felt.false_alarm.phase == "omen" and felt.omen
    _run(manager, SETTINGS.omen_s[1] + 2.0)
    assert felt.false_alarm.phase in ("up", "back") and felt.value > 90


def test_b_a_bump_shoots_it_up() -> None:
    manager = _game()
    assert Scenarios().press("b", manager) == "撞到暴衝"
    _run(manager, 2.5)
    assert manager.felt.bump.going and manager.felt.value >= SETTINGS.bump_level[0] - SETTINGS.drift


def test_u_the_true_urgency_50_80_95_in_turn() -> None:
    manager = _game()
    scenarios = Scenarios()
    manager.urgency.temporary_urgency = 7.0
    for level in TrueUrgency.LEVELS * 2:
        assert scenarios.press("u", manager) == f"真便意 {level:.0f}%"
        assert manager.urgency.total_urgency == level


def test_o_out_of_the_anus_moving_it_stays_out_still_it_goes_back() -> None:
    from tests.test_felt_urgency import pygame_key
    from tests.big_map import stand_at

    manager = _game()
    felt = manager.felt
    assert Scenarios().press("o", manager) == OutOfTheAnus.name
    assert felt.cramping and felt.value > 100
    _run(manager, 1.0)
    assert felt.value < 100  # (still)
    other = _game()
    Scenarios().press("o", other)
    other.player.yaw_deg = -90.0
    stand_at(other, (2173, 489))  # (the hallway: room to run, as test_felt_urgency's)
    for _ in range(round((SETTINGS.over_fail_s + 0.5) * 60)):
        other.update(1 / 60, keys(pygame_key("a"), pygame_key("LSHIFT")))
    assert other.state is GameState.FAILING


def test_n_the_bell_in_15_seconds() -> None:
    manager = _game()
    assert Scenarios().press("n", manager) == "下課剩 15 秒"
    assert manager.break_left_s == pytest.approx(BellSoon.LEFT_S)
    _run(manager, BellSoon.LEFT_S + 0.5)
    assert manager.state is GameState.IN_CLASS


def test_none_of_it_draws_the_games_random_numbers() -> None:
    manager = _game()
    state = manager.rng.getstate()
    scenarios = Scenarios()
    for scenario in every_scenario():
        scenarios.press(scenario.key, manager)
    assert manager.rng.getstate() == state
