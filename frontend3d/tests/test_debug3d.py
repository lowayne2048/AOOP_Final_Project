"""A2c: the developer tools of the 3D view (frontend3d/debug3d.py)."""

from __future__ import annotations

import re
from collections import Counter
from types import SimpleNamespace

import pytest

pytest.importorskip("panda3d")

import pygame  # noqa: E402
from panda3d.core import NodePath, PerspectiveLens, Point2, Point3  # noqa: E402

from debug_tools import SPEEDS  # noqa: E402
from frontend3d import replay  # noqa: E402
from frontend3d.camera3d import setup_lens  # noqa: E402
from frontend3d.debug3d import PHASES, DebugTools3D, DebugView, people_of, remembered  # noqa: E402
from frontend3d.game3d import FRAME_S, Frontend, Game3D, new_game  # noqa: E402
from frontend3d.hud3d import LARGE_MAP, MAP, MapView  # noqa: E402
from frontend3d.world3d import heading  # noqa: E402
from map_data import floor_of  # noqa: E402
from npc_trip import TripPhase  # noqa: E402
import restroom_choice  # noqa: E402
from restroom_choice import ChoiceSettings  # noqa: E402
from stall_queue import PLAYER  # noqa: E402

SIZE = (1280, 720)


def _frontend(big_map=None) -> Frontend:
    manager = new_game(replay.SEED, big_map) if big_map else replay.start_route("restroom")
    return Frontend(manager, NodePath("render"), NodePath("camera"))


def _draw(frontend, tools, drawn_frames: int, dt: float = FRAME_S) -> None:
    for _ in range(drawn_frames):
        frontend.step(dt, tools.clock.frames(dt))


def _crowded() -> tuple[Frontend, DebugTools3D]:
    """2F's men's restroom with people in it, some in line."""
    frontend, tools = _frontend(), DebugTools3D(seed=replay.SEED, speed=8)
    while sum(person.npc.location == "mens" for person in people_of(frontend.manager)) < 8:
        _draw(frontend, tools, 1)
    return frontend, tools


# --- time ----------------------------------------------------------------------


def test_paused_the_game_stands_still_but_the_view_turns() -> None:
    frontend, tools = _crowded()
    manager = frontend.manager
    tools.press("2", manager)
    before = replay.state(manager)
    _draw(frontend, tools, 30)
    assert replay.state(manager) == before
    yaw, place = manager.player.yaw_deg, manager.player.rect.center
    frontend.input.press("arrow_right")
    frontend.input.press("w")
    _draw(frontend, tools, 30)
    assert manager.player.yaw_deg > yaw + 10 and manager.player.rect.center == place
    assert (frontend.view.camera.getH() - heading(manager.player.yaw_deg)) % 360 == pytest.approx(0, abs=1e-3)
    frontend.input.release("arrow_right")
    elapsed = manager.attempt.elapsed_s
    tools.press("3", manager)
    _draw(frontend, tools, 10)
    assert manager.attempt.elapsed_s == pytest.approx(elapsed + FRAME_S)  # one frame
    tools.press("2", manager)
    _draw(frontend, tools, 1)
    assert manager.attempt.elapsed_s == pytest.approx(elapsed + 9 * FRAME_S)  # on at 8 times


@pytest.mark.parametrize("speed", SPEEDS[1:])
def test_fast_forward_comes_to_the_same_as_frame_by_frame(speed) -> None:
    frames = 1600
    states = []
    for tools in (None, DebugTools3D(speed=speed)):
        frontend = _frontend()
        for _ in range(frames if tools is None else frames // speed):
            frontend.step(FRAME_S, None if tools is None else tools.clock.frames(FRAME_S))
        states.append(replay.state(frontend.manager))
        assert people_of(frontend.manager)
    assert states[0] == states[1]


# --- keys ------------------------------------------------------------------------


def _game(tools) -> Game3D:
    """The 3D game without a window, as far as its keys."""
    game = object.__new__(Game3D)
    game.base = SimpleNamespace(mouseWatcherNode=SimpleNamespace(isButtonDown=lambda name: False))
    game.frontend = _frontend()
    if tools is not None:
        game.tools = tools
    return game


def test_the_number_keys_do_nothing_without_debug() -> None:
    game = _game(None)
    for name in "123456789":
        game._press(name)
    events = game.frontend.input.take_events()
    assert [event.key for event in events] == [pygame.K_0 + n for n in range(1, 10)]  # the game has no use for them
    before = replay.state(game.frontend.manager)
    for event in events:
        game.frontend.manager.handle_event(event)
    assert replay.state(game.frontend.manager) == before and game.frontend.manager.urgency_frozen


def test_each_key_does_what_the_panel_says() -> None:
    done = []
    tools = DebugTools3D(shadows=lambda: done.append("7"), per_pixel=lambda: done.append("8"),
                         screenshot=lambda: done.append("9"))
    game = _game(tools)
    manager = game.frontend.manager

    def pressed(name) -> str:
        game._press(name)
        game.frontend.input.release(name)
        game.frontend.input.take_events()
        return "\n".join(tools.panel_lines(manager, []))

    assert "便意：凍結" in "\n".join(tools.panel_lines(manager, []))
    assert "便意：進行中" in pressed("6") and not manager.urgency_frozen
    urgency = manager.urgency.base_urgency
    game.frontend.step(1.0)
    assert manager.urgency.base_urgency > urgency
    assert "便意：凍結" in pressed("6") and manager.urgency_frozen
    assert "2 倍速" in pressed("5") and "4 倍速" in pressed("5") and "2 倍速" in pressed("4")
    assert "暫停中" in pressed("2") and "暫停中" not in pressed("2")
    pressed("1")
    assert not tools.overlay
    pressed("1")
    assert tools.overlay
    for name in "789":
        pressed(name)
    assert done == ["7", "8", "9"]
    game._press("5")
    assert game.frontend.input.take_events() == []  # not the game's
    game._press("w")
    assert [event.key for event in game.frontend.input.take_events()] == [pygame.K_w]


def test_a_scenario_letter_is_the_tools_and_the_panel_says_what_it_did(monkeypatch) -> None:
    """G4-9: the letters (debug_scenarios), listed on the panel; what one
    did, for SAID_S."""
    from frontend3d import debug3d

    tools = DebugTools3D()
    game = _game(tools)
    manager = game.frontend.manager
    lines = "\n".join(tools.panel_lines(manager, []))
    assert "C 絞痛（先預兆）" in lines and "N 下課剩 15 秒" in lines
    clock = [100.0]
    monkeypatch.setattr(debug3d, "monotonic", lambda: clock[0])
    game._press("b")
    assert game.frontend.input.take_events() == []  # not the game's
    assert manager.felt.bump.going and "情境：撞到暴衝" in tools.panel_lines(manager, [])
    clock[0] += debug3d.SAID_S + 0.1
    assert "情境：撞到暴衝" not in tools.panel_lines(manager, [])
    without = _game(None)
    without._press("b")
    assert [event.key for event in without.frontend.input.take_events()] == [pygame.K_b]  # (no tools: the game's)
    assert not without.frontend.manager.felt.bump.going


# --- what it shows -----------------------------------------------------------------


def _view(size=SIZE):
    render2d = NodePath("render2d")
    map_view = MapView(render2d)
    lens = PerspectiveLens()
    setup_lens(lens, size[0] / size[1])
    return DebugView(render2d, map_view, map_view.font), map_view, lens


def _show(frontend, tools, view, map_view, lens, size=SIZE) -> None:
    manager = frontend.manager
    view.show(tools.overlay, manager, frontend.view, lens, tools.panel_lines(manager, ["畫面"]), size)
    map_view.show(manager, size)


def _texts(node) -> list[str]:
    return [n.node().getText() for n in node.findAllMatches("**/+TextNode") if not n.isHidden()]


def test_every_phase_has_its_chinese() -> None:
    assert set(PHASES) == set(TripPhase) and len(set(PHASES.values())) == len(PHASES)


def test_everyone_here_is_listed_with_what_blocks_them() -> None:
    frontend, _ = _crowded()
    manager = frontend.manager
    trips = {trip.npc: trip for traffic in manager.school.traffic.values() for trip in traffic.trips}
    here = [npc for npc in trips if manager.school.space_of(npc.location) == manager.player_location()]  # the floor
    people = people_of(manager)
    assert [person.npc for person in people] == here
    assert all(PHASES[trips[p.npc].phase] in p.label and p.label.startswith(p.number + " ") for p in people)
    first, second = people[0], people[1]
    trips[first.npc].walker.blocked_by, trips[first.npc].walker.blocked_s = PLAYER, 1.26
    trips[second.npc].walker.blocked_by = first.npc
    first, second = people_of(manager)[:2]
    assert first.label.endswith("被玩家擋 1.3 秒") and first.blocked_by == manager.player.rect.center
    assert f"被 {first.number} 擋" in second.label and second.blocked_by == first.middle
    # M5-2a: by the pupil each is (class 2-3, row 4 from the board, seat 2).
    assert all(p.number == p.npc.looks_like.npc_id for p in people_of(manager))
    assert re.fullmatch(r"\d-\d-[1-6][1-6]", first.number)


def test_who_is_on_the_way_to_another_floor_says_to_which(monkeypatch) -> None:
    """M5-2b: setting off for the nearest restroom, a floor up or down."""
    monkeypatch.setattr(restroom_choice, "SETTINGS", ChoiceSettings(nearest_above=0.0))
    frontend, tools = _frontend(), DebugTools3D(seed=replay.SEED, speed=8)
    manager = frontend.manager

    def labels():
        owners = {trip.npc: traffic for traffic in manager.school.traffic.values() for trip in traffic.trips}
        return [(person, floor_of(owners[person.npc].restroom_id)) for person in people_of(manager)]

    for _ in range(2000):
        if any(going != floor_of(person.npc.location) for person, going in labels()):
            break
        _draw(frontend, tools, 1)
    found = 0
    for person, going in labels():
        if going != floor_of(person.npc.location):
            assert person.label.endswith(f" → {going}F")
            found += 1
        else:
            assert "→" not in person.label
    assert found


def test_the_panel_counts_who_went_to_another_floor_and_who_came(monkeypatch) -> None:
    """M5-2b.1: of the player's floor (both restrooms)."""
    monkeypatch.setattr(restroom_choice, "SETTINGS", ChoiceSettings(nearest_above=0.0))
    frontend, tools = _frontend(), DebugTools3D(seed=replay.SEED, speed=8)
    manager = frontend.manager
    journeys = [traffic.outside for room_id, traffic in manager.school.traffic.items() if floor_of(room_id) == manager.floor]
    for _ in range(2000):
        if sum(journey.sent_straight for journey in journeys) and sum(journey.came_in for journey in journeys):
            break
        _draw(frontend, tools, 1)
    straight = sum(journey.sent_straight for journey in journeys)
    on = sum(journey.sent_on for journey in journeys)
    came = sum(journey.came_in for journey in journeys)
    again = sum(journey.sent_again for journey in journeys)
    assert straight and came
    line = f"{manager.floor}F 去別層 {straight + on}（出發就去 {straight}、到了才換 {on}，其中再換 {again}）／從別層來 {came}"
    assert line in tools.panel_lines(manager, [])


def test_who_found_a_restroom_full_says_what_they_did_and_the_panel_counts_it(monkeypatch) -> None:
    """M5-2c-1."""
    monkeypatch.setattr(restroom_choice, "SETTINGS", ChoiceSettings(full_line=1))
    frontend, tools = _frontend(), DebugTools3D(seed=replay.SEED, speed=8)
    manager = frontend.manager
    journeys = [traffic.outside for room_id, traffic in manager.school.traffic.items() if floor_of(room_id) == manager.floor]

    def judged():
        return [p for p in people_of(manager) if any(p.npc is trip.npc for j in journeys for trip in j.full_choices)]

    for _ in range(2000):
        if judged():
            break
        _draw(frontend, tools, 1)
    choices = {
        trip.npc: choice.label + remembered(journey.full_memory[trip])
        for journey in journeys
        for trip, choice in journey.full_choices.items()
    }
    people = judged()
    assert people and all(p.label.endswith(f"　看到很滿：{choices[p.npc]}") for p in people)
    others = [p for p in people_of(manager) if p.npc not in choices]
    assert all("看到很滿" not in p.label for p in others)
    counts = sum((journey.full_counts for journey in journeys), Counter())
    line = f"{manager.floor}F 看到很滿：插隊 {counts['插隊']}、回教室 {counts['回教室']}、改去別層 {counts['改去別層']}、排隊 {counts['排隊']}"
    assert sum(counts.values()) and line in tools.panel_lines(manager, [])


def test_the_label_says_how_many_one_remembered_in_line_at_which_floor() -> None:
    """M5-2c-2."""
    assert remembered({}) == ""
    assert remembered({3: 4, 1: 2}) == "（記得 1F 2 人、3F 4 人）"


def test_the_panel_counts_each_class_of_the_floor_in_and_out() -> None:
    frontend, tools = _crowded()
    manager = frontend.manager
    lines = tools.panel_lines(manager, [])
    ways = manager.school.floor_ways[manager.floor]
    title = lines.index(f"{manager.floor}F 在教室／在外（出去、回來）")
    cells = "　".join(lines[title + 1:title + 3])
    for number, roster in ways.rosters.items():
        # (M5-3c: those going out of the building too.)
        away = sum(npc.looks_like in roster.members.values() for npc in manager.school.all_npcs())
        assert f"{number}班 {roster.in_the_room}／{away}（出{roster.left} 回{roster.returned}）" in cells
    assert sum(roster.left for roster in ways.rosters.values()) > 0


@pytest.mark.parametrize("size", [(1280, 720), (2880, 1800)])
def test_a_name_stands_over_the_head_of_each_one_in_sight_and_clear_of_the_others(size) -> None:
    frontend, _ = _crowded()
    manager = frontend.manager
    manager.player.position.update(540, 380)  # in 2F's men's, looking across it
    manager.player.yaw_deg = -160.0
    frontend.step(0.0, 0)
    view, _, lens = _view(size)
    people = people_of(manager)
    places = view.name_places(people, frontend.view, lens, size)
    labels = {person.label: person for person in people}
    shown = {npc.npc_id for npc in frontend.view.shown_npcs(manager.current_scene)}
    assert len(places) >= 3 and {labels[label].npc.npc_id for label, _, _ in places} <= shown
    assert len(shown) < len(people)  # those in the stalls are on the map only
    scale = min(size[0] / 1280, size[1] / 720)
    from frontend3d.debug3d import OVER_HEAD_M
    from frontend3d.looks3d import look_of

    for label, x, y in places:
        node = frontend.view.npcs[labels[label].npc.npc_id]
        spot = Point2()
        lens.project(frontend.view.camera.getRelativePoint(node, Point3(0, 0, look_of(labels[label].npc).height + OVER_HEAD_M)), spot)
        left, top = (size[0] - 1280 * scale) / 2, (size[1] - 720 * scale) / 2
        assert x * scale + left == pytest.approx((spot.x + 1) / 2 * size[0], abs=1)
        assert y * scale + top <= (1 - spot.y) / 2 * size[1] + 1
    boxes = [pygame.Rect(x - view.names.width(label) / 2, y - 15, view.names.width(label), 18) for label, x, y in places]
    assert all(box.collidelist(boxes[index + 1:]) == -1 for index, box in enumerate(boxes))


def test_the_overlay_shows_everyone_on_a_larger_map_and_takes_them_away_again() -> None:
    frontend, tools = _crowded()
    parts = view, map_view, _ = _view()
    _show(frontend, tools, *parts)
    people = people_of(frontend.manager)
    assert map_view.box == LARGE_MAP and not view.on_map.isHidden()
    assert sorted(_texts(view.on_map)) == sorted(person.number for person in people)
    assert "畫面" in _texts(view.panel) and any("NPC" in line for line in _texts(view.panel))
    place = map_view._place
    left, top, width, height = LARGE_MAP
    # RF-2b: the floor is larger than it, so it goes with the player (V5 by
    # itself, gone, was all on it).
    assert map_view.arrow.getX() == pytest.approx(left + width / 2)
    assert -map_view.arrow.getZ() == pytest.approx(top + height / 2)
    x, y = frontend.manager.player.rect.center
    assert map_view.arrow.getX() == pytest.approx(place.getX() + x * map_view.scale, abs=1e-3)
    assert -map_view.arrow.getZ() == pytest.approx(-place.getZ() + y * map_view.scale, abs=1e-3)
    tools.press("1", frontend.manager)
    _show(frontend, tools, *parts)
    assert view.root.isHidden() and view.on_map.isHidden() and map_view.box == MAP
    assert map_view.arrow.getX() == pytest.approx(MAP[0] + MAP[2] / 2)  # the player in the middle


def test_the_true_urgency_stands_top_right_with_the_overlay() -> None:
    """G4-2 (the user): the HUD's gut is not the true urgency; this is."""
    from frontend3d.debug3d import A_WHILE, LASTING, TRUE_BAR

    frontend, tools = _frontend(), DebugTools3D()
    parts = view, map_view, _ = _view()
    urgency = frontend.manager.urgency
    urgency.base_urgency, urgency.temporary_urgency = 50.04, 12.3
    felt = frontend.manager.felt
    felt.value, felt.cramps.next_in_s = 87.0, 4.2
    _show(frontend, tools, *parts)
    # G4-4: and the break's clock (the HUD has none); G4-6: and the felt
    # urgency (the gut's), what is on
    assert sorted(_texts(view.true_bar)) == sorted(
        ["實際 62.3%（永久 50.0＋暫時 12.3）", "第 1 節下課\u30003:00", "假 87%\u3000下次絞痛 4 秒"]
    )
    cards = {}
    for card in view.true_bar.findAllMatches("**/card"):
        low, high = card.getTightBounds(view.root)
        color = tuple(round(255 * card.getColor()[i]) for i in range(3))
        cards[color] = round(high.x - low.x)
    x, _, width, _ = TRUE_BAR
    assert cards[LASTING] == round(0.5004 * width) and cards[A_WHILE] == round(0.123 * width)
    assert x + width <= 1280 and TRUE_BAR[1] > 90  # top right, under the clock
    # G4-8: the achievements reached this game, under it
    from achievements import Earned

    frontend.manager.rewards.achievements.earned += [Earned("放風", 1, 3.0), Earned("頂樓的風", 1, 9.0)]
    _show(frontend, tools, *parts)
    assert "成就：放風、頂樓的風" in _texts(view.true_bar)
    urgency.temporary_urgency = 0.0  # a while's gone: it is less
    _show(frontend, tools, *parts)
    assert "實際 50.0%（永久 50.0＋暫時 0.0）" in _texts(view.true_bar)
    tools.press("1", frontend.manager)
    _show(frontend, tools, *parts)
    assert view.root.isHidden()


def test_the_overlay_changes_nothing_in_the_game_and_works_on_the_big_map() -> None:
    frontend, tools = _crowded()
    parts = _view()
    before = replay.state(frontend.manager)
    _show(frontend, tools, *parts)
    assert replay.state(frontend.manager) == before
    big = _frontend("male")
    _show(big, tools, *parts)
    # M4-1: the people of both restrooms of the floor (and of no other).
    here = {npc for room in ("mens", "womens") for npc in big.manager.school.traffic[room].npcs}
    assert here and {person.npc for person in people_of(big.manager)} == here
    assert len(_texts(parts[0].on_map)) == len(here)
    big.manager.change_character()  # no one is being played
    _show(big, tools, *parts)
    assert any("位置 無" in line for line in _texts(parts[0].panel))
