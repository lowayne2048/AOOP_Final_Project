"""G2: the loading screen's photos, taken in the game itself (offscreen).

    .venv/bin/python tools/intro_shots.py [--seed 7] [--into assets/intro] [--only NAME ...]

The classroom's (G2.1, class_*) right at the start of the first break, the
boys' class all in their seats; the rest a while into it, with nobody at
the keys (the player at the desk), so that people are out on the track and
in the restroom. The camera at each of SHOTS in turn, everyone near it in
sight, one JPEG each: WIDE x 720 for the wide ones (the same height of
view, more across), the middle 1280 of that for the rest.
"""

from __future__ import annotations

import argparse
import math
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

SIZE = (1280, 720)
IN_CLASS_S = 0.5  # into the break: the class still in its seats
PLAYED_S = 75.0  # into the break: the track and the restrooms busy
NEAR_M = 70.0  # who is drawn: this near the camera
CLASSROOM = (2, (2130, 14, 2630, 464))  # the boys' (3 on 2F), map px: whose seats are drawn

from frontend3d.intro3d import SHOT_FOV, SHOTS, WIDE, world_point  # noqa: E402 (the shots' places are the loading screen's)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seed", type=int, default=7)
    parser.add_argument("--into", type=Path, default=ROOT / "assets" / "intro")
    parser.add_argument("--only", nargs="*", help="these shots only")
    args = parser.parse_args()

    from frontend3d.env import configure

    configure("G2 shots", size=(WIDE, SIZE[1]), offscreen=True)
    from direct.showbase.ShowBase import ShowBase
    from panda3d.core import Filename, PNMImage, Point3

    from frontend3d.camera3d import DEFAULT_FOV_DEG, setup_lens
    from frontend3d.game3d import Frontend, new_game, use_sky
    from frontend3d.input3d import InputAdapter
    from frontend3d.lighting3d import Lighting
    from frontend3d.outline3d import Outline
    from frontend3d.world3d import PX_PER_M, floor_height
    from map_data import floor_of

    manager = new_game(args.seed, "male")
    manager.urgency_frozen = True
    keys = InputAdapter().held()  # (none held)
    base = ShowBase(windowType="offscreen")
    use_sky(base)

    def lens(fov: float) -> None:
        """As wide as WIDE px with the 1280's height of view (``fov`` across the 1280)."""
        across = 2 * math.degrees(math.atan(math.tan(math.radians(fov / 2)) * WIDE / SIZE[0]))
        setup_lens(base.camLens, WIDE / SIZE[1], across)

    lighting = Lighting(base.render)
    Outline(base)
    frontend = Frontend(manager, base.render, base.camera, lighting)
    view = frontend.view
    args.into.mkdir(parents=True, exist_ok=True)
    played = 0.0

    def play_to(seconds: float) -> None:
        nonlocal played
        while played < seconds:
            manager.update(1 / 60, keys)
            played += 1 / 60

    def in_classroom(point, floor, up=0.0) -> bool:
        x0, y0, x1, y1 = CLASSROOM[1]
        return floor == CLASSROOM[0] and x0 <= point[0] <= x1 and y0 <= point[1] <= y1

    view.sight = lambda scene: in_classroom  # (the class's seats drawn, nobody else's)
    shots = sorted(SHOTS.items(), key=lambda shot: not shot[0].startswith("class_"))
    for name, (eye, target, wide) in shots:
        if args.only and name not in args.only:
            continue
        play_to(IN_CLASS_S if name.startswith("class_") else PLAYED_S)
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
            for figure in [*view.figures.values(), *view.desks.made.values()]:
                figure.finish()
        lens(SHOT_FOV.get(name, DEFAULT_FOV_DEG))
        base.camera.setPos(*at)
        base.camera.lookAt(Point3(*world_point(target)))
        floor = floor_height(eye[3]) if eye[0] == "map" else max(0.0, at[2] * PX_PER_M - 160)
        lighting.follow(at[0], at[1], floor, 150 if eye[0] == "map" else 160)
        base.graphicsEngine.renderFrame()
        base.graphicsEngine.renderFrame()
        shot = PNMImage()
        base.win.getScreenshot(shot)
        if not wide:
            middle = PNMImage(*SIZE)
            middle.copySubImage(shot, 0, 0, (shot.getXSize() - SIZE[0]) // 2, 0, *SIZE)
            shot = middle
        path = args.into / f"{name}.jpg"
        shot.write(Filename.fromOsSpecific(str(path)))
        print(path, shot.getXSize(), "x", shot.getYSize(), path.stat().st_size // 1024, "KB")
    base.destroy()


if __name__ == "__main__":
    main()
