"""T1-2a: the game played in the 3D front end (input3d, view3d, game3d)."""

import math
import os
import subprocess
import sys
from pathlib import Path

import pytest

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_NO_SIGNAL_HANDLERS", "1")

import pygame  # noqa: E402
from panda3d.core import NodePath  # noqa: E402

from frontend3d import replay  # noqa: E402
from frontend3d.game3d import Frontend, new_game  # noqa: E402
from frontend3d.hud3d import hud_of  # noqa: E402
from frontend3d.menu3d import menu_of  # noqa: E402
from frontend3d.input3d import InputAdapter  # noqa: E402
from frontend3d.world3d import heading, panel_placement, to_world  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]


def _close(a, b, tolerance=1e-4) -> bool:
    return all(abs(p - q) <= tolerance for p, q in zip(a, b))


def _frontend():
    """The replay's game in a front end with no window (the view's nodes
    are placed all the same)."""
    frontend = Frontend(replay.start_route("restroom"), NodePath("render"), NodePath("camera"))
    frontend.input.pointer(replay.POINTER_START)
    frontend.replay_frame = 0
    return frontend


def _play(frontend, until_frame: int) -> None:
    """On through the replay script, up to ``until_frame``."""
    for index, (pressed, released, pointer) in enumerate(replay.frames()):
        if index >= until_frame:
            return
        if index < frontend.replay_frame:
            continue
        frontend.replay_frame = index + 1
        for name in pressed:
            frontend.input.press(name)
        for name in released:
            frontend.input.release(name)
        frontend.input.pointer(pointer)
        frontend.step(replay.FRAME_S)


def _frame_of(segment: int) -> int:
    """The first frame of the replay script's ``segment``."""
    return sum(count for count, _, _ in replay.SCRIPT[:segment])


# --- input3d ------------------------------------------------------------------


def test_panda3d_buttons_are_held_and_pressed_as_pygame_keys() -> None:
    adapter = InputAdapter()
    for name in ("w", "shift", "arrow_left", "rshift", "mouse1"):
        adapter.press(name)
    adapter.press("w")  # a key's repeat: no second press
    keys = adapter.held()
    assert keys[pygame.K_w] and keys[pygame.K_LSHIFT] and keys[pygame.K_RSHIFT] and keys[pygame.K_LEFT]
    assert not keys[pygame.K_s] and not keys[pygame.K_a]
    events = adapter.take_events()
    assert [(e.type, e.key) for e in events] == [
        (pygame.KEYDOWN, pygame.K_w),
        (pygame.KEYDOWN, pygame.K_LSHIFT),
        (pygame.KEYDOWN, pygame.K_LEFT),
        (pygame.KEYDOWN, pygame.K_RSHIFT),
    ]  # mouse1 is no key
    adapter.release("w")
    assert not adapter.held()[pygame.K_w]
    assert [(e.type, e.key) for e in adapter.take_events()] == [(pygame.KEYUP, pygame.K_w)]
    assert adapter.take_events() == []
    for name, key in (("e", pygame.K_e), ("k", pygame.K_k), ("l", pygame.K_l), ("p", pygame.K_p), ("escape", pygame.K_ESCAPE)):
        adapter.press(name)
        assert [e.key for e in adapter.take_events()] == [key]


def test_a_drag_is_the_frames_whole_move_with_the_left_button() -> None:
    adapter = InputAdapter()
    adapter.pointer((100, 100))
    adapter.pointer((100, 100))
    assert adapter.take_events() == []  # no move, nothing
    adapter.pointer((90, 120))
    (moved,) = adapter.take_events()
    assert (moved.type, moved.rel, moved.buttons) == (pygame.MOUSEMOTION, (-10, 20), (0, 0, 0))
    adapter.press("mouse1")
    adapter.pointer((96, 117))
    (dragged,) = adapter.take_events()
    assert (dragged.rel, dragged.buttons, dragged.pos) == ((6, -3), (1, 0, 0), (96, 117))
    adapter.pointer(None)  # out of the window
    adapter.pointer((300, 300))  # back in: no jump
    assert adapter.take_events() == []


# --- view3d ---------------------------------------------------------------------


def test_the_camera_is_at_the_players_eyes_each_frame() -> None:
    looks = []
    frontend = _frontend()  # one game, on through the script (RF-2b-1)
    for segment in (5, 7, 9, 13):  # dragged right; up; turned left; running
        _play(frontend, _frame_of(segment) + 10)
        camera = frontend.view.camera
        player, scene = frontend.manager.player, frontend.manager.current_scene
        eye = frontend.view.base_height(scene) + scene.fp_camera().eye_height  # (on 2F)
        assert _close(tuple(camera.getPos()), to_world(*player.rect.center, eye))
        assert abs((camera.getH() - heading(player.yaw_deg) + 180) % 360 - 180) < 1e-3
        assert abs(camera.getP() - player.pitch_deg) < 1e-3
        looks.append((player.rect.center, player.yaw_deg, player.pitch_deg))
    assert len(set(looks)) == 4 and looks[1][2] > 5  # all different, one looking up


def test_the_door_panels_swing_with_the_stall_doors() -> None:
    frontend = _frontend()
    _play(frontend, _frame_of(15) + 10)  # walked into the first stall's door
    doors = frontend.view.scene.doors  # every floor's (RF-2b: on the big map)
    angles = {stall_id: view.door.angle_deg for stall_id, view in doors.items() if stall_id.startswith("2:mens-")}
    assert max(abs(a) for a in angles.values()) > 45, angles
    for view in doors.values():
        middle, facing, _, _ = panel_placement(view.door.corners)
        assert _close(tuple(view.node.getPos()), (middle[0], middle[1], middle[2] + view.base / 50))
        assert abs((view.node.getH() - facing + 180) % 360 - 180) < 1e-3


def test_each_npc_in_sight_is_a_person_on_its_body() -> None:
    """T1-3 (was a column, T1-2a): a person on the middle of the NPC's body,
    its shoulders along the body's shoulders (the way it lies in the game),
    as tall as its look says (looks3d), or sitting behind it (NPC-3); the rest
    hidden."""
    from frontend3d.looks3d import look_of
    from frontend3d.motion3d import STRAIGHT, strike
    from frontend3d.world3d import floor_height

    frontend = _frontend()
    seen, settled = set(), 0
    for frame in range(1150, replay.frame_count(), 30):  # from the first coming in, on
        _play(frontend, frame)
        scene = frontend.manager.current_scene
        shown = frontend.view.shown_npcs(scene)
        root = frontend.view.npc_root
        for npc, floor in shown.items():
            node = frontend.view.npcs[npc.npc_id]
            assert not node.isHidden()
            x, y, width, height = npc.rect
            facing = frontend.view.facings[npc.npc_id]
            # RF-2b: on the big map, each on its floor (M5-1: or on its stairs)
            base = floor_height(floor) + frontend.view.on_stairs(scene, npc, floor)
            middle, back = to_world(x + width / 2, y + height / 2, base), frontend.view.motions[npc.npc_id].back
            if back > 0:  # NPC-3: on a toilet, or on the way down or up: right behind where it stands
                turned = math.radians(facing.shown)
                behind = to_world(x + width / 2 - 50 * back * math.cos(turned), y + height / 2 - 50 * back * math.sin(turned), base)
                assert _close(tuple(node.getPos()), behind)
                continue
            assert _close(tuple(node.getPos()), middle)
            if facing.shown != facing.target:
                continue  # turning
            settled += 1
            strike(frontend.view.figures[npc.npc_id], STRAIGHT)  # (its steps reach out of its body)
            low, high = node.getTightBounds(root)
            shoulders, depth = (s / 50 for s in npc.body)
            across, along = (high.y - low.y, high.x - low.x) if npc.lies_across else (high.x - low.x, high.y - low.y)
            assert 0.85 * shoulders < across <= shoulders + 1e-4 and 0.7 * depth < along <= depth + 1e-4
            assert abs(low.z - base / 50) < 1e-4 and abs(high.z - base / 50 - look_of(npc).height) < 1e-4
            corner_low, corner_high = to_world(x, y + height, 0), to_world(x + width, y, 0)
            assert all(corner_low[i] - 1e-4 <= low[i] and high[i] <= corner_high[i] + 1e-4 for i in (0, 1))
        hidden = set(frontend.view.npcs) - {npc.npc_id for npc in shown}
        assert all(frontend.view.npcs[npc_id].isHidden() for npc_id in hidden)
        seen |= {npc.npc_id for npc in shown}
    assert len(seen) >= 2 and settled >= 5


def test_the_hud_says_what_the_game_says() -> None:
    frontend = _frontend()
    _play(frontend, _frame_of(18) + 5)  # locked, by the toilet
    hud = hud_of(frontend.manager)
    assert hud.percent == round(frontend.manager.urgency.total_urgency) and hud.floor == "2 樓"
    assert ("said", "上鎖了。") in hud.lines and ("keys", "E：使用馬桶　　L：解鎖　　P：開門") in hud.lines
    assert menu_of(frontend.manager) is None
    _play(frontend, replay.frame_count())  # on: through to the toilet
    assert menu_of(frontend.manager).texts[0][0] == "成功！"  # A2a: the menu's


# --- the replay -----------------------------------------------------------------


def _json(command: list[str]) -> dict:
    import json

    env = {key: value for key, value in os.environ.items() if key != "GALLIUM_DRIVER"}
    done = subprocess.run(command, cwd=ROOT, capture_output=True, text=True, timeout=180, env=env)
    assert done.returncode == 0, done.stderr[-2000:]
    return json.loads(done.stdout.strip().splitlines()[-1])


def test_the_replay_is_the_same_in_the_game_loop_and_in_3d() -> None:
    game = _json([sys.executable, "-m", "frontend3d.replay"])
    drawn = _json([sys.executable, "-m", "frontend3d.replay", "--panda", "--offscreen"])
    assert drawn["digest"] == game["digest"]
    assert game["frames"] == replay.frame_count()
    # And it did what it was for.
    assert game["states"] == ["PAUSED", "PLAYING", "SUCCESS"]
    assert {"Locked.", "Unlock the door first (L)."} <= set(game["messages"])
    assert game["locks"] == ["LOCKED", "UNLOCKED"] and game["max_door_deg"] >= 80
    assert game["npcs"] >= 5 and "USING" in game["phases"]


# --- T1-2b: the big map -----------------------------------------------------------


def _map_frontend():
    frontend = Frontend(replay.start_route("stairs"), NodePath("render"), NodePath("camera"))
    frontend.input.pointer(replay.POINTER_START)
    frontend.replay_frame = 0
    return frontend


def _play_route(frontend, until_frame: int, each=None) -> None:
    for index, (pressed, released, pointer) in enumerate(replay.frames(replay.STAIRS_SCRIPT)):
        if index >= until_frame:
            return
        if index < frontend.replay_frame:
            continue
        frontend.replay_frame = index + 1
        for name in pressed:
            frontend.input.press(name)
        for name in released:
            frontend.input.release(name)
        frontend.input.pointer(pointer)
        frontend.step(replay.FRAME_S)
        if each is not None:
            each(frontend)


def test_on_the_big_map_the_camera_climbs_the_stairs_through_the_floors() -> None:
    from map_data import FP_EYE_HEIGHT
    from frontend3d.world3d import floor_height

    frontend = _map_frontend()
    built = frontend.view.scene
    seen = []

    def check(frontend) -> None:
        scene = frontend.manager.current_scene
        camera = frontend.view.camera
        x, y = frontend.manager.player.rect.center
        eye = floor_height(scene.floor) + FP_EYE_HEIGHT + scene.eye_elevation
        assert _close(tuple(camera.getPos()), to_world(x, y, eye))
        assert abs(camera.getP() - frontend.manager.player.pitch_deg) < 1e-3
        seen.append((scene.floor, camera.getZ()))

    _play_route(frontend, replay.frame_count(replay.STAIRS_SCRIPT), check)
    assert {floor for floor, _ in seen} == {1, 2, 3}
    heights = [z for _, z in seen]
    # Smoothly up and down, a change of floor or not (no jumps of a storey).
    assert max(abs(b - a) for a, b in zip(heights, heights[1:])) < 0.5  # a storey is 3.6 m
    assert max(heights) > to_world(0, 0, floor_height(3) + FP_EYE_HEIGHT - 1)[2]
    assert min(heights) < to_world(0, 0, floor_height(1) + FP_EYE_HEIGHT + 1)[2]
    assert frontend.view.scene is built  # the building built once, every floor


def test_every_floors_stall_doors_stand_on_that_floor_and_swing() -> None:
    from frontend3d.world3d import floor_height

    frontend = _map_frontend()
    doors = frontend.view.scene.doors
    scene = frontend.manager.current_scene
    assert len(doors) == sum(len(m.stall_manager.stalls) for m in scene.maps.values()) == 24
    door_3f = next(view for key, view in doors.items() if key.startswith("3:"))
    door_3f.door.snap_open()
    frontend.view.sync()
    for key, view in doors.items():
        floor = int(key.split(":")[0])
        middle, facing, _, _ = panel_placement(view.door.corners)
        assert _close(tuple(view.node.getPos()), (middle[0], middle[1], floor_height(floor) / 50))
        assert abs((view.node.getH() - facing + 180) % 360 - 180) < 1e-3
    assert abs(door_3f.door.angle_deg) > 45


def test_the_hud_tells_the_floor() -> None:
    frontend = _map_frontend()
    _play_route(frontend, _segment_end(replay.STAIRS_SCRIPT, 4))  # up on 3F
    assert hud_of(frontend.manager).floor == "3 樓"
    _play_route(frontend, replay.frame_count(replay.STAIRS_SCRIPT))
    assert hud_of(frontend.manager).floor == "1 樓"


def _segment_end(script, segment: int) -> int:
    return sum(count for count, _, _ in script[: segment + 1])


def test_the_stairs_replay_is_the_same_in_the_game_loop_and_in_3d() -> None:
    game = _json([sys.executable, "-m", "frontend3d.replay", "--route", "stairs"])
    drawn = _json([sys.executable, "-m", "frontend3d.replay", "--route", "stairs", "--panda", "--offscreen"])
    assert drawn["digest"] == game["digest"]
    assert game["floors"] == [1, 2, 3] and game["heights"] == [0.0, 360] and game["last_floor"] == 1


@pytest.mark.parametrize("gender", ["male", "female"])
def test_with_no_options_the_big_map_opens_at_the_start_screen(gender) -> None:
    """RF-2a: main.py with no options: the start screen first (its menu
    drawn by menu3d), then the big map at the desk of whoever was picked."""
    from floor_scene import FloorScene
    from scenes import GameState, StartScene

    frontend = Frontend(new_game(replay.SEED), NodePath("render"), NodePath("camera"))
    manager = frontend.manager
    # G1: the cover first; a click goes on.
    assert manager.state is GameState.COVER and "點一下開始" in [text for text, *_ in menu_of(manager).texts]
    frontend.input.click((640, 360))
    frontend.step(1 / 60)
    assert manager.state is GameState.START and isinstance(manager.current_scene, StartScene)
    menu = menu_of(manager)
    labels = {button.label for button in menu.buttons}
    assert {"男生", "女生"} <= labels
    frontend.step(1 / 60)
    assert manager.state is GameState.START  # nothing happens until a pick

    (button,) = [b for b in menu.buttons if b.label == ("男生" if gender == "male" else "女生")]
    x, y, width, height = button.rect
    frontend.input.click((x + width // 2, y + height // 2))
    frontend.step(1 / 60)

    assert manager.state is GameState.PLAYING
    assert isinstance(manager.current_scene, FloorScene)
    assert manager.player.gender == gender
    assert manager.first_person_controls and not manager.urgency_frozen  # G1: urgency runs
    assert frontend.view.game_scene() is manager.current_scene
