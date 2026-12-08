"""Task 05A: NPCs coming in to use stalls and leaving again."""

from random import Random

import pygame
import pytest

from behavior import EatingBehavior, NormalUseBehavior, SmokingBehavior
from map_data import HALLWAY_MAP, MENS_RESTROOM_MAP, WOMENS_RESTROOM_MAP
from map_renderer import MapRenderer
from npc import MaleDelinquentStudent, MaleLonerStudent, MaleNormalStudent
from npc_traffic import RestroomTraffic, TrafficSettings
from game_session import FailureReason
from scenes import GameState, RestroomScene, SceneManager
from stall import Availability, DoorState, LockState
from stall_manager import StallManager


@pytest.fixture(autouse=True)
def initialize_pygame_font() -> None:
    pygame.font.init()


class FixedRandom(Random):
    """A Random whose random() always returns the same value."""

    def __init__(self, value: float) -> None:
        super().__init__(0)
        self._value = value

    def random(self) -> float:
        return self._value


ALLOWED = {"smoking_allowed": True, "eating_allowed": True}


def _keys() -> dict[int, bool]:
    return {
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


def _run(update, seconds: float, step: float = 1 / 60) -> None:
    for _ in range(round(seconds / step)):
        update(step)


def _assert_consistent(stall_manager: StallManager) -> None:
    seen = set()
    for stall in stall_manager.stalls.values():
        npc = stall.occupant
        if npc is None:
            continue
        assert npc.current_stall is stall
        assert npc not in seen
        seen.add(npc)


# --- Behavior durations, choices and locking --------------------------------


@pytest.mark.parametrize(
    ("behavior", "low", "high"),
    [
        (NormalUseBehavior(), 15, 45),
        (SmokingBehavior(), 60, 120),
        (EatingBehavior(), 90, 150),
    ],
)
def test_behavior_decides_how_long_the_npc_stays(behavior, low, high) -> None:
    npc = MaleNormalStudent("npc", "Someone")
    rng = Random(7)

    durations = [behavior.get_duration(npc, rng) for _ in range(200)]

    assert all(low <= duration <= high for duration in durations)


def test_normal_student_only_ever_uses_the_toilet() -> None:
    npc = MaleNormalStudent("npc", "Someone")

    assert isinstance(npc.choose_behavior(ALLOWED, FixedRandom(0.0)), NormalUseBehavior)


@pytest.mark.parametrize(
    ("npc_type", "special"),
    [(MaleDelinquentStudent, SmokingBehavior), (MaleLonerStudent, EatingBehavior)],
)
def test_special_behavior_comes_from_the_npc_and_context(npc_type, special) -> None:
    npc = npc_type("npc", "Someone")

    assert isinstance(npc.choose_behavior(ALLOWED, FixedRandom(0.0)), special)
    assert isinstance(npc.choose_behavior(ALLOWED, FixedRandom(0.99)), NormalUseBehavior)
    assert isinstance(npc.choose_behavior({}, FixedRandom(0.0)), NormalUseBehavior)
    assert isinstance(npc.choose_behavior(None, FixedRandom(0.0)), NormalUseBehavior)


@pytest.mark.parametrize(
    ("npc_type", "chance"),
    [(MaleNormalStudent, 0.8), (MaleDelinquentStudent, 0.5), (MaleLonerStudent, 0.95)],
)
def test_lock_chance_depends_on_the_npc_type(npc_type, chance) -> None:
    npc = npc_type("npc", "Someone")

    assert npc.decides_to_lock(FixedRandom(chance - 0.01))
    assert not npc.decides_to_lock(FixedRandom(chance))


def test_use_timer_counts_down_with_behavior_updates() -> None:
    npc = MaleNormalStudent("npc", "Someone")
    assert npc.remaining_use_s is None
    assert not npc.is_done_using

    npc.begin_stall_use(2.0)
    npc.update_behavior(1.5)
    assert npc.remaining_use_s == pytest.approx(0.5)
    assert not npc.is_done_using
    npc.update_behavior(1.0)
    assert npc.remaining_use_s == 0
    assert npc.is_done_using

    npc.finish_stall_use()
    assert npc.remaining_use_s is None


# --- RestroomTraffic ----------------------------------------------------------


def _traffic(map_data=MENS_RESTROOM_MAP, seed: int = 1, **settings) -> RestroomTraffic:
    return RestroomTraffic(
        StallManager.from_map_data(map_data),
        Random(seed),
        TrafficSettings(**settings),
    )


def test_initial_population_fills_part_of_the_usable_stalls() -> None:
    for seed in range(30):
        traffic = _traffic(WOMENS_RESTROOM_MAP, seed)
        traffic.stall_manager.get_stall("womens-2").set_availability(Availability.CLEANING)

        traffic.populate_initial()

        stalls = traffic.stall_manager.stalls.values()
        occupied = [stall for stall in stalls if stall.occupant is not None]
        assert len(occupied) == 2  # 3 usable stalls x 50-70% rounds to 2
        assert traffic.stall_manager.get_stall("womens-2").occupant is None
        assert set(traffic.npcs) == {stall.occupant for stall in occupied}
        _assert_consistent(traffic.stall_manager)


def test_initial_npcs_are_part_way_through_their_stay() -> None:
    traffic = _traffic(seed=3, initial_occupancy=(1.0, 1.0))

    traffic.populate_initial()

    for npc in traffic.npcs:
        low, high = npc.current_behavior.DURATION_RANGE_S
        assert 0 < npc.remaining_use_s <= high


def test_npc_leaves_when_done_unlocking_and_opening_the_door() -> None:
    traffic = _traffic(seed=2, initial_occupancy=(1.0, 1.0), arrival_interval_s=(999, 999))
    traffic.populate_initial()
    stall = traffic.stall_manager.get_stall("mens-1")
    npc = stall.occupant
    stall.lock_door()

    traffic.update(npc.remaining_use_s + 0.01)

    assert stall.occupant is None
    assert npc.current_stall is None
    assert npc not in traffic.npcs
    assert stall.lock_state is LockState.UNLOCKED
    assert stall.door_state is DoorState.OPENING
    stall.update_door(3.0)
    assert stall.door_state is DoorState.CLOSED


def test_new_npc_arrives_in_a_free_closed_stall_after_the_interval() -> None:
    traffic = _traffic(seed=4, arrival_interval_s=(5.0, 5.0))

    traffic.update(4.9)
    assert not traffic.npcs
    traffic.update(0.2)

    assert len(traffic.npcs) == 1
    npc = next(iter(traffic.npcs))
    assert npc.current_stall.occupant is npc
    assert npc.remaining_use_s > 0
    assert traffic.next_arrival_s == pytest.approx(5.0)


@pytest.mark.parametrize(
    "block",
    [
        lambda stall: stall.set_availability(Availability.CLEANING),
        lambda stall: stall.set_availability(Availability.OUT_OF_ORDER),
        lambda stall: stall.pull_door(),
        lambda stall: stall.lock_door(),
    ],
    ids=["cleaning", "out-of-order", "door-open", "locked"],
)
def test_npc_never_takes_an_unusable_stall(block) -> None:
    traffic = _traffic(seed=5, arrival_interval_s=(1.0, 1.0))
    for stall in traffic.stall_manager.stalls.values():
        block(stall)

    traffic.update(1.5)

    assert not traffic.npcs
    _assert_consistent(traffic.stall_manager)


def test_npc_never_takes_a_reserved_stall() -> None:
    traffic = _traffic(seed=6, arrival_interval_s=(1.0, 1.0))
    reserved = traffic.stall_manager.get_stall("mens-2")

    def step(dt: float) -> None:
        traffic.update(dt, lambda stall: stall is reserved)
        for stall in traffic.stall_manager.stalls.values():
            stall.update_door(dt)

    _run(step, 60)

    assert reserved.occupant is None
    assert traffic.npcs


def test_a_failed_arrival_waits_a_full_interval_before_trying_again() -> None:
    traffic = _traffic(seed=8, arrival_interval_s=(5.0, 5.0))

    traffic.update(5.1, lambda stall: True)
    assert not traffic.npcs
    traffic.update(4.0)
    assert not traffic.npcs
    traffic.update(1.0)
    assert len(traffic.npcs) == 1


def test_same_seed_gives_the_same_history() -> None:
    def history(seed: int) -> list:
        traffic = _traffic(WOMENS_RESTROOM_MAP, seed)
        traffic.populate_initial()
        frames = []

        def step(dt: float) -> None:
            traffic.update(dt)
            for stall in traffic.stall_manager.stalls.values():
                stall.update_door(dt)
            frames.append(
                tuple(
                    (
                        stall.occupant.npc_id if stall.occupant else None,
                        type(stall.occupant.current_behavior).__name__
                        if stall.occupant
                        else None,
                        stall.lock_state,
                    )
                    for stall in traffic.stall_manager.stalls.values()
                )
            )

        _run(step, 120, 0.25)
        return frames

    assert history(11) == history(11)
    assert history(11) != history(12)


def test_long_run_keeps_npcs_and_stalls_consistent() -> None:
    traffic = _traffic(WOMENS_RESTROOM_MAP, 13)
    traffic.populate_initial()
    arrivals = set()

    def step(dt: float) -> None:
        traffic.update(dt)
        for stall in traffic.stall_manager.stalls.values():
            stall.update_door(dt)
        _assert_consistent(traffic.stall_manager)
        assert traffic.npcs == {
            stall.occupant
            for stall in traffic.stall_manager.stalls.values()
            if stall.occupant is not None
        }
        arrivals.update(npc.npc_id for npc in traffic.npcs)

    _run(step, 600, 1 / 30)

    # Ten minutes of play: plenty of people came and went.
    assert len(arrivals) > 20


# --- In the game --------------------------------------------------------------


def _manager(**kwargs) -> SceneManager:
    return SceneManager(MapRenderer(), npc_traffic=True, rng_seed=21, **kwargs)


def _occupants(manager: SceneManager) -> dict:
    return {
        stall.stall_id: stall.occupant
        for stall_manager in manager.stall_managers.values()
        for stall in stall_manager.stalls.values()
    }


def test_both_restrooms_start_partly_occupied() -> None:
    manager = _manager()
    manager.start_game("male")

    assert set(manager.traffic) == {"mens", "womens"}
    occupants = _occupants(manager)
    assert sum(npc is not None for npc in occupants.values()) >= 3


def test_restrooms_keep_changing_while_the_player_is_in_the_hallway() -> None:
    manager = _manager()
    manager.start_game("male")
    before = _occupants(manager)

    _run(lambda dt: manager.update(dt, _keys()), 120)

    assert isinstance(manager.current_scene, type(manager.hallway_scene))
    assert _occupants(manager) != before


def test_pause_freezes_npc_traffic() -> None:
    manager = _manager()
    manager.start_game("male")
    manager.state = GameState.PAUSED
    before = _occupants(manager)
    timers = {npc: npc.remaining_use_s for npc in before.values() if npc}

    _run(lambda dt: manager.update(dt, _keys()), 120)

    assert _occupants(manager) == before
    assert {npc: npc.remaining_use_s for npc in timers} == timers


def test_npc_never_takes_the_stall_the_player_waits_at() -> None:
    manager = _manager()
    manager.start_game("male")
    door = next(door for door in HALLWAY_MAP.doors if door.destination == "mens")
    manager.enter_restroom(door)
    scene = manager.current_scene
    assert isinstance(scene, RestroomScene)
    waiting_at = scene.stall_manager.get_stall("mens-1")
    player = manager.player
    taken_while_waiting = []

    def step(dt: float) -> None:
        manager.update(dt, _keys())
        if waiting_at.occupant is not None and waiting_at.occupant.remaining_use_s > 0:
            npc = waiting_at.occupant
            if npc not in taken_while_waiting:
                taken_while_waiting.append(npc)

    # Wait until the stall is free, then stand at its door for a long time.
    _run(lambda dt: manager.update(dt, _keys()), 200)
    while waiting_at.occupant is not None:
        manager.update(1 / 60, _keys())
    player.position.update(
        waiting_at.interaction_point[0] - player.width // 2,
        waiting_at.interaction_point[1] - player.height // 2,
    )
    manager.urgency.base_urgency = 0  # stay alive for the long wait
    _run(step, 300)

    assert manager.state is GameState.PLAYING
    assert taken_while_waiting == []
    others = [
        stall for stall in scene.stall_manager.stalls.values() if stall is not waiting_at
    ]
    assert any(stall.occupant is not None for stall in others)


def test_off_screen_doors_close_after_an_npc_leaves() -> None:
    manager = _manager()
    manager.start_game("female")
    manager.urgency.base_urgency = 0

    _run(lambda dt: manager.update(dt, _keys()), 240)

    open_for_long = [
        stall.stall_id
        for stall_manager in manager.stall_managers.values()
        for stall in stall_manager.stalls.values()
        if not stall.door.is_fully_closed and stall.occupant is None
    ]
    _run(lambda dt: manager.update(dt, _keys()), 3)
    still_open = [
        stall.stall_id
        for stall_manager in manager.stall_managers.values()
        for stall in stall_manager.stalls.values()
        if not stall.door.is_fully_closed and stall.stall_id in open_for_long
    ]
    assert still_open == []


def test_retry_starts_fresh_traffic() -> None:
    manager = _manager()
    manager.start_game("male")
    old = dict(manager.traffic)

    manager.finish_attempt(FailureReason.GIVE_UP)
    manager.retry_current_character()

    assert set(manager.traffic) == {"mens", "womens"}
    assert all(manager.traffic[key] is not old[key] for key in old)


def test_debug_mode_turns_traffic_off_and_keeps_debug_npcs() -> None:
    manager = SceneManager(MapRenderer(), debug_stalls=True, npc_traffic=True)
    manager.start_game("male")
    door = next(door for door in HALLWAY_MAP.doors if door.destination == "mens")
    manager.enter_restroom(door)
    stalls = manager.current_scene.stall_manager
    before = _occupants(manager)
    manager.urgency.base_urgency = 0

    _run(lambda dt: manager.update(dt, _keys()), 300)

    assert manager.traffic == {}
    assert _occupants(manager) == before
    assert stalls.get_stall("mens-2").occupant is not None


def test_traffic_is_off_unless_asked_for() -> None:
    manager = SceneManager(MapRenderer())
    manager.start_game("male")

    assert manager.traffic == {}
