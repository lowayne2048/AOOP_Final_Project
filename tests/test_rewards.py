"""G4-4 (the user): what eases the urgency (rewards.py), the urgency from
nothing, and what a class adds."""

from __future__ import annotations

import pytest

from rewards import PATIENCE_RELIEF, PATIENCE_S, SNEAK_FIRST_S, SNEAK_RELIEF, Moment, Patience, Rewards, Sneaking
import scenes
from scenes import CLASS_TIME_S, FULL_AT_BREAK, GameState, SceneManager
from stall_queue import PLAYER
from tests.big_map import go_into, keys, stand_at
from traffic_settings import BREAK_LENGTH_S
from urgency import UrgencySystem

FRAME = 1 / 60
IN_THE_WOMENS = (3925, 430)  # (as test_caught's)
SNEAKING, OUT = Moment(sneaking=True), Moment()


def _hold(reward, seconds: float, now: Moment, dt: float = 0.1) -> float:
    return sum(reward.tick(dt, now) for _ in range(round(seconds / dt)))


def test_sneaking_eases_it_and_each_time_wants_a_second_more() -> None:
    """The user: 3 s unseen, -8; 7 s in all, -16; 6 s, only -8, and the
    next time 4 s for -8."""
    first = Sneaking()
    assert _hold(first, SNEAK_FIRST_S - 0.1, SNEAKING) == 0
    assert _hold(first, 0.1, SNEAKING) == SNEAK_RELIEF
    assert _hold(first, SNEAK_FIRST_S + 1, SNEAKING) == SNEAK_RELIEF  # (7 s in all: -16)
    six = Sneaking()
    assert _hold(six, 6.0, SNEAKING) == SNEAK_RELIEF
    first.tick(0.1, OUT)  # (out of there, or seen: what was held is lost)
    six.tick(0.1, OUT)
    assert _hold(six, SNEAK_FIRST_S + 0.9, SNEAKING) == 0
    assert _hold(six, 0.1, SNEAKING) == SNEAK_RELIEF
    assert first.needed_s == SNEAK_FIRST_S + 2


def test_waiting_a_minute_in_the_same_line_eases_it_once() -> None:
    patience, stall, other = Patience(), object(), object()
    line = Moment(line=stall)
    assert _hold(patience, PATIENCE_S - 0.2, line) == 0
    assert _hold(patience, 0.2, line) == PATIENCE_RELIEF
    assert _hold(patience, 2 * PATIENCE_S, line) == 0  # (once a line)
    assert _hold(patience, PATIENCE_S - 0.2, Moment(line=other)) == 0  # (another line: again)
    patience.tick(0.1, OUT)
    assert _hold(patience, PATIENCE_S - 0.2, Moment(line=other)) == 0
    assert _hold(patience, 0.3, Moment(line=other)) == PATIENCE_RELIEF


def test_a_reward_takes_lasting_urgency_away_and_no_further_than_nothing() -> None:
    urgency, rewards = UrgencySystem(), Rewards()
    urgency.base_urgency, urgency.temporary_urgency = 20.0, 10.0
    for _ in range(31):
        rewards.tick(0.1, SNEAKING, urgency)
    assert urgency.base_urgency == pytest.approx(20.0 - SNEAK_RELIEF) and urgency.temporary_urgency == 10.0
    urgency.base_urgency = 3.0
    for _ in range(41):
        rewards.tick(0.1, SNEAKING, urgency)
    assert urgency.base_urgency == 0.0 and rewards.given == [("sneaking", SNEAK_RELIEF)] * 2


def _sneaker() -> SceneManager:
    manager = SceneManager(npc_traffic=False, rng_seed=0)
    manager.start_game("male")
    manager.urgency.base_urgency = 50.0
    return manager


def _run(manager: SceneManager, seconds: float, dt: float = FRAME) -> None:
    for _ in range(round(seconds / dt)):
        manager.update(dt, keys())


def test_a_boy_unseen_in_the_womens_out_of_the_stalls_is_eased() -> None:
    manager = _sneaker()
    stand_at(manager, IN_THE_WOMENS)
    rate = manager.urgency.settings.base_rate
    _run(manager, SNEAK_FIRST_S + 0.05)
    assert manager.sneaking
    assert manager.urgency.base_urgency == pytest.approx(50.0 + rate * (SNEAK_FIRST_S + 0.05) - SNEAK_RELIEF, abs=0.01)
    # in the men's, or in a stall of the women's: nothing
    for where in (None, "stall"):
        other = _sneaker()
        if where is None:
            go_into(other, "mens")
        else:
            stall = next(s for s in other.current_scene.stall_manager.stalls.values() if s.restroom_id == "womens")
            stand_at(other, stall.npc_use_point)
        _run(other, SNEAK_FIRST_S + 0.5)
        assert not other.sneaking and other.urgency.base_urgency > 50.0


def test_a_minute_in_a_line_of_the_game_is_eased() -> None:
    manager = SceneManager(npc_traffic=True, rng_seed=5)
    manager.start_game("male")
    for traffic in manager.school.traffic.values():
        traffic.stop_arrivals()
    manager.school.outings = None
    go_into(manager, "mens")
    scene = manager.current_scene
    stall = scene.stall_manager.get_stall("mens-3")
    traffic = manager.school.traffic["mens"]
    stand_at(manager, traffic.queue_for(stall).spot(len(traffic.queue_for(stall))))
    manager.update(FRAME, keys())
    assert PLAYER in traffic.queue_for(stall).members and manager._line_stall() is stall
    manager.urgency.base_urgency = 50.0
    _run(manager, PATIENCE_S + 0.5, dt=0.1)
    assert ("patience", PATIENCE_RELIEF) in manager.rewards.given


def test_from_nothing_and_full_standing_still_at_the_end_of_break_6() -> None:
    """The user: a little before the day is out, the rewards matter."""
    manager = SceneManager(npc_traffic=False, rng_seed=0)
    manager.start_game("male")
    settings = manager.urgency.settings  # (the game's)
    assert manager.urgency.base_urgency == 0 and settings.initial_base_urgency == 0 and settings.class_lasting == 10
    assert settings.base_rate * FULL_AT_BREAK * BREAK_LENGTH_S + settings.class_lasting * (FULL_AT_BREAK - 1) == pytest.approx(100)
    # (a longer break, as slow)
    assert scenes.urgency_settings(240).base_rate == pytest.approx(settings.base_rate * 180 / 240)


def test_a_class_adds_to_the_lasting_urgency_and_full_it_is_over_at_the_bell() -> None:
    manager = SceneManager(npc_traffic=False, rng_seed=3)
    manager.start_game("male")
    manager.break_length_s = 1.0
    manager.urgency.base_urgency = 40.0
    _run(manager, 1.0 + 2 * FRAME)
    assert manager.state is GameState.IN_CLASS
    rate = manager.urgency.settings.base_rate
    assert manager.urgency.base_urgency == pytest.approx(40.0 + rate * 1.0 + 10.0, abs=0.01)
    _run(manager, CLASS_TIME_S + FRAME)
    assert manager.state is GameState.PLAYING and manager.break_number == 2
    manager.urgency.base_urgency = 95.0
    _run(manager, 1.0 + 2 * FRAME)
    assert manager.state is GameState.FAILING
