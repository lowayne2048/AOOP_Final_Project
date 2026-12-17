"""M5-2c-2: what a pupil remembers of the restrooms they came to, and moving
on again (restroom_choice.RestroomMemory, FloorJourney.when_full)."""

import os

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")

import pytest  # noqa: E402

import restroom_choice  # noqa: E402
from map_data import floor_of  # noqa: E402
from npc_trip import TripPhase  # noqa: E402
from restroom_choice import ChoiceSettings, RestroomMemory, TryAnotherFloor  # noqa: E402
from tests.test_classroom_ways import FRAME, _game, _NoKeys  # noqa: E402

# Every restroom full, everyone in a hurry and daring, waiting long.
RESTLESS = dict(nearest_above=1.0, full_line=1, urgent_above=0.0, risk_above=0.0, mean_use_s=600.0)


def test_what_one_saw_counts_for_memory_s_and_not_for_others() -> None:
    memory, settings = RestroomMemory(), ChoiceSettings(memory_s=60.0)
    memory.see("1-2-63", "mens-1F", 3, 10.0)
    assert memory.recall("1-2-63", "mens-1F", 70.0, settings) == 3
    assert memory.recall("1-2-63", "mens-1F", 70.5, settings) is None  # (forgotten)
    assert memory.recall("1-2-63", "mens-3F", 20.0, settings) is None  # (not seen)
    assert memory.recall("1-2-64", "mens-1F", 20.0, settings) is None  # (someone else)
    assert memory.recall("1-2-63", "mens-1F", 5.0, settings) is None  # (a break before)
    memory.see("1-2-63", "mens-1F", 5, 30.0)
    assert memory.recall("1-2-63", "mens-1F", 80.0, settings) == 5  # (seen again)
    assert memory.moves("1-2-63") == 0
    memory.moved("1-2-63")
    memory.moved("1-2-63")
    assert (memory.moves("1-2-63"), memory.moves("1-2-64")) == (2, 0)


def _run(seconds: float) -> tuple[list, dict, dict, dict]:
    """Every judgment at a full restroom, in order (trip, floor, choice,
    what it remembered); each trip's pupil and moves; where each trip that
    was back at its seat went home from (its own floor's restroom); whose
    each trip still out is at the end, and whose seat it goes back to."""
    manager = _game(7)
    judged: list = []
    seen: set = set()
    codes: dict = {}
    last: dict = {}
    home_from: dict = {}
    for _ in range(round(seconds / FRAME)):
        manager.update(FRAME, _NoKeys())
        now: dict = {}
        for room_id, traffic in manager.school.traffic.items():
            journey = traffic.outside
            for trip, choice in journey.full_choices.items():
                if (trip, room_id) not in seen:
                    seen.add((trip, room_id))
                    judged.append((trip, floor_of(room_id), choice, dict(journey.full_memory[trip])))
            for trip in traffic.trips:
                now[trip] = (journey, journey._visitors.get(trip, journey), trip.phase)
                codes[trip] = (journey._code(trip), journey.memory.moves(journey._code(trip)))
        for trip, (journey, _, phase) in last.items():
            if trip not in now and phase is TripPhase.TO_CLASSROOM:
                home_from[trip] = journey._floor_number
        last = now
    return judged, codes, home_from, last


def _back_to_one_seen_full(judged: list) -> int:
    """How often someone went on to a restroom they had found full."""
    full_at: dict = {}
    back = 0
    for trip, floor, choice, _ in judged:
        if isinstance(choice, TryAnotherFloor) and choice.floor in full_at.get(trip, set()):
            back += 1
        full_at.setdefault(trip, set()).add(floor)
    return back


def test_one_moves_on_again_and_keeps_their_own_seat(monkeypatch) -> None:
    monkeypatch.setattr(restroom_choice, "SETTINGS", ChoiceSettings(**RESTLESS))
    judged, codes, home_from, out = _run(120)
    again = [trip for trip, (_, moves) in codes.items() if moves >= 2]
    assert len(again) >= 5
    # Wherever they are, their seat is with their own floor's restroom
    # (the first digit of who they are), and those back went home there.
    for trip in again:
        if trip in out:
            journey, owner, _ = out[trip]
            assert owner._floor_number == int(codes[trip][0][0]) and trip in owner._seats
            assert (owner is journey) == (journey._floor_number == owner._floor_number)
        else:
            assert home_from[trip] == int(codes[trip][0][0])
    # What one remembered, one had seen at that floor's restroom before.
    went: dict = {}
    for trip, floor, choice, recalled in judged:
        assert set(recalled) <= went.get(trip, set())
        went.setdefault(trip, set()).add(floor)
    assert any(recalled for *_, recalled in judged)


def test_remembering_one_does_not_go_back_to_where_it_was_full(monkeypatch) -> None:
    monkeypatch.setattr(restroom_choice, "SETTINGS", ChoiceSettings(**RESTLESS))
    remembering = _back_to_one_seen_full(_run(90)[0])
    monkeypatch.setattr(restroom_choice, "SETTINGS", ChoiceSettings(**RESTLESS, memory_s=0.0))
    forgetting = _back_to_one_seen_full(_run(90)[0])
    assert forgetting > 0 and remembering < forgetting / 2


@pytest.mark.parametrize("most", [1, 2])
def test_nobody_moves_on_more_than_max_moves(monkeypatch, most) -> None:
    monkeypatch.setattr(restroom_choice, "SETTINGS", ChoiceSettings(**RESTLESS, max_moves=most))
    _, codes, _, _ = _run(90)
    assert max(moves for _, moves in codes.values()) == most
