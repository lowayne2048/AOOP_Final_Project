"""M5-2c-1: what an NPC does on finding every line of a restroom long
(restroom_choice.when_full)."""

import os
from collections import Counter

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")

import pytest  # noqa: E402

import restroom_choice  # noqa: E402
import stall_queue  # noqa: E402
from map_data import floor_of  # noqa: E402
from npc_trip import TripPhase  # noqa: E402
from restroom_choice import (  # noqa: E402
    CUT_IN,
    GO_BACK,
    WAIT,
    ChoiceSettings,
    CutIn,
    GoBackToClass,
    Motives,
    TryAnotherFloor,
    WaitInLine,
    wait_there_s,
    when_full,
)
from tests.test_classroom_ways import FRAME, _game, _NoKeys  # noqa: E402

SETTINGS = ChoiceSettings()
HURRIED = Motives(nearest=0.0, cut_in=0.99, urgency=0.9, faster_floor=0.9, risk=0.9)


def test_cutting_in_comes_first_as_likely_as_ever() -> None:
    lazy = Motives(nearest=0.0, cut_in=0.3, urgency=0.1)
    assert when_full(lazy, 0.5, 90, {3: 30}, SETTINGS) is CUT_IN  # (even not in a hurry)
    assert when_full(lazy, 0.05, 90, {3: 30}, SETTINGS) is GO_BACK
    assert when_full(Motives(nearest=0.0, cut_in=0.04), 0.05, 90, {}, SETTINGS) is CUT_IN
    assert when_full(lazy, 0.0, 90, {3: 30}, SETTINGS) is GO_BACK  # (a loner never)


def test_not_in_a_hurry_one_goes_back_to_class() -> None:
    calm = Motives(nearest=0.0, cut_in=0.99, urgency=0.3, faster_floor=0.9, risk=0.9)
    assert when_full(calm, 0.05, 90, {3: 30}, SETTINGS, line=3) is GO_BACK  # (B2: 0.35 with 3)
    assert when_full(calm, 0.05, 90, {3: 30}, ChoiceSettings(urgent_above=0.2)) == TryAnotherFloor(3)


def test_in_a_hurry_one_goes_where_it_is_sooner_and_one_dares() -> None:
    elsewhere = {3: 40.0, 2: 70.0}
    assert when_full(HURRIED, 0.05, 90, elsewhere, SETTINGS) == TryAnotherFloor(3)
    # The next fastest, the faster_floor motive not over its threshold.
    slow = Motives(nearest=0.0, cut_in=0.99, urgency=0.9, faster_floor=0.2, risk=0.9)
    assert when_full(slow, 0.05, 90, elsewhere, SETTINGS) == TryAnotherFloor(2)
    assert when_full(slow, 0.05, 60, elsewhere, SETTINGS) is WAIT  # (2F's is not sooner)
    # Sooner, but not daring.
    timid = Motives(nearest=0.0, cut_in=0.99, urgency=0.9, faster_floor=0.9, risk=0.5)
    assert when_full(timid, 0.05, 90, elsewhere, SETTINGS) is WAIT
    assert when_full(HURRIED, 0.05, 30, elsewhere, SETTINGS) is WAIT  # waiting here is sooner
    assert when_full(HURRIED, 0.05, 90, {}, SETTINGS) is WAIT  # nowhere else to go
    assert when_full(slow, 0.05, 90, {3: 40.0}, SETTINGS) == TryAnotherFloor(3)  # only one
    assert when_full(HURRIED, 0.05, 90, elsewhere, ChoiceSettings(risk_above=1.0)) is WAIT
    labels = [choice.label for choice in (CUT_IN, GO_BACK, WAIT, TryAnotherFloor(3))]
    assert labels == ["插隊", "回教室", "排隊", "改去 3F"]


def test_with_two_in_line_one_leans_to_waiting_with_three_to_leaving() -> None:
    """B2 (the user): the thresholds go by the shortest line."""
    elsewhere = {3: 30.0}
    torn = Motives(nearest=0.0, cut_in=0.99, urgency=0.9, faster_floor=0.9, risk=0.55)
    assert when_full(torn, 0.05, 90, elsewhere, SETTINGS, line=2) is WAIT
    assert when_full(torn, 0.05, 90, elsewhere, SETTINGS, line=3) == TryAnotherFloor(3)
    assert when_full(torn, 0.05, 120, elsewhere, SETTINGS, line=4) == TryAnotherFloor(3)  # (more: as 3)
    calm = Motives(nearest=0.0, cut_in=0.99, urgency=0.3, faster_floor=0.9, risk=0.9)
    assert when_full(calm, 0.05, 90, elsewhere, SETTINGS, line=2) == TryAnotherFloor(3)
    assert when_full(calm, 0.05, 90, elsewhere, SETTINGS, line=3) is GO_BACK
    # One number: any line.
    assert ChoiceSettings(risk_above=0.5).at_line(0.5, 3) == 0.5


def test_a_restroom_not_seen_is_reckoned_with_nobody_in_line_and_someone_inside() -> None:
    assert wait_there_s(None, SETTINGS) == SETTINGS.mean_use_s / 2 == 15.0
    assert wait_there_s(2, SETTINGS) == 60.0
    assert wait_there_s(None, ChoiceSettings(mean_use_s=50)) == 25.0


def test_the_new_motives_come_after_the_old() -> None:
    motives = Motives.of("2-1-66", "mens-npc-3", 140.0)
    assert (motives.nearest, motives.down) == (0.8099136775488591, 0.5472991994846025)  # M5-2b, M5-2b.1
    many = [Motives.of(f"1-2-{seat}", "mens-npc-9", 130.0) for seat in range(11, 67)]
    for name in ("cut_in", "urgency", "faster_floor", "risk"):
        values = [getattr(m, name) for m in many]
        assert 0.25 < sum(v > 0.5 for v in values) / len(values) < 0.75, name


def test_from_1f_3fs_restroom_is_sooner_than_2fs_on_the_same_side() -> None:
    manager = _game(7)
    journey = manager.school.traffic["mens-1F"].outside
    trip = manager.school.traffic["mens-1F"].trips[0]
    to_3f, to_2f = journey.walk_s(trip, 3), journey.walk_s(trip, 2)
    assert to_3f < to_2f / 2
    assert 30 * 50 < to_3f * trip.npc.walk_speed < 40 * 50  # about 35 m: two flights


def _choices(manager, seconds: float) -> dict:
    """What everyone who found a restroom full did there: (trip, the
    restroom) -> (the restroom, its choice, the trip's motives); M5-2c-2:
    one may find more than one full."""
    found: dict = {}
    for _ in range(round(seconds / FRAME)):
        manager.update(FRAME, _NoKeys())
        for room_id, traffic in manager.school.traffic.items():
            journey = traffic.outside
            for trip, choice in journey.full_choices.items():
                if (trip, room_id) not in found:
                    found[trip, room_id] = (room_id, choice, journey._motives(trip))
                    if isinstance(choice, WaitInLine) and trip.phase is TripPhase.QUEUED:
                        assert trip.queue is not None and trip.queue.position_of(trip.npc) == len(trip.queue) - 1
    return found


def test_each_does_what_its_motives_say_and_the_counts_add_up() -> None:
    manager = _game(7)
    found = _choices(manager, 150)
    assert len(found) >= 10
    kinds = {type(choice) for _, choice, _ in found.values()}
    assert {GoBackToClass, WaitInLine, TryAnotherFloor} <= kinds
    for (trip, _), (room_id, choice, motives) in found.items():
        if motives.cut_in < trip.npc.CUT_IN_CHANCE:
            assert isinstance(choice, CutIn)
        elif motives.urgency <= min(SETTINGS.urgent_above):  # (B2: by the line, from 2 on)
            assert isinstance(choice, GoBackToClass)
        elif isinstance(choice, TryAnotherFloor):
            assert motives.risk > min(SETTINGS.risk_above) and choice.floor != floor_of(room_id)
    counts = sum((traffic.outside.full_counts for traffic in manager.school.traffic.values()), Counter())
    assert sum(counts.values()) == len(found)


@pytest.mark.parametrize("above, floor", [(0.0, 3), (1.0, 2)])
def test_from_1f_the_faster_floor_threshold_sends_them_to_3f_or_2f(monkeypatch, above, floor) -> None:
    monkeypatch.setattr(restroom_choice, "SETTINGS", ChoiceSettings(
        nearest_above=1.0, full_line=1, urgent_above=0.0, risk_above=0.0, mean_use_s=600.0,
        faster_floor_above=above,
    ))
    found = _choices(_game(7), 60)
    going = {choice.floor for room_id, choice, _ in found.values() if room_id == "mens-1F" and isinstance(choice, TryAnotherFloor)}
    assert going == {floor}


def test_from_1f_some_go_to_3f_and_some_to_2f(monkeypatch) -> None:
    monkeypatch.setattr(restroom_choice, "SETTINGS", ChoiceSettings(
        nearest_above=1.0, full_line=1, urgent_above=0.0, risk_above=0.0, mean_use_s=600.0,
    ))
    # (M5-3b: everyone sits at the bell; seed 7 then has 3 to 3F, 5 to 2F.)
    found = _choices(_game(11), 60)
    going = [choice.floor for room_id, choice, _ in found.values() if room_id == "mens-1F" and isinstance(choice, TryAnotherFloor)]
    assert going.count(3) > going.count(2) > 0


def test_who_goes_back_to_class_uses_no_stall_and_is_back_at_their_desk(monkeypatch) -> None:
    monkeypatch.setattr(restroom_choice, "SETTINGS", ChoiceSettings(full_line=1, urgent_above=1.0))
    manager = _game(7)
    used: set = set()
    back: set = set()
    gone: set = set()
    for _ in range(round(100 / FRAME)):
        manager.update(FRAME, _NoKeys())
        for traffic in manager.school.traffic.values():
            for trip in traffic.trips:
                if trip.phase is TripPhase.USING:
                    used.add(trip)
                if isinstance(traffic.outside.full_choices.get(trip), GoBackToClass):
                    back.add(trip)
                if trip in back and trip.phase is TripPhase.TO_CLASSROOM:
                    gone.add(trip)
    assert len(back) >= 5 and not back & used and gone


def test_who_cuts_in_at_a_full_restroom_joins_its_line_cutting_in_and_who_waits_does_not(monkeypatch) -> None:
    monkeypatch.setattr(restroom_choice, "SETTINGS", ChoiceSettings(nearest_above=1.0, full_line=1, risk_above=1.0))
    joined: dict = {}
    join = stall_queue.StallQueue.join

    def recorded(self, member, *, cut_in=False):
        joined.setdefault(member, cut_in)
        return join(self, member, cut_in=cut_in)

    monkeypatch.setattr(stall_queue.StallQueue, "join", recorded)
    found = _choices(_game(11), 80)  # (M5-3b: seed 7 has nobody cutting in)
    cutting = [trip for (trip, _), (_, choice, _) in found.items() if isinstance(choice, CutIn) and trip.npc in joined]
    waiting = [trip for (trip, _), (_, choice, _) in found.items() if isinstance(choice, WaitInLine) and trip.npc in joined]
    assert cutting and waiting
    assert all(joined[trip.npc] for trip in cutting) and not any(joined[trip.npc] for trip in waiting)
