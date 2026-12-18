"""One floor of the school as a single map (M1b, the big map).

The user's decisions (2026-12-11, docs/CHANGELOG.md, series M): the hallway runs along
the bottom, a parapet on its outer side; above it, side by side, from left
to right: a staircase, a restroom, six classrooms, a restroom, a staircase
(docs/art_references/V.jpg). A restroom's bottom wall faces the hallway
(V5's entrance is in it). The men's restroom is V5 (layout_prototypes);
the women's is V5 built left for right, its urinals replaced by stalls.
The restrooms alternate ends from floor to floor (map_data.LEFT_RESTROOM).
A classroom is walked into, the player starting at a desk. M1b.1: as in
Taiwan and Japan, sitting facing the blackboard the windows are on the left
and the doors on the right: the blackboard is on a classroom's right wall;
windows are cut in its outer wall and in its hallway wall between the doors.

M1b is a static map: no NPCs (M2a: the stairs are walked; M2b: over the top
floor is the roof, ROOF). Like the layout prototypes, its
sizes live here, not in map_data.py, until the big map replaces the game's
scenes. One px is 2 cm (PX_PER_M).
"""

from __future__ import annotations

from dataclasses import dataclass, field, replace
from math import ceil, cos, floor as round_down, radians, sin
from random import Random

from gender import Gender
from layout_prototypes import PX_PER_M, V5_HEIGHT, WALL_THICKNESS, v5_room, v5_ways
from map_data import (
    FLOORS,
    FP_FIXTURE_HEIGHTS,
    FP_STORE,
    FP_TREAD,
    LEFT_RESTROOM,
    Fixture,
    MapData,
    Point,
    RectData,
    Step,
    floor_label,
    restroom_id,
)
from restroom_layout import TailJoinLayout

WALL = WALL_THICKNESS  # 0.28 m
# The rooms along the hallway are this deep inside (9 m).
ROOM_DEPTH = 9 * PX_PER_M
HALLWAY_WIDTH = 3 * PX_PER_M
# M4-1: how far from the hallway's wall NPCs on their way into a restroom (or
# just out of it) stand in front of its entrance.
OUTSIDE_STEP = 40
PARAPET = (10, 65)  # 0.2 m thick, 1.3 m high (map_data FP heights)
CEILING = round(3.2 * PX_PER_M)

# A classroom: 10 m along the hallway, 9 m deep (90 m²); a door 1.0 m
# wide at each end of its hallway wall, 0.5 m from the corner: the front
# one by the blackboard (M1b.1: the right wall), the back one by the
# cabinets (the left wall).
CLASSROOM_WIDTH = 10 * PX_PER_M
CLASSROOM_DOOR = PX_PER_M
CLASSROOM_DOOR_INSET = PX_PER_M // 2
# M1c-2 (the user): the doors stand open, two in three of them as far as the room's
# side wall lets them (the handle touching it), the others at any angle from
# 75 degrees; each the same every time.
DOOR_LEAF = 2  # px: how thick
DOOR_ANGLES = (75, 116)  # degrees from shut
DOORS_WIDE = 2 / 3  # how many as far as they go
DOOR_PIECES = 5  # what is in the way: a leaf at an angle, as short blocks
# Desks face the blackboard: six rows from the front, six columns across.
FRONT_ZONE = 2 * PX_PER_M  # the teacher's desk and the blackboard
DESK = (22, 30)  # 0.45 m front to back, 0.6 m across
CHAIR = (20, 20)  # 0.4 x 0.4 m, behind the desk
CHAIR_GAP = 4
ROW_PITCH = 55  # 1.1 m from desk to desk
ROWS = COLUMNS = 6
TEACHER_DESK = (30, 50)  # 0.6 m deep, 1.0 m wide
BLACKBOARD = (3, 200)  # on the right wall, 4 m long
# Along the back wall, clear of the back door and (M1c-2, the user) of the
# curtains in the corner: from 0.72 m from the windows' wall, 6.36 m long.
CABINET_DEPTH = 22
CABINET_START, CABINET_LENGTH = 36, 318
# M1b: the player's seat (row from the front, column from the top wall:
# the windows), the same in every classroom; its chair is pulled out (not
# there).
PLAYER_SEAT = (3, 3)

# M1b.1: the sky stands this far beyond the parapet and the outer wall, not
# on them: a face on a face (as deep) is drawn in some columns and not in
# others, which showed as spikes along the parapet's top.
SKY_GAP = 2

# M1b.1: a classroom's windows, holes in the wall, the same on both sides
# (Taiwanese schools): a 1.0 m sill, a 1.4 m window of four sliding panes,
# a 0.5 m vent over it, wall again from 2.9 m to the ceiling; each 2.7 m
# wide. Three in the outer wall, two in the hallway wall between the doors.
WINDOW_WIDTH = round(2.7 * PX_PER_M)
WINDOW_PANES = 4
MULLION = (2, 4)  # an aluminium frame: along the wall, across it
OUTER_WINDOWS = 3
HALLWAY_WINDOWS = 2

# A staircase (a U-shaped one, two flights): 6.0 m deep (a 1.5 m landing at
# each end of 2.97 m flights). Each flight has 12 risers of 15 cm and 11
# treads of 27 cm (3.6 m from floor to floor). Up on the left flight, down on
# the right one (map_data). M2b (the user): 3.6 m along the hallway, the
# flights 1.5 m wide; between them (STAIR_WALL) a low wall along each and a
# well open from the ground floor to the roof (0.16 m walls round a 0.28 m
# well: whole px).
STAIR_WIDTH = round(3.6 * PX_PER_M)
STAIR_DEPTH = 6 * PX_PER_M
LANDING = round(1.5 * PX_PER_M)
FLIGHT = round(1.5 * PX_PER_M)
STAIR_WALL = STAIR_WIDTH - 2 * FLIGHT
WELL_WALL = 8
WELL = STAIR_WALL - 2 * WELL_WALL
TREADS = 11
TREAD = FP_TREAD  # 0.27 m
# M2b-2: a flight's parapet on the staircase's outer side: as long as 12
# risers take, from landing level to landing level.
STAIR_PARAPET_RUN = round(12 * TREAD)
# M2b-2: the door of the store room under the ground floor's flight: 0.8 m
# wide (1.8 m high: map_data).
STORE_DOOR = round(0.8 * PX_PER_M)
STORE_DOOR_JAMB = 4
# M1c-1 (the user): the ground floor's hallway has no parapet: past its edge
# a walkway as high, 3 m wide, then a brick planter 1.5 m deep. What grows
# in it: garden3d. M1c-6f (the user): only flowers and low bushes, no trees
# (they are in the campus's tree pits); two beds, along the classrooms,
# none in front of the stairs and the restrooms nor in the middle (between
# classes 3 and 4) PLANTER_GAP wide.
WALKWAY_WIDTH = 3 * PX_PER_M
PLANTER = round(1.5 * PX_PER_M)
PLANTER_EDGE = 5
PLANTER_GAP = 4 * PX_PER_M
BUSH_EVERY = 4 * PX_PER_M
# M1c-4: the restrooms' windows, high in the outer wall, over the stalls'
# partitions: one where V5 has each of its own (heights: map_data).
VENT_WIDTH = 42  # 0.84 m
# M1c-3: what hangs in the hallway, off the wall by a few px or over
# everyone's head (frontend3d.hallway3d gives each its height and shape).
SIGN = (3, 29)  # a class's: how thick, how far out from the wall
RESTROOM_SIGN = (3, 33)
SIGN_INSET = 15  # from the front door back to the middle of the class's sign
# Beside each restroom's entrance, on the classrooms' side, from its edge:
# the restroom's sign, the fire-hose box, the notice board.
RESTROOM_SIGN_AT = 10
HOSE_BOX = (24, 36, 4)  # (from the edge, how long, how thick)
NOTICE_BOARD = (80, 168, 2)
HALLWAY_LAMP = (62, 10)  # a 1.2 m tube along the hallway
# M2b: over the top floor the roof, a floor of its own (nothing on it yet:
# the user; its edge stops the player unseen, walkable_bounds).
ROOF = max(FLOORS) + 1
MAP_FLOORS = (*FLOORS, ROOF)


@dataclass(frozen=True)
class DoorLeaf:
    """M1c-2: a classroom's door, open into the room."""

    hinge: Point  # at the doorway's side by the room's corner, on the wall
    swing: int  # the way it points when shut: 1 right on the map, -1 left
    angle: float  # degrees from shut

    def at(self, along: float, off: float = 0.0) -> Point:
        """The point ``along`` the leaf from its hinge, ``off`` from the
        side that faces the doorway when it stands at 90 degrees."""
        turned = radians(self.angle)
        x = along * cos(turned) - off * sin(turned)
        return (self.hinge[0] + self.swing * x, self.hinge[1] - along * sin(turned) - off * cos(turned))

    def blocks(self) -> tuple[RectData, ...]:
        """What is in the way."""
        pieces = []
        for piece in range(DOOR_PIECES):
            ends = [CLASSROOM_DOOR * (piece + more) / DOOR_PIECES for more in (0, 1)]
            corners = [self.at(along, off) for along in ends for off in (0, DOOR_LEAF)]
            xs, ys = [round(c[0], 6) for c in corners], [round(c[1], 6) for c in corners]
            left, top = round_down(min(xs)), round_down(min(ys))
            # (No further than the wall's face at its hinge.)
            bottom = min(ceil(max(ys)), round(self.hinge[1]))
            pieces.append((left, top, ceil(max(xs)) - left, bottom - top))
        return tuple(pieces)


@dataclass(frozen=True)
class FloorRestroom:
    """M4-1: one restroom of a floor, for the NPCs who use it: what is in it
    (``map``: only its own walls, fixtures and stalls, where they are on
    the floor, with its ways in ``npc_layout``), and where in the hallway
    people stand about to go in and just out of it."""

    room_id: str
    map: MapData
    outside_in: Point
    outside_out: Point
    # M5-1: the floor's staircases, as FloorPlan.stairwells.
    stairwells: tuple[RectData, ...] = ()


@dataclass(frozen=True)
class FloorPlan:
    """One floor: its map and where things are on it."""

    floor: int
    map: MapData
    # The inside of each classroom, class 1 to 6: from the right (the east)
    # to the left (M1c-3, the user).
    classrooms: tuple[RectData, ...]
    # Seat centres per classroom, row by row from the front.
    seats: tuple[tuple[Point, ...], ...]
    # The inside of each restroom and staircase, left to right.
    restrooms: tuple[RectData, ...]
    stairwells: tuple[RectData, ...]
    # M1c-1: what grows and stands in the planters outside (only seen:
    # frontend3d.garden3d gives each kind its shape).
    garden: tuple[Fixture, ...] = ()
    # M1c-2: the classrooms' doors, two a class: the back one, the front one.
    door_leaves: tuple[DoorLeaf, ...] = ()
    # M1c-3: what hangs in the hallway (only seen: frontend3d.hallway3d).
    hallway: tuple[Fixture, ...] = ()
    # M4-1: the same restrooms as ``restrooms``, for their NPCs.
    npc_restrooms: tuple[FloorRestroom, ...] = ()

    @property
    def location_id(self) -> str:
        return floor_location(self.floor)

    def player_seat(self, class_number: int) -> Point:
        """Where the player starts in classroom ``class_number``."""
        row, column = PLAYER_SEAT
        return self.seats[class_number - 1][row * COLUMNS + column]


def class_name(floor: int, class_number: int) -> str:
    """M1c-3: what a class is called on its notice board."""
    return f"{'一二三'[floor - 1]}年{'一二三四五六'[class_number - 1]}班"


def floor_location(floor: int) -> str:
    """M1b: the location ID of a whole floor of the big map."""
    return f"floor-{floor_label(floor)}"


def floor_plan(floor: int) -> FloorPlan:
    if floor not in MAP_FLOORS:
        raise ValueError(f"No floor {floor}")
    if floor == ROOF:
        return _roof()
    builder = _Floor(floor)
    return builder.build()


def _roof() -> FloorPlan:
    """M2b: the roof, over the top floor: nothing on it but the staircases'
    ways down (and the parapets round them) and a parapet round its edge,
    the sky over it."""
    below = _Floor(max(FLOORS)).build()
    steps: list[Step] = []
    fixtures: list[Fixture] = []
    scenery: list[Fixture] = []
    for (x, top, _, depth), outer in zip(below.stairwells, (-1, 1)):
        parts = _stair_parts(x, top, top + depth, ROOF, outer)
        steps += parts.steps
        fixtures += parts.fixtures
        scenery += parts.scenery
    # M1c-5 (the user): a parapet along its edges, but for where the
    # staircases are open at the building's ends (over their own).
    _, _, width, depth = below.map.walkable_bounds
    _, top, _, stairs_depth = below.stairwells[0]
    start = top + stairs_depth - LANDING
    fixtures += [
        Fixture("roof_parapet", rect)
        for rect in (
            (WALL, depth - PARAPET[0], width - 2 * WALL, PARAPET[0]),
            (0, 0, width, WALL),
            *((end, y, WALL, until - y) for end in (0, width - WALL) for y, until in ((WALL, top - WALL), (start, depth))),
        )
    ]
    data = MapData(
        name="",
        background=(196, 196, 190),
        walkable_bounds=below.map.walkable_bounds,
        walls=(),
        fixtures=tuple(fixtures),
        doors=(),
        spawn=(0, 0),
        scenery=tuple(scenery),
        steps=tuple(steps),
        open_sky=True,
        ceiling_height=CEILING,
    )
    return FloorPlan(ROOF, data, (), (), (), below.stairwells)


def _overlap(rect: RectData, other: RectData) -> bool:
    return (
        rect[0] < other[0] + other[2]
        and other[0] < rect[0] + rect[2]
        and rect[1] < other[1] + other[3]
        and other[1] < rect[1] + rect[3]
    )


def _round(middle: float, y: int, width: int, depth: int) -> RectData:
    """``width`` px round ``middle``, from ``y`` down."""
    return (round(middle - width / 2), y, width, depth)


class _Floor:
    def __init__(self, floor: int) -> None:
        self.floor = floor
        self.walls: list[RectData] = []
        self.fixtures: list[Fixture] = []
        self.door_leaves: list[DoorLeaf] = []
        self.restroom_gaps: list[tuple[int, int]] = []  # in the hallway wall (x, width)
        self.partitions: list[RectData] = []
        self.stalls: list = []
        self.npc_ways: list[tuple[str, bool, TailJoinLayout]] = []
        # Gaps in the hallway wall (x, width).
        self.openings: list[tuple[int, int]] = []
        # M1b.1: gaps in the outer (top) wall: windows (x, width).
        self.outer_openings: list[tuple[int, int]] = []
        self.scenery: list[Fixture] = []
        self.steps: list[Step] = []
        self.top = WALL
        self.bottom = WALL + ROOM_DEPTH  # the hallway wall's top
        self.hallway_top = self.bottom + WALL
        self.parapet_top = self.hallway_top + HALLWAY_WIDTH

    def build(self) -> FloorPlan:
        x = WALL
        left_kind = LEFT_RESTROOM[self.floor]
        right_kind = "womens" if left_kind == "mens" else "mens"
        stairwells = [self.stairwell(x, outer=-1)]
        x += STAIR_WIDTH + WALL
        restrooms = [self.restroom(x, left_kind, mirrored=False)]
        x += restrooms[0][2] + WALL
        classrooms, seats = [], []
        for _ in range(6):
            room, room_seats = self.classroom(x)
            classrooms.append(room)
            seats.append(room_seats)
            x += CLASSROOM_WIDTH + WALL
        # M1c-3: class 1 at the right end.
        classrooms.reverse()
        seats.reverse()
        leaves = [leaf for room in range(5, -1, -1) for leaf in self.door_leaves[2 * room : 2 * room + 2]]
        restrooms.append(self.restroom(x, right_kind, mirrored=True))
        x += restrooms[1][2] + WALL
        stairwells.append(self.stairwell(x, outer=1))
        x += STAIR_WIDTH
        width = x + WALL
        # Between the rooms, and the outer walls; the hallway wall with its
        # openings; the parapet (the ground floor: M1c-1, outside), and the
        # sky beyond it.
        on_ground = self.floor == min(FLOORS)
        outside = WALKWAY_WIDTH + PLANTER if on_ground else PARAPET[0]
        bounds = (0, 0, width, self.parapet_top + outside)
        self.walls += _with_gaps(0, width, 0, self.outer_openings)
        # M2b-2: the building's ends: walls as far as the staircases' back,
        # then open over parapets (a staircase's own: _stair_parts).
        self.walls += [(end, 0, WALL, stairwells[0][1]) for end in (0, width - WALL)]
        for room in [*stairwells, *restrooms, *classrooms]:
            right = room[0] + room[2]
            if right < width - WALL:
                self.walls.append((right, WALL, WALL, ROOM_DEPTH))
        self.walls += _with_gaps(WALL, width - WALL, self.bottom, self.openings)
        starts = _parapet_starts(self.bottom)
        garden: tuple[Fixture, ...] = ()
        if on_ground:
            garden = self.outside(width, classrooms)
        else:
            self.fixtures.append(
                Fixture("parapet", (WALL, self.parapet_top, width - 2 * WALL, PARAPET[0]), "Parapet")
            )
            for end, start in zip((0, width - WALL), starts):
                self.fixtures.append(Fixture("parapet", (end, start, WALL, bounds[3] - start)))
        data = MapData(
            name="",  # no title drawn over the top-down map
            background=(214, 214, 206),
            walkable_bounds=bounds,
            walls=tuple(self.walls),
            fixtures=tuple(self.fixtures),
            doors=(),
            spawn=(0, 0),
            stalls=tuple(self.stalls),
            partitions=tuple(self.partitions),
            # Past the parapet, and (M1b.1) outside the outer wall, seen
            # through the classroom windows.
            sky=((0, bounds[3] + SKY_GAP, width, 4), (0, -4 - SKY_GAP, width, 4)),
            scenery=tuple(self.scenery),
            steps=tuple(self.steps),
            ceiling_height=CEILING,
        )
        return FloorPlan(
            self.floor, data, tuple(classrooms), tuple(seats), tuple(restrooms), tuple(stairwells), garden,
            tuple(leaves),
            self.hallway(classrooms, (left_kind, right_kind), (*stairwells, *restrooms)),
            tuple(
                replace(self.npc_restroom(data, area, *ways), stairwells=tuple(stairwells))
                for area, ways in zip(restrooms, self.npc_ways)
            ),
        )

    def npc_restroom(self, data: MapData, area: RectData, room_id: str, women: bool, ways: TailJoinLayout) -> FloorRestroom:
        """M4-1: the part of the floor's map its NPCs walk in."""
        x, y, width, height = area
        near = (x - WALL, y - WALL, width + 2 * WALL, height + 2 * WALL)

        def part(rects):
            return tuple(rect for rect in rects if _overlap(rect, near))

        room = MapData(
            name="",
            background=data.background,
            # With the doorway (the hallway starts at its outer side).
            walkable_bounds=(x, y, width, height + WALL),
            walls=part(data.walls),
            fixtures=tuple(thing for thing in data.fixtures if _overlap(thing.rect, near)),
            doors=(),
            spawn=(0, 0),
            stalls=tuple(stall for stall in data.stalls if stall.restroom_id == room_id),
            partitions=part(data.partitions),
            gender=Gender.FEMALE if women else Gender.MALE,
            npc_layout=ways,
        )
        outside_y = self.hallway_top + OUTSIDE_STEP
        return FloorRestroom(room_id, room, (ways.entry[0], outside_y), (ways.exit[0], outside_y))

    def hallway(self, classrooms, kinds: tuple[str, str], ends: tuple[RectData, ...]) -> tuple[Fixture, ...]:
        """M1c-3: the classes' signs on the wall between the front door and
        the window beside it (the user); the restrooms' signs, a fire-hose box and
        a notice board beside their entrances; the lamps down the middle of
        the ceiling, two a classroom and one before each of ``ends``."""
        wall_y = self.hallway_top
        things = []
        for number, (x, _, width, _) in enumerate(classrooms, 1):
            middle = x + width - CLASSROOM_DOOR_INSET - CLASSROOM_DOOR - SIGN_INSET
            things.append(Fixture("class_sign", _round(middle, wall_y, *SIGN), f"{self.floor}-{number}"))
        for kind, (gap_x, gap_width), way in zip(kinds, self.restroom_gaps, (1, -1)):
            edge = gap_x + gap_width if way > 0 else gap_x

            def beside(start: int, length: int, depth: int) -> RectData:
                return (edge + start if way > 0 else edge - start - length, wall_y, length, depth)

            things += [
                Fixture(f"{kind}_sign", _round(edge + way * RESTROOM_SIGN_AT, wall_y, *RESTROOM_SIGN)),
                Fixture("hose_box", beside(*HOSE_BOX), "消防栓"),
                Fixture("hallway_notices", beside(*NOTICE_BOARD), "公佈欄"),
            ]
        middles = [x + width * share / 4 for x, _, width, _ in classrooms for share in (1, 3)]
        middles += [x + width / 2 for x, _, width, _ in ends]
        lamp_y = wall_y + (HALLWAY_WIDTH - HALLWAY_LAMP[1]) // 2
        things += [Fixture("hallway_lamp", _round(middle, lamp_y, *HALLWAY_LAMP)) for middle in sorted(middles)]
        return tuple(things)

    def outside(self, width: int, classrooms) -> tuple[Fixture, ...]:
        """M1c-1: past the ground floor's hallway: the walkway and the
        planters along it (M1c-5, the user: none across the hallway's ends,
        open to the grounds; the player stops at the map's edge, unseen;
        M1c-6f: two, along the classrooms, open in the middle).
        Returns what grows and stands in them (FloorPlan.garden)."""
        front = self.parapet_top + WALKWAY_WIDTH
        self.scenery.append(Fixture("walkway", (0, self.parapet_top, width, WALKWAY_WIDTH)))
        start = min(room[0] for room in classrooms)
        end = max(room[0] + room[2] for room in classrooms)
        middle = (start + end) // 2
        beds = (
            (start, front, middle - PLANTER_GAP // 2 - start, PLANTER),
            (middle + PLANTER_GAP // 2, front, end - middle - PLANTER_GAP // 2, PLANTER),
        )
        for bed in beds:
            x, y, w, h = bed
            inside = (x + PLANTER_EDGE, y + PLANTER_EDGE, w - 2 * PLANTER_EDGE, h - 2 * PLANTER_EDGE)
            self.fixtures.append(Fixture("planter", bed))
            self.scenery += [Fixture("planter_edge", bed), Fixture("planter_earth", inside)]
        garden = [Fixture("flowers", bed) for bed in beds]
        # In each bed a notice board in the middle, low bushes along its back.
        back = front + PLANTER
        for x, _, w, _ in beds:
            garden.append(Fixture("notice_board", (x + w // 2 - 60, front + 22, 120, 4)))
            count = w // BUSH_EVERY
            for index in range(count):
                at = x + round(w * (index + 0.5) / count)
                garden.append(Fixture("bush", (at - 28, back - 40, 56, 34)))
        return tuple(garden)

    # --- rooms -----------------------------------------------------------------

    def restroom(self, x: int, kind: str, *, mirrored: bool) -> RectData:
        """V5 against the hallway wall, its inside top-left at ``x``
        (M1b.1: as deep as the row; any of the row above it is solid)."""
        top = self.bottom - V5_HEIGHT
        room, screen_end = v5_room(
            origin=(x, top),
            mirrored=mirrored,
            room_id=restroom_id(kind, self.floor),
            women=kind == "womens",
        )
        if top > WALL:
            self.walls.append((x, WALL, room.width, top - WALL))
        self.walls += room.walls
        for thing in room.fixtures:
            if thing.kind != "window":
                self.fixtures.append(thing)
                continue
            rect = (thing.rect[0] + (thing.rect[2] - VENT_WIDTH) // 2, 0, VENT_WIDTH, WALL)
            self.outer_openings.append((rect[0], VENT_WIDTH))
            self.fixtures += [Fixture("vent_sill", rect, "Window"), Fixture("vent_lintel", rect)]
        self.partitions += room.partitions
        self.stalls += room.stalls
        gap = room.entrance_rect()
        self.openings.append((gap[0], gap[2]))
        self.restroom_gaps.append((gap[0], gap[2]))
        women = kind == "womens"
        self.npc_ways.append((restroom_id(kind, self.floor), women, v5_ways(room, screen_end, women=women)))
        return (x, top, room.width, room.height)

    def classroom(self, x: int) -> tuple[RectData, tuple[Point, ...]]:
        """M1b.1: the blackboard on the right wall, the desks facing it,
        the cabinets along the left (back) wall; windows on the left of
        whoever sits facing the board, the doors on the right."""
        top = self.top
        middle_y = top + ROOM_DEPTH // 2
        right = x + CLASSROOM_WIDTH

        def from_front(distance: float, width: int) -> int:
            """The left edge of something ``width`` wide ``distance`` from
            the blackboard's wall."""
            return round(right - distance - width)

        doors = (x + CLASSROOM_DOOR_INSET, right - CLASSROOM_DOOR_INSET - CLASSROOM_DOOR)
        for door_x in doors:
            self.door(door_x)
        # M1c-2: each door stands open, on the side of the doorway by the
        # corner. (Random numbers of its own, not the game's.)
        for hinge_x, swing in ((doors[0], 1), (doors[1] + CLASSROOM_DOOR, -1)):
            chance = Random(f"door {self.floor} {len(self.door_leaves)}")
            narrow, wide = DOOR_ANGLES
            angle = wide if chance.random() < DOORS_WIDE else chance.randint(narrow, wide - 4)
            leaf = DoorLeaf((hinge_x, self.bottom), swing, angle)
            self.door_leaves.append(leaf)
            self.fixtures += [Fixture("classroom_door", rect) for rect in leaf.blocks()]
        between = (doors[0] + CLASSROOM_DOOR, doors[1])
        for gap_x in _spread(*between, HALLWAY_WINDOWS):
            self.window(gap_x, self.bottom, self.openings)
        for gap_x in _spread(x, right, OUTER_WINDOWS):
            self.window(gap_x, 0, self.outer_openings)
        self.fixtures.append(
            Fixture(
                "blackboard",
                (from_front(0, BLACKBOARD[0]), middle_y - BLACKBOARD[1] // 2, *BLACKBOARD),
                "Blackboard",
            )
        )
        self.fixtures.append(
            Fixture(
                "teacher_desk",
                (
                    from_front((FRONT_ZONE - TEACHER_DESK[0]) // 2, TEACHER_DESK[0]),
                    middle_y - TEACHER_DESK[1] // 2,
                    *TEACHER_DESK,
                ),
                "Teacher's desk",
            )
        )
        self.fixtures.append(
            Fixture("cabinet", (x, top + CABINET_START, CABINET_DEPTH, CABINET_LENGTH), "Cabinets")
        )
        aisle = (ROOM_DEPTH - COLUMNS * DESK[1]) / (COLUMNS + 1)
        seats = []
        for row in range(ROWS):
            desk_x = from_front(FRONT_ZONE + row * ROW_PITCH, DESK[0])
            chair_x = desk_x - CHAIR_GAP - CHAIR[0]  # behind it: further from the board
            for column in range(COLUMNS):
                desk_y = top + round(aisle * (column + 1) + DESK[1] * column)
                self.fixtures.append(Fixture("desk", (desk_x, desk_y, *DESK)))
                chair_y = desk_y + (DESK[1] - CHAIR[1]) // 2
                seats.append((chair_x + CHAIR[0] / 2, chair_y + CHAIR[1] / 2))
                if (row, column) != PLAYER_SEAT:
                    self.fixtures.append(Fixture("chair", (chair_x, chair_y, *CHAIR)))
        return (x, top, CLASSROOM_WIDTH, ROOM_DEPTH), tuple(seats)

    def door(self, x: int) -> None:
        """M1b.1: a classroom doorway in the hallway wall, 2.4 m high (as
        the windows' top): a gap in the wall, and over the way through
        (scenery: in no one's way) a thicker frame, a vent of two panes as
        the windows' and the wall from 2.9 m to the ceiling."""
        self.openings.append((x, CLASSROOM_DOOR))
        rect = (x, self.bottom, CLASSROOM_DOOR, WALL)
        self.scenery.append(Fixture("door_header", rect))
        self.scenery.append(Fixture("window_lintel", rect))
        frame_y = self.bottom + (WALL - MULLION[1]) // 2
        middle = x + CLASSROOM_DOOR // 2
        self.scenery.append(
            Fixture("door_mullion", (middle - MULLION[0] // 2, frame_y, MULLION[0], MULLION[1]))
        )

    def window(self, x: int, wall_y: int, gaps: list[tuple[int, int]]) -> None:
        """M1b.1: a window ``WINDOW_WIDTH`` wide at ``x`` cut through the
        wall whose top is at ``wall_y``: a gap in it (``gaps``), the sill
        and the wall over the window filling it (fixtures as high as
        map_data.FP_FIXTURE_HEIGHTS says; the sill blocks like the wall),
        and an aluminium frame in the middle of it: mullions between the
        panes (through the vent too) and a transom under the vent. The
        glass is not drawn: what is beyond is seen."""
        gaps.append((x, WINDOW_WIDTH))
        rect = (x, wall_y, WINDOW_WIDTH, WALL)
        self.fixtures.append(Fixture("window_sill", rect, "Window"))
        self.fixtures.append(Fixture("window_lintel", rect))
        frame_y = wall_y + (WALL - MULLION[1]) // 2
        for pane in range(1, WINDOW_PANES):
            middle = x + WINDOW_WIDTH * pane // WINDOW_PANES
            self.fixtures.append(
                Fixture("window_mullion", (middle - MULLION[0] // 2, frame_y, MULLION[0], MULLION[1]))
            )
        self.fixtures.append(Fixture("window_transom", (x, frame_y, WINDOW_WIDTH, MULLION[1])))

    def stairwell(self, x: int, outer: int) -> RectData:
        """Against the hallway, open to it: a landing at the hallway, the
        flights either side of the well and the landing at the back
        (_stair_parts)."""
        top = self.bottom - STAIR_DEPTH
        self.walls.append((x, WALL, STAIR_WIDTH, top - WALL))
        self.openings.append((x, STAIR_WIDTH))
        parts = _stair_parts(x, top, self.bottom, self.floor, outer)
        self.steps += parts.steps
        self.fixtures += parts.fixtures
        self.scenery += parts.scenery
        return (x, top, STAIR_WIDTH, STAIR_DEPTH)


@dataclass
class _StairParts:
    """M2b: a staircase's part on one floor: the steps walked from it, the
    fixtures in the way there and (M2b-2) what is only seen."""

    steps: list[Step] = field(default_factory=list)
    fixtures: list[Fixture] = field(default_factory=list)
    scenery: list[Fixture] = field(default_factory=list)


def _parapet_starts(bottom: int) -> tuple[int, int]:
    """M2b-2: where (y) the level parapets at the building's left and right
    ends begin: where the flight beside them leaves the floor. The left
    staircase's outer flight goes up: its line of nosings meets the floor a
    tread in front of it. The right one's goes down, from its first edge."""
    flights_bottom = bottom - LANDING
    return flights_bottom + round(TREAD), flights_bottom


def _stair_parts(x: int, top: int, bottom: int, floor: int, outer: int) -> _StairParts:
    """The staircase at ``x`` (its inside from ``top`` to ``bottom``, the
    hallway) on ``floor``. M2a: walked (map_data.Step): up the left flight
    to the landing halfway to the floor above (it reaches across the back,
    over the landing halfway to the floor below), and on from it up the next
    floor's right flight; down this floor's right flight to the landing
    halfway down. M2b: between the flights a low wall along each and the
    well, joined across its ends on the floor and on the landing; the ground
    floor has no way down, but (M2b-2) a store room under the floor above's
    flight (_store); the roof's left flight is open down to the top floor's
    (a low wall along its front, parapets round it). M2b-2: on its ``outer`` side
    (-1 left, where the flight goes up; 1 right, where it goes down), the
    building's end, a parapet as high over the steps as the hallway's over
    the floor: a slope along the flights, level along the landings."""
    flights_top = top + LANDING
    flights_bottom = bottom - LANDING
    up_x = x
    down_x = x + FLIGHT + STAIR_WALL
    well_x = up_x + FLIGHT
    landing = (x, top, STAIR_WIDTH, flights_top - top)
    parts = _StairParts()
    flight = (flights_top, flights_bottom - flights_top)  # y, length
    outer_x = x - WALL if outer < 0 else x + STAIR_WIDTH
    slope_bottom = _parapet_starts(bottom)[0 if outer < 0 else 1]
    slope = (outer_x, slope_bottom - STAIR_PARAPET_RUN, WALL, STAIR_PARAPET_RUN)
    beside_landing = (outer_x, top, WALL, max(slope[1], flights_top) - top)

    def treads(flight_x: int, width: int, kind: str) -> list[tuple[str, RectData]]:
        found = []
        for step in range(1, TREADS + 1):
            near = flights_bottom - round((step - 1) * TREAD)
            # The last tread reaches the landing: nowhere is off the steps.
            far = flights_top if step == TREADS else flights_bottom - round(step * TREAD)
            found.append((f"{kind}_{step}", (flight_x, far, width, near - far)))
        return found

    if floor != ROOF:
        parts.steps += [Step(kind, rect) for kind, rect in treads(up_x, FLIGHT, "stair_up")]
        parts.steps.append(Step("landing_up", landing))
        # Up to a tread in under the landing: its underside meets theirs.
        parts.scenery.append(
            Fixture("stair_slab_up", (up_x, flights_bottom - STAIR_PARAPET_RUN, FLIGHT, STAIR_PARAPET_RUN))
        )
        well_wall = "well_wall_ground" if floor == min(FLOORS) else "well_wall_up"
        parts.fixtures.append(Fixture(well_wall, (well_x, flight[0], WELL_WALL, flight[1])))
        parts.fixtures.append(
            Fixture("well_wall_landing_up", (well_x, flights_top - WELL_WALL, STAIR_WALL, WELL_WALL))
        )
        if outer < 0:
            parts.fixtures.append(Fixture("stair_parapet_up", slope))
        parts.fixtures.append(Fixture("stair_parapet_landing", beside_landing))
    if floor > min(FLOORS):
        parts.steps += [Step(kind, rect) for kind, rect in treads(down_x, FLIGHT, "stair_down")]
        parts.steps.append(Step("landing_down", landing))
        parts.scenery.append(Fixture("stair_slab_down", (down_x, flight[0], FLIGHT, flight[1])))
        parts.fixtures.append(
            Fixture("well_wall_down", (down_x - WELL_WALL, flight[0], WELL_WALL, flight[1]))
        )
        parts.fixtures.append(
            Fixture("well_wall_landing_down", (well_x, flights_top - WELL_WALL, STAIR_WALL, WELL_WALL))
        )
        if floor != ROOF:
            parts.fixtures.append(
                Fixture("well_wall_front", (well_x, flights_bottom, STAIR_WALL, WELL_WALL))
            )
        if outer > 0:
            parts.fixtures.append(Fixture("stair_parapet_down", slope))
        parts.fixtures.append(Fixture("stair_parapet_landing_down", beside_landing))
    else:
        store_x = well_x + WELL_WALL
        store_end = x + STAIR_WIDTH
        _store(parts, store_x, store_end, flights_top, WALL if outer > 0 else 0)
    if floor == ROOF:
        # Round the way down: a low wall along the front of what is open
        # (over the top floor's flight up; M2b-2: out to the building's
        # end, and joined to the low wall down), parapets on the walls, behind and on the inner side (the
        # outer side is open over the flights' own).
        guard_x = min(x, outer_x)
        parts.fixtures.append(
            Fixture("roof_guard", (guard_x, flights_bottom, down_x - guard_x, WELL_WALL))
        )
        inner_x = x + STAIR_WIDTH if outer < 0 else x - WALL
        for rect in (
            (x - WALL, top - WALL, STAIR_WIDTH + 2 * WALL, WALL),
            (inner_x, top, WALL, flights_bottom - top),
        ):
            parts.fixtures.append(Fixture("stair_parapet", rect))
    return parts


def _store(parts: _StairParts, start: int, end: int, landing_y: int, beyond: int) -> None:
    """M2b-2 (the user): the store room under the ground floor's landing and
    the last of the flight over it, from x ``start`` to ``end`` (and
    ``beyond``: the building's end): nothing in it, a block with a small
    steel door in its front."""
    front = landing_y + FP_STORE
    parts.fixtures.append(Fixture("store", (start, landing_y, end - start + beyond, FP_STORE)))
    door_x = (start + end - STORE_DOOR) // 2
    parts.scenery += [
        Fixture("store_door", (door_x, front, STORE_DOOR, 2)),
        Fixture("store_door_jamb", (door_x - STORE_DOOR_JAMB, front, STORE_DOOR_JAMB, 3)),
        Fixture("store_door_jamb", (door_x + STORE_DOOR, front, STORE_DOOR_JAMB, 3)),
        Fixture("store_door_header", (door_x, front, STORE_DOOR, 3)),
        Fixture("store_door_window", (door_x + STORE_DOOR // 2 - 1, front, 10, 3)),
        Fixture("store_door_knob", (door_x + STORE_DOOR - 6, front, 3, 5)),
    ]


def _with_gaps(start: int, end: int, y: int, gaps: list[tuple[int, int]]) -> list[RectData]:
    """A wall WALL thick along y from ``start`` to ``end``, but for the
    ``gaps`` (x, width) in it."""
    pieces = []
    for gap_x, gap_width in sorted(gaps):
        if gap_x > start:
            pieces.append((start, y, gap_x - start, WALL))
        start = max(start, gap_x + gap_width)
    if end > start:
        pieces.append((start, y, end - start, WALL))
    return pieces


def _spread(start: int, end: int, count: int) -> list[int]:
    """Where ``count`` windows go from ``start`` to ``end``, as much wall
    between them as at either end."""
    pillar = (end - start - count * WINDOW_WIDTH) / (count + 1)
    return [round(start + pillar + index * (WINDOW_WIDTH + pillar)) for index in range(count)]
