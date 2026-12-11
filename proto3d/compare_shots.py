"""T1-1: the same views drawn by the Pygame first-person renderer (left)
and by Panda3D (right), side by side, to check the 3D scene against it.

    .venv3d/bin/python -m proto3d.compare_shots OUT_DIR [--layout V5]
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
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)

    from proto3d.app import add_lights, load_game
    from proto3d.env import configure

    manager = load_game(args.layout)
    game_map = manager.current_scene.game_map
    configure("T1-1 compare", size=SIZE, offscreen=True)
    import pygame
    from direct.showbase.ShowBase import ShowBase
    from panda3d.core import PNMImage

    from fp_camera import FirstPersonCamera
    from fp_renderer import FirstPersonRenderer
    from map_data import FP_EYE_HEIGHT
    from proto3d.camera3d import place_camera, setup_lens
    from proto3d.scene3d import build_scene

    base = ShowBase()
    setup_lens(base.camLens, SIZE[0] / SIZE[1])
    build_scene(game_map.data, game_map.stall_manager).root.reparentTo(base.render)
    add_lights(base)
    renderer = FirstPersonRenderer()
    for name, x, y, yaw in VIEWS[args.layout]:
        renderer.draw(pygame.Surface((1280, 720)), game_map, FirstPersonCamera((x, y), yaw, eye_height=FP_EYE_HEIGHT))
        old = pygame.transform.scale(renderer.view, SIZE)
        place_camera(base.camera, x, y, FP_EYE_HEIGHT, yaw)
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
