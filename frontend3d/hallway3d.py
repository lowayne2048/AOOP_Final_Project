"""M1c-3: what hangs in the hallways (floor_plan.FloorPlan.hallway): the
classes' and the restrooms' signs, the lamps, the notice boards and the
fire-hose boxes. Only seen: flat on the wall or over everyone's head.

Sizes in map px (2 cm), heights over the floor; whoever faces the hallway's
wall looks north (the map's up). Colors are for the time being (M1c-5).
"""

from __future__ import annotations

from math import cos, pi, sin
from random import Random

from panda3d.core import NodePath

from floor_plan import CEILING, FloorPlan
from frontend3d.geometry import Rgb
from frontend3d.shapes3d import EAST, NO_SHADOW, NORTH, WEST, Shapes, pale, plain, write
from frontend3d.world3d import floor_height
from map_data import Fixture

# How high: the signs' undersides at least 2.1 m up, the classes' higher
# (the user): 2.5 m.
CLASS_SIGN = (125, 139)
RESTROOM_SIGN = (109, 137)
NOTICE = (44, 106)
HOSE_BOX = (10, 76)
BRACKET = 5  # px from the wall to a sign's plate

METAL, METAL_DARK = (176, 182, 190), (128, 134, 144)
PLATE, LETTERS = (250, 250, 248), (70, 76, 88)
MENS, WOMENS = (62, 116, 190), (214, 92, 112)
WHITE: Rgb = (255, 255, 255)
LAMP, GLOW = (236, 238, 240), (255, 255, 248)
FELT, PAPER, PRINT = (126, 152, 178), (248, 248, 244), (150, 154, 162)
INKS: tuple[Rgb, ...] = ((214, 110, 96), (96, 142, 196), (226, 182, 84), (116, 168, 112), (150, 124, 182))
HOSE, HOSE_DARK, ALARM = (204, 62, 54), (150, 40, 36), (236, 84, 70)
NOTICES = ("衛生宣導", "洗手五步驟", "社團招生", "段考日程", "失物招領", "營養午餐", "節約用水", "掃區分配")


class Hallway:
    """One floor's, as a node (``node``)."""

    def __init__(self, plan: FloorPlan) -> None:
        base = floor_height(plan.floor)
        self.solid = Shapes("on the wall", base)
        self.plates = Shapes("plates", base)  # in their own color on both sides
        self.overhead = Shapes("lamps", base)
        self.glow = Shapes("tubes", base)
        self.node = NodePath(f"hallway {plan.floor}")
        self.writing = self.node.attachNewNode("writing")
        for thing in plan.hallway:
            self.random = Random(f"{thing.kind} {plan.floor} {thing.rect[0]}")
            _THINGS[thing.kind](self, thing)
        self.node.attachNewNode(self.solid.node())
        plain(self.node.attachNewNode(self.plates.node()))
        lamps = self.node.attachNewNode("overhead")
        lamps.attachNewNode(self.overhead.node())
        plain(lamps.attachNewNode(self.glow.node()))
        lamps.hide(NO_SHADOW)
        plain(self.writing)
        self.writing.flattenStrong()

    def _write(self, text: str, x: float, y: float, height: float, size: float, color: Rgb, looking: int) -> None:
        write(self.writing, text, self.solid.at(x, y, height), size, color, looking)

    # --- the signs, out from the wall over the hallway ------------------------

    def _sign(self, thing: Fixture, heights: tuple[int, int], color: Rgb) -> tuple[float, float]:
        """A plate in a metal frame, on a bracket on the wall. Returns its
        middle along the map's x and y."""
        x, y, width, reach = thing.rect
        low, high = heights
        block, middle = self.solid.block, x + width / 2
        block(x - 1, y, width + 2, 1, low - 2, high + 2, METAL_DARK)  # screwed to the wall
        block(x, y + 1, width, BRACKET - 1, low + 1.5, high - 1.5, METAL)
        start, end = y + BRACKET, y + reach
        for at in (start, end - 1):
            block(x, at, width, 1, low, high, METAL)
        for at in (low, high - 1):
            block(x, start + 1, width, end - start - 2, at, at + 1, METAL)
        self.plates.block(middle - 1, start + 1, 2, end - start - 2, low + 1, high - 1, color)
        return middle, (start + end) / 2

    def _class_sign(self, thing: Fixture) -> None:
        x, y = self._sign(thing, CLASS_SIGN, PLATE)
        for side, looking in ((-1.1, EAST), (1.1, WEST)):
            self._write(thing.label, x + side, y, CLASS_SIGN[0] + 3.8, 9.5, LETTERS, looking)

    def _restroom_sign(self, thing: Fixture) -> None:
        """A figure in its color on white (M1c-5: the user's picture), a
        skirt on the women's; no words (the user)."""
        women = thing.kind == "womens_sign"
        middle = sum(RESTROOM_SIGN) / 2
        x, y = self._sign(thing, RESTROOM_SIGN, PLATE)
        if women:
            body = [((-2, 19.7), (2, 19.7), (3.4, 12.6), (-3.4, 12.6)), ((-1.6, 12.6), (-0.3, 12.6), (-0.5, 8), (-1.3, 8)),
                    ((0.3, 12.6), (1.6, 12.6), (1.3, 8), (0.5, 8)),
                    ((-3.1, 19.5), (-2.3, 19.7), (-3, 14.6), (-3.9, 14.6)), ((2.3, 19.7), (3.1, 19.5), (3.9, 14.6), (3, 14.6))]
        else:
            body = [((-2.2, 19.7), (2.2, 19.7), (2, 13.8), (-2, 13.8)), ((-2, 13.8), (-0.25, 13.8), (-0.4, 8), (-1.7, 8)),
                    ((0.25, 13.8), (2, 13.8), (1.7, 8), (0.4, 8)),
                    ((-3.6, 19.5), (-2.6, 19.7), (-2.7, 14), (-3.6, 14)), ((2.6, 19.7), (3.6, 19.5), (3.6, 14), (2.7, 14))]
        head = tuple((1.9 * cos(pi * side / 8), 22.3 + 1.9 * sin(pi * side / 8)) for side in range(16))
        for side in (-1.1, 1.1):
            for shape in (head, *body):
                self.plates.sheet([(x + side, y + 1.3 * across, middle + 1.3 * (up - 16.1)) for across, up in shape],
                                  WOMENS if women else MENS)

    # --- on the wall ----------------------------------------------------------

    def _notice_board(self, thing: Fixture) -> None:
        """A title, and notices pinned up in two rows, a heading on each."""
        x, y, width, depth = thing.rect
        block, random = self.solid.block, self.random
        low, high = NOTICE
        block(x, y, width, 1, low, high, FELT)
        for at in (x - 1.5, x + width):
            block(at, y, 1.5, depth, low - 1.5, high + 1.5, METAL)
        for at in (low - 1.5, high):
            block(x, y, width, depth, at, at + 1.5, METAL)
        self._write(thing.label, x + width / 2, y + 1.2, high - 8.5, 7, WHITE, NORTH)
        columns = 6
        wide, tall, headings = width / columns, (high - low - 11) / 2, list(NOTICES)
        random.shuffle(headings)
        for column in range(columns):
            for row in range(2):
                across, up = (18, 23) if random.random() < 0.6 else (23, 18)
                left = x + wide * column + (wide - across) / 2 + random.uniform(-1, 1)
                foot = low + 0.8 + tall * row + (tall - up) / 2
                color = PAPER if random.random() < 0.6 else pale(random.choice(INKS), 0.75)
                ink = random.choice(INKS)
                block(left, y + 1, across, 0.25, foot, foot + up, color)
                block(left + across / 2 - 0.5, y + 1.25, 1, 0.4, foot + up - 1.2, foot + up - 0.2, INKS[0])
                lines = foot + up - 3
                if headings and (column + row) % 2:
                    block(left + 1, y + 1.25, across - 2, 0.08, foot + up - 6, foot + up - 1.6, ink)
                    self._write(headings.pop(), left + across / 2, y + 1.4, foot + up - 5.1, 3.2, WHITE, NORTH)
                    lines = foot + up - 8
                if random.random() < 0.45:  # a picture or a table
                    block(left + 2, y + 1.25, across - 4, 0.08, lines - 6, lines, pale(ink, 0.5))
                    lines -= 8
                while lines > foot + 1.5:
                    block(left + 1.6, y + 1.25, across - 3.2 - random.uniform(0, across * 0.4), 0.08, lines - 0.5, lines, PRINT)
                    lines -= 1.8

    def _hose_box(self, thing: Fixture) -> None:
        """A red steel box: the alarm's lamp, bell and button over the
        door to the hose."""
        x, y, width, depth = thing.rect
        block = self.solid.block
        low, high = HOSE_BOX
        split = high - 17
        block(x, y, width, depth - 0.5, low, high, HOSE_DARK)
        for bottom, top in ((low + 0.8, split - 0.4), (split + 0.4, high - 0.8)):
            block(x + 0.8, y + depth - 0.5, width - 1.6, 0.5, bottom, top, HOSE)
        face = y + depth
        self._write(thing.label, x + width / 2, face + 0.15, split - 13, 8, WHITE, NORTH)
        block(x + width - 4.5, face, 1.4, 1, 30, 38, METAL)  # the handle
        block(x + 5, face, width - 10, 0.1, low + 5, low + 13, HOSE_DARK)  # the slits
        for slit in range(3):
            block(x + 6, face + 0.1, width - 12, 0.1, low + 6.2 + 2.4 * slit, low + 7.2 + 2.4 * slit, HOSE)
        middle = split + 8.5
        for across, radius, out, color in ((8, 3.4, 2.2, ALARM), (19, 4.2, 1.0, METAL), (29, 2.4, 0.6, WHITE)):
            self._stud(x + across, face, middle, radius, out, color)
        self._stud(x + 29, face + 0.6, middle, 1.3, 0.5, ALARM)

    def _stud(self, x: float, y: float, height: float, radius: float, out: float, color: Rgb) -> None:
        """Round, standing out from the wall, a little narrower at its face."""
        points = [(cos(pi * side / 8), sin(pi * side / 8)) for side in range(16)]
        at = self.solid.at
        rim = [at(x + radius * c, y, height + radius * s) for c, s in points]
        face = [at(x + radius * 0.8 * c, y + out, height + radius * 0.8 * s) for c, s in points]
        self.solid.flat(face, color)
        for side in range(16):
            after = (side + 1) % 16
            self.solid.flat([rim[side], rim[after], face[after], face[side]], color)

    # --- on the ceiling -------------------------------------------------------

    def _lamp(self, thing: Fixture) -> None:
        """One tube along the hallway under a white shade, as the classes'
        but flat on the ceiling."""
        x, y, width, depth = thing.rect
        middle = y + depth / 2
        self.overhead.block(x, middle - 2, width, 4, CEILING - 4, CEILING - 0.05, LAMP)
        for way in (-1, 1):
            self.overhead.sheet(
                [(x, middle + 2 * way, CEILING - 1), (x + width, middle + 2 * way, CEILING - 1),
                 (x + width, middle + way * depth / 2, CEILING - 5), (x, middle + way * depth / 2, CEILING - 5)],
                LAMP,
            )
        self.glow.block(x + 2, middle - 1, width - 4, 2, CEILING - 6.2, CEILING - 4.2, GLOW)
        for end in (x, x + width - 2):
            self.overhead.block(end, middle - 1.8, 2, 3.6, CEILING - 6.6, CEILING - 4, METAL)


_THINGS = {
    "class_sign": Hallway._class_sign,
    "mens_sign": Hallway._restroom_sign,
    "womens_sign": Hallway._restroom_sign,
    "hallway_notices": Hallway._notice_board,
    "hose_box": Hallway._hose_box,
    "hallway_lamp": Hallway._lamp,
}
