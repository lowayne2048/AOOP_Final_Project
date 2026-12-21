"""G4-8 (the user): achievements: reached once a game, each eases the
urgency by 5 (the felt one too), only their names told."""

from __future__ import annotations

import pygame
import pytest

import campus_plan as cp
from achievements import (
    ACHIEVEMENT_RELIEF,
    BRINK_S,
    CALM_MOVED_M,
    FIRST_BREAK,
    HIGH_AT,
    HIGH_S,
    KNOCK_DOORS,
    LAST_ONE,
    LAST_S,
    LONG_WAIT_S,
    MEET_M,
    SURVIVE_BREAK,
    TACKLE_PEOPLE,
    TACKLE_S,
    UNSEEN_S,
    Achievements,
    Place,
    every_achievement,
)
from floor_plan import ROOF
from layout_prototypes import PX_PER_M
from map_data import FLOORS, restroom_id
from rewards import Moment, Rewards

TRACK = (cp.TRACK.middle[0], cp.TRACK.middle[1])
SHOP_DOOR = (109.0, 130.6)
POND_PATH = (274.0, 60.0)
GATE = (170.0, 3.0)
FAR = (60.0, 230.0)  # (out on the campus, by none of them)


def _given(achievements: Achievements, *moments: Moment) -> float:
    return sum(achievements.tick(1 / 60, moment) for moment in moments)


def test_each_once_each_5() -> None:
    """The user's eleven, then eight more and two at the end of a game won."""
    names = [achievement.name for achievement in every_achievement()]
    assert len(names) == len(set(names)) == 19 and ACHIEVEMENT_RELIEF == 5.0
    assert LAST_ONE not in names and FIRST_BREAK not in names
    achievements = Achievements()
    assert _given(achievements, Moment(floor=ROOF, break_number=1, second=12.34)) == 5.0
    assert _given(achievements, Moment(floor=ROOF, break_number=1, second=13.0)) == 0.0  # (once a game)
    assert achievements.names == ["頂樓的風"] and achievements.earned[0].second == 12.3


def test_up_on_the_roof_and_not_on_the_floor_under_it() -> None:
    achievements = Achievements()
    assert _given(achievements, Moment(floor=max(FLOORS))) == 0.0
    assert _given(achievements, Moment(floor=ROOF)) == 5.0


@pytest.mark.parametrize(
    ("spot", "name", "test"),
    [
        (TRACK, "跑道上的便意", Place.on_track),
        (SHOP_DOOR, "先買包衛生紙", Place.by_the_shop),
        (POND_PATH, "水聲好近", Place.by_the_pond),
        (GATE, "差點翹課", Place.at_the_gate),
    ],
)
def test_out_on_the_campus_somewhere(spot, name, test) -> None:
    assert test(spot) and not test(FAR)
    achievements = Achievements()
    _given(achievements, Moment(spot=FAR))
    assert achievements.names == ["放風"]  # (out of the building at all)
    _given(achievements, Moment(spot=spot))
    assert achievements.names == ["放風", name]


def test_the_places_out_there_are_where_they_should_be() -> None:
    track = cp.TRACK
    x0, _, x1, _ = track.rect
    assert Place.on_track((x0 + 0.5, track.middle[1])) and not Place.on_track((x0 - 2, track.middle[1]))
    assert Place.by_the_shop((109.0, 127.0)) and not Place.by_the_shop((109.0, 125.0))
    gate = cp.GATES[0]
    assert Place.at_the_gate((gate.x0, gate.y + 1)) and not Place.at_the_gate((gate.x0, gate.y + 10))
    x, y = cp.POND_MIDDLE
    assert Place.by_the_pond((x, y)) and not Place.by_the_pond((x, y + 25))


def test_into_ones_own_restroom_on_every_floor() -> None:
    achievements = Achievements()
    own = [Moment(restroom=restroom_id("mens", floor), own_kind="mens") for floor in FLOORS]
    others = [Moment(restroom=restroom_id("womens", floor), own_kind="mens") for floor in FLOORS]
    assert _given(achievements, *own[:-1], *others) == 0.0
    assert _given(achievements, own[-1]) == 5.0 and achievements.names == ["廁所巡禮"]


def test_on_past_the_third_break() -> None:
    achievements = Achievements()
    assert _given(achievements, Moment(break_number=SURVIVE_BREAK)) == 0.0
    assert _given(achievements, Moment(break_number=SURVIVE_BREAK + 1)) == 5.0 and achievements.names == ["憋功三成"]


def _break(achievements: Achievements, number: int, metres: float, bumped: bool = False) -> float:
    steps = 100
    moments = [Moment(break_number=number, moved_px=metres * PX_PER_M / steps, bumped=bumped and i == 50) for i in range(steps)]
    return _given(achievements, *moments)


def test_a_whole_break_walking_into_nothing() -> None:
    achievements = Achievements()
    _break(achievements, 1, CALM_MOVED_M + 1, bumped=True)
    _break(achievements, 2, CALM_MOVED_M - 1)  # (standing about, it is no feat)
    assert "閃避大師" not in achievements.names
    _break(achievements, 3, CALM_MOVED_M + 1)
    assert "閃避大師" not in achievements.names  # (not till the break is over)
    _given(achievements, Moment(break_number=4))
    assert set(achievements.names) == {"閃避大師", "憋功三成"}


def test_still_through_a_whole_cramp() -> None:
    achievements = Achievements()
    moving = [Moment(cramping=True), Moment(cramping=True, moving=True), Moment(cramping=True), Moment()]
    assert _given(achievements, *moving) == 0.0
    still = [Moment(cramping=True)] * 3
    assert _given(achievements, *still) == 0.0  # (not till it is over)
    assert _given(achievements, Moment(moving=True)) == 5.0 and achievements.names == ["定力"]


def test_five_different_doors_knocked_on() -> None:
    achievements = Achievements()
    doors = [(2, "mens", f"mens-{n}") for n in range(1, KNOCK_DOORS)]
    assert _given(achievements, Moment(knocked=tuple(doors)), Moment(knocked=(doors[0],))) == 0.0
    assert _given(achievements, Moment(knocked=((3, "mens-3F", "mens-1"),))) == 5.0 and achievements.names == ["敲門磚"]


def _for(achievements: Achievements, seconds: float, moment: Moment, dt: float = 0.1) -> float:
    return sum(achievements.tick(dt, moment) for _ in range(round(seconds / dt)))


def test_unseen_in_the_other_restroom_ten_seconds() -> None:
    achievements = Achievements()
    assert _for(achievements, UNSEEN_S - 1, Moment(sneaking=True)) == 0.0
    _given(achievements, Moment())  # (seen, or out: again from nothing)
    assert _for(achievements, UNSEEN_S - 1, Moment(sneaking=True)) == 0.0
    assert _for(achievements, 1.0, Moment(sneaking=True)) == 5.0 and achievements.names == ["You can't see me"]


def test_three_people_walked_into_within_ten_seconds() -> None:
    achievements = Achievements()
    assert achievements.tick(1.0, Moment(bumped_people=("a",))) == 0.0
    achievements.tick(TACKLE_S + 0.5, Moment(bumped_people=("b",)))  # (a too long ago)
    assert achievements.tick(1.0, Moment(bumped_people=("b", "c"))) == 0.0  # (b again: still two)
    assert TACKLE_PEOPLE == 3 and achievements.tick(1.0, Moment(bumped_people=("d",))) == 5.0
    assert achievements.names == ["橄欖球員"]


def test_two_clogged_toilets_in_a_row() -> None:
    achievements = Achievements()
    one, two, three = (2, "mens", "mens-1"), (2, "mens", "mens-2"), (2, "mens", "mens-3")
    assert _given(achievements, Moment(tried=((one, True),)), Moment(tried=((one, True),))) == 0.0  # (the same one)
    assert _given(achievements, Moment(tried=((three, False),)), Moment(tried=((two, True),))) == 0.0  # (sat down between)
    assert _given(achievements, Moment(tried=((one, True),))) == 5.0 and achievements.names == ["狗屎運"]


def test_out_of_the_anus_two_seconds_and_back_in() -> None:
    achievements = Achievements()
    assert _given(achievements, Moment(over_s=1.0), Moment(over_s=BRINK_S - 0.5), Moment()) == 0.0
    assert _given(achievements, Moment(over_s=1.0), Moment(over_s=BRINK_S + 0.1)) == 0.0  # (not till back in)
    assert _given(achievements, Moment()) == 5.0 and achievements.names == ["懸崖勒馬"]


def test_the_gut_at_90_or_over_twenty_seconds() -> None:
    achievements = Achievements()
    assert _for(achievements, HIGH_S - 1, Moment(felt=HIGH_AT)) == 0.0
    _given(achievements, Moment(felt=HIGH_AT - 1))
    assert _for(achievements, HIGH_S, Moment(felt=95.0)) == 5.0 and achievements.names == ["控分狂魔"]


def test_two_minutes_in_one_line() -> None:
    achievements = Achievements()
    assert LONG_WAIT_S == 120 and _for(achievements, LONG_WAIT_S - 1, Moment(line="a stall")) == 0.0
    assert _for(achievements, 1.0, Moment(line="a stall")) == 5.0 and achievements.names == ["天荒地老"]


def test_someone_barged_in_on_met_again_in_another_break() -> None:
    achievements = Achievements()
    assert not achievements.wants_near
    _given(achievements, Moment(break_number=1, barged=("2-1-66",)))
    assert achievements.wants_near
    assert _given(achievements, Moment(break_number=1, near=("2-1-66",)), Moment(break_number=2, near=("2-1-11",))) == 0.0
    assert _given(achievements, Moment(break_number=2, near=("2-1-66",))) == 5.0 and achievements.names == ["頗有故人之姿"]


def test_someone_who_cut_in_ahead_met_again_in_another_break() -> None:
    achievements = Achievements()
    _given(achievements, Moment(break_number=2, cut_ahead=("3-2-14",)))
    assert achievements.wants_near
    assert _given(achievements, Moment(break_number=2, near=("3-2-14",)), Moment(break_number=3, barged=(), near=())) == 0.0
    assert _given(achievements, Moment(break_number=3, near=("3-2-14",))) == 5.0 and achievements.names == ["血海深仇"]


def test_won_in_the_last_ten_seconds_or_in_the_first_break() -> None:
    achievements = Achievements()
    achievements.won(2, LAST_S + 1, 100.0)
    assert achievements.names == []
    achievements.won(1, LAST_S - 1, 171.0)
    assert achievements.names == [LAST_ONE, FIRST_BREAK] and achievements.earned[0].second == 171.0


def test_rewards_hold_the_achievements_and_their_ease_is_taken_off() -> None:
    from urgency import UrgencySystem

    rewards, urgency = Rewards(), UrgencySystem()
    urgency.base_urgency = 30.0
    assert rewards.tick(1 / 60, Moment(floor=ROOF), urgency) == 5.0
    assert urgency.base_urgency == pytest.approx(25.0) and rewards.given == [("achievement", 5.0)]


# --- In the game ---------------------------------------------------------------------------


def _game():
    from scenes import SceneManager

    manager = SceneManager(npc_traffic=False, rng_seed=0)
    manager.start_game("male")
    manager.urgency.base_urgency = 50.0
    return manager


def _frame(manager) -> None:
    from tests.big_map import keys

    manager.update(1 / 60, keys())


def test_in_the_game_up_on_the_roof_eases_the_true_and_the_felt_urgency() -> None:
    manager = _game()
    manager.current_scene._change_floor(ROOF - manager.floor)
    _frame(manager)
    assert manager.rewards.achievements.names == ["頂樓的風"]
    assert manager.urgency.base_urgency < 50.0 - ACHIEVEMENT_RELIEF + 0.1
    assert manager.felt.relief.now() == pytest.approx(ACHIEVEMENT_RELIEF, abs=0.1)


def test_in_the_game_out_on_the_track() -> None:
    from tests.big_map import stand_at

    manager = _game()
    manager.current_scene._change_floor(min(FLOORS) - manager.floor)
    _frame(manager)
    assert manager.rewards.achievements.names == []  # (in the building)
    stand_at(manager, cp.to_map(*TRACK))
    _frame(manager)
    assert manager.rewards.achievements.names == ["放風", "跑道上的便意"]


def test_in_the_game_bumps_and_knocks_are_told_to_the_achievements() -> None:
    from tests.big_map import go_into, press, stand_at

    manager = _game()
    manager.player_hit_wall(True)
    assert manager.bumped_since
    _frame(manager)
    assert not manager.bumped_since
    go_into(manager, "mens")
    scene = manager.current_scene
    stall = scene.stall_manager.get_stall("mens-1")
    stand_at(manager, stall.interaction_point)
    assert scene.nearby_stall() is stall
    press(manager, pygame.K_k)
    _frame(manager)
    knocks = next(a for a in manager.rewards.achievements.waiting if a.name == "敲門磚")
    assert knocks.doors == {(manager.floor, stall.restroom_id, stall.stall_id)}


def test_in_the_game_what_is_walked_into_tried_and_pushed_open_is_told() -> None:
    from npc import MaleNormalStudent

    manager = _game()
    student = MaleNormalStudent("n", "N")
    manager.player_bumped([student])
    stall = next(iter(manager.current_scene.stall_manager.stalls.values()))
    manager.tried_toilet(stall, True)
    manager.barged_in(student)
    manager.school.take_cut_ahead = lambda: [student]
    manager.felt.value, manager.felt.over_s = 93.0, 0.5
    moment = manager._moment(manager._activity_for_speed(0.0), 0.0)
    assert moment.bumped_people == ("n",) and moment.barged == ("n",) and moment.cut_ahead == ("n",)
    assert moment.tried == (((manager.floor, stall.restroom_id, stall.stall_id), True),)
    assert (moment.felt, moment.over_s) == (93.0, 0.5)


def test_in_the_game_a_clogged_toilet_tried_is_told() -> None:
    from stall import ResultCode
    from tests.big_map import go_into, press, stand_at

    manager = _game()
    go_into(manager, "mens")
    scene = manager.current_scene
    stall = scene.stall_manager.get_stall("mens-1")
    stall.clog()
    stand_at(manager, stall.npc_use_point)
    assert stall.check_player_use(manager.player.rect.center).result_code is ResultCode.TOILET_CLOGGED
    press(manager, pygame.K_e)
    assert manager.tried_since == [((manager.floor, stall.restroom_id, stall.stall_id), True)]


def test_in_the_game_someone_near_is_looked_for_only_when_wanted() -> None:
    from npc import MaleNormalStudent

    manager = _game()
    student = MaleNormalStudent("n", "N")
    student.position.update(manager.player.rect.center)
    manager.school.npcs_at = lambda location: [student]
    assert manager._moment(manager._activity_for_speed(0.0), 0.0).near == ()
    manager.rewards.achievements.tick(1 / 60, Moment(break_number=1, barged=("n",)))
    assert manager._moment(manager._activity_for_speed(0.0), 0.0).near == ("n",)
    student.position.x += (MEET_M + 0.5) * PX_PER_M
    assert manager._moment(manager._activity_for_speed(0.0), 0.0).near == ()


def test_in_the_game_won_in_the_first_break() -> None:
    manager = _game()
    assert manager.complete_attempt()
    assert FIRST_BREAK in manager.rewards.achievements.names


def test_in_the_game_pushing_open_an_unlocked_door_on_someone_is_told() -> None:
    from npc import MaleNormalStudent
    from tests.big_map import go_into
    from tests.test_stall_interactions import _push_door

    manager = _game()
    go_into(manager, "mens")
    scene = manager.current_scene
    stall = scene.stall_manager.get_stall("mens-1")
    student = MaleNormalStudent("npc-barged", "Barged")
    scene.stall_manager.enter_stall(student, stall)
    _push_door(scene, stall)
    assert manager.barged_since == ["npc-barged"]


def test_in_a_restroom_someone_cutting_in_ahead_of_the_player_is_kept(monkeypatch) -> None:
    from npc import NPC
    from stall_queue import PLAYER
    from tests.test_restroom_traffic import _Run, _until
    from npc_trip import TripPhase

    monkeypatch.setattr(NPC, "decides_to_cut_in", lambda self, rng: True)
    run = _Run(1, populate=False)
    traffic = run.traffic
    traffic.stop_arrivals()
    stalls = list(run.stalls.stalls.values())
    for index, stall in enumerate(stalls):
        traffic.place_in_stall(stall, 300)
        if index:
            traffic.place_in_line(stall, 2)
    queue = run.queue(0)
    queue.join(PLAYER)  # (the player's line the shortest)
    trip = traffic.send_in()
    assert _until(run, lambda: trip.phase is TripPhase.QUEUED, 10)
    assert queue.members.index(trip.npc) < queue.members.index(PLAYER)
    assert traffic.take_cut_ahead() == [trip.npc] and traffic.take_cut_ahead() == []
    behind = traffic.send_in()  # (one squeezed in at a time: this one behind the player)
    assert _until(run, lambda: behind.phase is TripPhase.QUEUED, 10)
    assert behind.queue is not queue or queue.members.index(behind.npc) > queue.members.index(PLAYER)
    assert traffic.take_cut_ahead() == []
