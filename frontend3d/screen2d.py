"""A2: drawing over the 3D view, in the px of the game's 1280x720 screen:
plain cards and text, for the menus (menu3d) and the HUD (hud3d); G3:
polygons, ellipses and rings, each corner its own colour (gradients, soft
shadows), and the pictograms."""

from __future__ import annotations

from math import cos, pi, sin
from pathlib import Path

from map_data import SCREEN_SIZE

FONT = Path(__file__).resolve().parent.parent / "assets" / "fonts" / "NotoSansTC-VF.ttf"
EDGE_PX = 2
THICKER = 0.12  # of a letter's strokes (TextFont's outline width)


def fitted(size: tuple[int, int]) -> tuple[float, float, float]:
    """How the game's screen lies in a window of ``size``: its scale, and
    the window px left of it and over it (as Game._present_scaled)."""
    scale = min(size[0] / SCREEN_SIZE[0], size[1] / SCREEN_SIZE[1])
    return scale, (size[0] - SCREEN_SIZE[0] * scale) / 2, (size[1] - SCREEN_SIZE[1] * scale) / 2


def on_screen(position, size: tuple[int, int]) -> tuple[int, int] | None:
    """The place on the game's screen of a place in the window (px)."""
    if position is None or min(size) <= 0:
        return None
    scale, left, top = fitted(size)
    return round((position[0] - left) / scale), round((position[1] - top) / scale)


def load_font():
    from panda3d.core import DynamicTextFont, Filename, SamplerState

    font = DynamicTextFont(Filename.fromOsSpecific(str(FONT)))
    font.setPixelsPerUnit(120)
    font.setPageSize(1024, 1024)
    # The file opens at its thinnest weight: an edge of the letters' own
    # colour makes them as heavy as a medium one.
    font.setOutline((1, 1, 1, 1), THICKER, 0.0)
    font.setMinfilter(SamplerState.FT_linear_mipmap_linear)
    return font


class Layer:
    """What is drawn over the view, ``order``: the higher, the nearer."""

    def __init__(self, render2d, name: str, order: int, font=None) -> None:
        self.root = render2d.attachNewNode(name)
        self.root.setDepthTest(False)
        self.root.setDepthWrite(False)
        self.root.setBin("fixed", order)
        self.root.setTransparency(True)
        self.root.setTwoSided(True)
        self.font = font if font is not None else load_font()

    def fit(self, size: tuple[int, int]) -> tuple[float, float, float]:
        """Lay the game's screen in a window of ``size`` (see ``fitted``)."""
        scale, left, top = fitted(size)
        self.root.setScale(2 * scale / size[0], 1, 2 * scale / size[1])
        self.root.setPos(2 * left / size[0] - 1, 0, 1 - 2 * top / size[1])
        return scale, left, top

    def card(self, rect, color, into=None):
        from panda3d.core import CardMaker

        x, y, width, height = rect
        card = CardMaker("card")
        card.setFrame(x, x + width, -(y + height), -y)
        node = (into or self.root).attachNewNode(card.generate())
        node.setColor(*(c / 255 for c in (*color, 255)[:4]))
        return node

    def mesh(self, points, colors, triangles, into=None):
        """G3: triangles (index triples) between ``points`` (screen px),
        each point its ``colors`` (RGB or RGBA, 0-255)."""
        from panda3d.core import Geom, GeomNode, GeomTriangles, GeomVertexData, GeomVertexFormat, GeomVertexWriter

        data = GeomVertexData("shape", GeomVertexFormat.getV3c4(), Geom.UHStatic)
        vertex, paint = GeomVertexWriter(data, "vertex"), GeomVertexWriter(data, "color")
        for (x, y), color in zip(points, colors):
            vertex.addData3(x, 0, -y)
            paint.addData4(*(c / 255 for c in (*color, 255)[:4]))
        drawn = GeomTriangles(Geom.UHStatic)
        for a, b, c in triangles:
            drawn.addVertices(a, b, c)
        geom = Geom(data)
        geom.addPrimitive(drawn)
        node = GeomNode("shape")
        node.addGeom(geom)
        return (into or self.root).attachNewNode(node)

    def polygon(self, points, color, into=None):
        """A convex polygon, one colour, or ``color`` a list: one a corner."""
        colors = color if isinstance(color, list) else [color] * len(points)
        return self.mesh(points, colors, [(0, i, i + 1) for i in range(1, len(points) - 1)], into)

    def gradient(self, rect, first, second, across: bool = False, into=None):
        """A rectangle from ``first`` to ``second``: top to bottom, or left
        to right (``across``)."""
        x, y, width, height = rect
        corners = [(x, y), (x + width, y), (x + width, y + height), (x, y + height)]
        colors = [first, second, second, first] if across else [first, first, second, second]
        return self.polygon(corners, colors, into)

    def ellipse(self, x, y, rx, ry, color, rim=None, sides: int = 40, into=None):
        """Filled; ``rim``: the colour at its edge, the middle ``color`` (a
        soft shadow, a pool of light)."""
        points = [(x, y)] + [(x + rx * cos(2 * pi * i / sides), y + ry * sin(2 * pi * i / sides)) for i in range(sides)]
        colors = [color] + [rim if rim is not None else color] * sides
        return self.mesh(points, colors, [(0, 1 + i, 1 + (i + 1) % sides) for i in range(sides)], into)

    def ring(self, x, y, inner, outer, inside, outside, sides: int = 48, into=None):
        """Between two ellipses ((rx, ry) each), ``inside`` to ``outside``."""
        points, colors = [], []
        for i in range(sides):
            turn = 2 * pi * i / sides
            for (rx, ry), color in ((inner, inside), (outer, outside)):
                points.append((x + rx * cos(turn), y + ry * sin(turn)))
                colors.append(color)
        triangles = []
        for i in range(sides):
            a, b, c, d = 2 * i, 2 * i + 1, 2 * ((i + 1) % sides), 2 * ((i + 1) % sides) + 1
            triangles += [(a, b, d), (a, d, c)]
        return self.mesh(points, colors, triangles, into)

    def figure(self, shapes, x, y, scale, color, into=None) -> None:
        """A pictogram (pictogram.py: (across, up), feet at 0), its feet's
        middle at (x, y), ``scale`` px a unit."""
        for shape in shapes:
            self.polygon([(x + across * scale, y - up * scale) for across, up in shape], color, into)

    def outline(self, rect, color, thick) -> None:
        """Only the edge of a rectangle."""
        x, y, width, height = rect
        for side in ((x, y, width, thick), (x, y + height - thick, width, thick),
                     (x, y, thick, height), (x + width - thick, y, thick, height)):
            self.card(side, color)

    def framed(self, rect, color, edge, thick) -> None:
        x, y, width, height = rect
        self.card(rect, edge)
        self.card((x + thick, y + thick, width - 2 * thick, height - 2 * thick), color)

    def text(self, text, x, y, height, color, align: str = "center", behind=None, turn: float = 0.0, into=None):
        """``text`` with its middle at ``y``, its middle, left or right end at
        ``x``; ``behind``: the colour of a card under it; ``turn``: degrees,
        clockwise (G3: a stamp)."""
        from panda3d.core import TextNode

        node = TextNode(text)
        node.setFont(self.font)
        node.setText(text)
        node.setAlign({"center": TextNode.ACenter, "left": TextNode.ALeft, "right": TextNode.ARight}[align])
        node.setTextColor(*(c / 255 for c in (*color, 255)[:4]))
        if behind is not None:
            width = node.getWidth() * height
            left = x - {"center": width / 2, "left": 0, "right": width}[align]
            self.card((left - 0.5 * height, y - 0.8 * height, width + height, 1.6 * height), behind, into)
        into = into or self.root
        placed = into.attachNewNode(node)
        placed.setScale(height)
        # The middle of a Chinese character, not of the line with its gaps.
        if turn:
            pivot = into.attachNewNode("turned")
            pivot.setPos(x, 0, -y)
            pivot.setR(turn)
            placed.reparentTo(pivot)
            placed.setPos(0, 0, -0.36 * height)
            return placed
        placed.setPos(x, 0, -y - 0.36 * height)
        return placed
