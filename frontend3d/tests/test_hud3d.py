"""A2b: what the 3D view tells the player (frontend3d/hud3d.py)."""

from __future__ import annotations

import ast
from pathlib import Path

import pytest

from felt_urgency import Reading

pytest.importorskip("panda3d")

from panda3d.core import NodePath  # noqa: E402

from frontend3d import hud3d, replay  # noqa: E402
from frontend3d.hud3d import KEYS, MAP, MAP_SCALE, MESSAGES, HudView, MapView, chinese, hud_of  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
SIZE = (1280, 720)


def _has_chinese(text: str) -> bool:
    return any("一" <= letter <= "鿿" for letter in text)


def _calls(tree, name):
    return [n for n in ast.walk(tree) if isinstance(n, ast.Call) and getattr(n.func, "attr", None) == name]


def _strings(node) -> set[str]:
    return {n.value for n in ast.walk(node) if isinstance(n, ast.Constant) and isinstance(n.value, str)}


def test_every_message_and_key_of_the_game_has_its_chinese() -> None:
    """Read from the game's source, so one added later is missed here."""
    tree = ast.parse((ROOT / "floor_scene.py").read_text(encoding="utf-8"))  # RF-4b: from scenes.py
    room = next(n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == "PlayScene")
    said = {text for call in _calls(room, "_show_message") for text in _strings(call)}
    said |= {text for text in room_failures(room)}
    assert len(said) >= 10 and said == set(MESSAGES)
    hint = next(n for n in room.body if isinstance(n, ast.FunctionDef) and n.name == "key_hint")
    keys = {text for text in _strings(hint) if ": " in text and "\n" not in text}
    assert len(keys) >= 5 and keys == set(KEYS)
    assert all(_has_chinese(text) for text in (*MESSAGES.values(), *KEYS.values()))
    # What the doors answer is Chinese already.
    stall = ast.parse((ROOT / "stall.py").read_text(encoding="utf-8"))
    for call in _calls(stall, "_result"):
        assert all(_has_chinese(text) for arg in call.args[1:2] for text in _strings(arg))


def room_failures(room) -> set[str]:
    table = next(n for n in room.body if isinstance(n, ast.Assign) and n.targets[0].id == "USE_FAILURE_MESSAGES")
    return {value.value for value in table.value.values}


def test_the_keys_are_put_into_chinese_one_by_one() -> None:
    assert chinese("E: Sit Down  |  L: Unlock  |  P: Open Door") == "E：坐上馬桶　　L：解鎖　　P：開門"  # B6; G4-5a


def test_the_gut_fills_as_far_as_the_felt_urgency_and_warns_from_80() -> None:
    """G4-6 (the user): what the gut shows is the felt urgency, and the
    warning goes by it too (nothing on the screen is to be trusted)."""
    from frontend3d.colon3d import MOST_FILL

    manager = replay.start_route("restroom")
    felt = manager.felt
    felt.value = 70.0
    hud = hud_of(manager)
    assert (hud.fill, hud.percent, hud.alarm, hud.floor) == (0.7, 70, False, "2 樓")
    felt.value = 80.0
    assert hud_of(manager).alarm
    felt.value = 103.0
    assert hud_of(manager).fill == pytest.approx(1.03, abs=1 / 240)  # (out of the anus; in FILL_STEPS)
    felt.value = 130.0
    assert hud_of(manager).fill == MOST_FILL  # not past its end
    manager.change_character()
    assert hud_of(manager) is None


def test_the_true_urgency_does_not_show_on_the_gut() -> None:
    """G4-1 (the user): the player is not to know a while's urgency from the
    lasting kind; G4-6: nor the true urgency at all, only the felt one."""
    manager = replay.start_route("restroom")
    urgency = manager.urgency
    manager.felt.value = 30.0
    urgency.base_urgency, urgency.temporary_urgency = 40.0, 25.0
    shown = hud_of(manager)
    urgency.base_urgency, urgency.temporary_urgency = 90.0, 5.0
    assert hud_of(manager) == shown and shown.percent == 30 and not shown.alarm


def _nodes(node) -> list:
    return list(node.findAllMatches("**"))


def test_the_slime_goes_further_along_the_gut_as_it_gets_worse_and_the_gut_is_made_once() -> None:
    from frontend3d.colon3d import SIZE
    from frontend3d.hud3d import GUT_AT, GUT_SCALE

    manager = replay.start_route("restroom")
    view = HudView(NodePath("render2d"))
    gut = view.gut
    made = _nodes(gut)
    reach = []
    for total in (5.0, 40.0, 75.0, 103.0):
        manager.felt.value = total  # (G4-6: the felt urgency)
        view.show(hud_of(manager), SIZE)
        view.tick(0.5, False)  # (the anus opening as the slime comes)
        assert view.root.getChild(0) == gut and not gut.isHidden() and _nodes(gut) == made
        now = view.colon.now
        reach.append(now.head + now.out_px)
        # G4-3: where the gut is on the screen, from the view (it shakes)
        corner, far = view.colon.to_screen((0, 0)), view.colon.to_screen(SIZE)
        assert corner == pytest.approx(GUT_AT) and far == pytest.approx((GUT_AT[0] + GUT_SCALE * SIZE[0], GUT_AT[1] + GUT_SCALE * SIZE[1]))
        low, high = gut.getTightBounds(view.root)
        # (screen px; y is down the screen, -z)
        assert corner[0] - 1 <= low.x and high.x <= far[0] and -high.z >= corner[1] - 1 and -low.z <= far[1]
    assert reach == sorted(reach) and len(set(reach)) == 4 and view.colon.now.out_px > 0
    # G4-6.1 (the user): out of the anus the slime's own band goes on, one strand
    colon = view.colon
    anus_y = colon.gut.line[colon.gut.gut - 1][1]
    for band in (colon.slime, colon.slime_edge):
        low, _ = band.node.getTightBounds(colon.inner)
        assert -low.z > anus_y + colon.now.out_px / 2  # (y is down, -z)
    # G4-2 (the user): as a while's urgency goes, it goes back (G4-3: in
    # at the anus again)
    manager.felt.value = 50.0
    view.show(hud_of(manager), SIZE)
    assert view.colon.now.head < reach[-1] and view.colon.now.out_px == 0
    # G4-1.1 (the user): 1.2 times as large as it was drawn at first
    assert GUT_SCALE == 1.2 and gut.getScale().x == pytest.approx(1.2) and GUT_AT[0] >= 36
    # G4-2 (the user): at 0% it is already up to the top right corner
    manager.felt.value = 0.0
    view.show(hud_of(manager), SIZE)
    head = view.colon.to_screen(view.colon.gut.line[view.colon.now.head])
    assert head[0] > GUT_AT[0] + GUT_SCALE * 95 and view.colon.now.head < reach[0]


def test_the_gut_moves_each_moment_and_shakes_as_the_player_runs() -> None:
    """G4-3 (the user): the gut squeezes the slime on; running, all of it
    shakes, the anchor staying where it is."""
    from felt_urgency import Wave
    from frontend3d.colon3d import BUZZ_PX, SETTLE_S
    from frontend3d.hud3d import GUT_AT

    manager = replay.start_route("restroom")
    view = HudView(NodePath("render2d"))
    view.show(hud_of(manager), SIZE)
    made, texts = _nodes(view.root), sorted(n.node().getText() for n in view.root.findAllMatches("**/+TextNode"))
    view.tick(10.0, False)  # (G4-6: no wave of its own)
    assert not view.colon.peristalsis.swells()
    view.tick(0.5, False, [Wave(1, 1.0)])  # (the felt urgency's)
    assert view.colon.peristalsis.swells() and view.colon.to_screen((0, 0)) == pytest.approx(GUT_AT)
    view.tick(0.1, False, [Wave(1, 1.0)])  # (that one started already)
    assert len(view.colon.peristalsis.waves) == 1
    places = []
    for _ in range(30):
        view.tick(1 / 60, True)
        places.append(view.colon.to_screen((0, 0)))
    assert len(set(places)) > 15
    assert all(abs(y - GUT_AT[1]) <= BUZZ_PX + 1e-6 and abs(x - GUT_AT[0]) <= BUZZ_PX + 1e-6 for x, y in places)
    for _ in range(round(SETTLE_S * 60) + 1):
        view.tick(1 / 60, False)
    assert view.colon.to_screen((0, 0)) == pytest.approx(GUT_AT)
    assert _nodes(view.root) == made  # (nothing made again)
    assert sorted(n.node().getText() for n in view.root.findAllMatches("**/+TextNode")) == texts
    # G4-7: in an omen it trembles, running or not
    trembles = []
    for _ in range(30):
        view.tick(1 / 60, False, (), True)
        trembles.append(view.colon.to_screen((0, 0)))
    assert len(set(trembles)) > 5
    view.tick(1 / 60, False)
    assert view.colon.to_screen((0, 0)) == pytest.approx(GUT_AT)
    view.show(None, SIZE)
    view.tick(1.0, True)  # (hidden: still)
    assert view.colon.to_screen((0, 0)) == pytest.approx(GUT_AT)


def test_an_achievement_reached_is_named_at_the_top_for_3_seconds() -> None:
    """G4-8 (the user): only its name, never how much it eased."""
    from achievements import Earned
    from frontend3d.hud3d import ACHIEVED_SHOW_S

    manager = replay.start_route("restroom")
    assert hud_of(manager).achieved == ""
    earned = manager.rewards.achievements.earned
    earned.append(Earned("頂樓的風", manager.break_number, manager.break_s))
    hud = hud_of(manager)
    assert hud.achieved == "成就達成：頂樓的風"
    view = HudView(NodePath("render2d"))
    view.show(hud, SIZE)
    assert "成就達成：頂樓的風" in {n.node().getText() for n in view.root.findAllMatches("**/+TextNode")}
    earned.append(Earned("放風", manager.break_number, manager.break_s))
    assert hud_of(manager).achieved == "成就達成：頂樓的風、放風"
    manager.break_s += ACHIEVED_SHOW_S + 0.1
    assert hud_of(manager).achieved == ""
    earned.append(Earned("定力", manager.break_number - 1, manager.break_s))  # (another break's)
    assert hud_of(manager).achieved == ""


def test_the_gut_is_moved_by_the_felt_urgencys_waves_and_omen() -> None:
    """G4-6, G4-7: what Game3D hands the gut each frame."""
    from frontend3d.hud3d import gut_moves

    manager = replay.start_route("restroom")
    felt = manager.felt
    assert gut_moves(manager) == (tuple(felt.waves), False)
    felt.cramps.soon(0.0)
    felt.tick(1 / 60, Reading(20.0))
    felt.bumped()  # (a wave)
    waves, omen = gut_moves(manager)
    assert omen and waves == tuple(felt.waves) and waves
    manager.change_character()
    assert gut_moves(manager) == ((), False)


def test_the_view_tells_running_from_walking_and_not_up_the_stairs() -> None:
    """G4-3: from how far the player went in the break's time."""
    from frontend3d.hud3d import Pace

    manager = replay.start_route("restroom")
    player, settings = manager.player, manager.urgency.settings
    pace = Pace()
    assert not pace.running(manager)  # (nothing to go by yet)

    def go(speed: float, dt: float = 0.1) -> bool:
        manager.break_s += dt
        player.position.x += speed * dt
        return pace.running(manager)

    assert not go(settings.walking_speed)
    assert go(settings.running_speed)
    assert not go(0.0)
    manager.floor += 1  # (up the stairs: far, but not running)
    assert not go(settings.running_speed * 10)
    assert go(settings.running_speed)
    assert not go(settings.running_speed, dt=0.0)  # (paused)


def test_what_is_said_stands_in_the_font_and_goes_away() -> None:
    manager = replay.start_route("restroom")
    scene = manager.current_scene
    view = HudView(NodePath("render2d"))

    def texts():
        view.show(hud_of(manager), SIZE)
        return sorted(node.node().getText() for node in view.root.findAllMatches("**/+TextNode"))

    # M5-3b: and the break's clock (G4-2: no per cent: the gut is not the
    # true urgency).
    # (G4-4: no longer how long it has left)
    shown = sorted(["2 樓", "第 1 節下課"])
    assert texts() == shown
    scene._show_message("撞屁啊！")
    assert "撞屁啊！" in texts()
    scene._show_message("It's locked.")
    assert "門鎖著。" in texts() and "It's locked." not in texts()
    scene.interaction_message = None
    assert texts() == shown
    from npc import FemaleNormalStudent, MaleDelinquentStudent, MaleLonerStudent, MaleNormalStudent

    for kind in (MaleNormalStudent, FemaleNormalStudent, MaleDelinquentStudent, MaleLonerStudent):
        for line in (kind.EXCUSE_LINE, kind.BUMP_LINE, kind.MOVE_UP_LINE):
            assert all(view.font.getGlyph(ord(letter)) is not None for letter in line)
    assert texts() and view.root.getNumChildren() > 0
    view.show(None, SIZE)
    assert [child for child in view.root.getChildren() if not child.isHidden()] == []  # G4-1: the gut stays, hidden


def test_the_small_map_turns_and_moves_with_the_player_and_m_hides_it() -> None:
    from frontend3d.game3d import new_game

    manager = new_game(7, "male")
    player = manager.player
    view = MapView(NodePath("render2d"))
    view.show(manager, SIZE)

    def shown_at(x, y):
        """Where a place of the map is, from the middle of the small map."""
        place = view._place
        return (place.getX() + x * MAP_SCALE - MAP[0] - MAP[2] / 2, -place.getZ() + y * MAP_SCALE - MAP[1] - MAP[3] / 2)

    for yaw, where in ((-90.0, (900, 553)), (0.0, (51, 300)), (135.0, (2000, 250))):
        player.position.update(where[0] - player.width / 2, where[1] - player.height / 2)
        player.yaw_deg = yaw
        view.show(manager, SIZE)
        x, y = player.rect.center
        assert shown_at(x, y) == pytest.approx((0, 0), abs=1e-3)
        assert shown_at(x + 100, y + 50) == pytest.approx((30, 15), abs=1e-3)  # east right, south down
        assert (view.arrow.getR() - (yaw + 90)) % 360 == pytest.approx(0, abs=1e-3)  # up is north
    first = [node for node in view._drawn.values() if not node.isHidden()]
    manager.current_scene._change_floor(1)
    view.show(manager, SIZE)
    then = [node for node in view._drawn.values() if not node.isHidden()]
    assert len(first) == len(then) == 1 and first[0] != then[0]  # each floor its own
    view.toggle()
    view.show(manager, SIZE)
    assert view.root.isHidden()
    view.toggle()
    view.show(manager, SIZE)
    assert not view.root.isHidden()


def test_the_small_map_gives_no_one_and_no_open_door_away() -> None:
    """Nothing drawn on it changes with the people or the stall doors."""
    from npc import MaleNormalStudent

    manager = replay.start_route("restroom")
    view = MapView(NodePath("render2d"))

    def drawn():
        view.show(manager, SIZE)
        return [
            (str(node), tuple(node.getTightBounds() or ()), node.node().getNumGeoms())
            for node in view.root.findAllMatches("**/+GeomNode")
        ]

    before = drawn()
    standing = [MaleNormalStudent(f"standing-{index}", f"standing-{index}") for index in range(3)]
    for index, npc in enumerate(standing):
        npc.place(manager.player_location(), (400, 250 + 50 * index))
    manager.school.visible_npcs = lambda location: list(standing)
    for stall in manager.current_scene.stall_manager.stalls.values():
        stall.door.snap_open()
    assert drawn() == before


def test_out_on_the_campus_the_small_map_shows_it_zoomed_out() -> None:
    # M1c-7c: the campus under the ground floor's map; out of the building
    # about 80 m across, back to the building's scale inside.
    import campus_plan as cp
    from frontend3d.game3d import new_game
    from frontend3d.hud3d import CAMPUS_SCALE

    manager = new_game(7, "male")
    scene, player = manager.current_scene, manager.player
    view = MapView(NodePath("render2d"))
    view.show(manager, SIZE)
    assert view._campus is None  # (2F: none drawn)
    scene._change_floor(-1)
    view.show(manager, SIZE)
    assert view._campus is not None and not view._campus.isHidden()
    assert view._place.getSx() == pytest.approx(MAP_SCALE)
    x, y = cp.to_map(170, 75)  # the courtyard
    player.position.update(x - player.width / 2, y - player.height / 2)
    view.show(manager, SIZE)
    assert view._place.getSx() == pytest.approx(CAMPUS_SCALE)
    assert CAMPUS_SCALE * 80 * 50 == pytest.approx(MAP[2])
    # The player in the middle of it.
    middle = (view._place.getX() + x * CAMPUS_SCALE, -view._place.getZ() + y * CAMPUS_SCALE)
    assert middle == pytest.approx((MAP[0] + MAP[2] / 2, MAP[1] + MAP[3] / 2), abs=1e-3)
    # Up a floor again: no campus.
    player.position.update(900, 553)
    scene._change_floor(1)
    view.show(manager, SIZE)
    assert view._campus.isHidden() and view._place.getSx() == pytest.approx(MAP_SCALE)
