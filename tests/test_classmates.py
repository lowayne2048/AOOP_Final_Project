"""M4-4: the player's classmates at their desks, up and away, and back."""

import math
import os

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")

import pytest  # noqa: E402

from classmates import CLASSMATES, GET_UP_S  # noqa: E402
from floor_plan import DESK  # noqa: E402
from gender import Gender  # noqa: E402
from map_data import HOME_FLOOR  # noqa: E402
from tests.test_classroom_ways import FRAME, _game, _NoKeys  # noqa: E402


def _set_off(traffic, ways):
    """The next NPC of ``traffic`` who is one of the player's classmates."""
    for _ in range(200):
        trip = traffic.new_trip()
        trip.class_number = ways.home
        if traffic.outside.set_off(trip) and trip.npc.looks_like is not None:
            return trip
        traffic._trips.remove(trip)
    raise AssertionError("no classmate sets off")


def test_only_the_players_class_is_sat_in_and_the_same_again_with_the_seed() -> None:
    manager = _game(7)
    assert manager.school.floor_ways[HOME_FLOOR].home == manager.player.class_number
    seated = manager.school.floor_ways[HOME_FLOOR].seated
    assert len(seated) == CLASSMATES == len(set(map(id, seated.values())))
    assert {seat.class_number for seat in seated} == {manager.player.class_number}
    assert sum(npc.gender is Gender.FEMALE for npc in seated.values()) in (CLASSMATES // 2, CLASSMATES // 2 + 1)
    for floor, ways in manager.school.floor_ways.items():
        assert floor == HOME_FLOOR or (ways.home is None and not ways.seated)
    chairs = {tuple(f.rect) for f in manager.current_scene.plan.map.fixtures if f.kind == "chair"}
    for seat in seated:
        x, y = seat.chair
        assert (x - 10, y - 10, 20, 20) in chairs and seat.spot[1] - y == DESK[1] / 2 + 2

    def who(game):
        return [(seat.index, type(npc), npc.walk_speed) for seat, npc in game.school.floor_ways[HOME_FLOOR].seated.items()]

    assert who(manager) == who(_game(7)) != who(_game(8))


@pytest.mark.parametrize("kind", ["mens", "womens"])
def test_a_classmate_gets_up_seen_goes_and_sits_down_again(kind) -> None:
    manager = _game(7)
    for traffic in manager.school.traffic.values():
        traffic.stop_arrivals()
    ways, traffic = manager.school.floor_ways[HOME_FLOOR], manager.school.traffic[kind]
    ways.sees = lambda point: True
    traffic._bodies = manager.bodies()
    before = dict(ways.seated)
    trip = _set_off(traffic, ways)
    seat, npc = traffic.outside.seat_of(trip), trip.npc
    mate = before[seat]
    assert npc.looks_like is mate and type(npc) is type(mate)
    assert seat not in ways.seated and seat in ways.taken and seat not in ways.free_seats(ways.home)
    # Beside the chair until it is up.
    up = round(GET_UP_S / FRAME)
    for frame in range(up - 2):
        manager.update(FRAME, _NoKeys())
        assert tuple(npc.position) == seat.spot and npc in traffic.outside.getting_up(), frame
    for _ in range(40):
        manager.update(FRAME, _NoKeys())
    assert not traffic.outside.getting_up() and math.dist(npc.position, seat.spot) > 10
    for _ in range(round(240 / FRAME)):
        manager.update(FRAME, _NoKeys())
        if trip not in traffic.trips:
            break
    assert trip not in traffic.trips
    assert ways.seated[seat] is mate and seat not in ways.taken  # the same one, to stay
    ways.sees = lambda point: False
    manager.update(FRAME, _NoKeys())
    assert ways.seated[seat] is mate


def test_nobody_is_there_twice_nor_lost_in_a_break() -> None:
    """Everyone of the class is at their desk or out as one NPC; those out
    at the bell take the empty seats."""
    manager = _game(1)  # M4-4.1: five of class 3 go out (seed 3: only one)
    ways = manager.school.floor_ways[HOME_FLOOR]
    class_ = set(ways.seated.values())
    went = set()
    for _ in range(round(100 / FRAME)):
        manager.update(FRAME, _NoKeys())
        # (Any floor's restroom: M5-1 sends some up or down the stairs.)
        trips = [trip for traffic in manager.school.traffic.values() for trip in traffic.trips]
        out = [trip.npc.looks_like for trip in trips if trip.npc.looks_like is not None]
        sitting = [npc for seat, npc in ways.seated.items() if seat.class_number == ways.home]
        assert len(set(out)) == len(out) and not set(out) & set(sitting)
        assert class_ <= set(out) | set(sitting)
        went |= set(out)
    assert len(went) >= 3
