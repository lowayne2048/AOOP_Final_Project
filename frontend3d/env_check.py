"""T1-0: does Panda3D work here? The OpenGL driver (hardware or software),
frame times over 1000 boxes, and the keyboard, mouse and window events.

    .venv/bin/python -m frontend3d.env_check            # window; Esc closes it
    .venv/bin/python -m frontend3d.env_check --report   # measure, print JSON, quit
"""

from __future__ import annotations

import argparse
import json
import math
from statistics import mean
from time import perf_counter

from frontend3d.env import configure, driver_info, is_software

GRID = 10  # 10 x 10 x 10 boxes
SPACING = 3.0
BENCH_SECONDS = 10.0
WARM_UP_SECONDS = 2.0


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


def build_scene(base, flatten: bool):
    from panda3d.core import AmbientLight, DirectionalLight, NodePath

    from frontend3d.geometry import box_node

    root = base.render.attachNewNode("boxes")
    for i in range(GRID):
        for j in range(GRID):
            for k in range(GRID):
                x, y, z = (n * SPACING for n in (i, j, k))
                color = (0.4 + 0.06 * i, 0.4 + 0.06 * j, 0.4 + 0.06 * k, 1.0)
                root.attachNewNode(box_node("box", (x, y, z), (x + 1.5, y + 1.5, z + 1.5), color))
    if flatten:
        root.flattenStrong()
    ambient = base.render.attachNewNode(AmbientLight("ambient"))
    ambient.node().setColor((0.35, 0.35, 0.38, 1))
    sun = base.render.attachNewNode(DirectionalLight("sun"))
    sun.node().setColor((0.8, 0.8, 0.75, 1))
    sun.setHpr(30, -50, 0)
    base.render.setLight(ambient)
    base.render.setLight(sun)
    return root


def orbit(base, t: float) -> None:
    middle = (GRID - 1) * SPACING / 2
    angle = t * 0.6
    base.camera.setPos(middle + 45 * math.cos(angle), middle + 45 * math.sin(angle), middle + 10)
    base.camera.lookAt(middle, middle, middle)


def bench(base, seconds: float = BENCH_SECONDS) -> dict[str, float]:
    """Frame times while orbiting (the first WARM_UP_SECONDS left out)."""
    engine = base.graphicsEngine
    times = []
    start = previous = perf_counter()
    while previous - start < WARM_UP_SECONDS + seconds:
        orbit(base, previous - start)
        engine.renderFrame()
        now = perf_counter()
        if previous - start >= WARM_UP_SECONDS:
            times.append((now - previous) * 1000)
        previous = now
    return frame_stats(times)


def report(offscreen: bool, seconds: float) -> dict:
    notes = configure("T1-0 env check", offscreen=offscreen)
    from direct.showbase.ShowBase import ShowBase

    base = ShowBase()
    base.disableMouse()
    info = driver_info(base)
    result = {"notes": notes, "driver": info, "software": is_software(info)}
    for flatten in (False, True):
        root = build_scene(base, flatten)
        result["flattened" if flatten else "separate"] = bench(base, seconds)
        root.removeNode()
    base.destroy()
    return result


class _Interactive:
    """The window for the user: what was pressed, dragged and resized."""

    def __init__(self) -> None:
        self.notes = configure("T1-0 env check (Esc closes)")
        from direct.gui.OnscreenText import OnscreenText
        from direct.showbase.ShowBase import ShowBase

        self.base = base = ShowBase()
        base.disableMouse()
        self.info = driver_info(base)
        build_scene(base, flatten=True)
        self.held: set[str] = set()
        self.events: list[str] = []
        self.drag_total = [0.0, 0.0]
        self.last_pointer: tuple[float, float] | None = None
        self.frame_times: list[float] = []
        self.previous = perf_counter()
        thrower = base.buttonThrowers[0].node()
        thrower.setButtonDownEvent("t1-down")
        thrower.setButtonUpEvent("t1-up")
        base.accept("t1-down", self._down)
        base.accept("t1-up", self._up)
        base.accept("window-event", self._window)
        base.accept("escape", base.userExit)
        self.text = OnscreenText(text="", pos=(-1.3, 0.92), scale=0.045, align=0, fg=(1, 1, 1, 1),
                                 bg=(0, 0, 0, 0.6), mayChange=True)
        self.size = (base.win.getXSize(), base.win.getYSize())
        base.taskMgr.add(self._frame, "t1-frame")

    def _down(self, button: str) -> None:
        self.held.add(button)
        self.events = (self.events + [f"down {button}"])[-6:]

    def _up(self, button: str) -> None:
        self.held.discard(button)
        self.events = (self.events + [f"up {button}"])[-6:]

    def _window(self, window) -> None:
        props = window.getProperties()
        self.size = (props.getXSize(), props.getYSize())
        self.events = (self.events + [f"window {self.size[0]}x{self.size[1]}"])[-6:]

    def _frame(self, task):
        now = perf_counter()
        self.frame_times = (self.frame_times + [(now - self.previous) * 1000])[-120:]
        self.previous = now
        pointer = self.base.win.getPointer(0)
        here = (pointer.getX(), pointer.getY())
        if "mouse1" in self.held and self.last_pointer is not None:
            dx, dy = here[0] - self.last_pointer[0], here[1] - self.last_pointer[1]
            self.drag_total[0] += dx
            self.drag_total[1] += dy
        self.last_pointer = here
        orbit(self.base, task.time * 0.3)
        stats = frame_stats(self.frame_times)
        self.text.setText("\n".join([
            f"renderer: {self.info['renderer']}  ({self.info['version']})",
            f"notes: {', '.join(self.notes) or '-'}",
            f"frame: mean {stats['mean_ms']} ms, p95 {stats['p95_ms']} ms, max {stats['max_ms']} ms (last 120)",
            f"window: {self.size[0]} x {self.size[1]}",
            f"held: {' '.join(sorted(self.held)) or '-'}",
            f"left-drag total: dx {self.drag_total[0]:.0f}, dy {self.drag_total[1]:.0f}",
            "events: " + " | ".join(self.events),
        ]))
        return task.cont

    def run(self) -> None:
        self.base.run()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--report", action="store_true", help="measure, print JSON and quit")
    parser.add_argument("--offscreen", action="store_true", help="with --report: no window")
    parser.add_argument("--seconds", type=float, default=BENCH_SECONDS)
    args = parser.parse_args()
    if args.report:
        print(json.dumps(report(args.offscreen, args.seconds), ensure_ascii=False))
    else:
        _Interactive().run()


if __name__ == "__main__":
    main()
