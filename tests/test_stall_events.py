"""B3-1: stalls out of use (stall_events): clogged or out of order."""

import os
from collections import Counter

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")

from map_data import MENS_RESTROOM_MAP, WOMENS_RESTROOM_MAP  # noqa: E402
from npc_trip import TripPhase  # noqa: E402
from stall import Availability, ResultCode, Stall  # noqa: E402
from stall_events import OutOfUse, StallEvents, Trouble, TroubleSettings  # noqa: E402
from tests.test_npc_traffic import _manager, _run_until, _tick, _traffic  # noqa: E402

MENS = [Stall(config) for config in MENS_RESTROOM_MAP.stalls]


def _stalls(restroom_id: str, count: int) -> list[Stall]:
    """``count`` new stalls of ``restroom_id`` (as a new break's)."""
    config = (MENS_RESTROOM_MAP if restroom_id.startswith("mens") else WOMENS_RESTROOM_MAP).stalls[0]
    from dataclasses import replace

    return [Stall(replace(config, stall_id=f"{restroom_id}-{n}", restroom_id=restroom_id)) for n in range(1, count + 1)]


def _out_of_use(stalls) -> dict[str, str]:
    found = {}
    for stall in stalls:
        if stall.availability is Availability.OUT_OF_ORDER:
            found[stall.stall_id] = "out of order"
        elif stall.clogged:
            found[stall.stall_id] = "clogged"
    return found


def test_the_first_break_some_of_the_players_restrooms_stalls_are_out_of_use() -> None:
    kinds = Counter()
    for seed in range(40):
        for gender, room, count, many in (("male", "mens", 3, 2), ("female", "womens", 5, 3)):
            events = StallEvents(seed, gender, room)
            events.next_break(1)
            mine, theirs = _stalls(room, count), _stalls(f"{room}-3F", count)
            events.set_up(room, mine)
            events.set_up(f"{room}-3F", theirs)
            found = _out_of_use(mine)
            assert len(found) == many
            assert not _out_of_use(theirs)  # only the player's restroom
            kinds.update(found.values())
    assert kinds["clogged"] > 30 and kinds["out of order"] > 30  # each as likely


def test_a_clogged_toilet_is_not_used_but_its_stall_may_be_gone_into() -> None:
    from tests.test_toilet_use import _ready_stall

    stall, by_toilet = _ready_stall()
    stall.lock_door()
    assert stall.check_player_use(by_toilet).result_code is ResultCode.PLAYER_CAN_USE
    stall.clog()
    assert stall.availability is Availability.AVAILABLE  # (nobody can tell)
    assert stall.check_player_use(by_toilet).result_code is ResultCode.TOILET_CLOGGED


def _goes_on(was: OutOfUse, players: str = "mens", seeds: int = 2000) -> Counter:
    found = Counter()
    for seed in range(seeds):
        events = StallEvents(seed, "male", players)
        events.next_break(2)
        events.out_of_use = {"mens-3F-1": was}
        events.next_break(3)
        after = events.out_of_use.get("mens-3F-1")
        found["mended" if after is None else after.trouble.name] += 1
        if after is not None:
            assert after.breaks == was.breaks + 1
    return Counter({kind: round(count / seeds, 1) for kind, count in found.items()})


def test_each_break_a_stall_out_of_use_goes_on_by_chance() -> None:
    clogged = OutOfUse(Trouble.CLOGGED, "mens-3F")
    assert _goes_on(clogged) == {"CLOGGED": 0.3, "OUT_OF_ORDER": 0.4, "mended": 0.3}
    # In the player's restroom, more often out of order.
    assert _goes_on(clogged, players="mens-3F") == {"CLOGGED": 0.2, "OUT_OF_ORDER": 0.6, "mended": 0.2}
    assert _goes_on(OutOfUse(Trouble.OUT_OF_ORDER, "mens-3F")) == {"OUT_OF_ORDER": 0.5, "mended": 0.5}
    # Out of use two breaks running: mended.
    assert _goes_on(OutOfUse(Trouble.CLOGGED, "mens-3F", breaks=2), seeds=50) == {"mended": 1.0}


def test_whoever_has_used_a_stall_may_clog_it_more_likely_ahead_of_the_player() -> None:
    for ahead, chance in ((False, 0.03), (True, 0.30)):
        clogged = 0
        for seed in range(2000):
            events = StallEvents(seed, "male", "mens")
            events.next_break(1)
            stall = Stall(MENS_RESTROOM_MAP.stalls[0])
            events.used(stall, ahead)
            clogged += stall.clogged
            if stall.clogged:
                assert events.out_of_use[stall.stall_id] == OutOfUse(Trouble.CLOGGED, stall.restroom_id)
        assert abs(clogged / 2000 - chance) < 0.02


def test_an_npc_finds_a_clogged_toilet_inside_and_goes_to_another() -> None:
    traffic = _traffic(seed=4, arrival_interval_s=(5.0, 999.0))
    stalls = list(traffic.stall_manager.stalls.values())
    for stall in stalls:
        stall.clog()
    traffic.arrivals.set_next_in(0.0)
    _tick(traffic, 1 / 60)
    npc = next(iter(traffic.npcs))
    trip = traffic.trip_of(npc)
    _run_until(traffic, lambda: trip.known_clogged, 60)
    first = next(iter(trip.known_clogged))
    assert trip.phase is TripPhase.OPENING_TO_LEAVE and npc.remaining_use_s is None
    # Out again, and on to another; at last, every one clogged, away.
    _run_until(traffic, lambda: len(trip.known_clogged) > 1 or trip.phase is TripPhase.TO_EXIT, 60)
    assert first.occupant is not npc
    _run_until(traffic, lambda: npc not in traffic.npcs or trip.phase is TripPhase.TO_EXIT, 120)
    assert all(stall.occupant is None or stall.occupant is not npc for stall in stalls)


def test_who_has_used_a_stall_says_so_and_whether_it_went_ahead_of_the_player() -> None:
    traffic = _traffic(seed=2, initial_occupancy=(1.0, 1.0), arrival_interval_s=(999, 999))
    traffic.populate_initial()
    told = []
    traffic.on_used = lambda stall, ahead: told.append((stall.stall_id, ahead))
    stall = traffic.stall_manager.get_stall("mens-1")
    traffic.update(stall.occupant.remaining_use_s + 0.01)
    assert ("mens-1", False) in told


def _game(stall_troubles: bool):
    manager = _manager()
    manager.stall_troubles = stall_troubles
    manager.start_game("male")
    return manager


def _mens(manager) -> list[Stall]:
    return [
        stall
        for stall_manager in manager.school.stall_managers.values()
        for stall in stall_manager.stalls.values()
        if stall.restroom_id == "mens"
    ]


def test_in_the_game_the_stalls_out_of_use_go_on_from_break_to_break() -> None:
    assert _game(False).school.stall_events is None  # (tests: none)
    manager = _game(True)
    events = manager.school.stall_events
    assert len(_out_of_use(_mens(manager))) == 2
    assert set(_out_of_use(_mens(manager))) == set(events.out_of_use)
    events.out_of_use = {"mens-1": OutOfUse(Trouble.CLOGGED, "mens")}
    events.settings = TroubleSettings(after_clogged_players=(0.0, 1.0, 0.0))
    manager._next_break()
    assert _out_of_use(_mens(manager)) == {"mens-1": "out of order"}  # the new break's stalls
    # Nobody is in a stall out of use at the bell.
    assert manager.school.stall_managers["floor-2F"].get_stall("mens-1").occupant is None
