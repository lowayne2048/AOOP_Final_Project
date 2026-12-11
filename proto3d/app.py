"""T1-1: a map in 3D with a free camera (no game yet: T1-2).

    .venv3d/bin/python -m proto3d.app --layout V5
    .venv3d/bin/python -m proto3d.app --layout V5 --report   # frame times, JSON

WASD move, Shift faster, Space / Ctrl up and down, left-drag or arrows to
look, F12 a screenshot (proto3d_shots/), Esc quits.
"""

from __future__ import annotations

import argparse
import json
import math
import os
from pathlib import Path
from time import perf_counter

from proto3d.env import configure, driver_info
from proto3d.env_check import frame_stats

WALK_PX_S = 140.0  # the prototype's walk (layout_prototypes)
FAST = 3.0
CLIMB_PX_S = 100.0
TURN_DEG_S = 90.0
DRAG_DEG_PX = 0.25
SHOTS = Path("proto3d_shots")


def load_game(layout_name: str):
    """The game as it starts on the layout (its map, stalls, player)."""
    os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
    os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
    # SDL would turn Ctrl+C and SIGTERM into its own quit event, which
    # nothing reads here (Panda3D runs the loop): the process would not stop.
    os.environ.setdefault("SDL_NO_SIGNAL_HANDLERS", "1")
    import pygame

    pygame.init()
    from layout_prototypes import LAYOUTS_BY_NAME
    from map_renderer import MapRenderer
    from scenes import SceneManager

    manager = SceneManager(MapRenderer(), layout=LAYOUTS_BY_NAME[layout_name])
    manager.first_person = True
    manager.start_game("male")
    return manager


def add_lights(base) -> None:
    from panda3d.core import AmbientLight, DirectionalLight

    ambient = base.render.attachNewNode(AmbientLight("ambient"))
    ambient.node().setColor((0.45, 0.45, 0.47, 1))
    sun = base.render.attachNewNode(DirectionalLight("sun"))
    sun.node().setColor((0.6, 0.6, 0.57, 1))
    sun.setHpr(35, -60, 0)
    base.render.setLight(ambient)
    base.render.setLight(sun)


class FreeView:
    def __init__(self, layout_name: str, size=(1280, 720)) -> None:
        self.notes = configure(f"T1-1 {layout_name} (Esc quits)", size=size)
        from direct.gui.OnscreenText import OnscreenText
        from direct.showbase.ShowBase import ShowBase

        from map_data import FP_EYE_HEIGHT
        from proto3d.camera3d import place_camera, setup_lens
        from proto3d.scene3d import build_scene

        self.place_camera = place_camera
        self.manager = manager = load_game(layout_name)
        scene = manager.current_scene
        self.base = base = ShowBase()
        base.disableMouse()
        setup_lens(base.camLens, size[0] / size[1])
        self.info = driver_info(base)
        self.scene = build_scene(scene.game_map.data, scene.game_map.stall_manager)
        self.scene.root.reparentTo(base.render)
        add_lights(base)
        x, y = manager.player.rect.center
        self.x, self.y, self.eye = float(x), float(y), float(FP_EYE_HEIGHT)
        self.yaw, self.pitch = manager.player.yaw_deg, 0.0
        self.held: set[str] = set()
        self.last_pointer = None
        self.frame_times: list[float] = []
        self.previous = perf_counter()
        thrower = base.buttonThrowers[0].node()
        thrower.setButtonDownEvent("t1-down")
        thrower.setButtonUpEvent("t1-up")
        base.accept("t1-down", self.held.add)
        base.accept("t1-up", self.held.discard)
        base.accept("escape", base.userExit)
        base.accept("f12", self.screenshot)
        self.text = OnscreenText(text="", pos=(-1.3, 0.92), scale=0.045, align=0, fg=(1, 1, 1, 1),
                                 bg=(0, 0, 0, 0.6), mayChange=True)
        self._resize(base.win)
        base.accept("window-event", self._resize)
        self.place()

    def _resize(self, window) -> None:
        from proto3d.camera3d import setup_lens

        props = window.getProperties()
        if props.getYSize() > 0:
            setup_lens(self.base.camLens, props.getXSize() / props.getYSize())

    def place(self) -> None:
        self.place_camera(self.base.camera, self.x, self.y, self.eye, self.yaw, self.pitch)

    def screenshot(self) -> None:
        SHOTS.mkdir(exist_ok=True)
        self.base.screenshot(str(SHOTS / "t1"), defaultFilename=True)

    def step(self, dt: float) -> None:
        held = self.held
        speed = WALK_PX_S * (FAST if "shift" in held or "lshift" in held else 1.0)
        ahead = ("w" in held) - ("s" in held)
        side = ("d" in held) - ("a" in held)
        yaw = math.radians(self.yaw)
        self.x += (math.cos(yaw) * ahead - math.sin(yaw) * side) * speed * dt
        self.y += (math.sin(yaw) * ahead + math.cos(yaw) * side) * speed * dt
        self.eye += (("space" in held) - ("control" in held or "lcontrol" in held)) * CLIMB_PX_S * dt
        self.yaw += (("arrow_right" in held) - ("arrow_left" in held)) * TURN_DEG_S * dt
        self.pitch += (("arrow_up" in held) - ("arrow_down" in held)) * TURN_DEG_S * dt
        pointer = self.base.win.getPointer(0)
        here = (pointer.getX(), pointer.getY())
        if "mouse1" in held and self.last_pointer is not None:
            self.yaw += (here[0] - self.last_pointer[0]) * DRAG_DEG_PX
            self.pitch -= (here[1] - self.last_pointer[1]) * DRAG_DEG_PX
        self.last_pointer = here
        self.pitch = max(-85.0, min(85.0, self.pitch))
        self.place()

    def _frame(self, task):
        now = perf_counter()
        dt = now - self.previous
        self.previous = now
        self.frame_times = (self.frame_times + [dt * 1000])[-120:]
        self.step(min(dt, 0.1))
        stats = frame_stats(self.frame_times)
        self.text.setText("\n".join([
            f"renderer: {self.info['renderer']}",
            f"frame: mean {stats['mean_ms']} ms, p95 {stats['p95_ms']} ms (last 120)",
            f"map x {self.x:.0f}  y {self.y:.0f}  eye {self.eye:.0f} px   yaw {self.yaw:.0f}  pitch {self.pitch:.0f}",
            "WASD move, Shift fast, Space/Ctrl up/down, drag or arrows look, F12 shot, Esc",
        ]))
        return task.cont

    def run(self) -> None:
        self.base.taskMgr.add(self._frame, "t1-frame")
        self.base.run()

    def report(self, seconds: float) -> dict:
        """Frame times turning round at a few spots (2 s warm-up left out)."""
        engine = self.base.graphicsEngine
        spots = [(self.x, self.y), (400.0, 300.0), (150.0, 450.0), (600.0, 200.0)]
        times = []
        start = previous = perf_counter()
        while previous - start < 2.0 + seconds:
            t = previous - start
            self.x, self.y = spots[int(t / 2.0) % len(spots)]
            self.yaw = t * 180.0
            self.pitch = 20 * math.sin(t)
            self.place()
            engine.renderFrame()
            now = perf_counter()
            if t >= 2.0:
                times.append((now - previous) * 1000)
            previous = now
        from panda3d.core import GeomNode

        geoms = sum(n.node().getNumGeoms() for n in self.scene.root.findAllMatches("**/+GeomNode"))
        return {
            "driver": self.info["renderer"],
            "notes": self.notes,
            "boxes": len(self.scene.boxes),
            "doors": len(self.scene.doors),
            "geom_nodes": self.scene.root.findAllMatches("**/+GeomNode").getNumPaths(),
            "geoms": geoms,
            **frame_stats(times),
        }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--layout", default="V5")
    parser.add_argument("--report", action="store_true")
    parser.add_argument("--seconds", type=float, default=10.0)
    args = parser.parse_args()
    view = FreeView(args.layout)
    if args.report:
        print(json.dumps(view.report(args.seconds)))
        view.base.destroy()
    else:
        view.run()


if __name__ == "__main__":
    main()
