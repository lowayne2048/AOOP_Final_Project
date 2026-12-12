"""T1-2a: the game in Panda3D: its own simulation (SceneManager), drawn in 3D.

    .venv/bin/python -m frontend3d.game3d                 # V5, as main.py --layout V5
    .venv/bin/python -m frontend3d.game3d --seed 7 --fixed
    .venv/bin/python -m frontend3d.game3d --map male      # T1-2b: the big map, as main.py --map
    .venv/bin/python -m frontend3d.game3d --report [V5] [--no-shadows] [--no-per-pixel]  # frame times, JSON

Each frame as game.py's: the frame's events to SceneManager.handle_event,
then turn_view and update with the held keys; render() is never called, the
3D view reads the state instead (View3D). WASD walk, Shift run, left-drag or
arrows look, E / L / F at a stall, Esc pause, 1 / 2 the shadows and the
per-pixel lighting off and on (T1-3), 3 a screenshot; close the window to
quit. ``--fixed``: every frame 1/60 s (as the debug tools' clock).
"""

from __future__ import annotations

import argparse
from pathlib import Path
from time import perf_counter

from frontend3d.app import load_pygame
from frontend3d.env import configure, driver_info, no_input_method, pointer_can_be_moved
from frontend3d.env_check import frame_stats
from frontend3d.input3d import InputAdapter

FRAME_S = 1 / 60
MAX_DT_S = 0.1  # a longer frame (the window dragged) counts as this
FRAME_RATE = 60  # as game.py's clock.tick(60)
SHOTS = Path("frontend3d_shots")


def new_game(layout: str | None = "V5", seed: int | None = None, big_map: str | None = None):
    """The game as main.py --layout starts it (NPCs on, straight into the
    layout in first person, urgency frozen: no debug key 6 here); with
    ``big_map`` ("male" or "female"), as main.py --map: at the desk on 2F."""
    load_pygame()
    from floor_plan import floor_plan
    from layout_prototypes import LAYOUTS_BY_NAME
    from map_data import HOME_FLOOR
    from map_renderer import MapRenderer
    from scenes import SceneManager

    manager = SceneManager(
        MapRenderer(),
        npc_traffic=True,
        rng_seed=seed,
        layout=LAYOUTS_BY_NAME[layout] if big_map is None and layout else None,
        floor_plan=floor_plan(HOME_FLOOR) if big_map is not None else None,
    )
    manager.urgency_frozen = True
    manager.first_person = True
    manager.start_game(big_map or "male")
    return manager


def use_sky(base) -> None:
    """The sky as the view's background (out of the windows, over the roof)."""
    from frontend3d.building3d import SKY_COLOR

    base.setBackgroundColor(*(c / 255 for c in SKY_COLOR), 1)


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

    def step(self, dt: float) -> None:
        for event in self.input.take_events():
            self.manager.handle_event(event)
        keys = self.input.held()
        self.manager.turn_view(dt, keys)
        if self.pointer_on_screen is None:
            self.manager.update(dt, keys)
        else:  # the countdown waits while the mouse is on a button
            self.manager.update(dt, keys, self.pointer_on_screen)
        self._show(dt)

    def _show(self, dt: float) -> None:
        self.view.sync(dt)
        scene = self.view.game_scene()
        if self.lighting is not None and scene is not None:
            from map_data import FP_CEILING_HEIGHT

            ceiling = scene.game_map.data.ceiling_height or FP_CEILING_HEIGHT
            position = self.view.camera.getPos()
            self.lighting.follow(position.getX(), position.getY(), self.view.base_height(scene), ceiling)


def hud_lines(manager) -> tuple[list[str], list[str], str]:
    """(top left, bottom, the middle) of the screen, as the game shows them;
    the menus are menu3d's."""
    from map_data import floor_label
    from scenes import GameState, RestroomScene, StartScene

    top, bottom, middle = [], [], ""
    scene = manager.current_scene
    if manager.urgency is not None:
        top.append(f"Urgency: {manager.urgency.total_urgency:.0f}%   Floor {floor_label(manager.floor)}")
    if isinstance(scene, RestroomScene):
        place = scene.queue_place()
        if place is not None:
            bottom.append(f"In line: {place}")
        if scene.interaction_message is not None:
            bottom.append(scene.interaction_message)
        hint = scene.key_hint()
        if hint is not None:
            bottom.append(hint)
    elif manager.state is GameState.PLAYING and not isinstance(scene, StartScene):
        middle = "Out of the restroom: no 3D view of it (the big map: --map)"
    return top, bottom, middle


class Game3D:
    def __init__(self, layout: str = "V5", seed: int | None = None, fixed: bool = False, size=(1280, 720),
                 big_map: str | None = None, mouse_look: bool = False,
                 mouse_speed: float = 1.0) -> None:
        self.notes = configure("Toilet Waiting Simulator", size=size)
        from direct.gui.OnscreenText import OnscreenText
        from direct.showbase.ShowBase import ShowBase
        from panda3d.core import ClockObject, TextNode

        from frontend3d.camera3d import setup_lens

        from frontend3d.menu3d import MenuView
        from frontend3d.mouse_look import MouseLook

        self.fixed = fixed
        manager = new_game(layout, seed, big_map)
        self.base = base = ShowBase()
        base.disableMouse()
        use_sky(base)
        setup_lens(base.camLens, size[0] / size[1])
        from frontend3d.lighting3d import Lighting

        self.lighting = Lighting(base.render)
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
        # Number keys: a laptop may keep F1 to F12 for itself (T1-4).
        base.accept("1", lambda: self.lighting.set_shadows(not self.lighting.shadows))
        base.accept("2", lambda: self.lighting.set_per_pixel(not self.lighting.per_pixel))
        base.accept("3", self.screenshot)
        for alt in ("alt-enter", "lalt-enter", "ralt-enter"):
            base.accept(alt, self.toggle_fullscreen)
        self.menu_view = MenuView(base.render2d)
        self.windowed: tuple | None = None  # its size and place, while full screen
        base.accept("window-event", self._resize)

        def text(pos, align, scale=0.05):
            return OnscreenText(text="", pos=pos, scale=scale, align=align, fg=(1, 1, 1, 1),
                                bg=(0, 0, 0, 0.55), mayChange=True)

        self.top = text((-1.7, 0.92), TextNode.ALeft)
        self.bottom = text((0, -0.8), TextNode.ACenter, 0.055)
        self.middle = text((0, 0.1), TextNode.ACenter, 0.08)
        self.corner = text((1.7, 0.92), TextNode.ARight, 0.04)
        self.frame_times: list[float] = []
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
        if name == "mouse1":
            menu = self.menu()
            if menu is not None:
                self.click(menu, self._pointer())
        self.frontend.input.press(name)

    def click(self, menu, position) -> None:
        """The left button on a menu, at ``position`` in the window."""
        from frontend3d.menu3d import WindowAction, on_screen

        place = on_screen(position, self._window_size())
        button = menu.button_at(place)
        if button is None:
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
        from frontend3d.menu3d import on_screen

        pointer = on_screen(self._pointer(), self._window_size())
        self.frontend.pointer_on_screen = pointer
        self.frontend.step(FRAME_S if self.fixed else min(dt, MAX_DT_S))
        self.menu_view.show(self.menu(), pointer, self._window_size())
        top, bottom, middle = hud_lines(self.frontend.manager)
        self.top.setText("\n".join(top))
        self.bottom.setText("\n".join(bottom))
        self.middle.setText(middle)
        stats = frame_stats(self.frame_times)
        light = f"shadows {'on' if self.lighting.shadows else 'off'} (1), per-pixel {'on' if self.lighting.per_pixel else 'off'} (2)"
        mouse = f"\n{self.mouse_look.hint()}" if self.mouse_look is not None else ""
        self.corner.setText(f"{self.info['renderer']}\nframe {stats['mean_ms']} ms (p95 {stats['p95_ms']})\n{light}{mouse}")
        return task.cont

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
    import math

    notes = configure("T1 report", size=size)
    from direct.showbase.ShowBase import ShowBase

    from map_data import FP_EYE_HEIGHT
    from frontend3d import replay
    from frontend3d.camera3d import place_camera, setup_lens
    from frontend3d.lighting3d import Lighting
    from frontend3d.world3d import floor_height

    manager = replay.start_route(route)
    base = ShowBase()
    setup_lens(base.camLens, size[0] / size[1])
    use_sky(base)
    lighting = Lighting(base.render, shadows=shadows, per_pixel=per_pixel)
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
    if replay.ROUTES[route]["big_map"] is not None:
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
    parser.add_argument("--layout", default="V5")
    parser.add_argument("--seed", type=int, default=None)
    parser.add_argument("--fixed", action="store_true", help="every frame 1/60 s")
    parser.add_argument("--map", choices=("male", "female"), help="T1-2b: the big map, at the desk on 2F")
    parser.add_argument("--mouse-look", action="store_true",
                        help="A0: moving the mouse turns the view, no button held (Esc: the menu, and the pointer)")
    parser.add_argument("--report", choices=("stairs", "V5"), nargs="?", const="stairs",
                        help="T1-2b: frame times on a replay route (the big map's stairs by default), JSON")
    parser.add_argument("--no-shadows", action="store_true", help="T1-3: the key light casts none")
    parser.add_argument("--no-per-pixel", action="store_true", help="T1-3: lighting per vertex")
    args = parser.parse_args()
    if args.report:
        import json

        print(json.dumps(report(args.report, not args.no_shadows, not args.no_per_pixel)))
        return
    Game3D(args.layout, args.seed, args.fixed, big_map=args.map, mouse_look=args.mouse_look).run()


if __name__ == "__main__":
    main()
