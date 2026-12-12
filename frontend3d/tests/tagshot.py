"""T1-1b: renders the tests read: offscreen, no lights, every box a flat
color given by a tag, counted by tag."""

from __future__ import annotations

from collections import Counter

SIZE = (192, 108)
BACKGROUND = (0, 0, 0)


class TagCamera:
    def __init__(self) -> None:
        from frontend3d.app import load_pygame
        from frontend3d.env import configure

        load_pygame()
        configure("T1-1b tags", size=SIZE, offscreen=True)
        from panda3d.core import (
            Camera,
            FrameBufferProperties,
            GraphicsEngine,
            GraphicsPipe,
            GraphicsPipeSelection,
            NodePath,
            PerspectiveLens,
            WindowProperties,
        )

        from frontend3d.camera3d import setup_lens

        self.engine = GraphicsEngine.getGlobalPtr()
        pipe = GraphicsPipeSelection.getGlobalPtr().makeDefaultPipe()
        frame = FrameBufferProperties()
        frame.setRgbColor(True)
        frame.setDepthBits(24)
        self.buffer = self.engine.makeOutput(
            pipe, "tags", 0, frame, WindowProperties.size(*SIZE), GraphicsPipe.BFRefuseWindow
        )
        self.buffer.setClearColor((*BACKGROUND, 1))
        self.render = NodePath("tags")
        lens = PerspectiveLens()
        setup_lens(lens, SIZE[0] / SIZE[1])
        self.camera = self.render.attachNewNode(Camera("tag camera", lens))
        self.buffer.makeDisplayRegion().setCamera(self.camera)
        self.scene = None

    def show(self, boxes, tag_of, colors: dict[str, tuple[int, int, int]]) -> None:
        """Every box colored by its tag (``tag_of(box)``; None: gray)."""
        from frontend3d.scene3d import scene_from_boxes

        if self.scene is not None:
            self.scene.root.removeNode()
        self.colors = colors
        self.scene = scene_from_boxes(boxes, color=lambda box: colors.get(tag_of(box), (128, 128, 128)))
        self.scene.root.reparentTo(self.render)

    def show_nodes(self, tagged: dict[str, object], colors: dict[str, tuple[int, int, int]]) -> None:
        """T1-3: whole node trees (a scene, people), each one flat color by
        its tag (textures, lights and shaders off)."""
        self.colors = colors
        for tag, node in tagged.items():
            node.reparentTo(self.render)
            node.setColor(*(c / 255 for c in colors[tag]), 1, 1)
            node.setTextureOff(1)
            node.setLightOff(1)
            node.setShaderOff(1)

    def shot(self, x: float, y: float, eye: float, yaw: float, pitch: float = 0.0):
        """The picture (a PNMImage) from map (x, y), ``eye`` px over the
        ground floor's floor."""
        from panda3d.core import PNMImage

        from frontend3d.camera3d import place_camera

        place_camera(self.camera, x, y, eye, yaw, pitch)
        self.engine.renderFrame()
        self.engine.renderFrame()
        image = PNMImage()
        assert self.buffer.getScreenshot(image)
        return image

    def count(self, x: float, y: float, eye: float, yaw: float, pitch: float = 0.0) -> Counter:
        """Pixels of each tag seen from map (x, y), ``eye`` px over the
        ground floor's floor."""
        image = self.shot(x, y, eye, yaw, pitch)
        by_color = {color: tag for tag, color in self.colors.items()}
        seen: Counter = Counter()
        for px in range(image.getXSize()):
            for py in range(image.getYSize()):
                color = tuple(round(v * 255) for v in image.getXel(px, py))
                seen[by_color.get(color, "other")] += 1
        return seen

    def close(self) -> None:
        self.engine.removeAllWindows()
