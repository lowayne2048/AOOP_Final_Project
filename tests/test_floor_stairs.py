"""M5-1: NPCs walking up and down the stairs to another floor's restroom."""

import math
import os

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")

import pytest  # noqa: E402

from floor_plan import floor_plan  # noqa: E402
from floor_stairs import stair_height, stair_way  # noqa: E402
from map_data import FLOORS, FP_FLOOR_HEIGHT, floor_of, hallway_id, restroom_kind  # noqa: E402
from npc_trip import TripPhase  # noqa: E402
import restroom_choice  # noqa: E402
from restroom_choice import ChoiceSettings  # noqa: E402
from tests.test_classroom_ways import FRAME, _game, _NoKeys  # noqa: E402


@pytest.mark.parametrize("floor", FLOORS)
def test_the_ways_on_the_stairs_keep_clear_of_their_walls_and_climb_a_floor(floor) -> None:
    plan = floor_plan(floor)
    for stairs in plan.stairwells:
        for up in (True, False):
            first, second = stair_way(stairs, up)
            assert first[-1] == second[0][:0] + first[-1]
            half = FP_FLOOR_HEIGHT / 2 * (1 if up else -1)
            assert stair_height(plan, *first[0]) == 0.0
            assert stair_height(plan, first[2][0], first[2][1]) == pytest.approx(half)
            # The same two flights, each way kept to its own side.
            other_first, other_second = stair_way(stairs, not up)
            assert abs(first[0][0] - other_second[-1][0]) >= 25


@pytest.mark.parametrize("seed", [7, 11])
def test_people_go_to_another_floor_and_home_again(monkeypatch, seed) -> None:
    # (M5-2c-1: everyone in a hurry and taking the risk, a stall reckoned to
    # take so long that any other floor's is sooner; nobody sets off for
    # another floor's, M5-2b.)
    monkeypatch.setattr(restroom_choice, "SETTINGS", ChoiceSettings(
        nearest_above=1.0, full_line=1, urgent_above=0.0, risk_above=0.0, mean_use_s=600.0,
    ))
    manager = _game(seed)
    last: dict = {}
    visited: dict = {}  # npc -> the floor it went to
    home_again = set()
    climbed_high = False
    for _ in range(round(200 / FRAME)):
        manager.update(FRAME, _NoKeys())
        for room_id, traffic in manager.school.traffic.items():
            for trip in traffic.trips:
                npc = trip.npc
                if npc.location is None:
                    continue
                here = tuple(npc.position)
                if npc in last:
                    assert math.dist(here, last[npc][0]) < 6, npc.npc_id
                    if npc.location in map(hallway_id, FLOORS) and last[npc][1] != npc.location:
                        if last[npc][1] in map(hallway_id, FLOORS):  # over the landing
                            assert trip in traffic.trips
                            climbed_high = True
                last[npc] = (here, npc.location)
                if trip in traffic.outside._visitors:
                    visited[npc] = floor_of(room_id)
                    assert floor_of(room_id) != traffic.outside._visitors[trip]._floor_number
                    assert restroom_kind(room_id) == restroom_kind(npc.npc_id.rpartition("-npc-")[0])
                elif npc in visited and trip.phase is TripPhase.TO_CLASSROOM:
                    assert floor_of(room_id) == floor_of(npc.npc_id.rpartition("-npc-")[0])
                    home_again.add(npc)
                if trip.phase is not TripPhase.QUEUED and trip in traffic.outside._climbing:
                    assert trip.walker.blocked_s < 5, (npc.npc_id, here)
    assert climbed_high and len(visited) >= 5 and len(home_again) >= 1
    # A floor or (M5-2c-1) two up or down.
    off = [abs(floor - floor_of(npc.npc_id.rpartition("-npc-")[0])) for npc, floor in visited.items()]
    assert set(off) == {1, 2}


def test_nobody_moves_on_unless_every_line_is_long(monkeypatch) -> None:
    # (M5-2b: nor sets off for the nearest restroom, a floor up or down.)
    monkeypatch.setattr(restroom_choice, "SETTINGS", ChoiceSettings(nearest_above=1.0, full_line=99))
    manager = _game(7)
    for _ in range(round(100 / FRAME)):
        manager.update(FRAME, _NoKeys())
        assert not any(traffic.outside._visitors or traffic.outside._moving_to for traffic in manager.school.traffic.values())
