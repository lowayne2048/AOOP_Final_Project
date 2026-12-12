"""What classroom3d and hallway3d are drawn with: shapes in map px on a
floor, writing, and the parts no light falls on."""

from __future__ import annotations

from math import cos, pi, sin

from panda3d.core import BitMask32, NodePath, TextNode

from frontend3d.colors3d import ALUMINIUM, GLASS, GLASS_SHINE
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

    def ring(self, x: float, y: float, height: float, across: float, deep: float, sides: int = 20) -> list:
        """An oval round (``x``, ``y``): ``across`` and ``deep`` are its
        half widths along the map's x and y. For ``loft``."""
        return [
            self.at(x + across * cos(2 * pi * side / sides), y - deep * sin(2 * pi * side / sides), height)
            for side in range(sides)
        ]

    def loft(self, rings, color: Rgb, capped: bool = True) -> None:
        """A skin from ring to ring: from the foot up the outside, over the
        rim and down the inside; the last one closed (``capped``), facing up."""
        for a, b in zip(rings, rings[1:]):
            for side in range(len(a)):
                after = (side + 1) % len(a)
                for corners in ((a[side], a[after], b[after]), (a[side], b[after], b[side])):
                    if _area(corners) > 1e-9:
                        self.flat(corners, color)
        if capped:
            self.flat(rings[-1], color)

    def prism(self, outline, start: float, end: float, color: Rgb) -> None:
        """``outline``: (y, height) corners, from the foot by the wall out
        and up; from x ``start`` to ``end``."""
        near = [self.at(start, y, height) for y, height in outline]
        far = [self.at(end, y, height) for y, height in outline]
        # (Both from the first corner, which sees all the others.)
        self.flat(near, color)
        self.flat(far[:1] + far[:0:-1], color)
        for index in range(len(outline)):
            after = (index + 1) % len(outline)
            self.flat([far[index], far[after], near[after], near[index]], color)

    def sheet(self, corners, color: Rgb) -> None:
        """A flat face seen from both its sides."""
        points = [self.at(*corner) for corner in corners]
        self.flat(points, color)
        self.flat(points[::-1], color)


class Glazed:
    """Draws windows along the map's x: frames into ``solid``, panes into
    ``glass``."""

    solid: Shapes
    glass: Shapes

    def _vent(self, x: float, middle: float, width: float, low: float, high: float, opened: bool = False) -> None:
        """Two panes in two tracks, one over the other where they meet; or
        one slid partly behind the other."""
        half = width / 2
        self._sash(x, middle - 1.8, half + 1, low, high)
        self._sash(x + half - 1 - (half * 0.4 if opened else 0), middle + 0.4, half + 1, low, high)

    def _sash(self, x: float, y: float, width: float, low: float, high: float) -> None:
        block, thick = self.solid.block, 1.4
        for at in (x, x + width - 1.8):
            block(at, y, 1.8, thick, low, high, ALUMINIUM)
        for at in (low, high - 1.8):
            block(x, y, width, thick, at, at + 1.8, ALUMINIUM)
        pane_y = y + thick / 2
        left, right, bottom, top = x + 1.8, x + width - 1.8, low + 1.8, high - 1.8
        self._pane(lambda run, off, height: (run, pane_y + off, height), left, right, bottom, top)

    def _pane(self, at, left: float, right: float, bottom: float, top: float) -> None:
        """Glass from ``left`` to ``right``, with two streaks of light
        across it. ``at``: the map's point for a distance along it, one off
        its face and a height."""
        sheet = self.glass.sheet
        sheet([at(left, 0, bottom), at(right, 0, bottom), at(right, 0, top), at(left, 0, top)], GLASS)
        lean = min(right - left, (top - bottom) * 0.5) * 0.45
        for start, wide in ((0.18, 0.16), (0.42, 0.07)):
            foot = left + (right - left - lean) * start
            across = (right - left - lean) * wide
            sheet([at(foot, 0.1, bottom), at(foot + across, 0.1, bottom),
                   at(foot + across + lean, 0.1, top), at(foot + lean, 0.1, top)], GLASS_SHINE)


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


def _area(corners) -> float:
    (ax, ay, az), (bx, by, bz), (cx, cy, cz) = corners
    ux, uy, uz, vx, vy, vz = bx - ax, by - ay, bz - az, cx - ax, cy - ay, cz - az
    return abs(uy * vz - uz * vy) + abs(uz * vx - ux * vz) + abs(ux * vy - uy * vx)


def pale(color: Rgb, share: float = 0.55) -> Rgb:
    return tuple(round(c + (255 - c) * share) for c in color)


_loaded = None


def _font():
    global _loaded
    if _loaded is None:
        from frontend3d.screen2d import load_font

        _loaded = load_font()
    return _loaded
