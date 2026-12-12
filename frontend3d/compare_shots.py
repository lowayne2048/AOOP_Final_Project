"""T1-1: the same views drawn by the Pygame first-person renderer (left)
and by Panda3D (right), side by side, to check the 3D scene against it.

    .venv/bin/python -m frontend3d.compare_shots OUT_DIR [--layout V5]
    .venv/bin/python -m frontend3d.compare_shots OUT_DIR --stairs   # T1-1b, 2F's map

Looking up or down, Pygame moves the horizon (the walls stay upright)
where Panda3D tilts the camera: those views differ in shape.
"""

from __future__ import annotations

import argparse
from pathlib import Path

SIZE = (640, 360)
# (name, map x, map y, yaw): pitch 0 (Pygame moves the horizon, Panda3D tilts).
VIEWS = {
    "V5": [
        ("entrance_north", 303, 470, -90),
        ("stall_doors", 369, 230, -90),
        ("middle_west", 420, 300, 180),
        ("middle_east", 300, 300, 0),
        ("corner_northwest", 560, 500, -130),
        ("back_south", 250, 110, 70),
    ],
}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("out", type=Path)
    parser.add_argument("--layout", default="V5")
    parser.add_argument("--stairs", action="store_true", help="T1-1b: the staircase from 2F")
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)

    from frontend3d.app import add_lights, load_game, load_pygame, stair_views
    from frontend3d.env import configure

    if args.stairs:
        load_pygame()
        from floor_plan import floor_plan
        from game_map import GameMap
        from stall_manager import StallManager

        plan = floor_plan(2)
        game_map = GameMap(plan.map, StallManager(plan.location_id, plan.map.stalls, any_restroom=True))
        views = [(name, x, y, yaw, pitch, eye) for name, (x, y, eye, yaw, pitch) in stair_views().items()]
    else:
        manager = load_game(args.layout)
        game_map = manager.current_scene.game_map
        views = [(name, x, y, yaw, 0, None) for name, x, y, yaw in VIEWS[args.layout]]
    configure("T1-1 compare", size=SIZE, offscreen=True)
    import pygame
    from direct.showbase.ShowBase import ShowBase
    from panda3d.core import PNMImage

    from fp_camera import FirstPersonCamera
    from fp_renderer import FirstPersonRenderer
    from map_data import FP_EYE_HEIGHT
    from frontend3d.camera3d import place_camera, setup_lens
    from frontend3d.scene3d import build_scene
    from frontend3d.world3d import floor_height

    base = ShowBase()
    setup_lens(base.camLens, SIZE[0] / SIZE[1])
    if args.stairs:
        from frontend3d.building3d import SKY_COLOR, build_stairs

        build_stairs().root.reparentTo(base.render)
        base.setBackgroundColor(*(c / 255 for c in SKY_COLOR), 1)
    else:
        build_scene(game_map.data, game_map.stall_manager).root.reparentTo(base.render)
    add_lights(base)
    renderer = FirstPersonRenderer()
    for name, x, y, yaw, pitch, eye in views:
        eye = FP_EYE_HEIGHT if eye is None else eye
        camera = FirstPersonCamera((x, y), yaw, pitch_deg=pitch, eye_height=eye)
        renderer.draw(pygame.Surface((1280, 720)), game_map, camera)
        old = pygame.transform.scale(renderer.view, SIZE)
        lift = floor_height(2) if args.stairs else 0
        place_camera(base.camera, x, y, lift + eye, yaw, pitch)
        base.graphicsEngine.renderFrame()
        base.graphicsEngine.renderFrame()
        image = PNMImage()
        base.win.getScreenshot(image)
        panda_path = args.out / f"{name}_panda.png"
        image.write(str(panda_path))
        sheet = pygame.Surface((SIZE[0] * 2 + 8, SIZE[1]))
        sheet.fill((255, 0, 0))
        sheet.blit(old, (0, 0))
        sheet.blit(pygame.image.load(str(panda_path)), (SIZE[0] + 8, 0))
        pygame.image.save(sheet, str(args.out / f"{name}.png"))
        print(args.out / f"{name}.png")
    base.destroy()


if __name__ == "__main__":
    main()
