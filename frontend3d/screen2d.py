"""A2: drawing over the 3D view, in the px of the game's 1280x720 screen:
plain cards and text, for the menus (menu3d) and the HUD (hud3d)."""

from __future__ import annotations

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

    def framed(self, rect, color, edge, thick) -> None:
        x, y, width, height = rect
        self.card(rect, edge)
        self.card((x + thick, y + thick, width - 2 * thick, height - 2 * thick), color)

    def text(self, text, x, y, height, color, align: str = "center", behind=None) -> None:
        """``text`` with its middle at ``y``, its middle, left or right end at
        ``x``; ``behind``: the colour of a card under it."""
        from panda3d.core import TextNode

        node = TextNode(text)
        node.setFont(self.font)
        node.setText(text)
        node.setAlign({"center": TextNode.ACenter, "left": TextNode.ALeft, "right": TextNode.ARight}[align])
        node.setTextColor(*(c / 255 for c in color), 1)
        if behind is not None:
            width = node.getWidth() * height
            left = x - {"center": width / 2, "left": 0, "right": width}[align]
            self.card((left - 0.5 * height, y - 0.8 * height, width + height, 1.6 * height), behind)
        placed = self.root.attachNewNode(node)
        placed.setScale(height)
        # The middle of a Chinese character, not of the line with its gaps.
        placed.setPos(x, 0, -y - 0.36 * height)
