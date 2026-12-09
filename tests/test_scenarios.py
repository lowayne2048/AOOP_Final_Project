"""07T-2b: fixed scenarios to watch the NPCs in, and their checks."""

from random import Random

import pygame
import pytest

from game_map import GameMap
from game_session import FailureReason
from main import list_scenarios, main, parse_args
from map_data import (
    HALLWAY_MAPS,
    HOME_FLOOR,
    MAPS,
    RESTROOM_NPC_EXIT,
    hallway_id,
)
from map_renderer import MapRenderer
from npc_trip import TripPhase
from restroom_traffic import RestroomTraffic
from scenarios import (
    SCENARIOS,
    SCENARIOS_BY_NAME,
    Arriving,
    Expect,
    InLine,
    InStall,
    Leaving,
    Returning,
    Scenario,
    ScenarioResult,
    run_scenario,
)
from scenes import SceneManager
from stall_manager import StallManager
from traffic_settings import TrafficSettings


@pytest.fixture(autouse=True)
def initialize_pygame_font() -> None:
    pygame.font.init()


# --- Every scenario -------------------------------------------------------------


def _checked(scenario: Scenario):
    if scenario.known_issue is None:
        return scenario
    # strict: once the issue is solved the test fails, to drop the mark.
    return pytest.param(
        scenario,
        marks=pytest.mark.xfail(strict=True, reason=f"known issue {scenario.known_issue}"),
    )


@pytest.mark.parametrize(
    "scenario", [_checked(s) for s in SCENARIOS], ids=[s.name for s in SCENARIOS]
)
def test_scenario_meets_its_expectations(scenario: Scenario) -> None:
    result = run_scenario(scenario)

    assert result.problems(scenario.expect) == []


def test_scenario_names_are_unique_and_described() -> None:
    names = [scenario.name for scenario in SCENARIOS]
    assert len(set(names)) == len(names)
    assert set(SCENARIOS_BY_NAME) == set(names)
    for scenario in SCENARIOS:
        assert scenario.description
        assert scenario.gender in ("male", "female")


def _game_map(location: str) -> GameMap:
    if location == hallway_id(HOME_FLOOR):
        return GameMap(HALLWAY_MAPS[HOME_FLOOR])
    return GameMap(MAPS[location])


def _body(point, size: int = 24) -> pygame.Rect:
    rect = pygame.Rect(0, 0, size, size)
    rect.center = (round(point[0]), round(point[1]))
    return rect


@pytest.mark.parametrize("scenario", SCENARIOS, ids=[s.name for s in SCENARIOS])
def test_scenario_places_people_where_they_can_stand(scenario: Scenario) -> None:
    assert not _game_map(scenario.location).blocks(_body(scenario.player))
    restroom = _game_map(scenario.restroom_id)
    stall_count = len(MAPS[scenario.restroom_id].stalls)
    for placed in scenario.npcs:
        if isinstance(placed, Leaving):
            assert not restroom.blocks(_body(placed.start))
            assert not _body(placed.start).colliderect(_body(scenario.player))
        if isinstance(placed, (InStall, InLine)):
            assert 1 <= placed.stall <= stall_count


# --- Setting one up -------------------------------------------------------------


def _set_up(scenario: Scenario) -> SceneManager:
    manager = SceneManager(MapRenderer(), rng_seed=scenario.seed, scenario=scenario)
    manager.start_game(scenario.gender)
    return manager


def test_scenario_puts_the_player_in_place_with_only_its_npcs() -> None:
    scenario = Scenario(
        name="test",
        description="test",
        gender="female",
        player=(250, 100),
        npcs=(InStall(1, 10), InLine(1, 2), Arriving(5)),
    )
    manager = _set_up(scenario)

    assert manager.player_location() == scenario.restroom_id
    assert manager.player.rect.center == (250, 100)
    assert manager.urgency_frozen is False  # the game or the run freezes it
    traffic = manager.traffic[scenario.restroom_id]
    assert len(traffic.trips) == 3
    assert all(t.arrivals_stopped for t in manager.traffic.values())
    assert sum(len(t.trips) for t in manager.traffic.values()) == 3
    stall = traffic.stall_manager.get_stall(f"{scenario.restroom_id}-1")
    assert stall.occupant is not None
    assert len(traffic.queue_for(stall)) == 2

    # The one arriving at 5 s comes then, and nobody else does.
    no_keys = {key: False for key in (pygame.K_a, pygame.K_d, pygame.K_w,
                                      pygame.K_s, pygame.K_LSHIFT, pygame.K_RSHIFT)}
    for _ in range(round(4.9 * 60)):
        manager.update(1 / 60, no_keys)
    assert len(traffic.trips) == 3
    for _ in range(round(0.2 * 60)):
        manager.update(1 / 60, no_keys)
    assert len(traffic.trips) == 4
    assert sum(len(t.trips) for t in manager.traffic.values()) == 4


def test_scenario_with_background_keeps_the_usual_traffic() -> None:
    scenario = Scenario(
        name="test", description="test", gender="male", player=(250, 100),
        background=True,
    )
    manager = _set_up(scenario)

    assert not any(t.arrivals_stopped for t in manager.traffic.values())
    assert sum(len(t.trips) for t in manager.traffic.values()) > 0


def test_hallway_scenario_leaves_the_player_in_the_hallway() -> None:
    scenario = SCENARIOS_BY_NAME["classroom-door"]
    manager = _set_up(scenario)

    assert manager.player_location() == hallway_id(HOME_FLOOR)
    assert manager.player.rect.center == tuple(round(v) for v in scenario.player)
    (trip,) = manager.traffic[scenario.restroom_id].trips
    assert trip.class_number == 2


def test_retrying_sets_the_scenario_up_again() -> None:
    scenario = SCENARIOS_BY_NAME["stall-door-front"]
    manager = _set_up(scenario)
    first = set(manager.traffic[scenario.restroom_id].trips)
    manager.player.position.update(100, 100)

    manager.finish_attempt(FailureReason.GIVE_UP)
    manager.retry_current_character()

    trips = manager.traffic[scenario.restroom_id].trips
    assert len(trips) == len(first) and not set(trips) & first
    assert manager.player.rect.center == tuple(round(v) for v in scenario.player)


# --- What a scenario places (RestroomTraffic) -------------------------------------


def _traffic(restroom_id: str = "mens") -> RestroomTraffic:
    return RestroomTraffic(
        StallManager.from_map_data(MAPS[restroom_id]),
        Random(2),
        TrafficSettings(arrival_interval_s=(1.0, 1.0)),
    )


def test_npc_placed_in_a_stall_comes_out_when_its_stay_is_over() -> None:
    traffic = _traffic()
    stall = traffic.stall_manager.get_stall("mens-2")

    trip = traffic.place_in_stall(stall, 2.0)

    assert stall.occupant is trip.npc
    assert trip.phase is TripPhase.USING
    assert trip.npc.position == pygame.Vector2(stall.npc_use_point)
    traffic.stop_arrivals()
    for _ in range(round(1.9 * 60)):
        traffic.update(1 / 60)
    assert trip.phase is TripPhase.USING
    for _ in range(round(0.2 * 60)):
        traffic.update(1 / 60)
    assert trip.phase is not TripPhase.USING


def test_npcs_placed_in_line_stand_in_its_places() -> None:
    traffic = _traffic()
    stall = traffic.stall_manager.get_stall("mens-3")
    traffic.place_in_stall(stall, 30.0)

    trips = traffic.place_in_line(stall, 3)

    queue = traffic.queue_for(stall)
    assert queue.members == tuple(trip.npc for trip in trips)
    for index, trip in enumerate(trips):
        assert trip.phase is TripPhase.QUEUED
        assert trip.npc.position == pygame.Vector2(queue.spot(index))


def test_npc_sent_out_walks_to_the_exit_and_back_to_its_class() -> None:
    traffic = _traffic()

    trip = traffic.send_out_from(RESTROOM_NPC_EXIT, class_number=5)

    assert trip.phase is TripPhase.TO_EXIT
    assert trip.class_number == 5
    traffic.stop_arrivals()
    traffic.update(1 / 60)
    assert trip.phase is TripPhase.TO_CLASSROOM
    assert trip.npc.location == traffic.hallway


def test_npc_sent_in_walks_in_at_the_restroom_door() -> None:
    traffic = _traffic()

    trip = traffic.send_in()

    assert trip is not None and trip.npc.location == traffic.hallway
    traffic.stop_arrivals()
    traffic.update(1 / 60)
    assert trip.npc.location == traffic.restroom_id
    assert trip.phase in (TripPhase.TO_STALL, TripPhase.QUEUED)


def test_stopped_arrivals_send_nobody_off() -> None:
    traffic = _traffic()
    traffic.stop_arrivals()

    for _ in range(5 * 60):
        traffic.update(1 / 60)

    assert traffic.trips == ()


# --- Checking -------------------------------------------------------------------


def test_result_lists_what_falls_short() -> None:
    result = ScenarioResult(
        overlap_frames=3, pass_throughs=1, max_blocked_s=6.0, unfinished=["x"]
    )

    assert result.problems(Expect(max_overlap_frames=3, max_pass_throughs=1,
                                  max_blocked_s=6.0, walkers_arrive=False)) == []
    assert len(result.problems(Expect())) == 4


def test_a_walker_that_never_gets_there_is_reported() -> None:
    # One walking back to class 6 from the men's room, given 1 s.
    scenario = Scenario(
        name="test", description="test", gender="male", player=(250, 100),
        in_restroom=False, npcs=(Returning(6),), duration_s=1.0,
    )

    result = run_scenario(scenario)

    assert len(result.unfinished) == 1
    assert "Returning" in result.unfinished[0]


# --- Starting one --------------------------------------------------------------------


def test_scenario_option_turns_on_the_developer_tools() -> None:
    args = parse_args(["--scenario", "between-aisles"])

    assert args.scenario == "between-aisles"
    assert args.debug


def test_unknown_scenario_is_refused() -> None:
    with pytest.raises(SystemExit):
        parse_args(["--scenario", "no-such-thing"])


def test_scenarios_are_listed_without_starting_the_game(capsys) -> None:
    main(["--list-scenarios"])

    out = capsys.readouterr().out
    assert out.strip() == list_scenarios()
    for scenario in SCENARIOS:
        assert scenario.name in out
    assert "known issue: P3-11" in out
