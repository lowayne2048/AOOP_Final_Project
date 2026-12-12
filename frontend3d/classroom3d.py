"""M1c-2: what a classroom looks like, up close: its desks, chairs,
blackboard, teacher's desk, lockers and windows in place of the plain boxes
floor_plan's fixtures are (what is in the way stays theirs), and what is
only seen: curtains, the big notice board over the lockers, lamps, a clock
and a loudspeaker.

Each classroom has its own books, bags, notices and door angles, the same
every time. Colors are for the time being (M1c-5 settles them all).

Sizes here are in map px (2 cm), heights over the floor. The blackboard is
on the right (map +x): whoever sits looks that way, the windows to the
outside on their left (the map's top), the lockers behind them.
"""

from __future__ import annotations

from math import cos, pi, sin
from random import Random

from panda3d.core import BitMask32, NodePath, TextNode

from floor_plan import CEILING, CLASSROOM_DOOR, DOOR_LEAF, WALL, WINDOW_WIDTH, DoorLeaf, FloorPlan
from frontend3d.geometry import Mesh, Rgb
from frontend3d.lighting3d import SHADOW_CAMERA_BIT
from frontend3d.world3d import PX_PER_M, floor_height, to_world
from map_data import FP_FIXTURE_HEIGHTS, Fixture, RectData

# The fixtures this draws itself.
REPLACED = frozenset(
    {
        "desk", "chair", "blackboard", "teacher_desk", "cabinet", "classroom_door",
        "window_mullion", "window_transom", "door_mullion",
    }
)
# Not seen by the ceiling's light, or the lamps would cast shadows under them.
NO_SHADOW = BitMask32.bit(SHADOW_CAMERA_BIT)

WOOD, WOOD_EDGE = (206, 164, 106), (160, 118, 70)
STEEL, STEEL_DARK = (158, 168, 182), (122, 132, 148)
RUBBER: Rgb = (62, 64, 70)
BOARD: Rgb = (44, 88, 70)
ALUMINIUM: Rgb = (196, 202, 208)
CHALKS: tuple[Rgb, ...] = ((246, 246, 242), (246, 246, 242), (240, 214, 110), (236, 160, 160))
PODIUM, PODIUM_DARK = (190, 148, 98), (150, 112, 72)
LOCKER, LOCKER_DOOR, LOCKER_GAP = (172, 182, 192), (188, 198, 208), (112, 120, 132)
DOOR, DOOR_EDGE, DOOR_FRAME = (150, 182, 198), (120, 150, 168), (108, 134, 152)
FELT: Rgb = (116, 148, 116)
CURTAIN, CURTAIN_FOLD = (232, 224, 204), (210, 200, 178)
LAMP: Rgb = (236, 238, 240)
GLOW: Rgb = (255, 255, 248)
PAPER: Rgb = (248, 248, 244)
INKS: tuple[Rgb, ...] = ((214, 110, 96), (96, 142, 196), (226, 182, 84), (116, 168, 112), (150, 124, 182))
BAGS: tuple[Rgb, ...] = ((52, 66, 104), (64, 68, 76), (112, 62, 60), (60, 92, 88))
# Pale ones, no green (the user).
BOOKS: tuple[Rgb, ...] = ((172, 204, 232), (196, 218, 238), (238, 228, 204), (238, 202, 200), (208, 202, 232))
RULED, MARGIN = (176, 202, 226), (232, 168, 166)
PRINT: Rgb = (150, 154, 162)

DESK_TOP = FP_FIXTURE_HEIGHTS["desk"][1]  # 0.76 m
SEAT = FP_FIXTURE_HEIGHTS["chair"][1]  # 0.45 m
LOCKER_ROWS, LOCKER_COLUMNS = 3, 12  # one each for 36 desks
NOTICE_HEIGHTS = (66, 128)  # over the lockers, 1.2 m high
NOTICE_LENGTH = 6 * PX_PER_M
# Hung from the 3.2 m ceiling on two rods: the tubes 2.8 m up, over the
# blackboard's top and the clock for whoever sits at the back.
LAMP_LENGTH, LAMP_WIDTH = 62, 14  # 1.2 m tubes
LAMP_LOW, LAMP_HIGH = 139, 145
# The blackboard's own lamps: across the room, between the teacher's desk
# and the first row; the class's in the room behind them, lengthways.
BOARD_LAMP = 82  # px from the blackboard's wall
BOARD_LAMPS = (-52, 52)  # from the room's middle
CLASS_LAMPS = (22, 108)  # the px kept clear at the lockers', at the front


def classroom_of(plan: FloorPlan, rect: RectData) -> int | None:
    """Which classroom (1 to 6) a fixture is in, its own windows' too."""
    x, y, width, depth = rect
    for number, (left, top, room_width, room_depth) in enumerate(plan.classrooms, 1):
        if left <= x and x + width <= left + room_width:
            if top - WALL <= y and y + depth <= top + room_depth + WALL:
                return number
    return None


def drawn_here(plan: FloorPlan, kind: str, rect: RectData) -> bool:
    """Whether this draws the fixture (so no box of it is drawn)."""
    return kind in REPLACED and classroom_of(plan, rect) is not None


def build_classrooms(plan: FloorPlan) -> list[NodePath]:
    return [Classroom(plan, number).node for number in range(1, len(plan.classrooms) + 1)]


class _Shapes(Mesh):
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


class Classroom:
    """One classroom's look as a node (``node``): solid things, the lamps'
    tubes (unlit), the window panes (seen through) and the writing."""

    def __init__(self, plan: FloorPlan, number: int) -> None:
        self.plan = plan
        self.number = number
        self.room = plan.classrooms[number - 1]
        base = floor_height(plan.floor)
        self.base = base
        self.random = Random(f"classroom {plan.floor} {number}")
        self.solid = _Shapes("furniture", base)
        self.overhead = _Shapes("lamps", base)
        self.glow = _Shapes("tubes", base)
        self.glass = _Shapes("panes", base)
        self.node = NodePath(f"classroom {plan.floor}-{number}")
        self.writing = self.node.attachNewNode("writing")
        windows = []
        for fixture in plan.map.fixtures:
            if classroom_of(plan, fixture.rect) != number:
                continue
            if fixture.kind == "window_sill":
                windows.append(fixture)
            draw = _FIXTURES.get(fixture.kind)
            if draw is not None:
                draw(self, *fixture.rect)
        for window in windows:
            self._window(window, vent_open=window is windows[-2])
        for fixture in plan.map.scenery:
            if fixture.kind == "door_mullion" and classroom_of(plan, fixture.rect) == number:
                self._doorway(fixture.rect)
        for leaf in plan.door_leaves[2 * number - 2 : 2 * number]:
            self._door(leaf)
        self._notice_board()
        self._lamps()
        self._clock_and_speaker()
        self.node.attachNewNode(self.solid.node())
        lamps = self.node.attachNewNode("overhead")
        lamps.attachNewNode(self.overhead.node())
        _plain(lamps.attachNewNode(self.glow.node()))
        lamps.hide(NO_SHADOW)
        panes = self.node.attachNewNode(self.glass.node())
        _plain(panes)
        panes.setTransparency(1)
        panes.setAlphaScale(0.16)
        panes.setDepthWrite(False)
        panes.hide(NO_SHADOW)
        _plain(self.writing)
        self.writing.flattenStrong()

    # --- what is in the way (floor_plan's fixtures) ---------------------------

    def _desk(self, x: float, y: float, width: float, depth: float) -> None:
        """A wooden top on a steel tray, open towards the chair (the left),
        on four legs; a bag on the hook or books on it, now and then."""
        block, top = self.solid.block, DESK_TOP
        block(x, y, width, depth, top - 1.6, top - 0.4, WOOD_EDGE)
        block(x, y, width, depth, top - 0.4, top, WOOD)
        tray = (x + 1.5, y + 2, width - 3, depth - 4)
        low, high = top - 8, top - 1.6
        block(tray[0], tray[1], tray[2], tray[3], low, low + 0.5, STEEL_DARK)
        block(tray[0], tray[1], tray[2], 0.5, low, high, STEEL)
        block(tray[0], tray[1] + tray[3] - 0.5, tray[2], 0.5, low, high, STEEL)
        block(tray[0] + tray[2] - 0.5, tray[1], 0.5, tray[3], low, high, STEEL)
        for side in (y + 1, y + depth - 2.4):
            for leg in (x + 1, x + width - 2.4):
                block(leg, side, 1.4, 1.4, 0.8, low, STEEL)
                block(leg - 0.1, side - 0.1, 1.6, 1.6, 0, 0.8, RUBBER)
            block(x + 2.4, side + 0.2, width - 4.8, 1, 4, 5, STEEL)  # a bar between the legs
        block(x + width - 2.2, y + 2.4, 1, depth - 4.8, 4, 5, STEEL)
        random = self.random
        chance = random.random()
        if chance < 0.28:  # a bag hung on its side
            side = y + depth if random.random() < 0.6 else y - 4.5
            bag_x, color = x + 4, random.choice(BAGS)
            block(bag_x, side, 13, 4.5, 9, 25, color)
            block(bag_x + 1.5, side + 0.5, 10, 3.5, 25, 26.5, color)
            block(bag_x + 5, side + 1.8, 3, 0.8, 26.5, 31, RUBBER)
        chance = random.random()  # what is on it
        if chance < 0.14:  # piled up, two or three side by side
            piles = random.choice((2, 2, 3))
            for pile in range(piles):
                at = x + width - 13.5 - random.uniform(0, 3)
                self._pile(at, y + 0.6 + pile * (depth - 0.4) / piles, top, random.randint(3, 8), 1.0 if piles == 2 else 0.9)
            if random.random() < 0.5:  # and one in front of the chair
                self._book(x + 0.6, y + random.uniform(4, 14), 7.4, 9.5, top, 0.8)
        elif chance < 0.30:  # one or two, shut
            self._pile(x + random.uniform(5, 8), y + random.uniform(5, 14), top, random.choice((1, 1, 2)), 1.0)
        elif chance < 0.48:
            self._open_book(x + random.uniform(4, 8), y + random.uniform(4, 8), top, ruled=False)
        elif chance < 0.72:
            at, across = x + random.uniform(4, 8), y + random.uniform(3, 7)
            self._open_book(at, across, top, ruled=True)
            block(at + 2, across + 20.4, 7, 0.5, top, top + 0.5, random.choice(INKS))  # a pen

        # In the tray, seen from the chair: nothing, or books in one or two
        # piles, pushed in more or less.
        if random.random() < 0.65:
            for side in random.choice(((0,), (1,), (0, 1), (0, 1))):
                at, height = tray[0] + random.uniform(0.2, 3), low + 0.5
                for _ in range(random.randint(1, 5)):
                    thick = random.uniform(0.6, 1.05)
                    self._book(at + random.uniform(0, 1.2), tray[1] + 1.2 + 12 * side + random.uniform(0, 1.6),
                               12.5, 9.2, height, thick)
                    height += thick

    def _pile(self, x: float, y: float, low: float, count: int, size: float) -> None:
        """Books one on the other, none quite in line."""
        random = self.random
        for _ in range(count):
            thick = random.uniform(0.7, 1.5)
            self._book(x + random.uniform(0, 1), y + random.uniform(0, 1), 12.5 * size, 9.5 * size, low, thick)
            low += thick

    def _book(self, x: float, y: float, deep: float, wide: float, low: float, thick: float) -> None:
        """Shut, lying flat, its back to the right of the chair's side: the
        pages white between the covers."""
        block, color = self.solid.block, self.random.choice(BOOKS)
        cover = 0.14
        block(x, y, deep, wide, low, low + cover, color)
        block(x, y, deep, wide, low + thick - cover, low + thick, color)
        block(x + 0.3, y + 0.3, deep - 0.6, wide - 0.5, low + cover, low + thick - cover, PAPER)
        block(x, y + wide - 0.25, deep, 0.25, low + cover, low + thick - cover, color)

    def _open_book(self, x: float, y: float, top: float, ruled: bool) -> None:
        """Open flat, read from the left (the chair): two pages either side
        of the fold; a textbook's print and pictures, or a ruled notebook."""
        block, ink, random = self.solid.block, self.solid.ink, self.random
        deep, wide = 12.5, 9.2
        block(x - 0.3, y - 0.3, deep + 0.6, 2 * wide + 0.6, top, top + 0.3, random.choice(BOOKS))  # the cover
        for page in (y, y + wide):
            block(x, page + 0.1, deep, wide - 0.2, top + 0.3, top + 0.8, PAPER)
            face = top + 0.84
            if ruled:
                ink(x, page + 1.6, deep, 0.2, face, MARGIN)
                for line in range(8):
                    ink(x + 1.2 + 1.35 * line, page + 0.4, 0.22, wide - 0.8, face, RULED)
                continue
            picture = random.random() < 0.6
            if picture:
                low = x + (1 if random.random() < 0.5 else 6.6)
                ink(low, page + 1, 4.8, wide - 2, face, _pale(random.choice(INKS), 0.45))
            for line in range(8):
                at = x + 1.1 + 1.35 * line
                if not (picture and low - 0.6 < at < low + 5):
                    ink(at, page + 1 + random.uniform(0, 1.5), 0.45, wide - 3.5, face, PRINT)
        ink(x, y + wide - 0.15, deep, 0.3, top + 0.84, PRINT)  # the fold

    def _chair(self, x: float, y: float, width: float, depth: float) -> None:
        """A wooden seat and back on a tubular frame; its back on the left."""
        block = self.solid.block
        block(x + 1, y + 0.8, width - 1.5, depth - 1.6, SEAT - 1, SEAT, WOOD)
        block(x + 1.2, y + 1, width - 1.9, depth - 2, SEAT - 1.3, SEAT - 1, WOOD_EDGE)
        for side in (y + 0.6, y + depth - 1.8):
            block(x, side, 1.2, 1.2, 0.7, 42, STEEL)  # up past the seat: the back's
            block(x + width - 1.8, side, 1.2, 1.2, 0.7, SEAT - 1.3, STEEL)
            for leg in (x - 0.1, x + width - 1.9):
                block(leg, side - 0.1, 1.4, 1.4, 0, 0.7, RUBBER)
            block(x + 1.2, side + 0.2, width - 3, 0.8, 5, 5.8, STEEL)
        block(x, y + 1.8, 1.2, depth - 3.6, 41, 42, STEEL)
        block(x + 1.2, y + 1.2, 0.8, depth - 2.4, 31.5, 40.5, WOOD)

    def _blackboard(self, x: float, y: float, width: float, depth: float) -> None:
        """In an aluminium frame, a tray for the chalk along its foot, the
        date down its right side."""
        block = self.solid.block
        low, high = FP_FIXTURE_HEIGHTS["blackboard"]
        face = x + width
        block(face - 1.4, y, 1.4, depth, low, high, BOARD)
        for at, size in ((y - 1.5, 1.5), (y + depth, 1.5), (y + depth / 2 - 0.3, 0.6)):
            block(face - 2, at, 2, size, low - 1.5, high + 1.5, ALUMINIUM)
        block(face - 2, y, 2, depth, high, high + 1.5, ALUMINIUM)
        block(face - 6, y - 1.5, 6, depth + 3, low - 1.5, low - 0.5, ALUMINIUM)
        block(face - 6, y - 1.5, 0.6, depth + 3, low - 0.5, low + 0.4, ALUMINIUM)
        for at in (y + 52, y + 60, y + 148):  # dusters: felt under wood
            block(face - 4.6, at, 2.6, 6, low - 0.5, low + 0.6, (84, 96, 120))
            block(face - 4.6, at, 2.6, 6, low + 0.6, low + 1.6, WOOD)
        for index, color in enumerate(CHALKS):
            block(face - 4, y + 88 + 5 * index, 0.5, 3.6, low - 0.5, low, color)
        for text, height in (("月", 97), ("日", 88), ("值", 74), ("日", 68), ("生", 62)):
            self._write(text, face - 1.6, y + depth - 10, height, 5, (226, 234, 228), east=True)

    def _teacher_desk(self, x: float, y: float, width: float, depth: float) -> None:
        """A podium: a slab over a closed front, open at the teacher's side."""
        block = self.solid.block
        top = FP_FIXTURE_HEIGHTS["teacher_desk"][1]
        block(x - 1, y - 1, width + 2, depth + 2, top - 2, top, PODIUM)
        block(x + 1, y + 1, 1.5, depth - 2, 0, top - 2, PODIUM)
        for side in (y + 1, y + depth - 2.5):
            block(x + 2.5, side, width - 4, 1.5, 0, top - 2, PODIUM)
        block(x + 2.5, y + 2.5, width - 4, depth - 5, 22, 23.5, PODIUM_DARK)
        block(x + 0.6, y + 5, 0.4, depth - 10, 8, top - 8, PODIUM_DARK)
        block(x + 8, y + 8, 14, 10, top, top + 1.4, BOOKS[1])
        block(x + 9, y + 9, 13, 9.5, top + 1.4, top + 2.4, PAPER)
        block(x + 12, y + 34, 6, 9, top, top + 3, (222, 206, 160))  # the chalk box

    def _lockers(self, x: float, y: float, width: float, depth: float) -> None:
        """Steel lockers (the user), three high, one for each desk: a door
        with slits, a number and a handle on each."""
        block = self.solid.block
        top = FP_FIXTURE_HEIGHTS["cabinet"][1]
        kick, edge, gap = 4.0, 1.0, 0.5
        front = x + width - 0.8
        block(x, y, width - 2.5, depth, 0, kick, LOCKER_GAP)
        block(x, y, width - 1.2, depth, kick, top - edge, LOCKER_GAP)  # dark between the doors
        block(x, y, width, depth, top - edge, top, LOCKER)
        for side in (y, y + depth - edge):
            block(x, side, width, edge, 0, top - edge, LOCKER)
        wide = (depth - 2 * edge) / LOCKER_COLUMNS
        tall = (top - edge - kick) / LOCKER_ROWS
        for level in range(LOCKER_ROWS):
            for column in range(LOCKER_COLUMNS):
                low, left = kick + tall * level + gap / 2, y + edge + wide * column + gap / 2
                across, up = wide - gap, tall - gap
                block(front - 1, left, 1.4, across, low, low + up, LOCKER_DOOR)
                face = front + 0.4
                for slit in range(3):
                    block(face, left + across * 0.3, 0.06, across * 0.4, low + up - 2.6 - 1.4 * slit,
                          low + up - 2.0 - 1.4 * slit, LOCKER_GAP)
                block(face, left + 2.5, 0.35, 1.2, low + up * 0.30, low + up * 0.52, STEEL_DARK)  # the handle
                block(face, left + across / 2 - 3, 0.08, 6, low + up * 0.30, low + up * 0.52, PAPER)
                # Numbered from the top left for whoever faces them (the map's
                # up, the smaller y, is on their right).
                number = (LOCKER_ROWS - 1 - level) * LOCKER_COLUMNS + LOCKER_COLUMNS - column
                self._write(str(number), face + 0.14, left + across / 2, low + up * 0.34, 2.8, (70, 76, 88), east=False)

    def _door(self, leaf: DoorLeaf) -> None:
        """Steel, open into the room: glass in two panes from a little over
        the handle to the top (the user: a small one looks like a prison's),
        a panel below, a kick plate, a round handle on both sides."""
        solid, glass = self.solid, self.glass
        started = len(solid.rows), len(glass.rows)
        low, high = FP_FIXTURE_HEIGHTS["classroom_door"]
        hinge_x, hinge_y = leaf.hinge
        # Drawn square to the wall, then turned round its hinge. ``x``: its
        # left side, the thickness towards the corner.
        x = hinge_x - (DOOR_LEAF if leaf.swing > 0 else 0)
        near, far = hinge_y - 1.5, hinge_y - CLASSROOM_DOOR + 2  # the hinges' side, the handle's
        stile, rails = 4.0, ((low, 50.0), (82.0, 85.0), (high - 4.0, high))

        def block(start: float, end: float, bottom: float, top: float, color: Rgb, out: float = 0.0) -> None:
            """From ``start`` to ``end`` (y), standing ``out`` on both sides."""
            solid.block(x - out, start, DOOR_LEAF + 2 * out, end - start, bottom, top, color)

        for start in (far, near - stile):
            block(start, start + stile, low, high, DOOR)
        for bottom, top in rails:
            block(far + stile, near - stile, bottom, top, DOOR)
        block(far + 5, near - 5, 17, 45, DOOR_EDGE, 0.15)  # the panel
        block(far + 1, near - 1, low + 0.5, 12, STEEL, 0.2)
        middle = x + DOOR_LEAF / 2
        for (_, bottom), (top, _) in zip(rails, rails[1:]):
            for start in (far + stile, near - stile - 0.8):
                block(start, start + 0.8, bottom, top, DOOR_EDGE, 0.2)
            for at in (bottom, top - 0.8):
                block(far + stile, near - stile, at, at + 0.8, DOOR_EDGE, 0.2)
            self._pane(lambda run, off, height: (middle + off, run, height), far + stile, near - stile, bottom, top)
        block(far + 0.8, far + 3.6, 44, 49, STEEL, 0.3)
        block(far + 1.8, far + 2.6, 46, 47, STEEL_DARK, 1.6)
        block(far + 1.1, far + 3.3, 45.4, 47.6, STEEL, 2.4)
        for hinge in (18, 60, 102):
            block(near - 1.2, near, hinge, hinge + 5, STEEL_DARK, 0.3)
        pivot = solid.at(hinge_x, hinge_y, 0)
        for mesh, first in zip((solid, glass), started):
            mesh.turn(first, pivot, leaf.swing * (leaf.angle - 90))

    # --- the windows ----------------------------------------------------------

    def _window(self, sill: Fixture, vent_open: bool = False) -> None:
        """Four panes sliding in two tracks under a thick bar; over it the
        vent, two panes sliding the same way in frames as thick (the user);
        curtains tied back on both sides."""
        x, y, width, depth = sill.rect
        block = self.solid.block
        low, high = FP_FIXTURE_HEIGHTS["window_mullion"]
        bar_low, bar_high = FP_FIXTURE_HEIGHTS["window_transom"][0] - 2, FP_FIXTURE_HEIGHTS["window_transom"][1] + 1
        middle = y + depth / 2
        for at in (x, x + width - 2):
            block(at, middle - 3, 2, 6, low, high, ALUMINIUM)
        for bottom, top in ((low, low + 1.6), (bar_low, bar_high), (high - 1.6, high)):
            block(x, middle - 3, width, 6, bottom, top, ALUMINIUM)
        pane = (width - 4) / 4
        for index in range(4):
            track = middle - 1.8 if index in (0, 3) else middle + 0.4
            left = x + 2 + pane * index - (1 if index in (1, 3) else 0)
            self._sash(left, track, pane + 1, low + 1.6, bar_low)
        self._vent(x + 2, middle, width - 4, bar_high, high - 1.6, vent_open)
        outside = y < self.room[1]
        self._curtains(x, self.room[1] if outside else self.room[1] + self.room[3], 1 if outside else -1)

    def _vent(self, x: float, middle: float, width: float, low: float, high: float, opened: bool = False) -> None:
        """Two panes in two tracks, one over the other where they meet; or
        one slid partly behind the other."""
        half = width / 2
        self._sash(x, middle - 1.8, half + 1, low, high)
        self._sash(x + half - 1 - (half * 0.4 if opened else 0), middle + 0.4, half + 1, low, high)

    def _doorway(self, mullion: RectData) -> None:
        """The steel frame round a doorway, standing out from both faces of
        the wall, and over the bar the vent, as the windows'."""
        low, high = FP_FIXTURE_HEIGHTS["door_mullion"]
        x = mullion[0] + mullion[2] / 2 - CLASSROOM_DOOR / 2
        middle = mullion[1] + mullion[3] / 2
        wall_y, deep = middle - WALL / 2 - 1, WALL + 2
        block = self.solid.block
        for at in (x - 3, x + CLASSROOM_DOOR - 1.5):
            block(at, wall_y, 4.5, deep, 0, high + 3, DOOR_FRAME)
        for bottom, top in ((low - 6, low + 0.5), (high - 1.5, high + 3)):
            block(x + 1.5, wall_y, CLASSROOM_DOOR - 3, deep, bottom, top, DOOR_FRAME)
        self._vent(x + 1.5, middle, CLASSROOM_DOOR - 3, low + 0.5, high - 1.5)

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
        sheet([at(left, 0, bottom), at(right, 0, bottom), at(right, 0, top), at(left, 0, top)], (214, 234, 246))
        lean = min(right - left, (top - bottom) * 0.5) * 0.45
        for start, wide in ((0.18, 0.16), (0.42, 0.07)):
            foot = left + (right - left - lean) * start
            across = (right - left - lean) * wide
            sheet([at(foot, 0.1, bottom), at(foot + across, 0.1, bottom),
                   at(foot + across + lean, 0.1, top), at(foot + lean, 0.1, top)], (255, 255, 255))

    def _curtains(self, x: float, wall_y: float, into: int) -> None:
        """Gathered at both sides of the window at ``x``, tied at the waist,
        hung from a rail along the wall at ``wall_y`` (the room is on the
        side ``into``: 1 down the map, -1 up)."""
        rail = 150
        self.solid.block(x - 10, wall_y + 3.1 * into - 0.5, WINDOW_WIDTH + 20, 1, rail, rail + 1, STEEL)
        shape = ((rail, 1.0), (128, 0.97), (106, 0.82), (88, 0.50), (82, 0.36), (76, 0.50), (58, 0.66), (40, 0.70))
        folds, full = 14, 24.0
        for outer, way in ((x - 10, 1), (x + WINDOW_WIDTH + 10, -1)):
            rows = []
            for height, share in shape:
                rows.append([
                    (outer + way * full * share * fold / folds,
                     wall_y + 3.1 * into + (1.5 if fold % 2 else -1.5) * (0.55 + 0.45 * share), height)
                    for fold in range(folds + 1)
                ])
            for upper, lower in zip(rows, rows[1:]):
                for fold in range(folds):
                    self.solid.sheet([lower[fold], lower[fold + 1], upper[fold + 1], upper[fold]],
                                     CURTAIN if fold % 2 else CURTAIN_FOLD)
            tie = full * 0.40
            self.solid.block(outer if way > 0 else outer - tie, wall_y + 3.1 * into - 2.5, tie, 5, 80.5, 83.5, WOOD_EDGE)

    # --- what is only seen ----------------------------------------------------

    def _notice_board(self) -> None:
        """Over the lockers: a title, papers pinned up in three groups."""
        x, top, _, _ = self.room
        block, random = self.solid.block, self.random
        (cabinet,) = [f.rect for f in self.plan.map.fixtures
                      if f.kind == "cabinet" and classroom_of(self.plan, f.rect) == self.number]
        start = cabinet[1] + (cabinet[3] - NOTICE_LENGTH) / 2
        low, high = NOTICE_HEIGHTS
        block(x, start, 1, NOTICE_LENGTH, low, high, FELT)
        for at in (start - 1.6, start + NOTICE_LENGTH):
            block(x, at, 1.8, 1.6, low - 1.6, high + 1.6, WOOD_EDGE)
        for at in (low - 1.6, high):
            block(x, start, 1.8, NOTICE_LENGTH, at, at + 1.6, WOOD_EDGE)
        # Seen from the room (looking left on the map) the board's left end
        # is at the larger y.
        left = start + NOTICE_LENGTH
        title = f"{'一二三'[self.plan.floor - 1]}年{'一二三四五六'[self.number - 1]}班　學習園地"
        self._write(title, x + 1.3, start + NOTICE_LENGTH / 2, high - 12, 9, (252, 248, 226), east=False)

        def paper(across: float, bottom: float, wide: float, tall: float, color: Rgb = PAPER) -> None:
            """``across``: from the board's left end."""
            y = left - across - wide
            block(x + 1, y, 0.25, wide, bottom, bottom + tall, color)
            block(x + 1.25, y + wide / 2 - 0.5, 0.4, 1, bottom + tall - 1.4, bottom + tall - 0.4, INKS[0])

        def lines(across: float, bottom: float, wide: float, tall: float, ink: Rgb) -> None:
            y = left - across - wide
            block(x + 1.25, y + 1.2, 0.1, wide - 2.4, bottom + tall - 4.4, bottom + tall - 2.4, ink)
            at = bottom + tall - 6.4
            while at > bottom + 1.4:
                short = random.uniform(0, wide * 0.4)
                block(x + 1.25, y + 1.2 + short, 0.1, wide - 2.4 - short, at, at + 0.5, (130, 134, 142))
                at -= 1.7

        # Left: notices. Middle: the timetable. Right: the class's pictures.
        for column in range(5):
            for row in range(2):
                wide, tall = (14.8, 21) if (column + row) % 3 else (21, 14.8)
                across = 6 + column * 22 + (22 - wide) / 2
                bottom = low + 2.5 + row * 23 + random.uniform(-0.6, 0.6)
                paper(across, bottom, wide, tall)
                lines(across, bottom, wide, tall, random.choice(INKS))
        across, bottom, wide, tall = 124, low + 5, 52, 38
        paper(across, bottom, wide, tall)
        y = left - across - wide
        for day in range(5):
            for lesson in range(7):
                cell = (wide - 8) / 5
                block(x + 1.25, y + 2 + cell * day, 0.1, cell - 0.7, bottom + 2 + 4.3 * lesson,
                      bottom + 5.6 + 4.3 * lesson, _pale(random.choice(INKS)))
        block(x + 1.25, y + 2, 0.1, wide - 4, bottom + tall - 5, bottom + tall - 2.6, INKS[1])
        for column in range(5):
            for row in range(2):
                across, bottom = 184 + column * 22.4, low + 3 + row * 22.5
                paper(across, bottom, 20, 19)
                self._picture(x + 1.25, left - across - 19, bottom + 1, 18, 17)

    def _picture(self, x: float, y: float, low: float, wide: float, tall: float) -> None:
        """A child's drawing: sky, a hill, a sun, a house."""
        block, random = self.solid.block, self.random
        block(x, y, 0.1, wide, low, low + tall, _pale(INKS[1]))
        block(x + 0.1, y, 0.05, wide, low, low + tall * random.uniform(0.25, 0.4), _pale(INKS[3], 0.3))
        sun = random.uniform(1, wide - 5)
        block(x + 0.1, y + sun, 0.05, 3.4, low + tall - 5, low + tall - 1.6, INKS[2])
        house, color = random.uniform(2, wide - 9), random.choice(INKS)
        block(x + 0.15, y + house, 0.05, 6.5, low + 3, low + 8.5, color)
        block(x + 0.2, y + house + 2.2, 0.05, 2, low + 3, low + 6, PAPER)

    def _lamps(self) -> None:
        """Double tubes under white shades, hung from the ceiling: the
        class's lengthways, three rows of three; two across the room for the
        blackboard, their shades open towards it."""
        x, y, width, depth = self.room
        clear_back, clear_front = CLASS_LAMPS
        zone = width - clear_back - clear_front
        for row in range(3):
            for column in range(3):
                middle = (x + clear_back + zone * (column + 0.5) / 3, y + depth * (row + 0.5) / 3)
                self._lamp(*middle, along=True)
        for offset in BOARD_LAMPS:
            self._lamp(x + width - BOARD_LAMP, y + depth / 2 + offset, along=False)

    def _lamp(self, x: float, y: float, along: bool) -> None:
        """One lamp round (``x``, ``y``), its tubes ``along`` the map's x or
        its y (the blackboard's: the shade higher on the board's side)."""
        half, side = LAMP_LENGTH / 2, LAMP_WIDTH / 2

        def put(mesh, run: float, length: float, off: float, wide: float, low: float, high: float, color: Rgb) -> None:
            if along:
                mesh.block(x + run, y + off, length, wide, low, high, color)
            else:
                mesh.block(x + off, y + run, wide, length, low, high, color)

        for run in (-half * 0.6, half * 0.6):  # the rods
            put(self.overhead, run - 0.4, 0.8, -0.4, 0.8, LAMP_HIGH, CEILING - 1, STEEL)
            put(self.overhead, run - 1.6, 3.2, -1.6, 3.2, CEILING - 1, CEILING - 0.05, STEEL)
        put(self.overhead, -half, 2 * half, -2.5, 5, LAMP_HIGH - 2, LAMP_HIGH, LAMP)
        # The shade: from the box out and down to both sides.
        for way in (-1, 1):
            foot = LAMP_LOW + 1 if along or way < 0 else LAMP_HIGH - 2.5
            corners = [(-half, 2.5 * way, LAMP_HIGH - 1), (half, 2.5 * way, LAMP_HIGH - 1),
                       (half, side * way, foot), (-half, side * way, foot)]
            self.overhead.sheet(
                [(x + run, y + off, height) if along else (x + off, y + run, height) for run, off, height in corners],
                LAMP,
            )
        for off in (-3.8, 2.0):
            put(self.glow, -half + 2, 2 * half - 4, off, 1.8, LAMP_LOW + 1, LAMP_LOW + 2.8, GLOW)
        for run in (-half, half - 2):
            put(self.overhead, run, 2, -4.4, 8.8, LAMP_LOW + 0.6, LAMP_HIGH - 2, STEEL)

    def _clock_and_speaker(self) -> None:
        """Over the blackboard: ten past ten."""
        x, y, width, depth = self.room
        wall, middle, height, radius = x + width, y + depth / 2, 126, 8
        sides = 24

        def disc(at: float, reach: float, color: Rgb) -> None:
            ring = [(at, middle + reach * cos(2 * pi * k / sides), height + reach * sin(2 * pi * k / sides))
                    for k in range(sides)]
            self.solid.sheet(ring, color)

        for step in range(sides):  # its rim
            a, b = 2 * pi * step / sides, 2 * pi * (step + 1) / sides
            self.solid.sheet([(at, middle + radius * cos(angle), height + radius * sin(angle))
                              for at, angle in ((wall, a), (wall, b), (wall - 2, b), (wall - 2, a))], RUBBER)
        disc(wall - 1.6, radius, PAPER)
        for hour in range(12):
            angle = 2 * pi * hour / 12
            self.solid.block(wall - 1.8, middle + 6.4 * sin(angle) - 0.35, 0.15, 0.7,
                             height + 6.4 * cos(angle) - 0.35, height + 6.4 * cos(angle) + 0.35, RUBBER)
        # (Clockwise for whoever faces it: the map's down, +y, is their right.)
        for turn, reach, thick in (((10 + 1 / 6) / 12, 4.0, 0.5), (1 / 6, 6.2, 0.35)):
            dy, dz = sin(2 * pi * turn), cos(2 * pi * turn)
            self.solid.sheet([
                (wall - 1.9, middle + dy * along - dz * side * thick, height + dz * along + dy * side * thick)
                for along, side in ((-1, -1), (reach, -1), (reach, 1), (-1, 1))], RUBBER)
        self.solid.block(wall - 7, middle + 34, 7, 18, 119, 133, (222, 216, 202))
        self.solid.block(wall - 7.3, middle + 36, 0.3, 14, 121, 131, (120, 116, 108))

    def _write(self, text: str, x: float, y: float, height: float, size: float, color: Rgb, east: bool) -> None:
        """``text`` centred at ``y``, its foot at ``height``, ``size`` px
        high, for whoever looks east (the map's right) or west."""
        node = TextNode(text)
        node.setFont(_font())
        node.setAlign(TextNode.ACenter)
        node.setText(text)
        node.setTextColor(*(c / 255 for c in color), 1)
        written = self.writing.attachNewNode(node.generate())
        written.setPos(*to_world(x, y, self.base + height))
        written.setScale(size / PX_PER_M)
        written.setH(-90 if east else 90)


def _plain(node: NodePath) -> None:
    """Its own color, no light on it; no shader either: one made when it is
    first seen held the game up for a tenth of a second."""
    node.setLightOff(1)
    node.setShaderOff(1)


_loaded = None


def _font():
    global _loaded
    if _loaded is None:
        from frontend3d.screen2d import load_font

        _loaded = load_font()
    return _loaded


def _pale(color: Rgb, share: float = 0.55) -> Rgb:
    return tuple(round(c + (255 - c) * share) for c in color)


_FIXTURES = {
    "desk": Classroom._desk,
    "chair": Classroom._chair,
    "blackboard": Classroom._blackboard,
    "teacher_desk": Classroom._teacher_desk,
    "cabinet": Classroom._lockers,
}
