"""M5-2a: every class's pupils, where each of them is, and who walks."""

import os

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")

from collections import Counter  # noqa: E402

from class_roster import Whereabouts, grade_of_code, pupil_code  # noqa: E402
from classmates import CLASSMATES  # noqa: E402
from floor_plan import COLUMNS, PLAYER_SEAT  # noqa: E402
from frontend3d.looks3d import grade_of  # noqa: E402
from gender import Gender  # noqa: E402
from layout_prototypes import BODIES  # noqa: E402
from map_data import FLOORS, HOME_FLOOR  # noqa: E402
from tests.test_classroom_ways import FRAME, _game, _NoKeys  # noqa: E402

SEATS = COLUMNS * COLUMNS - 1  # the player's has no chair, in every room


def test_every_class_has_a_pupil_at_every_seat_named_by_it() -> None:
    manager = _game(7)
    codes = []
    for floor, ways in manager.school.floor_ways.items():
        assert sorted(ways.rosters) == sorted(ways.classrooms)
        for number, roster in ways.rosters.items():
            assert set(roster.members) == set(ways.classrooms[number].seats) and len(roster.members) == SEATS
            # M5-3c: everyone at their desk at the bell, but those who asked
            # to go to a restroom during class (in one at the bell).
            assert CLASSMATES == SEATS and roster.count(Whereabouts.OUT) == 0
            assert roster.count(Whereabouts.AT_DESK) + roster.count(Whereabouts.AWAY) == CLASSMATES
            girls = sum(npc.gender is Gender.FEMALE for npc in roster.members.values())
            assert girls in (CLASSMATES // 2, CLASSMATES // 2 + 1)  # (half, the odd one either)
            for seat, npc in roster.members.items():
                assert npc.npc_id == pupil_code(floor, seat) and grade_of(npc.npc_id) == floor
                assert npc.body == BODIES[npc.gender]  # as they walk (the figure is theirs)
                codes.append(npc.npc_id)
    assert len(codes) == len(set(codes)) == len(FLOORS) * 6 * SEATS
    # Row from the blackboard, then seat from the windows.
    seats = manager.school.floor_ways[2].classrooms[1].seats
    assert pupil_code(2, seats[0]) == "2-1-11" and pupil_code(2, seats[-1]) == "2-1-66"
    row, column = PLAYER_SEAT
    assert f"2-1-{row + 1}{column + 1}" not in codes  # the player's seat
    assert grade_of_code("3-2-14") == 3 and grade_of_code("mens-npc-3") is None


def test_those_in_a_restroom_at_the_bell_are_pupils_from_the_start() -> None:
    manager = _game(7)
    inside = [trip for trip in _walking(manager) if trip.npc.location is not None]
    assert inside and all(trip.npc.looks_like is not None for trip in inside)
    for trip in inside:
        ways = manager.school.floor_ways[grade_of(trip.npc.looks_like.npc_id)]
        seat = next(seat for roster in ways.rosters.values() for seat, npc in roster.members.items() if npc is trip.npc.looks_like)
        # M5-3c: away from their desk since class (not the player's: all there).
        assert ways.rosters[seat.class_number].where(seat) is Whereabouts.AWAY
        assert seat.class_number != ways.home


def test_the_players_class_sits_as_its_roster_says_and_the_same_again_with_the_seed() -> None:
    def who(manager):
        return {
            floor: [(npc.npc_id, type(npc), npc.walk_speed) for roster in ways.rosters.values() for npc in roster.members.values()]
            for floor, ways in manager.school.floor_ways.items()
        }

    manager = _game(7)
    ways = manager.school.floor_ways[HOME_FLOOR]
    roster = ways.rosters[ways.home]
    assert ways.seated == {seat: roster.members[seat] for seat in roster.seats(Whereabouts.AT_DESK)}
    assert who(manager) == who(_game(7)) != who(_game(8))


def _walking(manager):
    return [trip for traffic in manager.school.traffic.values() for trip in traffic.trips]


def test_everyone_who_walks_is_a_pupil_away_once_and_no_class_is_more_than_its_seats() -> None:
    manager = _game(1)
    rosters = {
        id(npc): (ways, roster, seat)
        for ways in manager.school.floor_ways.values()
        for roster in ways.rosters.values()
        for seat, npc in roster.members.items()
    }
    trip_of = {}  # pupil -> the one trip they walk on
    for _ in range(round(120 / FRAME)):
        manager.update(FRAME, _NoKeys())
        trips = [trip for trip in _walking(manager) if trip.npc.location is not None]
        pupils = [trip.npc.looks_like for trip in trips]
        assert None not in pupils and len(set(map(id, pupils))) == len(pupils)
        away = Counter()
        for trip in trips:
            ways, roster, seat = rosters[id(trip.npc.looks_like)]
            assert roster.where(seat) is Whereabouts.AWAY and seat in ways.taken
            assert trip.class_number == roster.number
            assert trip_of.setdefault(id(trip.npc.looks_like), trip) is trip  # nobody goes twice
            away[id(roster)] += 1
        for ways in manager.school.floor_ways.values():
            for roster in ways.rosters.values():
                assert roster.count(Whereabouts.AWAY) == away[id(roster)]
                assert roster.in_the_room + roster.count(Whereabouts.AWAY) + roster.count(Whereabouts.OUT) == SEATS
                assert roster.in_the_room == roster.count(Whereabouts.AT_DESK) + roster.returned
    rosters_ = [roster for ways in manager.school.floor_ways.values() for roster in ways.rosters.values()]
    assert sum(roster.left for roster in rosters_) >= 20 and sum(roster.returned for roster in rosters_) >= 3


def test_with_nobody_of_its_kind_at_a_desk_on_the_floor_nobody_sets_off() -> None:
    manager = _game(7)
    traffic = manager.school.traffic["mens"]
    ways = manager.school.floor_ways[HOME_FLOOR]
    traffic._bodies = manager.bodies()
    ways.sees = lambda point: False
    trip = traffic.new_trip()
    kind = type(trip.npc)
    for roster in ways.rosters.values():
        for seat in roster.seats(Whereabouts.AT_DESK, kind):
            roster.go(seat)
    assert not traffic.outside.set_off(trip)
    assert trip not in traffic.trips and trip.npc.location is None and trip.npc.looks_like is None
    # Of another kind, someone goes.
    trip = traffic.new_trip()
    while type(trip.npc) is kind:
        traffic._trips.remove(trip)
        trip = traffic.new_trip()
    assert traffic.outside.set_off(trip) and trip.npc.looks_like is not None


def test_those_in_a_restroom_at_the_bell_asked_to_go_during_class() -> None:
    manager = _game(7)
    for traffic in manager.school.traffic.values():
        traffic.stop_arrivals()
    traffic = manager.school.traffic["mens"]
    ways = manager.school.floor_ways[HOME_FLOOR]
    traffic._bodies = manager.bodies()
    trip = traffic.send_out_from(traffic.ways.out_lane.start)
    for _ in range(round(30 / FRAME)):
        manager.update(FRAME, _NoKeys())
        if trip.npc.looks_like is not None:
            break
    seat = traffic.outside.seat_of(trip)
    roster = ways.rosters[seat.class_number]
    assert roster.members[seat] is trip.npc.looks_like and type(trip.npc.looks_like) is type(trip.npc)
    # M5-3c: from a desk (nobody is out at the bell), not of the player's class.
    assert roster.where(seat) is Whereabouts.AWAY and roster.left >= 1 and seat.class_number != ways.home
