"""G4-9 (the user): the developer tools put the game, at a letter, where a
mechanic can be tried (debug_scenarios)."""

from __future__ import annotations

import pytest

from debug_scenarios import BellSoon, OutOfTheAnus, Scenarios, TrueUrgency, every_scenario
from felt_urgency import SETTINGS
from scenes import GameState, SceneManager
from stall_queue import PLAYER
from tests.big_map import keys

GAME_KEYS = set("wasdeklpmr")


def _game() -> SceneManager:
    manager = SceneManager(npc_traffic=False, rng_seed=0)
    manager.start_game("male")
    manager.felt.cramps.next_in_s = 999.0  # (no cramp of its own)
    return manager


def _run(manager: SceneManager, seconds: float) -> None:
    for _ in range(round(seconds * 60)):
        manager.update(1 / 60, keys())


def test_each_its_own_letter_none_the_games() -> None:
    letters = [scenario.key for scenario in every_scenario()]
    assert len(letters) == len(set(letters)) and all(len(key) == 1 and key.isalpha() for key in letters)
    assert not GAME_KEYS & set(letters)


def test_not_in_a_game_it_says_so_and_does_nothing() -> None:
    manager = SceneManager(npc_traffic=False, rng_seed=0)
    scenarios = Scenarios()
    assert scenarios.press("c", manager) is None
    assert scenarios.press("w", manager) == ""  # (not one of these)


def test_in_class_it_does_nothing_either() -> None:
    manager = _game()
    manager.break_s = manager.break_length_s - 0.1
    _run(manager, 0.5)
    assert manager.state is GameState.IN_CLASS and manager.felt is not None
    break_s = manager.break_s
    assert Scenarios().press("n", manager) is None and manager.break_s == break_s


def test_c_a_cramp_after_its_omen() -> None:
    manager = _game()
    felt = manager.felt
    assert Scenarios().press("c", manager) == "絞痛（先預兆）"
    _run(manager, 0.1)
    assert felt.omen and not felt.cramping
    _run(manager, SETTINGS.omen_s[1] + 0.2)
    assert felt.cramping


def test_c_even_in_a_cramps_cool_down() -> None:
    manager = _game()
    felt = manager.felt
    felt.cramps.cooling_s = 8.0
    Scenarios().press("c", manager)
    _run(manager, SETTINGS.omen_s[1] + 0.2)
    assert felt.cramping


def test_f_a_false_alarm_told_before() -> None:
    manager = _game()
    felt = manager.felt
    assert Scenarios().press("f", manager) == "假警報（有預兆）"
    assert felt.false_alarm.phase == "omen" and felt.omen
    _run(manager, SETTINGS.omen_s[1] + 2.0)
    assert felt.false_alarm.phase in ("up", "back") and felt.value > 90


def test_b_a_bump_shoots_it_up() -> None:
    manager = _game()
    assert Scenarios().press("b", manager) == "撞到暴衝"
    _run(manager, 2.5)
    assert manager.felt.bump.going and manager.felt.value >= SETTINGS.bump_level[0] - SETTINGS.drift


def test_u_the_true_urgency_50_80_95_in_turn() -> None:
    manager = _game()
    scenarios = Scenarios()
    manager.urgency.temporary_urgency = 7.0
    for level in TrueUrgency.LEVELS * 2:
        assert scenarios.press("u", manager) == f"真便意 {level:.0f}%"
        assert manager.urgency.total_urgency == level


def test_o_out_of_the_anus_moving_it_stays_out_still_it_goes_back() -> None:
    from tests.test_felt_urgency import pygame_key
    from tests.big_map import stand_at

    manager = _game()
    felt = manager.felt
    assert Scenarios().press("o", manager) == OutOfTheAnus.name
    assert felt.cramping and felt.value > 100
    _run(manager, 1.0)
    assert felt.value < 100  # (still)
    other = _game()
    Scenarios().press("o", other)
    other.player.yaw_deg = -90.0
    stand_at(other, (2173, 489))  # (the hallway: room to run, as test_felt_urgency's)
    for _ in range(round((SETTINGS.over_fail_s + 0.5) * 60)):
        other.update(1 / 60, keys(pygame_key("a"), pygame_key("LSHIFT")))
    assert other.state is GameState.FAILING


def test_n_the_bell_in_15_seconds() -> None:
    manager = _game()
    assert Scenarios().press("n", manager) == "下課剩 15 秒"
    assert manager.break_left_s == pytest.approx(BellSoon.LEFT_S)
    _run(manager, BellSoon.LEFT_S + 0.5)
    assert manager.state is GameState.IN_CLASS


def test_none_of_it_draws_the_games_random_numbers() -> None:
    manager = _game()
    state = manager.rng.getstate()
    scenarios = Scenarios()
    for scenario in every_scenario():
        scenarios.press(scenario.key, manager)
    assert manager.rng.getstate() == state


# --- G4-9b: somewhere to stand -------------------------------------------------


def _free(manager) -> bool:
    scene = manager.current_scene
    return not scene.game_map.blocks_player(manager.player.rect)


def _press(manager, key: str, scenarios: Scenarios | None = None) -> str:
    said = (scenarios or Scenarios()).press(key, manager)
    assert said
    return said


def _restroom(manager) -> str | None:
    room = manager._restroom_here()
    return None if room is None else room.room_id


def _stall_around(manager):
    at = manager.player.rect.center
    return next((stall for stall in manager.current_scene.stall_manager.stalls.values() if stall.is_inside(at)), None)


@pytest.mark.parametrize("gender, kind", [("male", "mens"), ("female", "womens")])
def test_t_in_an_empty_stall_of_ones_own_its_door_shut_and_e_sits(gender, kind) -> None:
    from pygame import K_e, KEYDOWN, event

    manager = SceneManager(npc_traffic=False, rng_seed=0)
    manager.start_game(gender)
    said = _press(manager, "t")
    stall = _stall_around(manager)
    assert stall is not None and stall.restroom_id == kind and stall.stall_id in said
    assert stall.occupant is None and stall.door.is_fully_closed and _free(manager)
    manager.handle_event(event.Event(KEYDOWN, {"key": K_e}))
    assert manager.defecation is not None and manager.defecation.stall is stall


def test_t_from_the_roof_back_down_to_the_home_floor() -> None:
    from map_data import HOME_FLOOR

    manager = _game()
    scenarios = Scenarios()
    _press(manager, "h", scenarios)
    _press(manager, "t", scenarios)
    assert manager.floor == HOME_FLOOR and _stall_around(manager) is not None
    assert manager.current_scene.eye_elevation == 0.0


def test_t_with_every_door_open_the_one_it_is_in_shuts() -> None:
    manager = _game()
    for stall in manager.current_scene.stall_manager.stalls.values():
        stall.door.request_open()
    _run(manager, 0.3)  # (all swinging shut)
    _press(manager, "t")
    stall = _stall_around(manager)
    assert not stall.door.is_fully_closed
    _run(manager, 3.0)
    assert stall.door.is_fully_closed


def test_t_with_no_stall_empty_it_says_so_and_stays() -> None:
    manager = _game()
    for stall in manager.current_scene.stall_manager.stalls.values():
        stall.clog()
    before = manager.player.rect
    assert _press(manager, "t") == "沒有空隔間" and manager.player.rect == before


def test_x_just_inside_the_other_genders_facing_its_stalls() -> None:
    manager = _game()
    assert _press(manager, "x") == "異性廁所入口"
    assert _restroom(manager) == "womens" and _free(manager)
    assert -135 < manager.player.yaw_deg < -45  # (its stalls up the map)
    _run(manager, 0.1)
    assert _restroom(manager) == "womens"


def test_y_in_an_empty_stall_of_the_other_genders_25_seconds_left() -> None:
    from scenes import CLEAR_OUT_S

    manager = _game()
    said = _press(manager, "y")
    stall = _stall_around(manager)
    assert stall is not None and stall.restroom_id == "womens" and stall.stall_id in said
    assert manager.break_left_s == pytest.approx(25.0) and 25.0 > CLEAR_OUT_S


def test_q_at_the_back_of_the_longest_line_lined_up_next_frame() -> None:
    manager = SceneManager(npc_traffic=True, rng_seed=0)
    manager.start_game("male")
    manager.felt.cramps.next_in_s = 999.0
    (traffic,) = manager.school.traffic_at("mens")
    standing = lambda queue: sum(member in traffic.lines._settled for member in queue.members)
    for _ in range(90 * 60):  # (till two stand in one line)
        manager.update(1 / 60, keys())
        if max(standing(queue) for queue in traffic.queues) >= 2 and all(
            standing(queue) == len(queue) for queue in traffic.queues
        ):
            break
    longest = max(len(queue) for queue in traffic.queues)
    assert longest >= 2
    said = _press(manager, "q")
    assert f"前面 {longest} 人" in said and _free(manager)
    manager.update(1 / 60, keys())
    place = manager._line_stall()
    assert place is not None and place.stall_id in said
    queue = traffic.queue_for(place)
    assert queue.position_of(PLAYER) == longest == len(queue) - 1  # (at the back)


def test_q_no_line_without_room() -> None:
    from stall import Availability
    from tests.big_map import restroom_traffic

    traffic = restroom_traffic("mens")
    queue = traffic.queues[0]
    assert traffic.lines.join_point(queue) == queue.spot(0)  # (nobody in it)
    queue.stall.set_availability(Availability.OUT_OF_ORDER)
    assert traffic.lines.join_point(queue) is None


def test_g_two_stalls_clogged_at_the_door_of_one() -> None:
    manager = _game()
    said = _press(manager, "g")
    clogged = [stall for stall in manager.current_scene.stall_manager.stalls.values() if stall.clogged]
    assert len(clogged) == 2 and all(stall.restroom_id == "mens" for stall in clogged)
    assert all(stall.stall_id in said for stall in clogged)
    at = manager.player.rect.center
    assert clogged[0].is_near_interaction_point(at) and not clogged[0].is_inside(at) and _free(manager)


def test_h_on_the_roof_its_wind_reached() -> None:
    from floor_plan import ROOF

    manager = _game()
    assert _press(manager, "h") == "頂樓"
    assert manager.floor == ROOF and manager.current_scene.eye_elevation == 0.0 and _free(manager)
    _run(manager, 0.1)
    assert manager.floor == ROOF and "頂樓的風" in manager.rewards.achievements.names


def test_j_on_the_track_on_the_campus() -> None:
    from map_data import FLOORS

    manager = _game()
    assert _press(manager, "j") == "校園跑道"
    assert manager.floor == min(FLOORS) and _free(manager)
    _run(manager, 0.1)
    assert "跑道上的便意" in manager.rewards.achievements.names


def test_the_body_turns_the_way_it_faces() -> None:
    from body_shape import body_size

    manager = _game()
    player = manager.player
    assert player.body is not None
    _press(manager, "j")  # (along the track: across the map)
    assert (player.width, player.height) == body_size(player.body, True)
    _press(manager, "h")  # (down the map)
    assert (player.width, player.height) == body_size(player.body, False)


def test_each_place_off_the_toilet_first() -> None:
    manager = _game()
    scenarios = Scenarios()
    _press(manager, "t", scenarios)
    from pygame import K_e, KEYDOWN, event

    manager.handle_event(event.Event(KEYDOWN, {"key": K_e}))
    assert manager.defecation is not None
    _press(manager, "h", scenarios)
    assert manager.defecation is None
