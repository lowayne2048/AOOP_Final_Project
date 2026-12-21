"""G4-6 (the user): the felt urgency (what the colon shows) lies: cramps,
bumps, classes, an uneven pace; kept fair (felt_urgency.Bounds). G4-7: the
omen before a cramp, false alarms, a reward easing it."""

from __future__ import annotations

from random import Random

import pytest

import felt_urgency
from felt_urgency import SETTINGS, FeltSettings, FeltUrgency, Reading
from urgency import Activity

DT = 1 / 30
STILL = Activity.IDLE


def _felt(seed: int = 1, **changes) -> FeltUrgency:
    settings = FeltSettings(**changes) if changes else SETTINGS
    return FeltUrgency(Random(seed), settings)


def _run(felt: FeltUrgency, seconds: float, real: float = 20.0, activity: Activity = STILL) -> list[float]:
    values = []
    for _ in range(round(seconds / DT)):
        felt.tick(DT, Reading(real, activity))
        values.append(felt.value)
    return values


def _to_cramp(felt: FeltUrgency, real: float = 20.0, activity: Activity = STILL) -> None:
    for _ in range(round(120 / DT)):
        if felt.cramping:
            return
        felt.tick(DT, Reading(real, activity))
    raise AssertionError("no cramp")


# --- Cramps ------------------------------------------------------------------------


@pytest.mark.parametrize("seed", range(1, 9))
def test_the_first_break_starts_with_a_cramp_and_the_slime_rushes_on(seed: int) -> None:
    felt = _felt(seed)
    low, high = SETTINGS.first_cramp_s
    _run(felt, low - 0.1)
    assert not felt.cramping and felt.value < 40
    _run(felt, high - low + 0.2)
    assert felt.cramping and felt.cramps.count == 1
    _run(felt, 4.0)
    assert felt.value >= SETTINGS.cramp_level[0] - SETTINGS.cramp_sway - 1


def test_in_a_cramp_it_goes_in_and_out_and_back_down_after() -> None:
    felt = _felt(3)
    _to_cramp(felt)
    _run(felt, 4.0)
    values = []
    while felt.cramping:
        values.append(_run(felt, DT)[0])
    assert max(values) - min(values) > SETTINGS.cramp_sway  # (in and out)
    _run(felt, 20.0)
    assert felt.value < 40


@pytest.mark.parametrize("seed", range(1, 9))
def test_after_a_cramp_none_for_the_cool_down(seed: int) -> None:
    felt = _felt(seed)
    _to_cramp(felt)
    while felt.cramping:
        _run(felt, DT)
    _run(felt, SETTINGS.cramp_cooldown_s - 0.1)
    assert not felt.cramping and felt.cramps.count == 1
    felt.cramps.soon(0.0)  # (even asked to)
    _run(felt, DT)
    assert not felt.cramping


def test_cramps_come_about_every_50_seconds() -> None:
    gaps = []
    for seed in range(1, 41):
        cramps = felt_urgency.Cramps(Random(seed), SETTINGS)
        cramps.start()
        cramps.now.since_s = cramps.now.length_s
        cramps.tick(DT, 0.0)
        gaps.append(cramps.next_in_s)
    assert min(gaps) >= SETTINGS.cramp_cooldown_s
    assert 35 < sum(gaps) / len(gaps) < 65


# --- Fair: still, it never fails ---------------------------------------------------------


@pytest.mark.parametrize("seed", range(1, 9))
def test_standing_still_it_never_goes_over_97_and_never_fails(seed: int) -> None:
    felt = _felt(seed)
    values = _run(felt, 300, real=60.0)
    assert felt.cramps.count >= 3 and max(values) <= SETTINGS.still_most + 1e-6 and not felt.failed


def test_running_in_a_cramp_goes_over_100_and_three_seconds_of_it_is_a_failure() -> None:
    felt = _felt(2, cramp_level=(96.0, 97.0), cramp_s=(30.0, 30.0))
    _to_cramp(felt)
    seconds = 0.0
    while not felt.failed and seconds < 20:
        _run(felt, DT, activity=Activity.RUNNING)
        seconds += DT
    assert felt.failed and felt.over_s == pytest.approx(SETTINGS.over_fail_s, abs=DT)
    assert felt.value > 100


def test_over_100_and_still_again_it_is_back_under_100_within_a_second() -> None:
    felt = _felt(2, cramp_level=(96.0, 97.0), cramp_s=(30.0, 30.0))
    _to_cramp(felt)
    while felt.value <= 103:
        _run(felt, DT, activity=Activity.RUNNING)
    assert not felt.failed
    after = _run(felt, 1.0)
    assert after[-1] < 100 and not felt.failed and felt.over_s == 0


# --- Bumps ---------------------------------------------------------------------------


@pytest.mark.parametrize("seed", range(1, 9))
def test_a_bump_shoots_it_up_to_85_to_95(seed: int) -> None:
    felt = _felt(seed, first_cramp_s=(999.0, 999.0))
    _run(felt, 5.0)
    before = felt.value
    felt.bumped()
    level = felt.bump.level
    assert SETTINGS.bump_level[0] <= level <= SETTINGS.bump_level[1] and before < 50
    values = _run(felt, felt.bump.hold_s)
    assert max(values) == pytest.approx(level, abs=SETTINGS.drift + 0.5)


def test_the_longer_a_bump_holds_the_quicker_it_goes_back() -> None:
    longs, shorts = [], []
    for seed in range(1, 41):
        felt = _felt(seed, first_cramp_s=(999.0, 999.0))
        felt.bumped()
        hold, back = felt.bump.hold_s, felt.bump.back_s
        assert SETTINGS.bump_hold_s[0] <= hold <= SETTINGS.bump_hold_s[1]
        assert hold + back == pytest.approx(SETTINGS.bump_back_s)
        (longs if hold > 5 else shorts).append(back)
    assert max(longs) < min(shorts)


def test_bumping_when_already_high_adds_more() -> None:
    felt = _felt(4, first_cramp_s=(999.0, 999.0))
    felt.bumped()
    _run(felt, 2.5, activity=Activity.WALKING)
    high = felt.value
    assert high >= SETTINGS.bump_level[0]
    felt.bumped()
    assert felt.bump.level == pytest.approx(high + SETTINGS.bump_on_top)


# --- A class --------------------------------------------------------------------------


def test_a_class_leaves_it_better_worse_or_at_the_brink_about_40_40_20() -> None:
    ways = []
    for seed in range(200):
        felt = _felt(seed)
        ways.append(felt.to_class())
    for way, share in zip(("better", "worse", "brink"), SETTINGS.class_odds):
        assert abs(ways.count(way) / len(ways) - share) < 0.1


def test_worse_after_a_class_it_fades_over_the_next_break() -> None:
    felt = _felt(5, first_cramp_s=(999.0, 999.0), class_odds=(0.0, 1.0, 0.0))
    _run(felt, 10.0)
    before = felt.value
    assert felt.to_class() == "worse"
    change = felt.class_shift.change
    assert SETTINGS.class_change[0] <= change <= SETTINGS.class_change[1]
    _run(felt, 3.0)
    assert felt.value > before + change / 2
    _run(felt, SETTINGS.class_fade_s)
    assert felt.class_shift.offset() == 0 and felt.value < before + change / 2


def test_at_the_brink_after_a_class_and_caught_short_too() -> None:
    felt = _felt(6, first_cramp_s=(999.0, 999.0), class_odds=(1.0, 0.0, 0.0))
    assert felt.to_class(caught_short=True) == "better"  # (G4-5b: the brink anyway)
    _run(felt, 5.0)
    assert felt.value >= SETTINGS.brink_level[0] - SETTINGS.drift - 1


# --- The floor and catching up --------------------------------------------------------------


def test_from_80_the_felt_urgency_is_never_below_the_true_one() -> None:
    felt = _felt(7, first_cramp_s=(999.0, 999.0), class_odds=(1.0, 0.0, 0.0), curve_power=1.0)
    felt.to_class()
    _run(felt, 2.0, real=79.0)
    assert felt.value < 79.0  # (below it may be lower)
    for real in (80.0, 85.0, 90.0):
        assert min(_run(felt, 3.0, real=real)) >= real


def test_short_of_a_high_true_one_with_no_bump_a_cramp_comes_to_catch_up() -> None:
    felt = _felt(8, first_cramp_s=(999.0, 999.0), class_odds=(1.0, 0.0, 0.0), curve_power=1.0, class_change=(25.0, 25.0))
    felt.to_class()
    _run(felt, SETTINGS.catch_up_after_s - 1, real=75.0)
    assert not felt.cramping
    _run(felt, 1 + SETTINGS.catch_up_in_s + 0.2, real=75.0)
    assert felt.cramps.count == 1


# --- Getting it out, the waves -----------------------------------------------------------------------


def test_getting_it_out_it_goes_down_as_the_true_one_does() -> None:
    felt = _felt(9)
    _to_cramp(felt)
    _run(felt, 3.0)
    high = felt.value
    felt.relieve_to(high * 0.25, 0.25)
    assert felt.value == pytest.approx(high * 0.25) and not felt.bump.going


def test_the_colon_is_told_a_wave_now_and_then_and_one_on_anothers_heels_in_a_cramp() -> None:
    felt = _felt(10, first_cramp_s=(30.0, 30.0))
    _run(felt, 25.0)
    calm = len(felt.waves)
    assert 1 <= calm <= 3 and all(wave.strength == SETTINGS.calm_wave for wave in felt.waves)
    _to_cramp(felt)
    numbered = felt.waves[-1].number
    _run(felt, 5.0)
    assert felt.waves[-1].number - numbered >= 4
    assert felt.waves[-1].strength == SETTINGS.cramp_wave


# --- G4-7: the omen, false alarms, rewards ---------------------------------------------------


def _starts(felt: FeltUrgency, seconds: float, real: float = 60.0, activity: Activity = STILL) -> list[float]:
    """How long the omen had been on as each cramp started."""
    leads, omen_on = [], 0.0
    for _ in range(round(seconds / DT)):
        was = felt.cramping
        felt.tick(DT, Reading(real, activity))
        if felt.cramping and not was:
            leads.append(omen_on)
        omen_on = omen_on + DT if felt.cramps.omen else 0.0
    return leads


@pytest.mark.parametrize("seed", range(1, 9))
def test_every_cramp_is_told_2_to_4_seconds_before(seed: int) -> None:
    felt = _felt(seed, false_alarm_every_s=1e9)
    leads = _starts(felt, 300)
    low, high = SETTINGS.omen_s
    assert len(leads) >= 3 and all(low - DT <= lead <= high + 2 * DT for lead in leads)
    assert "預兆" not in felt.doing() or felt.cramps.omen


def test_a_cramp_brought_on_to_catch_up_is_told_too() -> None:
    felt = _felt(8, first_cramp_s=(999.0, 999.0), class_odds=(1.0, 0.0, 0.0), curve_power=1.0,
                 class_change=(25.0, 25.0), false_alarm_every_s=1e9)
    felt.to_class()
    leads = _starts(felt, SETTINGS.catch_up_after_s + SETTINGS.catch_up_in_s + SETTINGS.omen_s[1] + 1, real=75.0)
    assert len(leads) == 1 and leads[0] >= SETTINGS.omen_s[0] - DT


def test_a_cramp_wanted_at_once_still_waits_for_its_whole_omen() -> None:
    felt = _felt(15, first_cramp_s=(999.0, 999.0), false_alarm_every_s=1e9)
    _run(felt, 1.0)
    felt.cramps.soon(0.0)
    lead = felt.cramps.lead_s
    _run(felt, lead - 0.2)
    assert felt.cramps.omen and not felt.cramping
    _run(felt, 0.4)
    assert felt.cramping


def test_a_cramp_coming_in_a_false_alarms_omen_takes_its_place() -> None:
    felt = _alarmed(16, false_alarm_omen=1.0)
    _while(felt, lambda: felt.false_alarm.phase is None)
    felt.cramps.soon(SETTINGS.omen_s[0])
    _run(felt, DT)
    assert felt.false_alarm.phase is None and felt.omen
    phases = {felt.false_alarm.phase for _ in _while(felt, lambda: not felt.cramping)}
    assert phases == {None}


def _while(felt: FeltUrgency, going, real: float = 20.0, activity: Activity = STILL, seconds: float = 120.0) -> list[float]:
    """Run as long as ``going()`` (no longer than ``seconds``)."""
    values = []
    for _ in range(round(seconds / DT)):
        if not going():
            return values
        values += _run(felt, DT, real, activity)
    raise AssertionError("it went on")


def _alarmed(seed: int, **changes) -> FeltUrgency:
    settings = dict(first_cramp_s=(999.0, 999.0), false_alarm_every_s=5.0, false_alarm_omen=0.0, drift=0.0)
    settings.update(changes)
    return _felt(seed, **settings)


@pytest.mark.parametrize("seed", range(1, 9))
def test_a_false_alarm_goes_to_the_anus_and_back_quicker_never_over_100(seed: int) -> None:
    felt = _alarmed(seed)
    before = _while(felt, lambda: felt.false_alarm.phase is None, activity=Activity.RUNNING)[-1]
    up = _while(felt, lambda: felt.false_alarm.phase != "back", real=60.0, activity=Activity.RUNNING)
    assert max(up) == pytest.approx(SETTINGS.false_alarm_level, abs=0.5) and max(up) <= SETTINGS.still_most + 1e-6
    assert "假警報" in felt.doing() and not felt.failed and felt.over_s == 0
    top = felt.value
    seconds = DT * len(_while(felt, lambda: felt.false_alarm.phase == "back", activity=Activity.RUNNING))
    assert felt.value < 70 and (top - felt.value) / seconds > SETTINGS.fall_per_s * 2
    assert before < 70


def test_no_false_alarm_in_a_cramp_its_cool_down_or_omen_or_a_bumps_surge() -> None:
    felt = _felt(12, false_alarm_every_s=1.0)
    started = 0
    for frame in range(600 * 30):
        if frame % 1500 == 0:
            felt.bumped()
        was = felt.false_alarm.phase
        felt.tick(DT, Reading(40.0))
        cramps = felt.cramps  # (as the false alarm saw them, this frame)
        busy = cramps.now is not None or cramps.cooling_s > 0 or cramps.omen or felt.bump.going
        if was is None and felt.false_alarm.phase is not None:
            started += 1
            assert not busy
    assert started >= 10


def test_false_alarms_come_about_every_90_seconds_half_of_them_told_before() -> None:
    told = alarms = 0
    for seed in range(1, 11):
        felt = _felt(seed, first_cramp_s=(999.0, 999.0))
        phase = None
        for _ in range(round(900 / DT)):
            felt.tick(DT, Reading(40.0))
            now = felt.false_alarm.phase
            if phase is None and now is not None:
                alarms += 1
                told += now == "omen"
            phase = now
    assert 60 < alarms < 130  # (10 x 900 s, about one each 90 s and its own length)
    assert 0.35 < told / alarms < 0.65


def test_a_false_alarm_told_before_rumbles_as_a_cramp_does() -> None:
    felt = _alarmed(13, false_alarm_omen=1.0)
    _while(felt, lambda: felt.false_alarm.phase is None)
    assert felt.false_alarm.phase == "omen" and felt.omen and not felt.cramps.omen
    numbered = felt.waves[-1].number if felt.waves else 0
    _while(felt, lambda: felt.false_alarm.phase == "omen")
    _run(felt, 1.0)
    assert felt.waves[-1].number - numbered >= 2 and felt.waves[-1].strength == SETTINGS.cramp_wave


def test_a_reward_eases_it_at_once_in_a_cramp_too_and_goes_over_20_seconds() -> None:
    felt = _felt(14, cramp_sway=0.0, drift=0.0, cramp_s=(60.0, 60.0), stall_every_s=1e9, false_alarm_every_s=1e9)
    _to_cramp(felt)
    _run(felt, 4.0)
    high = felt.value
    felt.relieve(8.0)
    _run(felt, 1.0)
    assert felt.value == pytest.approx(high - 8.0 * (1 - 1 / SETTINGS.relief_fade_s), abs=0.5)
    assert any(on.startswith("獎勵") for on in felt.doing())
    _run(felt, SETTINGS.relief_fade_s)
    assert felt.value == pytest.approx(high, abs=0.5) and felt.relief.now() == 0


# --- In the game ---------------------------------------------------------------------------


def _game():
    from scenes import SceneManager

    manager = SceneManager(rng_seed=3)
    manager.start_game("male")
    return manager


def _frames(manager, seconds: float, *held) -> None:
    from tests.big_map import keys

    for _ in range(round(seconds * 60)):
        manager.update(1 / 60, keys(*held))


def test_the_game_feels_it_from_the_start_a_cramp_first() -> None:
    manager = _game()
    assert manager.felt is not None and manager.felt.value == 0
    _frames(manager, SETTINGS.first_cramp_s[1] + 3)
    assert manager.felt.cramps.count == 1 and manager.felt.value > 60


def test_its_own_random_numbers_leave_the_games_as_they_were() -> None:
    manager = _game()
    again = _game()
    assert again.felt.cramps.next_in_s == manager.felt.cramps.next_in_s  # (the same game, the same)
    state = manager.rng.getstate()
    felt = FeltUrgency(manager._felt_rng())
    felt.bumped()
    felt.to_class()
    _run(felt, 30.0)
    assert manager.rng.getstate() == state


def test_walking_into_someone_or_a_wall_shoots_it_up() -> None:
    from npc import MaleNormalStudent

    manager = _game()
    manager.player_bumped([MaleNormalStudent("n", "N")])
    assert manager.felt.bump.going
    other = _game()
    other.player_hit_wall(True)
    assert other.felt.bump.going


def test_over_100_three_seconds_in_the_game_is_the_urgency_failure() -> None:
    from game_session import FailureReason
    from scenes import GameState

    manager = _game()
    felt = manager.felt
    felt.cramps.start()
    felt.cramps.now.level, felt.cramps.now.length_s = 97.0, 60.0
    felt.value = 104.0
    from tests.big_map import stand_at

    manager.player.yaw_deg = -90.0  # (along the hallway, A is west)
    stand_at(manager, (2173, 489))
    _frames(manager, SETTINGS.over_fail_s + 0.5, pygame_key("a"), pygame_key("LSHIFT"))
    assert manager.state is GameState.FAILING and manager.failure_reason is FailureReason.URGENCY
    assert manager.urgency.total_urgency < 100  # (the true one far from it)


def pygame_key(name: str) -> int:
    import pygame

    return getattr(pygame, f"K_{name}")


def test_a_class_changes_it_and_caught_short_it_is_at_the_brink() -> None:
    manager = _game()
    changes = manager.felt.class_shift
    manager.skip_break()
    assert changes.change != 0 or changes.brink.going


def test_frozen_or_sitting_it_stands_still() -> None:
    manager = _game()
    manager.urgency_frozen = True
    _frames(manager, 10.0)
    assert manager.felt.value == 0 and manager.felt.cramps.count == 0
    manager.urgency_frozen = False
    manager.defecation = object()  # (sitting)
    _frames(manager, 10.0)
    assert manager.felt.value == 0 and manager.felt.cramps.count == 0


def test_getting_it_out_the_felt_urgency_goes_down_alike() -> None:
    from defecation import PUSH_GAP_S, Defecation

    manager = _game()
    urgency, felt = manager.urgency, manager.felt
    urgency.base_urgency, felt.value = 40.0, 80.0
    sitting = Defecation(None, urgency, felt)
    for push in range(20):
        sitting.push(push * PUSH_GAP_S, urgency)
    assert sitting.left == pytest.approx(0.5)
    assert felt.value == pytest.approx(40.0) and urgency.base_urgency == pytest.approx(20.0)


def test_walking_at_the_brink_after_a_class_it_does_not_go_over_97() -> None:
    """Only in a cramp or a bump's surge may moving take it over 100: at
    the brink after a class (or the true one high) the player cannot help it."""
    felt = _felt(11, first_cramp_s=(999.0, 999.0), class_odds=(0.0, 0.0, 1.0))
    felt.to_class()
    values = _run(felt, 10.0, real=60.0, activity=Activity.RUNNING)
    assert max(values) >= SETTINGS.brink_level[0] - SETTINGS.drift and max(values) <= SETTINGS.still_most + 1e-6
    assert max(_run(felt, 10.0, real=96.0, activity=Activity.RUNNING)) <= SETTINGS.still_most + 1e-6


def test_unseen_in_the_other_restroom_the_reward_eases_the_felt_one_too() -> None:
    from rewards import SNEAK_FIRST_S, SNEAK_RELIEF
    from scenes import SceneManager
    from tests.big_map import stand_at

    manager = SceneManager(npc_traffic=False, rng_seed=0)
    manager.start_game("male")
    stand_at(manager, (3925, 430))  # (in the women's, as test_rewards')
    _frames(manager, SNEAK_FIRST_S + 0.05)
    assert manager.sneaking and manager.felt.relief.now() == pytest.approx(SNEAK_RELIEF, abs=0.1)
