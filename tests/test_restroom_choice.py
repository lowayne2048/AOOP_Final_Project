"""M5-2b: which floor's restroom an NPC sets off for (restroom_choice);
M5-2b.1: as near a floor up and down, some go up and some down."""

import math
import os

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")

import pytest  # noqa: E402

import floor_journey  # noqa: E402
import restroom_choice  # noqa: E402
from gender import Gender  # noqa: E402
from map_data import FLOORS, floor_of, hallway_id, restroom_id  # noqa: E402
from npc_trip import TripPhase  # noqa: E402
from restroom_choice import OWN_FLOOR, ChoiceSettings, Motives, Nearest, pick_for  # noqa: E402
from tests.test_classroom_ways import FRAME, _game, _NoKeys  # noqa: E402

RESTROOMS = {restroom_id(kind, floor) for kind in ("mens", "womens") for floor in FLOORS}


def test_the_pick_goes_by_the_motive_over_its_threshold() -> None:
    eager, idle = Motives(nearest=0.8), Motives(nearest=0.2)
    settings = ChoiceSettings(nearest_above=0.5)
    assert isinstance(pick_for(eager, settings), Nearest) and pick_for(idle, settings) is OWN_FLOOR
    assert isinstance(pick_for(idle, ChoiceSettings(nearest_above=0.0)), Nearest)
    assert pick_for(eager, ChoiceSettings(nearest_above=1.0)) is OWN_FLOOR
    far = {2: 3000.0, 1: 1700.0, 3: 1550.0}
    assert Nearest().floor(2, far) == 3 and OWN_FLOOR.floor(2, far) == 2
    assert Nearest().floor(2, {2: 1000.0, 3: 1000.0}) == 2  # as near: one's own


def test_as_near_a_floor_up_and_down_the_down_motive_says_which() -> None:
    far = {2: 3000.0, 1: 1700.0, 3: 1550.0}  # 3 m apart
    assert Nearest(goes_down=True, as_near=250).floor(2, far) == 1
    assert Nearest(goes_down=False, as_near=250).floor(2, far) == 3
    assert Nearest(goes_down=True, as_near=100).floor(2, far) == 3  # not as near
    assert Nearest(goes_down=True, as_near=250).floor(2, {2: 1700.0, 1: 1550.0}) == 2  # one's own as near
    eager = Motives(nearest=0.8, down=0.7)
    assert pick_for(eager, ChoiceSettings(down_above=0.5)) == Nearest(goes_down=True, as_near=250)
    assert pick_for(eager, ChoiceSettings(down_above=0.9, as_near_px=0)) == Nearest(goes_down=False, as_near=0)
    # The new motive is drawn after the old: those stay what they were.
    downs = [Motives.of(f"2-1-{seat}", "mens-npc-3", 140.0) for seat in range(11, 67)]
    assert 0.35 < sum(m.down > 0.5 for m in downs) / len(downs) < 0.65
    assert Motives.of("2-1-66", "mens-npc-3", 140.0).nearest == pytest.approx(_OLD_NEAREST)


# Motives.of("2-1-66", "mens-npc-3", 140.0).nearest in M5-2b.
_OLD_NEAREST = 0.8099136775488591


def test_motives_are_a_pupils_own_the_same_again_with_the_same_seed() -> None:
    assert Motives.of("2-1-66", "mens-npc-3", 140.0) == Motives.of("2-1-66", "mens-npc-3", 140.0)
    motives = [Motives.of(f"2-1-{seat}", "mens-npc-3", 140.0).nearest for seat in range(11, 67)]
    assert len(set(motives)) == len(motives) and all(0 <= m < 1 for m in motives)
    assert min(motives) < 0.2 and max(motives) > 0.8


def test_the_nearest_restroom_counts_the_stairs() -> None:
    manager = _game(7)
    journeys = {room_id: traffic.outside for room_id, traffic in manager.school.traffic.items()}
    ways = manager.school.floor_ways[2]

    def nearest(room_id: str, number: int) -> int:
        left, _, width, _ = ways.classrooms[number].room
        return Nearest().floor(floor_of(room_id), journeys[room_id].distances(left + width / 2))

    # 2F: the men's at the west end, the women's at the east; a floor up and
    # down it is the other way round, by the stairs at either end.
    assert [nearest("mens", number) for number in range(1, 7)][2:] == [2, 2, 2, 2]
    assert all(nearest("mens", number) != 2 for number in (1, 2))
    assert [nearest("womens", number) for number in range(1, 7)][:4] == [2, 2, 2, 2]
    assert all(nearest("womens", number) != 2 for number in (5, 6))
    # Only a floor up or down; a floor up or down is farther than the hallway's length.
    distances = journeys["mens"].distances(ways.classrooms[6].room[0])
    assert sorted(distances) == [1, 2, 3] and min(distances[1], distances[3]) > 3000
    # M5-2b.1: from 2F 1F's and 3F's are as near, by a few metres.
    left, _, width, _ = ways.classrooms[1].room
    distances = journeys["mens"].distances(left + width / 2)
    assert 0 < distances[1] - distances[3] <= restroom_choice.SETTINGS.as_near_px


def _run(manager, seconds: float):
    """Every trip that walked onto another floor before it was ever in a
    restroom: where it was handed over and to which floor's restroom; and
    who got back to their seat."""
    been_in: set = set()
    straight: dict = {}  # npc -> (its floor, the restroom's floor, where)
    back: set = set()
    last: dict = {}
    for _ in range(round(seconds / FRAME)):
        manager.update(FRAME, _NoKeys())
        for room_id, traffic in manager.school.traffic.items():
            for trip in traffic.trips:
                npc = trip.npc
                if npc.location is None:
                    continue
                if npc in last:
                    assert math.dist(tuple(npc.position), last[npc]) < 6, npc.npc_id
                last[npc] = tuple(npc.position)
                if npc.location in RESTROOMS:
                    been_in.add(npc)
                home = traffic.outside._visitors.get(trip)
                if home is not None and npc not in been_in and npc not in straight:
                    assert trip.phase is TripPhase.TO_RESTROOM
                    straight[npc] = (home._floor_number, floor_of(room_id), tuple(npc.position), npc.location)
                if npc in straight and trip.phase is TripPhase.TO_CLASSROOM:
                    assert floor_of(room_id) == straight[npc][0]  # its own floor's again
                    back.add(npc)
                if trip in traffic.outside._climbing:
                    assert trip.walker.blocked_s < 5, (npc.npc_id, tuple(npc.position))
    return straight, back


def _moves(manager) -> tuple[int, int, int]:
    journeys = [traffic.outside for traffic in manager.school.traffic.values()]
    return tuple(sum(getattr(journey, name) for journey in journeys) for name in ("sent_straight", "sent_on", "came_in"))


def test_with_everyone_making_for_the_nearest_some_set_off_straight_up_or_down(monkeypatch) -> None:
    monkeypatch.setattr(restroom_choice, "SETTINGS", ChoiceSettings(nearest_above=0.0))
    manager = _game(7)
    straight, back = _run(manager, 120)
    assert len(straight) >= 8 and back
    # M5-2b.1: from 2F, up and down both.
    assert {there for home, there, _, _ in straight.values() if home == 2} == {1, 3}
    # The debug panel's counts.
    sent_straight, sent_on, came_in = _moves(manager)
    assert sent_straight == len(straight) and came_in == sent_straight + sent_on
    for npc, (home, there, where, location) in straight.items():
        assert abs(there - home) == 1
        # Handed over out of its classroom door, in the hallway of its floor.
        assert location == hallway_id(home)
        assert manager.school.floor_ways[home].room_at(where) is None
        assert where[1] - manager.school.floor_ways[home].hallway_top < 40
        # Only those whose nearest restroom is a floor up or down.
        pupil = npc.looks_like
        assert pupil is not None
        number = int(pupil.npc_id.split("-")[1])
        if npc.gender is Gender.MALE:
            assert number in ((1, 2) if home == 2 else (5, 6)), pupil.npc_id
        else:
            assert number in ((5, 6) if home == 2 else (1, 2)), pupil.npc_id
    for ways in manager.school.floor_ways.values():
        for roster in ways.rosters.values():
            assert roster.left >= roster.returned


def test_with_the_threshold_at_one_nobody_sets_off_for_another_floor(monkeypatch) -> None:
    monkeypatch.setattr(restroom_choice, "SETTINGS", ChoiceSettings(nearest_above=1.0))
    monkeypatch.setattr(floor_journey, "LONG_LINE", 99)  # (nor moves on, M5-1)
    manager = _game(7)
    for _ in range(round(60 / FRAME)):
        manager.update(FRAME, _NoKeys())
        for traffic in manager.school.traffic.values():
            assert not traffic.outside._visitors and not traffic.outside._heading
    assert sum(roster.left for ways in manager.school.floor_ways.values() for roster in ways.rosters.values()) > 20


@pytest.mark.parametrize("down_above, floor", [(0.0, 1), (1.0, 3)])
def test_the_down_threshold_sends_everyone_from_2f_down_or_up(monkeypatch, down_above, floor) -> None:
    monkeypatch.setattr(restroom_choice, "SETTINGS", ChoiceSettings(nearest_above=0.0, down_above=down_above))
    straight, _ = _run(_game(7), 80)
    assert {there for home, there, _, _ in straight.values() if home == 2} == {floor}


@pytest.mark.parametrize("above", [0.3, 0.5, 0.8])
def test_about_as_many_as_the_threshold_says_set_off_for_the_nearest(monkeypatch, above) -> None:
    """Of those whose nearest restroom is a floor up or down, the share that
    goes there is about 1 - ``above`` (the motives are even from 0 to 1)."""
    eligible = going = 0
    for seat in range(11, 67):
        for npc_id in range(40):
            motives = Motives.of(f"2-1-{seat}", f"mens-npc-{npc_id}", 140.0)
            eligible += 1
            going += isinstance(pick_for(motives, ChoiceSettings(nearest_above=above)), Nearest)
    assert going / eligible == pytest.approx(1 - above, abs=0.03)
