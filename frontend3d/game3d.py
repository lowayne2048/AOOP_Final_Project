"""T1-2a: the game in Panda3D: its own simulation (SceneManager), drawn in 3D.

    .venv/bin/python -m frontend3d.game3d                 # the start screen, as main.py
    .venv/bin/python -m frontend3d.game3d --seed 7 --fixed
    .venv/bin/python -m frontend3d.game3d --map male      # T1-2b: at the desk, as main.py --map
    .venv/bin/python -m frontend3d.game3d --report [restroom] [--no-shadows] [--no-per-pixel]  # frame times, JSON

Each frame as the Pygame window's was (game.py, gone in RF-2a): the frame's
events to SceneManager.handle_event, then turn_view and update with the held
keys; the 3D view reads the state (View3D). WASD walk, Shift run, left-drag or
arrows look, E / L / F at a stall, Esc pause, M the small map; close the
window to quit. The number keys are the developer tools' (A2c, debug3d):
main.py --debug. ``--fixed``: every frame 1/60 s (as the debug tools' clock).
"""

from __future__ import annotations

import argparse
import math
from pathlib import Path
from statistics import mean
from time import perf_counter

from frontend3d.env import configure, driver_info, load_pygame, no_input_method, pointer_can_be_moved
from frontend3d.input3d import InputAdapter

FRAME_S = 1 / 60
MAX_DT_S = 0.1  # a longer frame (the window dragged) counts as this
FRAME_RATE = 60
TAKE_UP_AFTER_S = 0.05  # G2: into the loading screen
SHOTS = Path("frontend3d_shots")


def frame_stats(times_ms: list[float]) -> dict[str, float]:
    ordered = sorted(times_ms)

    def percentile(p: float) -> float:
        return ordered[min(len(ordered) - 1, math.ceil(p / 100 * len(ordered)) - 1)]

    return {
        "frames": len(ordered),
        "mean_ms": round(mean(ordered), 2),
        "p50_ms": round(percentile(50), 2),
        "p95_ms": round(percentile(95), 2),
        "p99_ms": round(percentile(99), 2),
        "max_ms": round(ordered[-1], 2),
        "over_16ms": sum(1 for t in ordered if t > 1000 / 60),  # a 60 Hz frame missed
        "over_33ms": sum(1 for t in ordered if t > 33.3),
    }


def new_game(seed: int | None = None, big_map: str | None = None, *, going_out: bool = True,
             leaderboard=None, stall_troubles: bool = False):
    """The game as main.py starts it: the big map with NPCs, in first
    person (G1: urgency running; --debug and key 6 freeze it), from the
    cover; with ``big_map`` ("male" or "female"), as main.py --map: at the
    desk on 2F. M5-3c, ``going_out`` False (tests): nobody goes out of the
    building. G1, ``leaderboard``: where the games' ends are kept (None:
    in memory). B3-1, ``stall_troubles``: stalls go out of use (the
    game's; tests and replay: none)."""
    load_pygame()
    from scenes import SceneManager

    manager = SceneManager(npc_traffic=True, rng_seed=seed, leaderboard=leaderboard)
    manager.first_person = True
    manager.going_out = going_out
    manager.stall_troubles = stall_troubles
    if big_map is not None:
        manager.start_game(big_map)
    return manager


def use_sky(base) -> None:
    """The sky behind everything (out of the windows, over the roof)."""
    from frontend3d.surroundings3d import HORIZON, hang_sky

    base.setBackgroundColor(*(c / 255 for c in HORIZON), 1)
    hang_sky(base)


class Frontend:
    """The game, the input adapter and the view; ``step`` is one frame."""

    def __init__(self, manager, render, camera, lighting=None) -> None:
        """``lighting``: a lighting3d.Lighting to keep over the player (None:
        no lights, as in tests with no window)."""
        from frontend3d.view3d import View3D

        self.manager = manager
        self.input = InputAdapter()
        self.view = View3D(render, camera, manager)
        self.lighting = lighting
        self.pointer_on_screen: tuple[int, int] | None = None  # on the game's 1280x720
        self._show(0.0)

    def step(self, dt: float, frames: int | None = None) -> None:
        """``dt``: since the last one. With the developer tools' clock the
        game goes on by ``frames`` fixed frames instead (none: paused), the
        view turning in real time all the same."""
        for event in self.input.take_events():
            self.manager.handle_event(event)
        keys = self.input.held()
        self.manager.turn_view(dt, keys)
        if frames is not None:
            dt = FRAME_S
        for _ in range(1 if frames is None else frames):
            if self.pointer_on_screen is None:
                self.manager.update(dt, keys)
            else:  # the countdown waits while the mouse is on a button
                self.manager.update(dt, keys, self.pointer_on_screen)
        self._show(dt if frames is None else frames * FRAME_S)

    def _show(self, dt: float) -> None:
        from scenes import GameState

        manager = self.manager
        self.view.build_ahead()  # G2: a few pieces of it each frame, from the cover on
        # G2: taking up the building built ahead held one frame up ~2 s (B7:
        # a third of a second): only once the first photo is on the screen.
        if manager.state is not GameState.LOADING or manager.intro_s >= TAKE_UP_AFTER_S:
            self.view.sync(dt)
        if manager.state is GameState.LOADING:  # the game goes on once it is built
            manager.world_ready = self.view.ready()
        scene = self.view.game_scene()
        if manager.state is GameState.FLY_IN and scene is not None and self.view.ready():
            self._fly_in(scene)
        if manager.state is GameState.FAILING and scene is not None and self.view.ready():
            from frontend3d.failing3d import falter, shake_head
            from game_session import FailureReason
            from scenes import CAUGHT_SAY_S, CAUGHT_SHAKE_S

            gone = manager.failing_s - manager.ending_left_s
            if manager.failure_reason is FailureReason.CAUGHT:  # B5: the cry heard, then the head shaken
                if gone > CAUGHT_SAY_S:
                    shake_head(self.view.camera, (gone - CAUGHT_SAY_S) / CAUGHT_SHAKE_S)
            else:
                falter(self.view.camera, gone / manager.failing_s, gone)  # G3: the view gives way
        if self.lighting is not None and scene is not None:
            from map_data import FP_CEILING_HEIGHT

            ceiling = scene.game_map.data.ceiling_height or FP_CEILING_HEIGHT
            position = self.view.camera.getPos()
            self.lighting.follow(position.getX(), position.getY(), self.view.base_height(scene), ceiling)


    def _fly_in(self, scene) -> None:
        """G2: the camera on its way in to the player's eye, through the
        window of the player's classroom."""
        from panda3d.core import NodePath

        from floor_plan import WALL
        from frontend3d.intro3d import fly_in
        from scenes import FLY_IN_S

        if getattr(self, "_scratch", None) is None:
            self._scratch = NodePath("fly-in")
        x, _ = scene.plan.player_seat(self.manager.player.class_number)
        share = 1.0 - self.manager.ending_left_s / FLY_IN_S
        fly_in(self.view.camera, share, (x, WALL / 2), self._scratch)  # (the window wall's middle)


class Game3D:
    tools = None  # debug3d.DebugTools3D, with main.py --debug
    sounds = None  # G5-1: sound3d.Sounds, unless --mute

    def __init__(self, seed: int | None = None, fixed: bool = False, size=(1280, 720),
                 big_map: str | None = None, mouse_look: bool = False,
                 mouse_speed: float = 1.0, debug: bool = False, speed: int = 1, sound: bool = False) -> None:
        """``debug``: the developer tools (debug3d), at ``speed`` times;
        ``sound``: G5's (sound3d)."""
        self.notes = configure("Toilet Waiting Simulator", size=size, sound=sound)
        from direct.showbase.ShowBase import ShowBase
        from panda3d.core import ClockObject

        from frontend3d.camera3d import setup_lens

        from frontend3d.hud3d import HudView, MapView, Pace
        from frontend3d.menu3d import MenuView
        from frontend3d.mouse_look import MouseLook

        from leaderboard import SAVES, Leaderboard

        self.fixed = fixed
        manager = new_game(seed, big_map, leaderboard=Leaderboard(SAVES), stall_troubles=True)
        manager.intro = big_map is None  # G2: the loading screen and the fly-in
        self.base = base = ShowBase()
        base.disableMouse()
        use_sky(base)
        setup_lens(base.camLens, size[0] / size[1])
        from frontend3d.lighting3d import Lighting
        from frontend3d.outline3d import Outline

        self.lighting = Lighting(base.render)
        self.outline = Outline(base)
        self.info = driver_info(base)
        no_input_method(base.win)
        self.mouse_look = MouseLook(base.win, pointer_can_be_moved()) if mouse_look else None
        clock = ClockObject.getGlobalClock()
        clock.setMode(ClockObject.MLimited)
        clock.setFrameRate(FRAME_RATE)
        self.frontend = Frontend(manager, base.render, base.camera, self.lighting)
        self.frontend.input.look_speed = mouse_speed
        thrower = base.buttonThrowers[0].node()
        thrower.setButtonDownEvent("t1-down")
        thrower.setButtonUpEvent("t1-up")
        base.accept("t1-down", self._press)
        base.accept("t1-up", self.frontend.input.release)
        for alt in ("alt-enter", "lalt-enter", "ralt-enter"):
            base.accept(alt, self.toggle_fullscreen)
        self.menu_view = MenuView(base.render2d)
        self.hud_view = HudView(base.render2d, self.menu_view.font)
        self.pace = Pace()  # G4-3: whether the player runs (the gut shakes)
        self.map_view = MapView(base.render2d, self.menu_view.font)
        from frontend3d.intro3d import IntroView

        self.intro_view = IntroView(base.render2d, self.menu_view.font)
        if big_map is None:
            self.frontend.view.prepare()  # G2: from the cover on
        base.accept("m", self.map_view.toggle)
        self.windowed: tuple | None = None  # its size and place, while full screen
        base.accept("window-event", self._resize)

        if debug:
            from frontend3d.debug3d import DebugTools3D, DebugView

            self.tools = DebugTools3D(
                seed, speed,
                shadows=lambda: self.lighting.set_shadows(not self.lighting.shadows),
                per_pixel=lambda: self.lighting.set_per_pixel(not self.lighting.per_pixel),
                screenshot=self.screenshot,
            )
            self.debug_view = DebugView(base.render2d, self.map_view, self.menu_view.font)
        from frontend3d.sound3d import Sounds

        self.sounds = Sounds(base) if sound else None
        self.frame_times: list[float] = []
        self._timing = ""  # of the panel, set again twice a second
        self._frames = 0
        self.previous = perf_counter()

    def _resize(self, window) -> None:
        from frontend3d.camera3d import setup_lens

        props = window.getProperties()
        no_input_method(self.base.win)  # the window may have been made anew
        if props.getYSize() > 0:
            setup_lens(self.base.camLens, props.getXSize() / props.getYSize())

    # --- the menus (A2a) ---

    def _window_size(self) -> tuple[int, int]:
        return self.base.win.getXSize(), self.base.win.getYSize()

    def menu(self):
        from frontend3d.menu3d import menu_of

        return menu_of(self.frontend.manager, self.windowed is not None)

    def _press(self, name: str) -> None:
        if name == "enter" and self.base.mouseWatcherNode.isButtonDown("alt"):
            return  # Alt+Enter is the window's, not the game's
        if self.tools is not None and self.tools.press(name, self.frontend.manager):
            return
        if name == "mouse1":
            menu = self.menu()
            if menu is not None:
                self.click(menu, self._pointer())
            else:
                from scenes import GameState

                manager = self.frontend.manager
                if manager.state in (GameState.LOADING, GameState.FLY_IN, GameState.IN_CLASS) or manager.cheering:
                    self.frontend.input.click((0, 0))  # B6 (the user): a click skips them, as a key does (G5-3: the class, the cheer)
                elif manager.state is GameState.PLAYING and manager.defecation is not None:
                    self.frontend.input.click((0, 0))  # G4-11: sitting, a click pushes as E does
        self._sound_of_key(name)
        self.frontend.input.press(name)

    def _sound_of_key(self, name: str) -> None:
        """G5-1: what the frame cannot see: a knock (B6: K at a stall's door,
        outside), a menu's confirm (Enter, or any key where any goes on)."""
        if self.sounds is None:
            return
        from scenes import GameState

        manager = self.frontend.manager
        scene = self.frontend.view.game_scene()
        if name == "k" and manager.state is GameState.PLAYING and scene is not None:
            if scene.current_stall() is None and scene.nearby_stall() is not None:
                self.sounds.cue("knock")
            return
        menu = self.menu()
        if menu is not None and (name in ("enter", "space") or menu.anywhere and not name.startswith("mouse")):
            self.sounds.cue("confirm")

    def click(self, menu, position) -> None:
        """The left button on a menu, at ``position`` in the window."""
        from frontend3d.menu3d import WindowAction, on_screen

        place = on_screen(position, self._window_size())
        button = menu.button_at(place)
        if self.sounds is not None and (button is not None or menu.anywhere and place is not None):
            self.sounds.cue("confirm")
        if button is None:
            if menu.anywhere and place is not None:  # G1.1: the cover, the results
                self.frontend.input.click(place)
            return
        if button.action is WindowAction.FULLSCREEN:
            self.toggle_fullscreen()
        elif button.action is WindowAction.QUIT:
            self.base.userExit()
        else:
            self.frontend.input.click(place)

    def toggle_fullscreen(self) -> None:
        """The whole screen without a frame, at its own resolution, and back."""
        from panda3d.core import WindowProperties

        props = WindowProperties()
        if self.windowed is None:
            now = self.base.win.getProperties()
            origin = (now.getXOrigin(), now.getYOrigin()) if now.hasOrigin() else (-2, -2)
            self.windowed = (self._window_size(), origin)
            props.setUndecorated(True)
            props.setOrigin(0, 0)
            props.setSize(self.base.pipe.getDisplayWidth(), self.base.pipe.getDisplayHeight())
        else:
            size, origin = self.windowed
            self.windowed = None
            props.setUndecorated(False)
            props.setOrigin(*origin)
            props.setSize(*size)
        self.base.win.requestProperties(props)

    def screenshot(self) -> None:
        SHOTS.mkdir(exist_ok=True)
        self.base.screenshot(str(SHOTS / "game3d"), defaultFilename=True)

    def _pointer(self):
        window = self.base.win
        pointer = window.getPointer(0)
        return (pointer.getX(), pointer.getY()) if pointer.getInWindow() else None

    def _read_mouse(self) -> None:
        from scenes import GameState

        moved = None
        if self.mouse_look is not None:
            moved = self.mouse_look.move(self.frontend.manager.state is GameState.PLAYING)
        if moved is None:
            self.frontend.input.pointer(self._pointer())
        else:
            self.frontend.input.look(*moved)
            self.frontend.input.pointer(None)

    def _frame(self, task):
        now = perf_counter()
        dt = now - self.previous
        self.previous = now
        self.frame_times = (self.frame_times + [dt * 1000])[-120:]
        self._read_mouse()
        from frontend3d.hud3d import gut_moves, hud_of
        from frontend3d.menu3d import on_screen

        pointer = on_screen(self._pointer(), self._window_size())
        self.frontend.pointer_on_screen = pointer
        dt = FRAME_S if self.fixed else min(dt, MAX_DT_S)
        self.frontend.step(dt, None if self.tools is None else self.tools.clock.frames(dt))
        self.menu_view.show(self.menu(), pointer, self._window_size())
        if self.sounds is not None:
            self.sounds.update(self.frontend.manager, self.frontend.view.game_scene(), self.menu(), pointer)
        from scenes import GameState

        manager = self.frontend.manager
        intro = manager.state in (GameState.LOADING, GameState.FLY_IN)
        self.hud_view.show(None if intro else hud_of(manager), self._window_size())
        self.hud_view.tick(dt, self.pace.running(manager), *gut_moves(manager))
        self.intro_view.show(manager, self._window_size())
        if self.tools is not None:
            self._show_tools()
        self.map_view.show(self.frontend.manager, self._window_size())
        if self.frontend.manager.quit_requested:  # G1: the way out, on the choosing screen
            self.base.userExit()
        return task.cont

    def _show_tools(self) -> None:
        if self._frames % 30 == 0:
            stats = frame_stats(self.frame_times)
            self._timing = f"每幀 {stats['mean_ms']:.1f} ms（95% 在 {stats['p95_ms']:.1f} 以內）"
        self._frames += 1
        on = {True: "開", False: "關"}
        drawing = [
            self._timing,
            self.info["renderer"].split("/")[0],
            f"陰影 {on[self.lighting.shadows]}　逐像素光照 {on[self.lighting.per_pixel]}　"
            f"轉視角：{self.mouse_look.hint() if self.mouse_look is not None else '左鍵拖曳'}",
        ]
        manager = self.frontend.manager
        self.debug_view.show(self.tools.overlay, manager, self.frontend.view, self.base.camLens,
                             self.tools.panel_lines(manager, drawing), self._window_size())

    def run(self) -> None:
        self.base.taskMgr.add(self._frame, "t1-game")
        self.base.run()


# --report: where to turn round in the building (map x, y, floor).
REPORT_SPOTS = [(2100, 553, 2), (900, 250, 3), (3300, 553, 1), (600, 553, 4)]
WARM_UP_FRAMES = 120


def report(route: str = "stairs", shadows: bool = True, per_pixel: bool = True, size=(1280, 720),
           seconds_per_spot: float = 3.0) -> dict:
    """Frame times, windowed, no frame limit: a replay route played (the
    game each frame, fixed 1/60 s; T1-2b), then on the big map turning
    round at a few spots in the building (the camera only); T1-3 with the
    shadows and the per-pixel lighting on or off."""
    notes = configure("T1 report", size=size)
    from direct.showbase.ShowBase import ShowBase

    from map_data import FP_EYE_HEIGHT
    from frontend3d import replay
    from frontend3d.camera3d import place_camera, setup_lens
    from frontend3d.lighting3d import Lighting
    from frontend3d.outline3d import Outline
    from frontend3d.world3d import floor_height

    manager = replay.start_route(route)
    base = ShowBase()
    setup_lens(base.camLens, size[0] / size[1])
    use_sky(base)
    lighting = Lighting(base.render, shadows=shadows, per_pixel=per_pixel)
    Outline(base)
    frontend = Frontend(manager, base.render, base.camera, lighting)
    frontend.input.pointer(replay.POINTER_START)
    engine = base.graphicsEngine
    played, simulated = [], []
    previous = perf_counter()
    for pressed, released, pointer in replay.frames(replay.ROUTES[route]["script"]):
        for name in pressed:
            frontend.input.press(name)
        for name in released:
            frontend.input.release(name)
        frontend.input.pointer(pointer)
        started = perf_counter()
        frontend.step(FRAME_S)
        simulated.append((perf_counter() - started) * 1000)
        engine.renderFrame()
        now = perf_counter()
        played.append((now - previous) * 1000)
        previous = now
    sweep = []
    for x, y, floor in REPORT_SPOTS:
        start = previous = perf_counter()
        while previous - start < seconds_per_spot:
            t = previous - start
            place_camera(base.camera, x, y, floor_height(floor) + FP_EYE_HEIGHT, t * 120.0, 10 * math.sin(t * 2))
            lighting.follow(base.camera.getX(), base.camera.getY(), floor_height(floor), 160)
            engine.renderFrame()
            now = perf_counter()
            sweep.append((now - previous) * 1000)
            previous = now
    nodes = frontend.view.scene.root.findAllMatches("**/+GeomNode")
    result = {
        "driver": driver_info(base)["renderer"],
        "notes": notes,
        "route": route,
        "shadows": shadows,
        "per_pixel": per_pixel,
        "boxes": len(frontend.view.scene.boxes),
        "doors": len(frontend.view.scene.doors),
        "geom_nodes": nodes.getNumPaths(),
        "played": frame_stats(played[WARM_UP_FRAMES:]),
        "simulation": frame_stats(simulated[WARM_UP_FRAMES:]),
    }
    if sweep:
        result["sweep"] = frame_stats(sweep)
    base.destroy()
    return result


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seed", type=int, default=None)
    parser.add_argument("--fixed", action="store_true", help="every frame 1/60 s")
    parser.add_argument("--map", choices=("male", "female"), help="T1-2b: the big map, at the desk on 2F")
    parser.add_argument("--mouse-look", action="store_true",
                        help="A0: moving the mouse turns the view, no button held (Esc: the menu, and the pointer)")
    parser.add_argument("--report", choices=("stairs", "restroom"), nargs="?", const="stairs",
                        help="T1-2b: frame times on a replay route (the big map's stairs by default), JSON")
    parser.add_argument("--no-shadows", action="store_true", help="T1-3: the key light casts none")
    parser.add_argument("--no-per-pixel", action="store_true", help="T1-3: lighting per vertex")
    args = parser.parse_args()
    if args.report:
        import json

        print(json.dumps(report(args.report, not args.no_shadows, not args.no_per_pixel)))
        return
    Game3D(args.seed, args.fixed, big_map=args.map, mouse_look=args.mouse_look).run()


if __name__ == "__main__":
    main()
