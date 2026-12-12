"""T1-1: a map in 3D with a free camera (no game yet: T1-2).

    .venv/bin/python -m frontend3d.app --layout V5
    .venv/bin/python -m frontend3d.app --layout V5 --report   # frame times, JSON
    .venv/bin/python -m frontend3d.app --stairs            # T1-1b: the staircase, 1F to the roof
    .venv/bin/python -m frontend3d.app --stairs --report

WASD move, Shift faster, Space / Ctrl up and down, left-drag or arrows to
look, F12 a screenshot (frontend3d_shots/), Esc quits.
"""

from __future__ import annotations

import argparse
import json
import math
import os
from pathlib import Path
from time import perf_counter

from frontend3d.env import configure, driver_info
from frontend3d.env_check import frame_stats

WALK_PX_S = 140.0  # the prototype's walk (layout_prototypes)
FAST = 3.0
CLIMB_PX_S = 100.0
TURN_DEG_S = 90.0
DRAG_DEG_PX = 0.25
SHOTS = Path("frontend3d_shots")
SPOT_S = 2.0  # --report: seconds at each spot
SWEEP_DEG = 15.0  # --stairs --report: turning either way at each view


def stair_views() -> dict[str, tuple[float, float, float, float, float]]:
    """T1-1b: M2b-1's views of the staircase (map x, y, eye over 2F's
    floor, yaw, pitch; its timing script), from the left staircase's
    measures; the last one, along the hallway, as far as is built."""
    from floor_plan import WALL
    from frontend3d.building3d import left_staircase

    s = left_staircase()
    _, flights_bottom = s.flights
    hallway = s.rect[1] + s.rect[3] + WALL + 75
    return {
        "hall": (s.up_x + 40, hallway, 80, -90, 0),
        "hall_up": (s.up_x + 40, flights_bottom + 30, 80, -90, 35),
        "flight": (s.up_x + 30, flights_bottom - 60, 130, -100, 0),
        "landing_down": (s.down_x + 20, s.back + 5, 170, 90, -30),
        "well": (s.down_x - 10, s.back + 5, 170, 100, -50),
        "hall_along": (260, hallway, 80, 180, 0),
    }




def load_pygame() -> None:
    """Pygame as a library only (the game's maps and rects), no window."""
    os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
    os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
    # SDL would turn Ctrl+C and SIGTERM into its own quit event, which
    # nothing reads here (Panda3D runs the loop): the process would not stop.
    os.environ.setdefault("SDL_NO_SIGNAL_HANDLERS", "1")
    import pygame

    pygame.init()


def load_game(layout_name: str):
    """The game as it starts on the layout (its map, stalls, player)."""
    load_pygame()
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
    def __init__(self, layout_name: str | None, size=(1280, 720)) -> None:
        """``layout_name``'s restroom, or (None) T1-1b's staircase."""
        title = f"T1-1 {layout_name}" if layout_name else "T1-1b stairs"
        self.notes = configure(f"{title} (Esc quits)", size=size)
        from direct.gui.OnscreenText import OnscreenText
        from direct.showbase.ShowBase import ShowBase

        from map_data import FP_EYE_HEIGHT
        from frontend3d.camera3d import place_camera, setup_lens

        self.place_camera = place_camera
        self.stairs = layout_name is None
        if self.stairs:
            load_pygame()
            from frontend3d.building3d import SKY_COLOR, build_stairs
            from frontend3d.world3d import floor_height

            self.scene = build_stairs()
            x, y, eye, yaw, _ = stair_views()["hall"]
            self.x, self.y, self.eye = x, y, floor_height(2) + eye
            self.yaw, self.pitch = yaw, 0.0
        else:
            from frontend3d.scene3d import build_scene

            self.manager = manager = load_game(layout_name)
            scene = manager.current_scene
            self.scene = build_scene(scene.game_map.data, scene.game_map.stall_manager)
            x, y = manager.player.rect.center
            self.x, self.y, self.eye = float(x), float(y), float(FP_EYE_HEIGHT)
            self.yaw, self.pitch = manager.player.yaw_deg, 0.0
        self.base = base = ShowBase()
        base.disableMouse()
        if self.stairs:
            base.setBackgroundColor(*(c / 255 for c in SKY_COLOR), 1)
        setup_lens(base.camLens, size[0] / size[1])
        self.info = driver_info(base)
        self.scene.root.reparentTo(base.render)
        add_lights(base)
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
        from frontend3d.camera3d import setup_lens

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
        climb = CLIMB_PX_S * (FAST if "shift" in held or "lshift" in held else 1.0)
        self.eye += (("space" in held) - ("control" in held or "lcontrol" in held)) * climb * dt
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
        if self.stairs:
            from map_data import FP_FLOOR_HEIGHT, floor_label

            floor = int(self.eye // FP_FLOOR_HEIGHT) + 1
            where = f"floor {floor_label(floor)}  eye {self.eye - (floor - 1) * FP_FLOOR_HEIGHT:.0f} px over it"
        else:
            where = f"eye {self.eye:.0f} px"
        self.text.setText("\n".join([
            f"renderer: {self.info['renderer']}",
            f"frame: mean {stats['mean_ms']} ms, p95 {stats['p95_ms']} ms (last 120)",
            f"map x {self.x:.0f}  y {self.y:.0f}  {where}   yaw {self.yaw:.0f}  pitch {self.pitch:.0f}",
            "WASD move, Shift fast, Space/Ctrl up/down, drag or arrows look, F12 shot, Esc",
        ]))
        return task.cont

    def run(self) -> None:
        self.base.taskMgr.add(self._frame, "t1-frame")
        self.base.run()

    def report(self, seconds: float) -> dict:
        """Frame times turning round at a few spots (2 s warm-up left out);
        on the staircase, at each of its views in turn, turning a little
        either way."""
        engine = self.base.graphicsEngine
        spots = [(self.x, self.y), (400.0, 300.0), (150.0, 450.0), (600.0, 200.0)]
        views = list(stair_views().values())
        times = []
        start = previous = perf_counter()
        while previous - start < 2.0 + seconds:
            t = previous - start
            if self.stairs:
                x, y, eye, yaw, pitch = views[int(t / SPOT_S) % len(views)]
                from frontend3d.world3d import floor_height

                self.x, self.y, self.eye = x, y, floor_height(2) + eye
                self.yaw = yaw + SWEEP_DEG * math.sin(t * 2)
                self.pitch = pitch
            else:
                self.x, self.y = spots[int(t / SPOT_S) % len(spots)]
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
    parser.add_argument("--stairs", action="store_true", help="T1-1b: the staircase instead")
    parser.add_argument("--report", action="store_true")
    parser.add_argument("--seconds", type=float, default=10.0)
    args = parser.parse_args()
    view = FreeView(None if args.stairs else args.layout)
    if args.report:
        print(json.dumps(view.report(args.seconds)))
        view.base.destroy()
    else:
        view.run()


if __name__ == "__main__":
    main()
