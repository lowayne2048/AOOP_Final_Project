"""What classroom3d and hallway3d are drawn with: shapes in map px on a
floor, writing, and the parts no light falls on."""

from __future__ import annotations

from panda3d.core import BitMask32, NodePath, TextNode

from frontend3d.geometry import Mesh, Rgb
from frontend3d.lighting3d import SHADOW_CAMERA_BIT
from frontend3d.world3d import PX_PER_M, to_world

# Not seen by the ceiling's light, or the lamps would cast shadows under them.
NO_SHADOW = BitMask32.bit(SHADOW_CAMERA_BIT)
# Which way whoever reads something looks (a TextNode's heading).
NORTH, EAST, WEST = 0, -90, 90


class Shapes(Mesh):
    """A Mesh in the map's px, on a floor ``base`` px up."""

    def __init__(self, name: str, base: float) -> None:
        super().__init__(name)
        self.base = base

    def at(self, x: float, y: float, height: float):
        return to_world(x, y, self.base + height)

    def block(self, x: float, y: float, width: float, depth: float, low: float, high: float, color: Rgb) -> None:
        self.box(self.at(x, y + depth, low), self.at(x + width, y, high), color)

    def ink(self, x: float, y: float, width: float, depth: float, height: float, color: Rgb) -> None:
        """A flat face up, with no sides to flicker dark from afar."""
        self.flat(
            [self.at(x, y + depth, height), self.at(x + width, y + depth, height),
             self.at(x + width, y, height), self.at(x, y, height)],
            color,
        )

    def sheet(self, corners, color: Rgb) -> None:
        """A flat face seen from both its sides."""
        points = [self.at(*corner) for corner in corners]
        self.flat(points, color)
        self.flat(points[::-1], color)


def plain(node: NodePath) -> None:
    """Its own color, no light on it; no shader either: one made when it is
    first seen held the game up for a tenth of a second."""
    node.setLightOff(1)
    node.setShaderOff(1)


def write(parent: NodePath, text: str, at, size: float, color: Rgb, looking: int) -> None:
    """``text`` centred over ``at`` (the world's), ``size`` px high, for
    whoever is ``looking`` that way."""
    node = TextNode(text)
    node.setFont(_font())
    node.setAlign(TextNode.ACenter)
    node.setText(text)
    node.setTextColor(*(c / 255 for c in color), 1)
    written = parent.attachNewNode(node.generate())
    written.setPos(*at)
    written.setScale(size / PX_PER_M)
    written.setH(looking)


def pale(color: Rgb, share: float = 0.55) -> Rgb:
    return tuple(round(c + (255 - c) * share) for c in color)


_loaded = None


def _font():
    global _loaded
    if _loaded is None:
        from frontend3d.screen2d import load_font

        _loaded = load_font()
    return _loaded
