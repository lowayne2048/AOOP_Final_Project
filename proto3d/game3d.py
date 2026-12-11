"""T1-2a: the game in Panda3D: its own simulation (SceneManager), drawn in 3D.

    .venv3d/bin/python -m proto3d.game3d                 # V5, as main.py --layout V5
    .venv3d/bin/python -m proto3d.game3d --seed 7 --fixed

Each frame as game.py's: the frame's events to SceneManager.handle_event,
then turn_view and update with the held keys; render() is never called, the
3D view reads the state instead (View3D). WASD walk, Shift run, left-drag or
arrows look, E / L / F at a stall, Esc pause, F12 a screenshot; close the
window to quit. ``--fixed``: every frame 1/60 s (as the debug tools' clock).
"""

from __future__ import annotations

import argparse
from pathlib import Path
from time import perf_counter

from proto3d.app import add_lights, load_pygame
from proto3d.env import configure, driver_info
from proto3d.env_check import frame_stats
from proto3d.input3d import InputAdapter

FRAME_S = 1 / 60
MAX_DT_S = 0.1  # a longer frame (the window dragged) counts as this
FRAME_RATE = 60  # as game.py's clock.tick(60)
SHOTS = Path("proto3d_shots")


def new_game(layout: str = "V5", seed: int | None = None):
    """The game as main.py --layout starts it: NPCs on, straight into the
    layout in first person, urgency frozen (no debug key 6 here)."""
    load_pygame()
    from layout_prototypes import LAYOUTS_BY_NAME
    from map_renderer import MapRenderer
    from scenes import SceneManager

    manager = SceneManager(MapRenderer(), npc_traffic=True, rng_seed=seed, layout=LAYOUTS_BY_NAME[layout])
    manager.urgency_frozen = True
    manager.first_person = True
    manager.start_game("male")
    return manager


class Frontend:
    """The game, the input adapter and the view; ``step`` is one frame."""

    def __init__(self, manager, render, camera) -> None:
        from proto3d.view3d import View3D

        self.manager = manager
        self.input = InputAdapter()
        self.view = View3D(render, camera, manager)
        self.view.sync()

    def step(self, dt: float) -> None:
        for event in self.input.take_events():
            self.manager.handle_event(event)
        keys = self.input.held()
        self.manager.turn_view(dt, keys)
        self.manager.update(dt, keys)
        self.view.sync()


def hud_lines(manager) -> tuple[list[str], list[str], str]:
    """(top left, bottom, the middle) of the screen, as the game shows them."""
    from map_data import floor_label
    from scenes import GameState, RestroomScene, StartScene

    top, bottom, middle = [], [], ""
    scene = manager.current_scene
    if manager.urgency is not None:
        top.append(f"Urgency: {manager.urgency.total_urgency:.0f}%   Floor {floor_label(manager.floor)}")
    if isinstance(scene, StartScene):
        middle = f"Choose: A boy / D girl ({scene.selected_gender})  -  Enter to start"
    elif isinstance(scene, RestroomScene):
        place = scene.queue_place()
        if place is not None:
            bottom.append(f"In line: {place}")
        if scene.interaction_message is not None:
            bottom.append(scene.interaction_message)
        hint = scene.key_hint()
        if hint is not None:
            bottom.append(hint)
    else:
        middle = "Out of the restroom: no 3D view of it yet (T1-2b)"
    if manager.state is GameState.PAUSED:
        middle = "PAUSED  -  Esc: Resume"
    elif manager.state is GameState.SUCCESS:
        middle = "SUCCESS!  -  R: Retry   Esc: Change character"
    elif manager.state is GameState.GAME_OVER:
        middle = f"GAME OVER  ({manager.game_over_remaining:.0f} s)  -  R: Retry   Esc: Change character"
    return top, bottom, middle


class Game3D:
    def __init__(self, layout: str = "V5", seed: int | None = None, fixed: bool = False, size=(1280, 720)) -> None:
        self.notes = configure("Toilet Waiting Simulator 3D (T1-2a)", size=size)
        from direct.gui.OnscreenText import OnscreenText
        from direct.showbase.ShowBase import ShowBase
        from panda3d.core import ClockObject, TextNode

        from proto3d.camera3d import setup_lens

        self.fixed = fixed
        manager = new_game(layout, seed)
        self.base = base = ShowBase()
        base.disableMouse()
        setup_lens(base.camLens, size[0] / size[1])
        add_lights(base)
        self.info = driver_info(base)
        clock = ClockObject.getGlobalClock()
        clock.setMode(ClockObject.MLimited)
        clock.setFrameRate(FRAME_RATE)
        self.frontend = Frontend(manager, base.render, base.camera)
        thrower = base.buttonThrowers[0].node()
        thrower.setButtonDownEvent("t1-down")
        thrower.setButtonUpEvent("t1-up")
        base.accept("t1-down", self.frontend.input.press)
        base.accept("t1-up", self.frontend.input.release)
        base.accept("f12", self.screenshot)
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
        from proto3d.camera3d import setup_lens

        props = window.getProperties()
        if props.getYSize() > 0:
            setup_lens(self.base.camLens, props.getXSize() / props.getYSize())

    def screenshot(self) -> None:
        SHOTS.mkdir(exist_ok=True)
        self.base.screenshot(str(SHOTS / "game3d"), defaultFilename=True)

    def _pointer(self):
        window = self.base.win
        pointer = window.getPointer(0)
        return (pointer.getX(), pointer.getY()) if pointer.getInWindow() else None

    def _frame(self, task):
        now = perf_counter()
        dt = now - self.previous
        self.previous = now
        self.frame_times = (self.frame_times + [dt * 1000])[-120:]
        self.frontend.input.pointer(self._pointer())
        self.frontend.step(FRAME_S if self.fixed else min(dt, MAX_DT_S))
        top, bottom, middle = hud_lines(self.frontend.manager)
        self.top.setText("\n".join(top))
        self.bottom.setText("\n".join(bottom))
        self.middle.setText(middle)
        stats = frame_stats(self.frame_times)
        self.corner.setText(f"{self.info['renderer']}\nframe {stats['mean_ms']} ms (p95 {stats['p95_ms']})")
        return task.cont

    def run(self) -> None:
        self.base.taskMgr.add(self._frame, "t1-game")
        self.base.run()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--layout", default="V5")
    parser.add_argument("--seed", type=int, default=None)
    parser.add_argument("--fixed", action="store_true", help="every frame 1/60 s")
    args = parser.parse_args()
    Game3D(args.layout, args.seed, args.fixed).run()


if __name__ == "__main__":
    main()
