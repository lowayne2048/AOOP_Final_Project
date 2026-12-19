"""G2: the loading screen's photos, taken in the game itself (offscreen).

    .venv/bin/python tools/intro_shots.py [--seed 7] [--into assets/intro]

A break played on for a while with nobody at the keys (the player at the
desk), so that people are out on the track and in the restroom; then the
camera at each of SHOTS in turn, everyone near it in sight, one JPEG each.
"""

from __future__ import annotations

import argparse
import math
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

SIZE = (1280, 720)
PLAYED_S = 75.0  # into the break: the track and the restrooms busy
NEAR_M = 70.0  # who is drawn: this near the camera

from frontend3d.intro3d import SHOTS, world_point  # noqa: E402 (the shots' places are the loading screen's)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seed", type=int, default=7)
    parser.add_argument("--into", type=Path, default=ROOT / "assets" / "intro")
    parser.add_argument("--only", nargs="*", help="these shots only")
    args = parser.parse_args()

    from frontend3d.env import configure

    configure("G2 shots", size=SIZE, offscreen=True)
    from direct.showbase.ShowBase import ShowBase
    from panda3d.core import Filename, Point3

    from frontend3d.camera3d import setup_lens
    from frontend3d.game3d import Frontend, new_game, use_sky
    from frontend3d.lighting3d import Lighting
    from frontend3d.outline3d import Outline
    from frontend3d.world3d import PX_PER_M
    from map_data import floor_of

    manager = new_game(args.seed, "male")
    manager.urgency_frozen = True
    from frontend3d.input3d import InputAdapter

    keys = InputAdapter().held()  # (none held)
    for _ in range(round(PLAYED_S * 60)):
        manager.update(1 / 60, keys)
    base = ShowBase(windowType="offscreen")
    use_sky(base)
    setup_lens(base.camLens, SIZE[0] / SIZE[1])
    lighting = Lighting(base.render)
    Outline(base)
    frontend = Frontend(manager, base.render, base.camera, lighting)
    view = frontend.view
    args.into.mkdir(parents=True, exist_ok=True)
    for name, (eye, target) in SHOTS.items():
        if args.only and name not in args.only:
            continue
        at = world_point(eye)

        def near(scene, at=at):
            """Everyone near the camera, as if the player stood there."""
            from frontend3d.view3d import View3D

            found = View3D.npcs_about(view, scene)
            for npc in view.walkers():
                if npc not in found:
                    try:
                        found[npc] = floor_of(npc.location) or 1
                    except (ValueError, TypeError, AttributeError):
                        found[npc] = 1  # (out on the campus)
            return {
                npc: floor for npc, floor in found.items()
                if math.dist((npc.position.x / PX_PER_M, -npc.position.y / PX_PER_M), at[:2]) <= NEAR_M
            }

        view.shown_npcs = near
        for _ in range(3):  # (the figures made, the frame settled)
            view.sync(0.0)
            for figure in view.figures.values():
                figure.finish()
        base.camera.setPos(*at)
        base.camera.lookAt(Point3(*world_point(target)))
        lighting.follow(at[0], at[1], max(0.0, at[2] * PX_PER_M - 160), 160)
        base.graphicsEngine.renderFrame()
        base.graphicsEngine.renderFrame()
        path = args.into / f"{name}.jpg"
        base.win.saveScreenshot(Filename.fromOsSpecific(str(path)))
        print(path, path.stat().st_size // 1024, "KB")
    base.destroy()


if __name__ == "__main__":
    main()
