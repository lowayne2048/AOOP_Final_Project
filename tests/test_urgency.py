import pytest

from urgency import Activity, UrgencySettings, UrgencySystem


def update(
    system: UrgencySystem,
    dt: float,
    activity: Activity = Activity.IDLE,
    speed: float = 0.0,
) -> None:
    system.update_values(dt, activity, speed)
    system.check_failure()


def test_initial_urgency_values() -> None:
    system = UrgencySystem()

    # G4-4 (the user): from nothing (it was 30)
    assert system.base_urgency == 0
    assert system.temporary_urgency == 0
    assert system.total_urgency == 0
    assert system.failed is False


def test_base_urgency_increases_while_idle() -> None:
    system = UrgencySystem()

    update(system, 2)

    assert system.base_urgency == pytest.approx(0.3)


def test_base_urgency_rate_increases_continuously_with_actual_speed() -> None:
    idle = UrgencySystem()
    walking = UrgencySystem()
    running = UrgencySystem()

    update(idle, 1, Activity.IDLE, 0)
    update(walking, 1, Activity.WALKING, 220)
    update(running, 1, Activity.RUNNING, 360)

    assert idle.base_urgency == pytest.approx(0.15)
    assert walking.base_urgency == pytest.approx(0.165)
    assert running.base_urgency == pytest.approx(0.18)
    assert idle.base_urgency < walking.base_urgency < running.base_urgency


def test_running_then_stopping_restores_idle_base_rate() -> None:
    system = UrgencySystem()

    update(system, 1, Activity.RUNNING, 360)
    after_running = system.base_urgency
    update(system, 1, Activity.IDLE, 0)

    assert after_running == pytest.approx(0.18)
    assert system.base_urgency - after_running == pytest.approx(0.15)


def test_increased_base_urgency_never_recovers() -> None:
    system = UrgencySystem()
    update(system, 4, Activity.RUNNING, 360)
    increased_base = system.base_urgency
    system.temporary_urgency = 10

    update(system, 5, Activity.IDLE, 0)

    assert system.base_urgency > increased_base
    assert system.temporary_urgency == pytest.approx(2.5)


def test_walking_and_running_add_temporary_urgency_by_speed() -> None:
    walking = UrgencySystem()
    running = UrgencySystem()

    update(walking, 10, Activity.WALKING, 220)
    update(running, 10, Activity.RUNNING, 360)

    assert walking.temporary_urgency == pytest.approx(2.5)
    assert running.temporary_urgency == pytest.approx(9.0)


def test_higher_actual_speed_causes_more_temporary_urgency() -> None:
    slower = UrgencySystem()
    faster = UrgencySystem()

    update(slower, 5, Activity.WALKING, 100)
    update(faster, 5, Activity.WALKING, 180)

    assert faster.temporary_urgency > slower.temporary_urgency


def test_temporary_urgency_recovers_to_zero_but_not_below() -> None:
    system = UrgencySystem()
    system.temporary_urgency = 1

    update(system, 2)
    update(system, 2)

    assert system.temporary_urgency == 0


def test_temporary_urgency_respects_its_upper_limit() -> None:
    system = UrgencySystem()

    update(system, 1000, Activity.RUNNING, 360)

    assert system.temporary_urgency == 60


def test_base_urgency_is_unchanged_by_temporary_recovery() -> None:
    system = UrgencySystem()
    system.base_urgency = 50
    system.temporary_urgency = 10

    update(system, 1)

    assert system.base_urgency == pytest.approx(50.15)
    assert system.temporary_urgency == pytest.approx(8.5)


def test_total_urgency_is_capped_at_one_hundred() -> None:
    system = UrgencySystem()
    system.base_urgency = 90
    system.temporary_urgency = 60

    assert system.total_urgency == 100


def test_reaching_one_hundred_latches_failure() -> None:
    system = UrgencySystem()
    system.base_urgency = 99.9
    system.temporary_urgency = 0.1

    assert system.check_failure() is True
    system.temporary_urgency = 0
    update(system, 1)

    assert system.failed is True
    assert system.base_urgency == pytest.approx(99.9)


def test_running_temporary_urgency_can_trigger_immediate_failure() -> None:
    system = UrgencySystem()
    system.base_urgency = 99.5

    system.update_values(1, Activity.RUNNING, 360)

    assert system.total_urgency == 100
    assert system.check_failure() is True


def test_zero_and_negative_dt_do_not_change_values() -> None:
    system = UrgencySystem()
    before = (system.base_urgency, system.temporary_urgency)

    update(system, 0, Activity.RUNNING, 360)
    update(system, -5, Activity.RUNNING, 360)

    assert (system.base_urgency, system.temporary_urgency) == before


def test_different_dt_slices_produce_equivalent_results() -> None:
    one_second_steps = UrgencySystem()
    fractional_steps = UrgencySystem()

    for _ in range(10):
        update(one_second_steps, 1, Activity.RUNNING, 360)
    for _ in range(100):
        update(fractional_steps, 0.1, Activity.RUNNING, 360)

    assert fractional_steps.base_urgency == pytest.approx(
        one_second_steps.base_urgency
    )
    assert fractional_steps.temporary_urgency == pytest.approx(
        one_second_steps.temporary_urgency
    )


def test_stairs_activity_uses_reserved_multipliers() -> None:
    settings = UrgencySettings()
    system = UrgencySystem(settings)

    update(system, 1, Activity.STAIRS, 220)

    assert system.base_urgency == pytest.approx(
        settings.base_rate * settings.stairs_base_multiplier
    )
    assert system.temporary_urgency == pytest.approx(
        settings.walking_rate * settings.stairs_temporary_multiplier
    )
