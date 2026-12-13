"""Candidate men's restroom layouts at real proportions (R1d-1 to R1d-1.4).

Static prototypes to walk through in first person (``main.py --layout``):
walls, stalls with working doors, toilets, urinals, sinks and windows, no
NPCs. They follow the user's sketches V1-V4 (docs/art_references/V.jpg)
and one more idea (V5); docs/R1D_LAYOUTS.md compares them.

Sizes live here, not in map_data.py, because these maps must not replace
the real restrooms; the chosen layout moves into map_data.py when it is
adopted. One px is about 2 cm (a body is 24 px, about 0.5 m).

Every layout fits inside the real restroom's footprint (so the top-down
view and the hallway door stay as they are): the room is centred on it, its
bottom wall is the real one (the hallway side), and the rest of the
footprint is solid wall. The entrance is a gap in the bottom wall and the
player arrives facing up (north).

The user's rules (R1d-1 to R1d-1.2): the entrance never looks straight at
a stall door; as in the sketches, the urinal wall holds, from its hallway
end, the sink (nearer the entrance than any urinal, yet whoever uses it
stands clear of the way in), a screen (or a wall), the accessible urinal
and the other urinals, those from the far corner with a screen between
neighbours (none on a corner urinal's wall side); a mirror hangs over the
sink; stalls never stand against the hallway wall; windows are on the top
wall (the one farthest from the hallway), so stalls against it have one
inside, just big enough to climb through; the tool closet looks like a
stall but never opens; partitions stand on metal feet; the toilet is in
the middle of its stall and the stall just deep enough that someone
standing against the toilet, facing the door, is clear of the door swinging
shut (R1d-1.3), whether a boy or a girl (R1d-1.4: the player has a body
the shape of a person here; the toilet is a floor-standing one with a
tank, as is usual in Taiwan).
"""

from __future__ import annotations

from dataclasses import dataclass, field, replace
from typing import Literal

from gender import Gender
from map_data import (
    HOME_FLOOR,
    PLAYER_SIZE,
    RESTROOM_BOTTOM_WALL_Y,
    Door,
    Fixture,
    MapData,
    Point,
    RectData,
    StallConfig,
    hallway_id,
    restroom_id,
)
from restroom_layout import BehindTheWall, Lane, QueueLine, TailJoinLayout, queue_line_for

PX_PER_M = 50

# The real restroom's walkable bounds and outer walls (map_data): every
# prototype is built inside them.
FOOTPRINT = (60, 60, 680, 480)
WALL_THICKNESS = 14
FOOTPRINT_CENTER_X = FOOTPRINT[0] + FOOTPRINT[2] // 2

# R1d-3b: a break runs faster than real time (the user's choice), so in a
# prototype people move this many times as fast as they really would.
TIME_SCALE = 2
# px/s for every real m/s, the game's time taken into account.
SPEED_SCALE = PX_PER_M * TIME_SCALE
# R1d-1.1: the player's speeds in a prototype (px/s): walking 1.4 m/s,
# running 5 m/s, sped up with the game's time (R1d-3b). NPCs walk at their
# own real speeds (NPC.WALK_SPEED_M_S) sped up the same. The rest of the
# game keeps its own until it is rescaled.
WALK_SPEED = 1.4 * SPEED_SCALE
RUN_SPEED = 5.0 * SPEED_SCALE
# R1d-1.4: the player's body in a prototype (across the shoulders, front to
# back, px), turned to the way they face (Player.set_body): a boy 0.5 x
# 0.26 m, a girl 0.4 x 0.28 m. The rest of the game keeps the 24 px square.
BODIES = {"male": (25, 13), "female": (20, 14)}

# Stalls (u runs along the wall they stand against, v away from it).
STALL_PITCH = 61          # 1.22 m from partition to partition (R1d-1.3)
# 1.74 m from the back wall to the front panel (R1d-1.4): the door opens
# inwards, so the stall is as deep as the toilet, a body against it (facing
# the door) and the door's swing, plus 2 cm. 1.72 m is the least that
# works for a girl's body, 1.70 m for a boy's; boys' and girls' stalls are
# the same depth (see the tests).
STALL_DEPTH = 87
PARTITION = 4             # 8 cm partitions and front panels
STALL_DOOR = 38           # 0.76 m door
DOOR_MARGIN = (STALL_PITCH - STALL_DOOR) // 2
STALL_ZONE = STALL_DEPTH + PARTITION
# A floor-standing toilet with a tank (R1d-1.4): 0.4 x 0.7 m in all, the
# tank the back 0.18 m of it.
TOILET = (20, 35)         # along the wall, out from it
TOILET_TANK = 9
# The toilet stands in the middle of its stall, against the back wall.
TOILET_U = round((STALL_PITCH - TOILET[0]) / 2)
# A metal foot under each partition's front end, shared by the stalls
# either side (R1d-1.2): how far it runs along the partition.
FOOT = 8
# Inside a stall, where an NPC using it stands (a body's centre, R1d-3a: a
# person's body, facing the door): right in front of the toilet, the deeper
# (a girl's) body touching it, so either is clear of the door's swing.
STALL_USE_SPOT = (STALL_PITCH // 2, TOILET[1] + max(depth for _, depth in BODIES.values()) // 2)

# Lines (queue spots are body centres, head first).
DOOR_AISLE = 50           # 1.0 m between a stall door and its line
QUEUE_SPACING = 40        # 0.8 m from one person to the next
# M1b.1: the women's restroom lines up closer (0.64 m), so a full line of
# stall 1 or 2 stays clear of the people at the sink behind the screen wall.
WOMEN_QUEUE_SPACING = 32
QUEUE_CAPACITY = 4
# R1d-3b: half the width of the strip in front of a stall counted as its
# line, and how far beside the line someone walks to step into it (half
# the way to the next line).
QUEUE_HALF_WIDTH = 20
QUEUE_APPROACH_OFFSET = 30
# R1d-3b: half the width of an NPC's way (V5).
WAY_HALF_WIDTH = 13
QUEUE_ZONE = DOOR_AISLE + (QUEUE_CAPACITY - 1) * QUEUE_SPACING + PLAYER_SIZE

PASSAGE = 60              # 1.2 m: two people pass each other, just
CROSS_AISLE = 92          # in front of the entrance, below the lines
ENTRANCE_WIDTH = 60       # 1.2 m doorway with no door
# Room beside a stall door the entrance keeps clear of, so it does not
# look straight at the door.
DOOR_SIGHT_MARGIN = 5

# Along the walls.
URINAL = (20, 18)         # along the wall, out from it
URINAL_PITCH = 40         # 0.8 m
URINAL_SCREEN = (4, 20)   # a privacy screen: thickness, out from the wall
URINAL_USE_DEPTH = 30     # where someone at a urinal stands
URINAL_ZONE = URINAL[1] + URINAL_USE_DEPTH
ACCESSIBLE_URINAL = (24, 20)
ACCESSIBLE_PITCH = 56     # room for the grab rails either side
RAIL = (4, 16)            # a grab rail: thickness, how far it sticks out
SINK_DEPTH = 28           # 0.56 m
BASIN_PITCH = 40          # 0.8 m for each person washing
SINK_BASINS = 2
SINK_LENGTH = SINK_BASINS * BASIN_PITCH + 4
SINK_USE_DEPTH = 30       # where someone washing stands
SINK_SCREEN = (4, 30)     # between the sink and the accessible urinal
SINK_WALL_GAP = 6         # from the sink to the hallway-side corner
MIRROR_DEPTH = 2          # flat on the wall over the sink
# Between whoever is washing and the way in (0.2 m; M1b.1: was 0.4, so the
# room is six stalls wide).
SINK_CLEARANCE = 10
# M1b.1: the women's sink, against the back of the screen wall, which is
# a little longer there (3.2 m): four basins 0.74 m apart.
WOMEN_SINK_BASINS = 4
WOMEN_BASIN_PITCH = 37
WOMEN_SCREEN_LENGTH = 160
# M4-1: how far the NPCs' ways behind the women's screen wall keep from the
# tails of the lines on one side and the washbasins on the other.
BEHIND_CLEARANCE = 18
FAUCET = 6
WINDOW_WIDTH = 32         # 0.64 x 0.48 m, 4:3 across (heights in map_data)
WINDOW_DEPTH = 3          # stands just off the wall, so it is seen on it
WINDOW_SPACING = 100
SCREEN_THICKNESS = 8
SCREEN_GAP = 84           # V5: from the hallway wall to the screen wall (1.7 m)
URINALS_AT_LEAST = 5


Wall = Literal["north", "east", "south", "west"]


@dataclass(frozen=True)
class LayoutPrototype:
    """One candidate layout: its map, and the design points the tests and
    the top-down view use (queue spots per stall, head first)."""

    name: str
    description: str
    map: MapData
    room: RectData
    entrance: RectData
    queue_spots: tuple[tuple[Point, ...], ...]
    room_id: str = field(default_factory=lambda: restroom_id("mens", HOME_FLOOR))

    @property
    def size_m(self) -> tuple[float, float]:
        return (self.room[2] / PX_PER_M, self.room[3] / PX_PER_M)


class _Room:
    """Builds one prototype: room-local coordinates, (0, 0) the room's
    inside top-left corner, turned into map coordinates on the way in.

    M1b: ``origin`` puts the room's inside top-left corner elsewhere on the
    map (by default it stands in the real restroom's footprint), and
    ``mirrored`` builds it left for right (x = 0 is then its right wall), as
    the women's restroom at the other end of a floor."""

    def __init__(
        self,
        width: int,
        height: int,
        entrance_x: int,
        *,
        origin: Point | None = None,
        mirrored: bool = False,
        room_id: str | None = None,
    ) -> None:
        self.width = width
        self.height = height
        if origin is None:
            origin = (FOOTPRINT_CENTER_X - width // 2, RESTROOM_BOTTOM_WALL_Y - height)
        self.left, self.top = origin
        self.mirrored = mirrored
        self.room_id = room_id if room_id is not None else restroom_id("mens", HOME_FLOOR)
        self.entrance_x = entrance_x
        self.walls: list[RectData] = []
        self.partitions: list[RectData] = []
        self.fixtures: list[Fixture] = []
        self.stalls: list[StallConfig] = []
        self.queues: list[tuple[Point, ...]] = []
        self.queue_spacing = QUEUE_SPACING
        self._feet: set[RectData] = set()

    # --- coordinates ---------------------------------------------------------

    def rect(self, x: int, y: int, width: int, height: int) -> RectData:
        if self.mirrored:
            x = self.width - x - width
        return (self.left + x, self.top + y, width, height)

    def point(self, x: float, y: float) -> Point:
        if self.mirrored:
            x = self.width - x
        return (round(self.left + x), round(self.top + y))

    def entrance_rect(self) -> RectData:
        """M1b: the gap in the bottom wall (the wall's own thickness)."""
        return self.rect(self.entrance_x, self.height, ENTRANCE_WIDTH, WALL_THICKNESS)

    def on_wall(self, wall: Wall, u: int, v: int, du: int, dv: int) -> RectData:
        """A rect ``du`` along ``wall`` from ``u`` and ``dv`` out from it
        from ``v``. u runs left to right on the north and south walls and
        top to bottom on the east and west ones."""
        if wall == "north":
            return self.rect(u, v, du, dv)
        if wall == "south":
            return self.rect(u, self.height - v - dv, du, dv)
        if wall == "west":
            return self.rect(v, u, dv, du)
        return self.rect(self.width - v - dv, u, dv, du)

    def wall_point(self, wall: Wall, u: float, v: float) -> Point:
        if wall == "north":
            return self.point(u, v)
        if wall == "south":
            return self.point(u, self.height - v)
        if wall == "west":
            return self.point(v, u)
        return self.point(self.width - v, u)

    # --- stalls --------------------------------------------------------------

    def _cubicle(self, wall: Literal["north", "east"], u: int) -> None:
        """The partitions of one stall-sized cubicle at ``u`` (both sides;
        shared ones are added twice) with a foot under each front end (one
        for both stalls), its front panel either side of the doorway, and
        its window when it stands against the top wall."""
        for side in (u, u + STALL_PITCH):
            self.partitions.append(
                self.on_wall(wall, side - PARTITION // 2, 0, PARTITION, STALL_ZONE)
            )
            foot = self.on_wall(wall, side - PARTITION // 2, STALL_ZONE - FOOT, PARTITION, FOOT)
            if foot not in self._feet:
                self._feet.add(foot)
                self.fixtures.append(Fixture("partition_foot", foot))
        self.partitions.append(self.on_wall(wall, u, STALL_DEPTH, DOOR_MARGIN, PARTITION))
        self.partitions.append(
            self.on_wall(
                wall,
                u + DOOR_MARGIN + STALL_DOOR,
                STALL_DEPTH,
                STALL_PITCH - DOOR_MARGIN - STALL_DOOR,
                PARTITION,
            )
        )
        if wall == "north":
            self.window(u + (STALL_PITCH - WINDOW_WIDTH) // 2)

    def stall_bank(
        self, wall: Literal["north", "east"], u0: int, count: int, *, lines: bool = False
    ) -> None:
        """``count`` stalls side by side against ``wall`` from ``u0``, doors
        facing into the room, hinged at the start end (left or top), each
        with a straight line of QUEUE_CAPACITY spots out from its door
        (R1d-3b: given to the stalls as their queue lines with ``lines``, for
        a layout whose NPCs line up there)."""
        room_id = self.room_id
        inward = (0, -1) if wall == "north" else (1, 0)
        # M1b: built left for right, a door on the top wall is hinged at its
        # right end (east-wall stalls are never mirrored).
        hinge = "end" if self.mirrored and wall == "north" else "start"
        for index in range(count):
            u = u0 + index * STALL_PITCH
            self._cubicle(wall, u)
            toilet = self.on_wall(wall, u + TOILET_U, 0, *TOILET)
            self.fixtures.append(Fixture("stall", toilet, f"Stall {index + 1}"))
            self.fixtures.append(
                Fixture("toilet_tank", self.on_wall(wall, u + TOILET_U, 0, TOILET[0], TOILET_TANK))
            )
            middle = u + STALL_PITCH / 2
            self.stalls.append(
                StallConfig(
                    stall_id=f"{room_id}-{index + 1}",
                    restroom_id=room_id,
                    door_rect=self.on_wall(
                        wall, u + DOOR_MARGIN, STALL_DEPTH, STALL_DOOR, PARTITION
                    ),
                    interaction_point=self.wall_point(wall, middle, STALL_ZONE + 20),
                    inward_direction=inward,
                    hinge_side=hinge,
                    inside_interaction_point=self.wall_point(
                        wall, middle, STALL_DEPTH - 24
                    ),
                    interior_rect=self.on_wall(
                        wall,
                        u + PARTITION // 2,
                        0,
                        STALL_PITCH - PARTITION,
                        STALL_DEPTH + PARTITION // 2,
                    ),
                    toilet_rect=toilet,
                    npc_use_point=self.wall_point(wall, u + STALL_USE_SPOT[0], STALL_USE_SPOT[1]),
                    queue=self._queue_line(wall, middle) if lines else None,
                )
            )
            head = STALL_ZONE + DOOR_AISLE + PLAYER_SIZE / 2
            self.queues.append(
                tuple(
                    self.wall_point(wall, middle, head + place * self.queue_spacing)
                    for place in range(QUEUE_CAPACITY)
                )
            )

    def _queue_line(self, wall: Literal["north", "east"], middle: float) -> QueueLine:
        """R1d-3b: the line out from the door of the stall whose middle is
        at ``middle``: its places are the design's queue spots."""
        out = (0, 1) if wall == "north" else (-1, 0)
        return queue_line_for(
            self.wall_point(wall, middle, STALL_ZONE + 20),
            front=self.wall_point(wall, middle, STALL_ZONE),
            direction=out,
            side=((-1, 0) if self.mirrored else (1, 0)) if wall == "north" else (0, 1),
            head_distance=DOOR_AISLE + PLAYER_SIZE // 2,
            spacing=self.queue_spacing,
            capacity=QUEUE_CAPACITY,
            approach_offset=QUEUE_APPROACH_OFFSET,
            half_width=QUEUE_HALF_WIDTH,
            front_thickness=PARTITION,
        )

    def closet(self, wall: Literal["north", "east"], u: int) -> None:
        """A tool closet built like a stall, its door shut for good: a
        fixture in the doorway, coloured and as tall as a stall door."""
        self._cubicle(wall, u)
        self.fixtures.append(
            Fixture(
                "closet_door",
                self.on_wall(wall, u + DOOR_MARGIN, STALL_DEPTH, STALL_DOOR, PARTITION),
                "Tools",
            )
        )

    def solid(self, x: int, y: int, width: int, height: int) -> None:
        self.walls.append(self.rect(x, y, width, height))

    # --- along the walls -------------------------------------------------------

    def window(self, x: int) -> None:
        self.fixtures.append(
            Fixture("window", self.rect(x, 0, WINDOW_WIDTH, WINDOW_DEPTH), "Window")
        )

    def windows_between(self, start: int, end: int) -> None:
        """Windows evenly along the top wall from ``start`` to ``end``."""
        count = (end - start) // WINDOW_SPACING
        if count == 0 and end - start >= WINDOW_WIDTH + 20:
            count = 1
        for index in range(count):
            middle = start + (end - start) * (2 * index + 1) / (2 * count)
            self.window(round(middle - WINDOW_WIDTH / 2))

    def sink(
        self,
        wall: Wall,
        u: int,
        *,
        v: int = 0,
        basins: int = SINK_BASINS,
        pitch: int = BASIN_PITCH,
    ) -> None:
        """A counter of ``basins`` basins ``pitch`` apart along ``wall``
        from ``u``, a faucet over each and a mirror on the wall above; ``v``
        out from the wall (M1b.1: against the back of the screen wall)."""
        length = basins * pitch + 4
        self.fixtures.append(
            Fixture("sink", self.on_wall(wall, u, v, length, SINK_DEPTH), "Sink")
        )
        self.fixtures.append(
            Fixture("mirror", self.on_wall(wall, u + 2, v, length - 4, MIRROR_DEPTH), "Mirror")
        )
        for basin in range(basins):
            middle = u + 2 + basin * pitch + pitch // 2
            self.fixtures.append(
                Fixture("faucet", self.on_wall(wall, middle - FAUCET // 2, v + 2, FAUCET, FAUCET))
            )

    def accessible_urinal(self, wall: Wall, middle: int) -> None:
        width, depth = ACCESSIBLE_URINAL
        self.fixtures.append(
            Fixture(
                "urinal_accessible",
                self.on_wall(wall, middle - width // 2, 0, width, depth),
                "Accessible urinal",
            )
        )
        for side in (-1, 1):
            u = middle + side * (width // 2 + 10) - (RAIL[0] if side < 0 else 0)
            self.fixtures.append(Fixture("rail", self.on_wall(wall, u, 0, *RAIL)))

    def urinal_run(self, wall: Wall, corner: int, stop: int, *, ends_in_corner: bool = False) -> None:
        """As many urinals as fit along ``wall`` from the ``corner`` u
        towards ``stop`` (either way), at least URINAL_PITCH apart and
        spread evenly to fill it, a screen between neighbours and one after
        the last (none there when the run ends in a corner too)."""
        span = stop - corner
        count = abs(span) // URINAL_PITCH
        step = span / count
        for index in range(count):
            middle = round(corner + step * (index + 0.5))
            self.fixtures.append(
                Fixture(
                    "urinal",
                    self.on_wall(wall, middle - URINAL[0] // 2, 0, *URINAL),
                    "Urinal",
                )
            )
        last_screen = count if not ends_in_corner else count - 1
        for index in range(1, last_screen + 1):
            between = round(corner + step * index)
            self.fixtures.append(
                Fixture(
                    "urinal_screen",
                    self.on_wall(wall, between - URINAL_SCREEN[0] // 2, 0, *URINAL_SCREEN),
                )
            )

    def urinal_wall(self, wall: Literal["east", "west"], screen: bool = True) -> None:
        """The urinal wall as in the sketches, from its hallway end up: the
        sink, a screen (unless a wall already stands there), the accessible
        urinal, then urinals from the top corner down to it."""
        sink_start = self.height - SINK_WALL_GAP - SINK_LENGTH
        self.sink(wall, sink_start)
        screen_u = sink_start - 2 - SINK_SCREEN[0]
        if screen:
            self.fixtures.append(
                Fixture("sink_screen", self.on_wall(wall, screen_u, 0, *SINK_SCREEN))
            )
        accessible = screen_u - 2 - ACCESSIBLE_PITCH // 2
        self.accessible_urinal(wall, accessible)
        self.urinal_run(wall, 0, accessible - ACCESSIBLE_PITCH // 2)

    # --- the map -------------------------------------------------------------

    def build(
        self, name: str, description: str, npc_layout: TailJoinLayout | None = None
    ) -> LayoutPrototype:
        x, y, width, height = FOOTPRINT
        right = self.left + self.width
        bottom = RESTROOM_BOTTOM_WALL_Y
        solid = [
            (x, y, self.left - x, height),
            (right, y, x + width - right, height),
            (self.left, y, self.width, self.top - y),
            (self.left, bottom, self.entrance_x, WALL_THICKNESS),
            (
                self.left + self.entrance_x + ENTRANCE_WIDTH,
                bottom,
                self.width - self.entrance_x - ENTRANCE_WIDTH,
                WALL_THICKNESS,
            ),
        ]
        walls = [rect for rect in solid if rect[2] > 0 and rect[3] > 0] + self.walls
        entrance = (self.left + self.entrance_x, bottom, ENTRANCE_WIDTH, WALL_THICKNESS)
        door_left = entrance[0]
        # The way out reaches into the room as far as the real one does.
        exit_rect = (door_left, bottom - 14, ENTRANCE_WIDTH, y + height - bottom + 14)
        spawn = (door_left + (ENTRANCE_WIDTH - PLAYER_SIZE) // 2, 464)
        data = MapData(
            name=f"Men's restroom ({name})",
            background=(198, 218, 228),
            walkable_bounds=FOOTPRINT,
            walls=tuple(walls),
            fixtures=tuple(self.fixtures),
            doors=(Door(exit_rect, hallway_id(HOME_FLOOR), spawn, "Exit"),),
            spawn=spawn,
            stalls=tuple(self.stalls),
            gender=Gender.MALE,
            partitions=tuple(self.partitions),
            npc_layout=npc_layout,
        )
        return LayoutPrototype(
            name,
            description,
            data,
            (self.left, self.top, self.width, self.height),
            entrance,
            tuple(self.queues),
        )


# How long the urinal wall must be for URINALS_AT_LEAST urinals.
URINAL_WALL = (
    URINALS_AT_LEAST * URINAL_PITCH
    + ACCESSIBLE_PITCH
    + 4
    + SINK_SCREEN[0]
    + SINK_LENGTH
    + SINK_WALL_GAP
)


def _last_door_end(bank: int, count: int = 3) -> int:
    """Where the last of ``count`` stalls from ``bank`` has its door end."""
    return bank + (count - 1) * STALL_PITCH + DOOR_MARGIN + STALL_DOOR


def _v1() -> LayoutPrototype:
    # The right wall from the top: tool closet, three stalls (doors facing
    # left, lines running left); the entrance right below them. The left
    # wall from the bottom: sink, accessible urinal, urinals.
    width = STALL_ZONE + QUEUE_ZONE + PASSAGE + URINAL_ZONE
    height = max(4 * STALL_PITCH + 120, URINAL_WALL)
    entrance_x = width - ENTRANCE_WIDTH - 12
    room = _Room(width, height, entrance_x)
    room.closet("east", 0)
    room.stall_bank("east", STALL_PITCH, 3)
    room.urinal_wall("west")
    room.windows_between(0, width - STALL_ZONE)
    return room.build(
        "V1",
        "Tool closet and stalls down the right wall, doors facing left, "
        "entrance right below them.",
    )


def _v2() -> LayoutPrototype:
    # Stalls along the top wall from the left corner, doors facing down,
    # lines running down towards the entrance; one passage on the right.
    # Down the right wall: urinals from the top corner, the accessible
    # urinal, the sink; the entrance to the sink's left, clear of anyone
    # washing and of the stall doors.
    # (The wall must hold URINAL_WALL; this height does.)
    height = STALL_ZONE + QUEUE_ZONE + CROSS_AISLE
    clear_of_sink = SINK_DEPTH + SINK_USE_DEPTH + SINK_CLEARANCE + ENTRANCE_WIDTH
    width = max(
        3 * STALL_PITCH + PASSAGE + URINAL_ZONE,
        _last_door_end(0) + DOOR_SIGHT_MARGIN + clear_of_sink,
    )
    entrance_x = width - clear_of_sink
    room = _Room(width, height, entrance_x)
    room.stall_bank("north", 0, 3)
    room.urinal_wall("east")
    room.windows_between(3 * STALL_PITCH, width)
    return room.build(
        "V2",
        "Stalls along the top wall from the left, lines towards the entrance, "
        "one passage on the right.",
    )


def _v3() -> LayoutPrototype:
    # The right wall from the top: tool closet, three stalls (doors facing
    # left), a solid block; the left wall from the bottom: sink, accessible
    # urinal, urinals; the entrance in the bottom wall left of middle,
    # clear of anyone at the sink.
    width = STALL_ZONE + QUEUE_ZONE + PASSAGE + URINAL_ZONE
    height = URINAL_WALL
    block = height - 4 * STALL_PITCH
    entrance_x = SINK_DEPTH + SINK_USE_DEPTH + SINK_CLEARANCE
    room = _Room(width, height, entrance_x)
    room.closet("east", 0)
    room.stall_bank("east", STALL_PITCH, 3)
    room.solid(width - STALL_ZONE, 4 * STALL_PITCH, STALL_ZONE, block)
    room.urinal_wall("west")
    room.windows_between(0, width - STALL_ZONE)
    return room.build(
        "V3",
        "Tool closet, stalls and a solid block down the right wall; entrance "
        "along the bottom wall past the sink.",
    )


def _v4_room(
    height: int,
    *,
    lines: bool = False,
    origin: Point | None = None,
    mirrored: bool = False,
    room_id: str | None = None,
    women: bool = False,
) -> tuple[_Room, int]:
    """V4 and V5: urinals down the left wall, then a passage, then three
    stalls and the tool closet along the top wall; the entrance in the
    bottom wall, clear of anyone at the sink at the bottom of the left wall
    and of the stall doors. Returns the room and where the stalls start.
    M1b, ``women``: no urinals; stalls fill the top wall instead (M1b.1:
    the tool closet in the corner over the sink, the stalls after it)."""
    entrance_x = SINK_DEPTH + SINK_USE_DEPTH + SINK_CLEARANCE
    bank = max(
        URINAL_ZONE + PASSAGE,
        entrance_x + ENTRANCE_WIDTH + DOOR_SIGHT_MARGIN - DOOR_MARGIN,
    )
    width = bank + 4 * STALL_PITCH
    room = _Room(width, height, entrance_x, origin=origin, mirrored=mirrored, room_id=room_id)
    if women:
        room.queue_spacing = WOMEN_QUEUE_SPACING
        room.closet("north", 0)
        room.stall_bank("north", STALL_PITCH, width // STALL_PITCH - 1, lines=lines)
        return room, STALL_PITCH
    room.stall_bank("north", bank, 3, lines=lines)
    room.closet("north", bank + 3 * STALL_PITCH)
    room.windows_between(0, bank)
    return room, bank


def _v4() -> LayoutPrototype:
    height = STALL_ZONE + QUEUE_ZONE + CROSS_AISLE
    room, _ = _v4_room(height)
    room.urinal_wall("west")
    return room.build(
        "V4",
        "Stalls and a tool closet along the top wall at the right, lines "
        "towards the hallway; passages on both sides; entrance near the "
        "bottom-left corner.",
    )


# M1b.1: 9 m deep, as deep as a classroom; the passage below the lines
# (where the ways up to them cross the way out) has the rest: 1.46 m.
V5_HEIGHT = 9 * PX_PER_M
assert V5_HEIGHT >= STALL_ZONE + QUEUE_ZONE + PASSAGE + SCREEN_THICKNESS + SCREEN_GAP


def v5_room(
    *,
    origin: Point | None = None,
    mirrored: bool = False,
    room_id: str | None = None,
    women: bool = False,
) -> tuple[_Room, int]:
    """V5 (see _v5), built where ``origin`` says (M1b: on a floor of the
    big map), left for right if ``mirrored``, a women's restroom if
    ``women`` (no urinals, stalls instead: _v4_room). Returns the room and
    where its screen wall ends (from the left wall, unmirrored)."""
    # V4 with a short screen wall in front of the entrance: from the
    # hallway, and on stepping in, the player sees a wall; turning right
    # round its end shows the room. The sink is in the entry against the
    # screen (M1b.1: the women's is behind it, facing the stalls); the accessible urinal is just past the screen, beside it.
    # The screen wall runs from the left wall and stops at 2.4 m, short of
    # the ceiling (R1d-1.2): a fixture that blocks like a wall.
    height = V5_HEIGHT
    room, _ = _v4_room(
        height, lines=True, origin=origin, mirrored=mirrored, room_id=room_id, women=women
    )
    bank = max(
        URINAL_ZONE + PASSAGE,
        room.entrance_x + ENTRANCE_WIDTH + DOOR_SIGHT_MARGIN - DOOR_MARGIN,
    )
    screen_top = height - SCREEN_GAP - SCREEN_THICKNESS
    screen_end = WOMEN_SCREEN_LENGTH if women else bank + STALL_PITCH // 2 - PLAYER_SIZE // 2
    if mirrored and not women:
        # M4-1: a man's body is an odd 25 px wide and reaches 1 px further
        # on its right: clear of the wall up the first line this way too.
        screen_end -= 1
    room.fixtures.append(
        Fixture("screen_wall", room.rect(0, screen_top, screen_end, SCREEN_THICKNESS), "Screen wall")
    )
    if women:
        # M1b.1: behind the screen wall, against it, facing the stalls.
        room.sink(
            "south",
            0,
            v=height - screen_top,
            basins=WOMEN_SINK_BASINS,
            pitch=WOMEN_BASIN_PITCH,
        )
        assert WOMEN_SINK_BASINS * WOMEN_BASIN_PITCH + 4 <= screen_end
        # M4-1: no room between the last line and the side wall to walk up
        # beside it (someone cutting in): up its other side.
        room.stalls[:] = [_beside_within(config, room) for config in room.stalls]
    else:
        room.sink("west", height - SCREEN_GAP)
        accessible = screen_top - 4 - RAIL[0] - 10 - ACCESSIBLE_URINAL[0] // 2
        room.accessible_urinal("west", accessible)
        room.urinal_run("west", 0, accessible - ACCESSIBLE_PITCH // 2)
    return room, screen_end


def _beside_within(config: StallConfig, room: _Room) -> StallConfig:
    line = config.queue
    assert line is not None
    x, _ = line.point(line.along(line.head), line.across(line.head) + line.approach_offset)
    if room.left + PLAYER_SIZE <= x <= room.left + room.width - PLAYER_SIZE:
        return config
    return replace(config, queue=replace(line, approach_offset=-line.approach_offset))


def _v5() -> LayoutPrototype:
    room, screen_end = v5_room()
    return room.build(
        "V5",
        "V4 with a screen wall inside the entrance: turn right round it to "
        "see the room.",
        v5_ways(room, screen_end),
    )


def v5_ways(room: _Room, screen_end: int, *, women: bool = False) -> TailJoinLayout:
    """R1d-3b: V5's ways for NPCs, after the user's flow sketch
    (docs/art_references/V5動線圖.jpg). In by the right half of the
    entrance and along near the hallway wall, round the end of the screen
    wall to the look point; out down beside one's own line, along nearer
    the screen wall and by the left half of the entrance. The two ways
    along the bottom of the room never meet; going up to a line crosses
    the way out. M4-1: ``women``, the big map's: the lines that stand
    behind the screen wall, with the washbasins against it, are reached and
    left round its end (BehindTheWall)."""
    foyer_top = room.height - SCREEN_GAP  # just under the screen wall
    out_v = foyer_top + PLAYER_SIZE
    in_v = room.height - PLAYER_SIZE - 2
    quarter = ENTRANCE_WIDTH // 4
    far = room.width - PLAYER_SIZE
    look = room.point(screen_end + PLAYER_SIZE, in_v)
    exit_foot = room.point(room.entrance_x + quarter, out_v)
    # Out of a stall: down beside its line on the side away from the
    # entrance, halfway to the next line (the last one: as far beyond it).
    columns = [config.interaction_point[0] for config in room.stalls]
    door_y = room.stalls[0].interaction_point[1]
    out_y = exit_foot[1]
    gaps = []
    for index, (config, column) in enumerate(zip(room.stalls, columns)):
        if index + 1 < len(columns):
            x = (column + columns[index + 1]) / 2
        else:
            x = column + (column - columns[index - 1]) / 2
            if not room.left + PLAYER_SIZE <= x <= room.left + room.width - PLAYER_SIZE:
                # M4-1: the wall is too near (the women's): the gap before it.
                x = (column + columns[index - 1]) / 2
        gaps.append((config.stall_id, Lane((x, out_y), (x, door_y), WAY_HALF_WIDTH)))
    behind = _behind_the_screen(room, screen_end, columns, gaps) if women else None
    if behind is not None:
        back_y = behind.out_lane.start[1]
        gaps = [
            (owner, Lane((gap.start[0], back_y), gap.end, WAY_HALF_WIDTH))
            if behind.hides(gap.start)
            else (owner, gap)
            for owner, gap in gaps
        ]
    return TailJoinLayout(
        entry=room.point(room.entrance_x + ENTRANCE_WIDTH - quarter, in_v),
        exit=room.point(room.entrance_x + quarter, room.height - PLAYER_SIZE // 2),
        way_in=(look,),
        in_lane=Lane(look, room.point(far, in_v), WAY_HALF_WIDTH),
        out_lane=Lane(exit_foot, room.point(far, out_v), WAY_HALF_WIDTH),
        exit_gaps=tuple(gaps),
        behind=behind,
    )


def _behind_the_screen(
    room: _Room, screen_end: int, columns: list[float], gaps: list[tuple[str, Lane]]
) -> BehindTheWall:
    """M4-1: in along just under the tails of the lines, out along just
    above the washbasins; in from the column of the first line clear of the
    wall, out to the first gap clear of it."""
    limit = room.point(screen_end + PLAYER_SIZE // 2, 0)
    sink = next(thing.rect for thing in room.fixtures if thing.kind == "sink")
    line = room.stalls[0].queue
    assert line is not None
    in_y = line.place(line.capacity - 1)[1] + PLAYER_SIZE // 2 + BEHIND_CLEARANCE
    out_y = sink[1] - BEHIND_CLEARANCE
    toward = 1 if room.mirrored else -1  # in behind the wall

    def clear(xs: list[float]) -> float:
        return next(x for x in xs if (x - limit[0]) * toward < 0)

    in_x, out_x = clear(columns), clear([gap.start[0] for _, gap in gaps])
    last = columns[0]
    return BehindTheWall(
        in_lane=Lane((in_x, in_y), (last, in_y), WAY_HALF_WIDTH),
        out_lane=Lane((out_x, out_y), (last, out_y), WAY_HALF_WIDTH),
        limit=(limit[0], in_y),
    )


LAYOUTS: tuple[LayoutPrototype, ...] = (_v1(), _v2(), _v3(), _v4(), _v5())
LAYOUTS_BY_NAME = {layout.name: layout for layout in LAYOUTS}


def list_layouts() -> str:
    """Every layout's name, size and what it is, one block each."""
    return "\n".join(
        f"{layout.name}  {layout.size_m[0]:.1f} x {layout.size_m[1]:.1f} m\n    {layout.description}"
        for layout in LAYOUTS
    )
