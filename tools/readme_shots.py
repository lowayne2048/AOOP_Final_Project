"""The README's screenshots, taken in the game itself (Game3D, a window of
its own: the HUD, the gut and the menus as played).

    .venv/bin/python tools/readme_shots.py [--seed 7] [--into docs/screenshots] [--only NAME ...]

From the cover a boy is chosen and the game played on a fixed 1/60 s a
frame, nobody at the keys; the developer tools' scenarios (debug_scenarios)
put the player where each shot is taken. The leaderboard is written to a
file of its own (not saves/), the pointer is never read (wherever the mouse
is, nothing is pointed at), and there is no sound.
"""

from __future__ import annotations

import argparse
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

SIZE = (1280, 720)
NAMES = ("cover", "start", "desk", "hallway", "line", "track", "pause", "stall", "results")
HALLWAY_AFTER_S = 25.0  # into the break: the hallway busy
CRAMP_SHOWN_S = 1.0  # after it shoots up (the warning shown 3 s)
LINE_BACK_PX = 130  # behind the circle of the longest line's back
STALL_TRIES = 60
STALL_FLOORS = (3, 2, 1)  # (3F the fewest people)
HALLWAY_FLOOR = 3  # (the crowd there coming this way)
HALLWAY_BACK_PX = 200  # from the restroom's door, along the hallway


class Shots:
    def __init__(self, seed: int, into: Path, only: set[str] | None) -> None:
        import leaderboard

        leaderboard.SAVES = Path(tempfile.mkdtemp()) / "leaderboard.json"  # (not the player's)
        from frontend3d.game3d import Game3D

        self.game = Game3D(seed=seed, fixed=True, size=SIZE)
        self.game._pointer = lambda: None
        self.game.base.taskMgr.add(self.game._frame, "t1-game")
        self.manager = self.game.frontend.manager
        self.into, self.only = into, only
        into.mkdir(parents=True, exist_ok=True)

    def frames(self, count: int) -> None:
        for _ in range(count):
            self.game.base.taskMgr.step()

    def seconds(self, seconds: float) -> None:
        self.frames(round(seconds * 60))

    def until(self, done, most: int = 6000, press: str | None = None) -> None:
        for frame in range(most):
            if done():
                return
            if press is not None and frame % 30 == 29:
                self.key(press)
            self.frames(1)
        raise RuntimeError("waited too long")

    def key(self, name: str) -> None:
        self.game._press(name)
        self.frames(1)
        self.game.frontend.input.release(name)
        self.frames(1)

    def shot(self, name: str) -> None:
        if self.only and name not in self.only:
            return
        from panda3d.core import Filename

        self.frames(2)
        path = self.into / f"{name}.jpg"
        self.game.base.win.saveScreenshot(Filename.fromOsSpecific(str(path)))
        print(path)

    def scenario(self, key: str) -> str:
        from debug_scenarios import Scenarios

        said = Scenarios().press(key, self.manager)
        self.frames(2)
        return said

    def take(self) -> None:
        from scenes import GameState

        manager = self.manager
        view = self.game.frontend.view
        self.until(lambda: view._pending is not None and view._pending["scene"] is not None)  # (built behind the cover)
        self.seconds(1.0)
        self.shot("cover")

        self.key("space")
        self.seconds(1.5)
        self.shot("start")

        self.key("enter")  # the boy (chosen first)
        self.until(lambda: manager.state is GameState.PLAYING, press="space")
        self.until(lambda: manager.felt.alarm_s > 0)  # (the first break's cramp, a few seconds in)
        self.seconds(CRAMP_SHOWN_S)
        self.shot("desk")

        self.seconds(HALLWAY_AFTER_S)
        self.hallway(HALLWAY_FLOOR)
        self.seconds(0.5)
        self.shot("hallway")

        self.line()
        self.seconds(1.0)
        self.shot("line")

        print(self.scenario("j"))
        manager.player.pitch_deg = 0.0
        self.seconds(1.0)
        self.shot("track")

        self.key("escape")
        self.seconds(0.5)
        self.shot("pause")
        self.key("escape")

        for _ in range(STALL_TRIES):  # (an empty one on any floor)
            for floor in STALL_FLOORS:
                self.hallway(floor)
                said = self.scenario("t")
                if said.startswith("自己廁所的空隔間"):
                    break
            else:
                self.seconds(1.0)
                continue
            print(said)
            break
        else:
            raise RuntimeError("no empty stall")
        stall = manager.current_scene.current_stall()
        self.until(lambda: stall.door.is_fully_closed)
        self.key("l")
        self.key("e")  # sits down
        for _ in range(8):
            self.key("e")
            self.frames(6)
        self.shot("stall")

        while manager.defecation is not None:
            self.key("e")
            self.frames(6)
        self.until(lambda: manager.state is GameState.SUCCESS and not manager.cheering)
        self.seconds(1.0)
        self.shot("results")

    def line(self) -> None:
        """A step behind the back of the longest line of the player's own
        restroom, looking down at the circle on the floor (not in it: not
        lined up)."""
        import math

        from debug_scenarios import Scenarios

        player = self.manager.player
        self.hallway()  # (on the home floor)
        print(Scenarios().press("q", self.manager))
        yaw = math.radians(player.yaw_deg)
        player.position.update(player.position.x - math.cos(yaw) * LINE_BACK_PX,
                               player.position.y - math.sin(yaw) * LINE_BACK_PX)
        player.pitch_deg = -28.0

    def hallway(self, floor: int | None = None) -> None:
        """In the hallway, a little way from the player's own restroom's
        door, its back to it (those coming to it walk this way)."""
        from debug_scenarios import Teleport

        from map_data import HOME_FLOOR

        scene = self.manager.current_scene
        floor = HOME_FLOOR if floor is None else floor
        if self.manager.floor != floor:
            Teleport.put(self.manager, scene, floor, self.manager.player.rect.center, ("way", 1.0, 0.0))
        room, floor = Teleport.room(self.manager, scene, own=True)
        x, y, width, height = room.map.walkable_bounds
        door = (x + width / 2, y + height)  # (the restroom's hallway side: below it on the map)
        hallway_y = door[1] + 90
        side = 1 if door[0] < 2000 else -1
        Teleport.put(self.manager, scene, floor, (door[0] + side * HALLWAY_BACK_PX, hallway_y), ("way", side, 0.0))


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seed", type=int, default=7)
    parser.add_argument("--into", type=Path, default=ROOT / "docs" / "screenshots")
    parser.add_argument("--only", nargs="*", choices=NAMES, help="these shots only")
    args = parser.parse_args()
    Shots(args.seed, args.into, set(args.only) if args.only else None).take()


if __name__ == "__main__":
    main()
