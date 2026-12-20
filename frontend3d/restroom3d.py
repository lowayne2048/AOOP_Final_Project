"""M1c-4: what a restroom looks like, up close, in place of the plain boxes
(what is in the way stays layout_prototypes' V5): the stalls' boards and the
rail over their doors, toilets, urinals, the sinks, tiled walls, windows up
high and a hung ceiling with light panels.

Each thing is drawn as if against the north wall (out from it: the map's
+y) and then turned to the wall it is on. Sizes in map px (2 cm), heights
over the floor. Colors are for the time being (M1c-5).
"""

from __future__ import annotations

from math import atan2, cos, hypot, pi, sin

from panda3d.core import NodePath

from floor_plan import CEILING, VENT_WIDTH, WALL, FloorPlan
from frontend3d.colors3d import (
    GLOW,
    RESTROOM_BOARD as BOARD,
    RESTROOM_BOARD_EDGE as BOARD_EDGE,
    RESTROOM_CEILING_BAR as CEILING_BAR,
    RESTROOM_CEILING_TILE as CEILING_TILE,
    RESTROOM_CHINA as CHINA,
    RESTROOM_CHINA_INSIDE as CHINA_INSIDE,
    RESTROOM_COUNTER as COUNTER,
    RESTROOM_DOORS as DOORS,
    RESTROOM_FLOOR as FLOOR,
    RESTROOM_MIRROR as MIRROR,
    RESTROOM_PAPER as PAPER,
    RESTROOM_SOAP as SOAP,
    RESTROOM_STEEL as STEEL,
    RESTROOM_STEEL_DARK as STEEL_DARK,
    RESTROOM_TILES as TILES,
    RESTROOM_TILE_TRIM as TILE_TRIM,
    RESTROOM_WATER as WATER,
    WALL_COLORS,
    WHITE,
)
from frontend3d.geometry import Rgb, run_steps
from frontend3d.scene3d import (
    DoorView,
    lay_tiles,
    lay_wall_tiles,
    panel_side,
)
from frontend3d.shapes3d import ALUMINIUM, NO_SHADOW, NORTH, Glazed, Shapes, plain, write
from frontend3d.world3d import PX_PER_M, floor_height
from map_data import FP_FIXTURE_HEIGHTS, FP_PARTITION_HEIGHTS, Fixture, MapData, RectData

# The fixtures this draws itself, and the partitions ("partition").
REPLACED = frozenset(
    {
        "stall", "toilet_tank", "sink", "mirror", "faucet", "urinal", "urinal_accessible", "urinal_screen",
        "rail", "closet_door", "partition_foot", "partition",
    }
)

LOW, HIGH = FP_PARTITION_HEIGHTS  # the boards', 0.16 to 2.2 m
RAIL = (HIGH, HIGH + 4)  # along the stalls' fronts, over the doors
DOOR_HEIGHTS = (LOW + 1, HIGH - 5)  # a gap under the rail
TILED = FP_FIXTURE_HEIGHTS["vent_sill"][1] - 2  # up to the windows' sills
HUNG = 145  # the ceiling: 2.9 m, the pipes over it
CEILING_GRID = 30  # 0.6 m
LAMP_TILES = (1, 2)  # a light panel: one tile by two
WINDOW = (FP_FIXTURE_HEIGHTS["vent_sill"][1], FP_FIXTURE_HEIGHTS["vent_lintel"][0])
HEADER = 125  # the entrance's head, 2.5 m


def _inside(room: RectData, rect: RectData) -> bool:
    (left, top, room_width, room_depth), (x, y, width, depth) = room, rect
    return left - 2 <= x and x + width <= left + room_width + 2 and top <= y and y + depth <= top + room_depth


def restroom_of(plan: FloorPlan, rect: RectData) -> int | None:
    """Which restroom (0: the left one) a fixture is in."""
    return next((index for index, room in enumerate(plan.restrooms) if _inside(room, rect)), None)


def drawn_here(plan: FloorPlan, kind: str, rect: RectData) -> bool:
    return kind in REPLACED and restroom_of(plan, rect) is not None


def kind_of(restroom_id: str) -> str:
    return "mens" if restroom_id.startswith("mens") else "womens"


def build_restrooms(plan: FloorPlan) -> list[NodePath]:
    return [Restroom.of(plan, index).node for index in range(len(plan.restrooms))]


def restroom_steps(plan: FloorPlan):
    """B7: build_restrooms a piece at a time (a generator: its value is
    the list)."""
    nodes = []
    for index in range(len(plan.restrooms)):
        nodes.append((yield from Restroom.of_steps(plan, index)).node)
    return nodes


class Restroom(Glazed):
    """One restroom's look as a node (``node``; the stalls' doors move:
    StallDoorView)."""

    @classmethod
    def of(cls, plan: FloorPlan, index: int) -> "Restroom":
        """One of a floor's of the big map."""
        return run_steps(cls.of_steps(plan, index))

    @classmethod
    def of_steps(cls, plan: FloorPlan, index: int):
        """B7: ``of`` a piece at a time (a generator: it yields between
        pieces, its value is the restroom)."""
        restroom = cls.__new__(cls)
        yield from restroom._build(plan.map, plan.restrooms[index], floor_height(plan.floor), CEILING)
        restroom.node.setName(f"restroom {plan.floor}-{restroom.kind}")
        return restroom

    def __init__(self, data: MapData, room: RectData, base: float, ceiling: float) -> None:
        run_steps(self._build(data, room, base, ceiling))

    def _build(self, data: MapData, room: RectData, base: float, ceiling: float):
        self.data, self.room, self.storey_ceiling = data, room, ceiling
        self.solid = Shapes("fittings", base)
        self.tiles = Shapes("wall tiles", base)
        self.floor = Shapes("restroom floor", base)
        self.overhead = Shapes("hung ceiling", base)
        self.glow = Shapes("light panels", base)
        self.glass = Shapes("frosted panes", base)
        self.shine = Shapes("mirror", base)
        mine = [f for f in data.fixtures if _inside(room, f.rect)]
        self.partitions = sorted({p for p in data.partitions if _inside(room, p)})
        self.stalls = [s for s in data.stalls if _inside(room, s.door_rect)]
        self.kind = kind_of(self.stalls[0].restroom_id)
        self.node = NodePath(f"restroom {self.kind}")
        self.writing = self.node.attachNewNode("writing")
        for thing in mine:
            draw = _THINGS.get(thing.kind)
            if draw is not None:
                draw(self, thing)
                yield
        self.faucets = [f.rect for f in mine if f.kind == "faucet"]
        for thing in mine:
            if thing.kind == "sink":
                self._sink(thing.rect)
                yield
        self._boards()
        yield
        for stall in self.stalls:
            self._stall(stall)
            yield
        left, top, width, _ = room
        self.windows = [f.rect for f in data.fixtures if f.kind == "vent_sill" and left <= f.rect[0] < left + width]
        for number, sill in enumerate(self.windows):
            self._window(sill, opened=number == 1)
        for window in (f.rect for f in mine if f.kind == "window"):
            # V5 by itself: no opening in its wall, daylight behind the panes.
            x = window[0] + (window[2] - VENT_WIDTH) / 2
            self._window((x, top - WALL / 2 + 3, VENT_WIDTH, WALL), opened=False)
            (low, high), at = WINDOW, self.shine.at
            self.shine.flat([at(x, top + 0.4, low), at(x + VENT_WIDTH, top + 0.4, low),
                             at(x + VENT_WIDTH, top + 0.4, high), at(x, top + 0.4, high)], WALL_COLORS["sky"])
        yield
        self._walls([f.rect for f in mine if f.kind == "screen_wall"])
        self._ceiling()
        yield
        self.node.attachNewNode((yield from self.solid.node_steps()))
        lay_wall_tiles(self.node.attachNewNode((yield from self.tiles.node_steps())))
        lay_tiles(self.node.attachNewNode((yield from self.floor.node_steps())))
        lamps = self.node.attachNewNode("overhead")
        lamps.attachNewNode((yield from self.overhead.node_steps()))
        plain(lamps.attachNewNode((yield from self.glow.node_steps())))
        lamps.hide(NO_SHADOW)
        plain(self.node.attachNewNode((yield from self.shine.node_steps())))
        panes = self.node.attachNewNode((yield from self.glass.node_steps()))
        plain(panes)
        panes.setTransparency(1)
        panes.setAlphaScale(0.5)
        panes.setDepthWrite(False)
        panes.hide(NO_SHADOW)
        plain(self.writing)
        self.writing.flattenStrong()

    # --- against which wall ---------------------------------------------------

    def _wall_of(self, rect: RectData) -> tuple[float, float, int, float, float]:
        """(x, y) of the middle of a fixture's back, the turn (degrees,
        counter-clockwise from above) from the north wall to its wall, its
        length along the wall and how far it stands out."""
        x, y, width, depth = rect
        left, top, room_width, _ = self.room
        if y == top:
            return x + width / 2, y, 0, width, depth
        if width > depth and width > room_width / 4:  # the women's sink: on the screen wall's back
            return x + width / 2, y + depth, 180, width, depth
        if x == left:
            return x, y + depth / 2, 90, depth, width
        return x + width, y + depth / 2, -90, depth, width

    def _turned(self, rect: RectData, draw) -> None:
        """Runs ``draw(x, y, length, reach)`` (as if against the north wall,
        (x, y) the middle of its back) and turns what it drew to its wall."""
        x, y, turn, length, reach = self._wall_of(rect)
        meshes = (self.solid, self.shine)
        started = [len(mesh.rows) for mesh in meshes]
        draw(x, y, length, reach)
        if turn:
            for mesh, first in zip(meshes, started):
                mesh.turn(first, self.solid.at(x, y, 0), turn)

    # --- the stalls -----------------------------------------------------------

    def _boards(self) -> None:
        """The boards between and beside the doors, edged in aluminium, and
        one rail along the whole front, over the doors too (the user)."""
        block = self.solid.block
        fronts = []
        for x, y, width, depth in self.partitions:
            if depth > width:  # between two stalls
                block(x, y, width, depth, LOW, HIGH, BOARD)
                block(x + 0.6, y, width - 1.2, depth - 4, HIGH, HIGH + 1.2, BOARD_EDGE)
                fronts.append((x, y + depth - 4))
            else:
                block(x, y, width, depth, LOW, HIGH, BOARD)
        left, right = min(x for x, _ in fronts), max(x for x, _ in fronts) + 4
        front = fronts[0][1]
        block(left, front - 0.6, right - left, 5.2, *RAIL, BOARD_EDGE)

    def _foot(self, thing: Fixture) -> None:
        x, y, width, depth = thing.rect
        at = (x + width / 2, y + depth / 2)
        rings = [self.solid.ring(*at, height, radius, radius, 12) for height, radius in
                 ((0, 2.6), (0.7, 2.6), (1.2, 1.1), (LOW - 1.5, 1.1), (LOW - 1.2, 1.9), (LOW, 1.9))]
        self.solid.loft(rings, STEEL)

    def _toilet(self, thing: Fixture) -> None:
        """Sat on, its tank behind, the lid up against it; narrow at the
        foot."""
        solid = self.solid

        def draw(x: float, y: float, length: float, reach: float) -> None:
            block, ring = solid.block, solid.ring
            tank = FP_FIXTURE_HEIGHTS["toilet_tank"][1]
            block(x - 9.2, y, 18.4, 7.6, 18.5, tank - 1.8, CHINA)
            block(x - 9.8, y, 19.6, 8.4, tank - 1.8, tank, CHINA)
            block(x - 5, y, 10, 14, 0, 18.5, CHINA)
            block(x + 4, y + 7.6, 1.2, 1.2, 33, 34.2, STEEL)  # the handle
            block(x + 4, y + 8.8, 4.6, 0.8, 33.1, 34.1, STEEL)
            seat = FP_FIXTURE_HEIGHTS["stall"][1]
            middle = y + reach - 13
            outside = [ring(x, middle - 2, 0, 5.8, 9), ring(x, middle - 2, 5, 5.4, 8.6), ring(x, middle - 1, 11, 7.4, 10.4),
                       ring(x, middle, 16, 9.4, 12.4), ring(x, middle, seat - 1.6, 9.6, 12.6)]
            solid.loft(outside, CHINA, capped=False)
            rim = [ring(x, middle, seat - 1.6, 10, 13), ring(x, middle, seat, 10, 13), ring(x, middle + 0.4, seat, 6.4, 9),
                   ring(x, middle + 0.4, seat - 1.6, 6.2, 8.8)]
            solid.loft(rim, CHINA, capped=False)
            solid.loft([rim[-1], ring(x, middle, 14, 4.6, 6.4), ring(x, middle, 11.5, 2.8, 4)], CHINA_INSIDE, capped=False)
            solid.flat(ring(x, middle, 12.6, 3.6, 5), WATER)
            # The lid, up: an oval leaning on the tank.
            lid = [(9.4 * cos(2 * pi * side / 20), 9.6 * sin(2 * pi * side / 20)) for side in range(20)]
            face = [solid.at(x + a, y + 11.2 - 0.09 * b, seat + 10.2 + b) for a, b in lid]
            back = [solid.at(x + a, y + 10.2 - 0.09 * b, seat + 10.2 + b) for a, b in lid]
            solid.flat(face, CHINA)
            solid.flat(back[::-1], CHINA)
            for side in range(20):
                after = (side + 1) % 20
                solid.flat([back[side], back[after], face[after], face[side]], CHINA)
            for hinge in (x - 5, x + 3.4):
                block(hinge, y + 8.6, 1.6, 3.4, seat, seat + 1.6, STEEL)

        self._turned(thing.rect, draw)

    def _stall(self, stall) -> None:
        """On its boards: the paper, the bolt's keeper; a small bin."""
        block = self.solid.block
        x, y, width, _ = stall.interior_rect
        toilet_x = stall.toilet_rect[0]
        # The paper on the board nearer the toilet.
        on_left = toilet_x - x <= x + width - toilet_x - stall.toilet_rect[2]
        wall_x, way = (x, 1) if on_left else (x + width, -1)
        low = 33

        def out(start: float, deep: float) -> float:
            return wall_x + start if way > 0 else wall_x - start - deep

        block(out(0, 1), y + 38, 1, 8, low, low + 9, STEEL)
        block(out(1, 6), y + 37.6, 6, 0.5, low + 1, low + 7, STEEL)
        block(out(1, 6), y + 45.9, 6, 0.5, low + 1, low + 7, STEEL)
        block(out(1, 3), y + 38, 3, 8, low + 7.4, low + 8, STEEL)
        centre = wall_x + way * 3.8
        points = [(2.9 * cos(pi * side / 8), 2.9 * sin(pi * side / 8)) for side in range(16)]
        ends = [[self.solid.at(centre + a, at, low + 4 + b) for a, b in points] for at in (y + 38.3, y + 45.7)]
        self.solid.flat(ends[1], PAPER)
        self.solid.flat(ends[0][::-1], PAPER)
        for side in range(16):
            after = (side + 1) % 16
            self.solid.flat([ends[0][side], ends[0][after], ends[1][after], ends[1][side]], PAPER)
        bin_x = wall_x + way * (width - 6)
        rings = [self.solid.ring(bin_x, y + 7, height, radius, radius, 14) for height, radius in
                 ((0, 4.2), (14, 4.8), (14, 5.1), (15, 5.1), (16.4, 3.6))]
        self.solid.loft(rings, STEEL)
        # What the bolt goes into, on the board past the door's free end.
        door_x, door_y, door_width, _ = stall.door_rect
        keeper = door_x + door_width if stall.hinge_side == "start" else door_x - 3
        block(keeper, door_y - 1, 3, 1.4, BOLT_HEIGHT - 1.6, BOLT_HEIGHT + 1.6, STEEL)

    def _closet_door(self, thing: Fixture) -> None:
        """Shut for good: looks like a stall's, the words on it."""
        x, y, width, depth = thing.rect
        low, high = DOOR_HEIGHTS
        block = self.solid.block
        block(x + 0.3, y + 0.8, width - 0.6, depth - 1.6, low, high, DOORS[self.kind])
        for at in (x + 0.3, x + width - 1.1):
            block(at, y + 0.6, 0.8, depth - 1.2, low, high, BOARD_EDGE)
        face = y + depth - 0.8
        block(x + width - 5, face, 2.6, 0.5, 46, 54, STEEL)
        block(x + width - 4.4, face + 0.5, 1.4, 1.6, 49.4, 50.8, STEEL_DARK)
        write(self.writing, "工具間", self.solid.at(x + width / 2, face + 0.15, 76), 5.5, WHITE, NORTH)

    # --- along the walls ------------------------------------------------------

    def _urinal(self, thing: Fixture) -> None:
        """China: a tall back with sides running down into a deep bowl; a
        sensor on the wall over it."""
        solid = self.solid
        low, high = FP_FIXTURE_HEIGHTS[thing.kind]

        def draw(x: float, y: float, length: float, reach: float) -> None:
            half, rim = length / 2, low + 15.0

            def bow(height: float, across: float, deep: float, back: float = 0.0) -> list:
                """Out from the wall and back: half an oval, its corners
                fuller."""
                points = []
                for side in range(15):
                    c, s = cos(pi * side / 14), sin(pi * side / 14)
                    points.append((across * abs(c) ** 0.55 * (1 if c > 0 else -1), deep * max(s, 0.0) ** 0.55))
                return [solid.at(x + a, y + back + b, height) for a, b in points[::-1]]

            solid.block(x - half + 0.6, y, length - 1.2, 2.4, rim - 3, high, CHINA)
            # Outside, up to the rim and down into the bowl.
            solid.loft([bow(low, half * 0.4, reach * 0.35), bow(low + 4, half * 0.62, reach * 0.66),
                        bow(rim - 4, half * 0.94, reach * 0.96), bow(rim, half, reach),
                        bow(rim, half - 1.6, reach - 4.4, 2.4), bow(rim - 6, half * 0.62, reach * 0.5, 2.4),
                        bow(rim - 9, half * 0.3, reach * 0.3, 2.4)], CHINA)
            solid.flat(bow(low, half * 0.4, reach * 0.35)[::-1], CHINA)
            for start in (x - half, x + half - 1.8):  # the sides
                solid.prism([(y, rim - 1), (y + reach * 0.6, rim - 1), (y + reach * 0.42, rim + 7),
                             (y + reach * 0.3, high - 3), (y + 2.4, high), (y, high)], start, start + 1.8, CHINA)
            solid.block(x - half + 0.6, y, length - 1.2, 4.6, high - 2.4, high, CHINA)
            solid.loft([solid.ring(x, y + 5.4, rim - 8.6, 1.6, 1.6, 10)], STEEL_DARK)
            solid.block(x - 4, y, 8, 0.6, high + 8, high + 14, STEEL)  # the sensor
            solid.block(x - 1.4, y + 0.6, 2.8, 0.15, high + 10, high + 12.6, STEEL_DARK)

        self._turned(thing.rect, draw)

    def _urinal_screen(self, thing: Fixture) -> None:
        low, high = FP_FIXTURE_HEIGHTS["urinal_screen"]

        def draw(x: float, y: float, length: float, reach: float) -> None:
            end, half = y + reach, 1.2
            self.solid.prism([(y + 0.8, low), (end - 4, low), (end - 1.2, low + 1.2), (end, low + 4), (end, high - 4),
                              (end - 1.2, high - 1.2), (end - 4, high), (y + 0.8, high)], x - half, x + half, BOARD)
            for height in (low + 8, high - 12):
                self.solid.block(x - 1.9, y, 3.8, 3, height, height + 4, STEEL)

        self._turned(thing.rect, draw)

    def _rail(self, thing: Fixture) -> None:
        """A grab rail: out from the wall, down and back to it."""
        low, high = FP_FIXTURE_HEIGHTS["rail"]

        def draw(x: float, y: float, length: float, reach: float) -> None:
            block = self.solid.block
            for height in (low, high - 1.8):
                block(x - 0.9, y, 1.8, reach, height, height + 1.8, STEEL)
                block(x - 2, y, 4, 0.5, height - 1.1, height + 2.9, STEEL_DARK)
            block(x - 0.9, y + reach - 1.8, 1.8, 1.8, low + 1.8, high - 1.8, STEEL)

        self._turned(thing.rect, draw)

    def _sink(self, rect: RectData) -> None:
        """A counter, a basin let into it under each faucet, a bottle of
        soap between two."""
        solid = self.solid
        top = FP_FIXTURE_HEIGHTS["sink"][1]
        x0, y0, turn, _, _ = self._wall_of(rect)
        spots = []
        for x, y, width, depth in self.faucets:
            middle = (x + width / 2 - x0, y + depth / 2 - y0)
            # Along the wall, as it is before the turn (the map's y is down).
            spots.append({0: middle[0], 180: -middle[0], 90: -middle[1], -90: middle[1]}[turn])
        spots.sort()

        def draw(x: float, y: float, length: float, reach: float) -> None:
            block, half = solid.block, length / 2
            block(x - half, y + reach - 1.4, length, 1.4, top - 9, top - 1.4, COUNTER)
            for end in (x - half, x + half - 1.4):
                block(end, y, 1.4, reach - 1.4, top - 9, top - 1.4, COUNTER)
            block(x - half, y, length, 1, top, top + 3, COUNTER)  # up the wall a little
            edges = [-half, *((a + b) / 2 for a, b in zip(spots, spots[1:])), half]
            for spot, start, end in zip(spots, edges, edges[1:]):
                self._basin(x + spot, y, x + start, x + end, reach, top)
                block(x + spot - 1.6, y + 1, 3.2, 3.2, top, top + 1, STEEL)
                block(x + spot - 0.8, y + 1.8, 1.6, 1.6, top + 1, top + 8, STEEL)
                block(x + spot - 0.7, y + 3.4, 1.4, 6, top + 6.4, top + 7.8, STEEL)
                block(x + spot - 0.6, y + 8, 1.2, 1.2, top + 5.6, top + 6.4, STEEL)
                block(x + spot - 1, y + 9, 2, 2, top - 18, top - 9, STEEL)  # the waste
                block(x + spot - 1, y, 2, 11, top - 20, top - 18, STEEL)
            for at in edges[1:-1]:
                rings = [solid.ring(x + at, y + 5, top + height, radius, radius, 10) for height, radius in
                         ((0, 1.9), (5, 1.9), (6, 0.8), (7.4, 0.8))]
                solid.loft(rings, SOAP)
                block(x + at - 0.5, y + 4.5, 1, 3.2, top + 7.4, top + 8, PAPER)

        self._turned(rect, draw)

    def _basin(self, x: float, y: float, start: float, end: float, reach: float, top: float) -> None:
        """The counter's top from ``start`` to ``end`` with an oval let in
        round ``x``."""
        solid = self.solid
        centre, across, deep = y + reach / 2 + 2, 13.0, 9.0
        corners = [(end, y), (start, y), (start, y + reach), (end, y + reach)]
        angles = sorted({2 * pi * side / 24 for side in range(24)}
                        | {atan2(centre - cy, cx - x) % (2 * pi) for cx, cy in corners})
        edge, oval, foot = [], [], []
        for angle in angles:
            c, s = cos(angle), -sin(angle)  # (counter-clockwise from above)
            reaches = [(limit - at) / way for limit, at, way in
                       ((end, x, c), (start, x, c), (y, centre, s), (y + reach, centre, s)) if abs(way) > 1e-9]
            far = min(r for r in reaches if r > 0)
            edge.append(solid.at(x + far * c, centre + far * s, top))
            oval.append(solid.at(x + across * c, centre + deep * s, top))
            foot.append(solid.at(x + across * 0.45 * c, centre + deep * 0.45 * s, top - 7))
        under = [(px, py, pz - 1.4 / PX_PER_M) for px, py, pz in edge]
        solid.loft([under, edge, oval], COUNTER, capped=False)
        solid.loft([oval, foot], CHINA)
        solid.loft([solid.ring(x, centre, top - 6.9, 1.5, 1.5, 10)], STEEL_DARK)

    def _mirror(self, thing: Fixture) -> None:
        """In an aluminium frame; streaks of light, no reflection (until
        there is someone to see in it)."""
        low, high = FP_FIXTURE_HEIGHTS["mirror"]
        x, y, width, depth = thing.rect
        # It hangs where the sink does, flat on that wall.
        long = max(width, depth)
        across = width > depth

        def draw(x: float, y: float, _length: float, _reach: float) -> None:
            block, half = self.solid.block, long / 2
            for bottom, top in ((low, low + 1), (high - 1, high)):
                block(x - half, y, long, 1.2, bottom, top, ALUMINIUM)
            for at in (x - half, x + half - 1):
                block(at, y, 1, 1.2, low + 1, high - 1, ALUMINIUM)
            face = y + 0.8

            def quad(points, color: Rgb, off: float) -> None:
                self.shine.flat([self.shine.at(px, face + off, height) for px, height in points], color)

            left, right, bottom, top = x - half + 1, x + half - 1, low + 1, high - 1
            quad([(left, bottom), (right, bottom), (right, top), (left, top)], MIRROR, 0)
            lean = (top - bottom) * 0.4
            for share, wide in ((0.12, 9), (0.2, 3), (0.62, 12)):
                foot = left + (right - left - lean) * share
                quad([(foot, bottom), (foot + wide, bottom), (foot + wide + lean, top), (foot + lean, top)], _lighter(MIRROR), 0.05)

        middle = (x + width / 2, y + depth / 2)
        if across:  # on the screen wall's back
            back, turn = (middle[0], y + depth), 180
        elif x == self.room[0]:
            back, turn = (x, middle[1]), 90
        else:
            back, turn = (x + width, middle[1]), -90
        started = len(self.solid.rows), len(self.shine.rows)
        draw(*back, 0, 0)
        for mesh, first in zip((self.solid, self.shine), started):
            mesh.turn(first, self.solid.at(*back, 0), turn)

    # --- the room itself ------------------------------------------------------

    def _window(self, sill: RectData, opened: bool) -> None:
        """Two frosted panes that slide, high in the outer wall."""
        x, y, width, depth = sill
        low, high = WINDOW
        block, middle = self.solid.block, y + depth / 2
        for at in (x, x + width - 2):
            block(at, middle - 3, 2, 6, low, high, ALUMINIUM)
        for bottom, top in ((low, low + 1.6), (high - 1.6, high)):
            block(x + 2, middle - 3, width - 4, 6, bottom, top, ALUMINIUM)
        self._vent(x + 2, middle, width - 4, low + 1.6, high - 1.6, opened)

    def _walls(self, screens: list[RectData]) -> None:
        """Tiles all round up to the windows, a band along their top; the
        same on both sides of the wall inside the entrance; the floor's."""
        x, y, width, depth = self.room
        right, bottom = x + width, y + depth
        # Where the entrance is: what the hallway wall leaves open.
        walls = sorted((w[0], w[0] + w[2]) for w in self.data.walls if w[1] == bottom and w[3] == WALL)
        ends = [end for _, end in walls if x <= end < right]
        starts = [start for start, _ in walls if x < start <= right]
        gap = (max(end for end in ends if any(start > end for start in starts)), 0)
        gap = (gap[0], min(start for start in starts if start > gap[0]))
        self.entrance = gap
        faces = [((x, y), (right, y)), ((right, y), (right, bottom)), ((right, bottom), (gap[1], bottom)),
                 ((gap[0], bottom), (x, bottom)), ((x, bottom), (x, y))]
        for sx, sy, wide, deep in screens:
            a, b, c, d = (sx, sy), (sx + wide, sy), (sx + wide, sy + deep), (sx, sy + deep)
            faces += [(b, a), (d, c), (c, b) if sx == x else (a, d)]
        for start, end in faces:
            self._tiled(start, end)
        # The entrance's head, a wall over the way in up to the hallway's ceiling.
        self.solid.block(gap[0], bottom, gap[1] - gap[0], WALL, HEADER, self.storey_ceiling, WALL_COLORS["wall"])
        self.floor.ink(x, y, width, depth, 0.2, FLOOR)
        drain = (x + width * 0.6, y + depth * 0.55)
        self.solid.ink(drain[0] - 4, drain[1] - 4, 8, 8, 0.26, STEEL)
        for slit in range(4):
            self.solid.ink(drain[0] - 3, drain[1] - 2.9 + 1.7 * slit, 6, 0.7, 0.3, STEEL_DARK)

    def _tiled(self, start, end) -> None:
        """Tiles on the wall from ``start`` to ``end``, the room on the
        right of whoever walks that way along the map (the wall's inside)."""
        (ax, ay), (bx, by) = start, end
        length = hypot(bx - ax, by - ay)
        if length < 1:
            return
        ux, uy = (bx - ax) / length, (by - ay) / length
        nx, ny = -uy, ux  # into the room (the map's y is down)
        off = 0.5
        at = self.tiles.at

        def face(mesh, out: float, low: float, high: float, color: Rgb) -> None:
            mesh.flat([at(bx + nx * out, by + ny * out, low), at(ax + nx * out, ay + ny * out, low),
                       at(ax + nx * out, ay + ny * out, high), at(bx + nx * out, by + ny * out, high)][::-1], color)

        face(self.tiles, off, 0, TILED, TILES)
        face(self.solid, off + 0.5, TILED - 3, TILED, TILE_TRIM)
        lower = [at(ax, ay, TILED), at(bx, by, TILED), at(bx + nx * (off + 0.5), by + ny * (off + 0.5), TILED),
                 at(ax + nx * (off + 0.5), ay + ny * (off + 0.5), TILED)]
        self.solid.flat(lower[::-1], TILE_TRIM)

    def _ceiling(self) -> None:
        """Hung under the pipes: square tiles in a grid of bars, a light
        panel in place of two tiles here and there."""
        x, y, width, depth = self.room
        solid = self.overhead

        def under(mesh, left: float, top: float, wide: float, deep: float, height: float, color: Rgb) -> None:
            """A flat face seen from below."""
            mesh.flat([mesh.at(left, top, height), mesh.at(left + wide, top, height),
                       mesh.at(left + wide, top + deep, height), mesh.at(left, top + deep, height)], color)

        under(solid, x, y, width, depth, HUNG, CEILING_TILE)
        columns, rows = int(width // CEILING_GRID), int(depth // CEILING_GRID)
        left, top = x + (width - columns * CEILING_GRID) / 2, y + (depth - rows * CEILING_GRID) / 2
        for column in range(columns + 1):
            under(solid, left + column * CEILING_GRID - 0.5, y, 1, depth, HUNG - 0.1, CEILING_BAR)
        for row in range(rows + 1):
            under(solid, x, top + row * CEILING_GRID - 0.5, width, 1, HUNG - 0.1, CEILING_BAR)
        wide, deep = LAMP_TILES
        self.lamps = [(column, row) for row in range(1, rows - 1, 4) for column in (2, columns - 3)]
        for column, row in self.lamps:
            px, py = left + column * CEILING_GRID, top + row * CEILING_GRID
            under(self.glow, px + 1.5, py + 1.5, wide * CEILING_GRID - 3, deep * CEILING_GRID - 3, HUNG - 0.5, GLOW)


def _lighter(color: Rgb) -> Rgb:
    return tuple(round(c + (255 - c) * 0.45) for c in color)


_THINGS = {
    "partition_foot": Restroom._foot,
    "stall": Restroom._toilet,
    "closet_door": Restroom._closet_door,
    "urinal": Restroom._urinal,
    "urinal_accessible": Restroom._urinal,
    "urinal_screen": Restroom._urinal_screen,
    "rail": Restroom._rail,
    "mirror": Restroom._mirror,
}

# --- the stalls' doors -------------------------------------------------------

BOLT_HEIGHT = 52.0
BOLT_SHOT = 3.6  # px it slides


# B3-2: a stall out of order has a notice on its door, outside (a sheet of
# paper, px: across, high, its middle this high); a clogged one a rainbow
# poop in its toilet, seen only once one is in (stall_events).
NOTICE_SIZE = (11.0, 15.0)
NOTICE_HEIGHT = 72.0
NOTICE_PAPER, NOTICE_INK = (246, 244, 236), (200, 30, 30)
RAINBOW = ((228, 48, 48), (240, 140, 40), (244, 214, 52), (72, 184, 82), (58, 120, 220), (140, 76, 196))
EYE = (30, 26, 30)
# A cartoon poop: rings up from the water (px over the seat, radius px).
POOP = ((-6.0, 4.6), (-3.0, 5.2), (-0.5, 5.0), (1.2, 3.8), (3.2, 4.2), (5.0, 3.5), (6.2, 2.4), (7.8, 2.7),
        (9.2, 1.8), (10.4, 0.7), (11.0, 0.05))
BOWL_FROM_FRONT = 13.0  # the bowl's middle, in from the toilet's front (as _toilet)


class StallDoorView(DoorView):
    """A stall's door: its restroom's color, a knob outside; inside a bolt
    (the user: nothing outside tells whether someone is in), slid across
    while the door is locked, and a hook. B3-2: the notice of a stall out
    of order, and the poop of a clogged toilet, shown while they are so."""

    def __init__(self, parent: NodePath, stall, base: float, kind: str) -> None:
        self.stall = stall
        self.color = DOORS[kind]
        self.bolt = None
        self.notice: NodePath | None = None
        self.poop = _poop(parent, stall, base)
        super().__init__(parent, stall.door, base)

    def _panel(self, length: float, thickness: float) -> None:
        # In px here: the node's own x along the panel, y across it.
        half = length * PX_PER_M / 2
        free, inside = panel_side(self.door)  # (+1 or -1 along x, along y)
        mesh, bolt = Shapes("door_panel", 0.0), Shapes("bolt", 0.0)
        low, high = DOOR_HEIGHTS

        def block(into, start: float, end: float, near: float, far: float, bottom: float, top: float, color: Rgb) -> None:
            """x from the hinges (0) to the free end, y from the panel's
            middle into the stall."""
            xs = sorted((free * (start - half), free * (end - half)))
            ys = sorted((inside * near, inside * far))
            into.box((xs[0] / PX_PER_M, ys[0] / PX_PER_M, bottom / PX_PER_M), (xs[1] / PX_PER_M, ys[1] / PX_PER_M, top / PX_PER_M), color)

        end = 2 * half
        block(mesh, 1.1, end - 1.1, -1.2, 1.2, low, high, self.color)
        for start in (0.3, end - 1.1):
            block(mesh, start, start + 0.8, -1.4, 1.4, low, high, BOARD_EDGE)
        block(mesh, end - 6.4, end - 3, -1.7, -1.2, 47, 55, STEEL)  # the knob, outside
        block(mesh, end - 5.6, end - 3.8, -3.6, -1.7, 50, 51.8, STEEL_DARK)
        for hinge in (18, 56, 94):
            block(mesh, 0, 3.4, -1.8, 1.8, hinge, hinge + 5, STEEL_DARK)
        block(mesh, end - 12, end - 2, 1.2, 1.5, BOLT_HEIGHT - 2, BOLT_HEIGHT + 2, STEEL)
        for strap in (end - 10.6, end - 4):
            block(mesh, strap, strap + 1.4, 1.5, 3, BOLT_HEIGHT - 1.4, BOLT_HEIGHT + 1.4, STEEL_DARK)
        block(mesh, half - 1, half + 1, 1.2, 1.6, 84, 89, STEEL)  # the hook
        block(mesh, half - 0.5, half + 0.5, 1.6, 4, 84, 85, STEEL)
        block(bolt, end - 12, end - 1.6, 1.7, 2.7, BOLT_HEIGHT - 0.6, BOLT_HEIGHT + 0.6, ALUMINIUM)
        block(bolt, end - 8.6, end - 7.6, 2.7, 4.6, BOLT_HEIGHT - 0.5, BOLT_HEIGHT + 0.5, ALUMINIUM)
        self.node.attachNewNode(mesh.node())
        self.bolt = self.node.attachNewNode(bolt.node())
        self.free = free
        self.notice = self._notice(-inside)

    def _notice(self, out: int) -> NodePath:
        """B3-2: a sheet on the outside of the door, 故障 on it."""
        notice = self.node.attachNewNode("notice")
        paper = Shapes("notice", 0.0)
        wide, high = NOTICE_SIZE
        face = out * 1.9 / PX_PER_M
        low, top = (NOTICE_HEIGHT - high / 2) / PX_PER_M, (NOTICE_HEIGHT + high / 2) / PX_PER_M
        left, right = -wide / 2 / PX_PER_M, wide / 2 / PX_PER_M
        corners = [(left, face, low), (right, face, low), (right, face, top), (left, face, top)]
        paper.flat(corners if out < 0 else corners[::-1], NOTICE_PAPER)
        plain(notice.attachNewNode(paper.node()))
        word = notice.attachNewNode("word")
        write(word, "故障", (0.0, out * 2.1 / PX_PER_M, (NOTICE_HEIGHT - 2.5) / PX_PER_M), 5.0, NOTICE_INK,
              0 if out < 0 else 180)
        plain(word)
        notice.hide()
        return notice

    def sync(self) -> None:
        super().sync()
        from stall import LockState

        from stall import Availability

        shut = self.stall.lock_state is LockState.LOCKED
        self.bolt.setX(self.free * BOLT_SHOT / PX_PER_M if shut else 0.0)
        _shown(self.notice, self.stall.availability is Availability.OUT_OF_ORDER)
        _shown(self.poop, self.stall.clogged)


def _shown(node: NodePath | None, shown: bool) -> None:
    if node is not None and node.isHidden() == shown:
        node.show() if shown else node.hide()


def _poop(parent: NodePath, stall, base: float) -> NodePath | None:
    """B3-2: a rainbow cartoon poop in ``stall``'s toilet (hidden till it
    clogs), its eyes to the door."""
    if stall.toilet_rect is None:
        return None
    x, y, width, depth = stall.toilet_rect
    inward = stall.inward_direction
    reach = abs(width * inward[0] + depth * inward[1])
    back = (x + width / 2 + inward[0] * reach / 2, y + depth / 2 + inward[1] * reach / 2)
    out = reach - BOWL_FROM_FRONT
    middle = (back[0] - inward[0] * out, back[1] - inward[1] * out)
    seat = FP_FIXTURE_HEIGHTS["stall"][1]
    shapes = Shapes("poop", base)
    curl = 0.0
    rings = []
    for number, (up, radius) in enumerate(POOP):
        curl = 0.9 if number >= len(POOP) - 3 else 0.0  # the tip leans over a little
        rings.append(shapes.ring(middle[0] + curl * inward[1], middle[1] - curl * inward[0], seat + up, radius, radius, 14))
    for number, (a, b) in enumerate(zip(rings, rings[1:])):
        shapes.loft([a, b], RAINBOW[number * len(RAINBOW) // (len(rings) - 1)], capped=number == len(rings) - 2)
    side = (-inward[1], inward[0])
    for way in (-1.0, 1.0):
        at = (middle[0] - inward[0] * 4.0 + side[0] * 1.6 * way, middle[1] - inward[1] * 4.0 + side[1] * 1.6 * way)
        shapes.block(at[0] - 0.55, at[1] - 0.55, 1.1, 1.1, seat + 2.4, seat + 3.6, EYE)
    node = parent.attachNewNode(shapes.node())
    node.setName(f"poop {stall.stall_id}")
    plain(node)
    node.hide()
    return node
