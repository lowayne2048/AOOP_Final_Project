"""Candidate men's restroom layouts at real proportions (R1d-1, R1d-1.1).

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

The user's rules (R1d-1, R1d-1.1): the entrance never looks straight at a
stall door; the sink is the fixture nearest the entrance, yet whoever uses
it stands clear of the way in; the accessible urinal is beside the sink;
the other urinals run from the corner farthest from the entrance, with a
screen between neighbours (none on a corner urinal's wall side); stalls
never stand against the hallway wall; windows are on the top wall (the one
farthest from the hallway), so stalls against it have one inside; the tool
closet looks like a stall but never opens.
"""

from __future__ import annotations

from dataclasses import dataclass, field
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

PX_PER_M = 50

# The real restroom's walkable bounds and outer walls (map_data): every
# prototype is built inside them.
FOOTPRINT = (60, 60, 680, 480)
WALL_THICKNESS = 14
FOOTPRINT_CENTER_X = FOOTPRINT[0] + FOOTPRINT[2] // 2

# R1d-1.1: the player's speeds in a prototype (px/s): walking 1.4 m/s,
# running 5 m/s. The rest of the game keeps its own until it is rescaled.
WALK_SPEED = 70.0
RUN_SPEED = 250.0

# Stalls (u runs along the wall they stand against, v away from it).
STALL_PITCH = 56          # 1.1 m from partition to partition
STALL_DEPTH = 80          # 1.6 m from the back wall to the front panel
PARTITION = 4             # 8 cm partitions and front panels
STALL_DOOR = 38           # 0.76 m door
DOOR_MARGIN = (STALL_PITCH - STALL_DOOR) // 2
STALL_ZONE = STALL_DEPTH + PARTITION
TOILET = (20, 30)         # along the wall, out from it
# Inside a stall, where the user stands: at the back beside the toilet,
# clear of the door's swing (the door is hinged at the toilet's side).
STALL_USE_SPOT = (40, 18)

# Lines (queue spots are body centres, head first).
DOOR_AISLE = 50           # 1.0 m between a stall door and its line
QUEUE_SPACING = 40        # 0.8 m from one person to the next
QUEUE_CAPACITY = 4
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
# Between whoever is washing and the way in (0.4 m).
SINK_CLEARANCE = 20
FAUCET = 6
WINDOW_WIDTH = 48         # 0.96 x 0.72 m, 4:3 across (heights in map_data)
WINDOW_DEPTH = 3          # stands just off the wall, so it is seen on it
WINDOW_SPACING = 100
SCREEN_THICKNESS = 8
SCREEN_GAP = 84           # V5: from the hallway wall to the screen wall (1.7 m)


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
    inside top-left corner, turned into map coordinates on the way in."""

    def __init__(self, width: int, height: int, entrance_x: int) -> None:
        self.width = width
        self.height = height
        self.left = FOOTPRINT_CENTER_X - width // 2
        self.top = RESTROOM_BOTTOM_WALL_Y - height
        self.entrance_x = entrance_x
        self.walls: list[RectData] = []
        self.partitions: list[RectData] = []
        self.fixtures: list[Fixture] = []
        self.stalls: list[StallConfig] = []
        self.queues: list[tuple[Point, ...]] = []

    # --- coordinates ---------------------------------------------------------

    def rect(self, x: int, y: int, width: int, height: int) -> RectData:
        return (self.left + x, self.top + y, width, height)

    def point(self, x: float, y: float) -> Point:
        return (round(self.left + x), round(self.top + y))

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
        shared ones are added twice), its front panel either side of the
        doorway, and its window when it stands against the top wall."""
        for side in (u, u + STALL_PITCH):
            self.partitions.append(
                self.on_wall(wall, side - PARTITION // 2, 0, PARTITION, STALL_ZONE)
            )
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

    def stall_bank(self, wall: Literal["north", "east"], u0: int, count: int) -> None:
        """``count`` stalls side by side against ``wall`` from ``u0``, doors
        facing into the room, hinged at the start end (left or top), each
        with a straight line of QUEUE_CAPACITY spots out from its door."""
        room_id = restroom_id("mens", HOME_FLOOR)
        inward = (0, -1) if wall == "north" else (1, 0)
        for index in range(count):
            u = u0 + index * STALL_PITCH
            self._cubicle(wall, u)
            toilet = self.on_wall(wall, u + 4, 0, *TOILET)
            self.fixtures.append(Fixture("stall", toilet, f"Stall {index + 1}"))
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
                )
            )
            head = STALL_ZONE + DOOR_AISLE + PLAYER_SIZE / 2
            self.queues.append(
                tuple(
                    self.wall_point(wall, middle, head + place * QUEUE_SPACING)
                    for place in range(QUEUE_CAPACITY)
                )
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

    def sink(self, wall: Wall, u: int) -> None:
        """A counter of SINK_BASINS basins along ``wall`` from ``u``, a
        faucet over each."""
        self.fixtures.append(
            Fixture("sink", self.on_wall(wall, u, 0, SINK_LENGTH, SINK_DEPTH), "Sink")
        )
        for basin in range(SINK_BASINS):
            middle = u + 2 + basin * BASIN_PITCH + BASIN_PITCH // 2
            self.fixtures.append(
                Fixture("faucet", self.on_wall(wall, middle - FAUCET // 2, 2, FAUCET, FAUCET))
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

    # --- the map -------------------------------------------------------------

    def build(self, name: str, description: str) -> LayoutPrototype:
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
        )
        return LayoutPrototype(
            name,
            description,
            data,
            (self.left, self.top, self.width, self.height),
            entrance,
            tuple(self.queues),
        )


def _last_door_end(bank: int, count: int = 3) -> int:
    """Where the last of ``count`` stalls from ``bank`` has its door end."""
    return bank + (count - 1) * STALL_PITCH + DOOR_MARGIN + STALL_DOOR


def _v1() -> LayoutPrototype:
    # The right wall from the top: tool closet, three stalls (doors facing
    # left, lines running left); the entrance right below them. Urinals
    # fill the left wall; the accessible urinal and the sink are on the
    # bottom wall, the sink nearest the entrance.
    width = STALL_ZONE + QUEUE_ZONE + PASSAGE + URINAL_ZONE
    height = 4 * STALL_PITCH + 120
    entrance_x = width - ENTRANCE_WIDTH - 12
    room = _Room(width, height, entrance_x)
    room.closet("east", 0)
    room.stall_bank("east", STALL_PITCH, 3)
    sink_start = entrance_x - SINK_CLEARANCE - SINK_LENGTH
    room.sink("south", sink_start)
    room.accessible_urinal("south", sink_start - ACCESSIBLE_PITCH // 2)
    room.urinal_run("west", 0, height, ends_in_corner=True)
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
    height = STALL_ZONE + QUEUE_ZONE + CROSS_AISLE
    clear_of_sink = SINK_DEPTH + SINK_USE_DEPTH + SINK_CLEARANCE + ENTRANCE_WIDTH
    width = max(
        3 * STALL_PITCH + PASSAGE + URINAL_ZONE,
        _last_door_end(0) + DOOR_SIGHT_MARGIN + clear_of_sink,
    )
    entrance_x = width - clear_of_sink
    room = _Room(width, height, entrance_x)
    room.stall_bank("north", 0, 3)
    sink_start = height - 6 - SINK_LENGTH
    room.sink("east", sink_start)
    accessible = sink_start - ACCESSIBLE_PITCH // 2
    room.accessible_urinal("east", accessible)
    room.urinal_run("east", 0, accessible - ACCESSIBLE_PITCH // 2)
    room.windows_between(3 * STALL_PITCH, width)
    return room.build(
        "V2",
        "Stalls along the top wall from the left, lines towards the entrance, "
        "one passage on the right.",
    )


def _v3() -> LayoutPrototype:
    # The right wall from the top: tool closet, three stalls (doors facing
    # left), a solid block; urinals down the left wall from the top corner;
    # the accessible urinal in the bottom-left corner, then the sink and
    # the entrance along the bottom wall.
    width = STALL_ZONE + QUEUE_ZONE + PASSAGE + URINAL_ZONE
    block = 72
    height = 4 * STALL_PITCH + block
    sink_start = ACCESSIBLE_PITCH
    entrance_x = sink_start + SINK_LENGTH + SINK_CLEARANCE
    room = _Room(width, height, entrance_x)
    room.closet("east", 0)
    room.stall_bank("east", STALL_PITCH, 3)
    room.solid(width - STALL_ZONE, 4 * STALL_PITCH, STALL_ZONE, block)
    room.sink("south", sink_start)
    room.accessible_urinal("south", ACCESSIBLE_PITCH // 2)
    room.urinal_run("west", 0, height - ACCESSIBLE_PITCH)
    room.windows_between(0, width - STALL_ZONE)
    return room.build(
        "V3",
        "Tool closet, stalls and a solid block down the right wall; entrance "
        "along the bottom wall past the sink.",
    )


def _v4_room(height: int) -> tuple[_Room, int]:
    """V4 and V5: urinals down the left wall, then a passage, then three
    stalls and the tool closet along the top wall; the entrance in the
    bottom wall, clear of anyone at the sink at the bottom of the left wall
    and of the stall doors. Returns the room and where the stalls start."""
    entrance_x = SINK_DEPTH + SINK_USE_DEPTH + SINK_CLEARANCE
    bank = max(
        URINAL_ZONE + PASSAGE,
        entrance_x + ENTRANCE_WIDTH + DOOR_SIGHT_MARGIN - DOOR_MARGIN,
    )
    width = bank + 4 * STALL_PITCH
    room = _Room(width, height, entrance_x)
    room.stall_bank("north", bank, 3)
    room.closet("north", bank + 3 * STALL_PITCH)
    room.windows_between(0, bank)
    return room, bank


def _v4() -> LayoutPrototype:
    height = STALL_ZONE + QUEUE_ZONE + CROSS_AISLE
    room, _ = _v4_room(height)
    sink_start = height - 6 - SINK_LENGTH
    room.sink("west", sink_start)
    accessible = sink_start - ACCESSIBLE_PITCH // 2
    room.accessible_urinal("west", accessible)
    room.urinal_run("west", 0, accessible - ACCESSIBLE_PITCH // 2)
    return room.build(
        "V4",
        "Stalls and a tool closet along the top wall at the right, lines "
        "towards the hallway; passages on both sides; entrance near the "
        "bottom-left corner.",
    )


def _v5() -> LayoutPrototype:
    # V4 with a short screen wall in front of the entrance: from the
    # hallway, and on stepping in, the player sees a wall; turning right
    # round its end shows the room. The sink is in the entry against the
    # screen; the accessible urinal is just past the screen, beside it.
    height = STALL_ZONE + QUEUE_ZONE + PASSAGE + SCREEN_THICKNESS + SCREEN_GAP
    room, bank = _v4_room(height)
    screen_top = height - SCREEN_GAP - SCREEN_THICKNESS
    screen_end = bank + STALL_PITCH // 2 - PLAYER_SIZE // 2
    room.solid(SINK_DEPTH, screen_top, screen_end - SINK_DEPTH, SCREEN_THICKNESS)
    room.sink("west", height - SCREEN_GAP)
    accessible = screen_top - 4 - RAIL[0] - 10 - ACCESSIBLE_URINAL[0] // 2
    room.accessible_urinal("west", accessible)
    room.urinal_run("west", 0, accessible - ACCESSIBLE_PITCH // 2)
    return room.build(
        "V5",
        "V4 with a screen wall inside the entrance: turn right round it to "
        "see the room.",
    )


LAYOUTS: tuple[LayoutPrototype, ...] = (_v1(), _v2(), _v3(), _v4(), _v5())
LAYOUTS_BY_NAME = {layout.name: layout for layout in LAYOUTS}


def list_layouts() -> str:
    """Every layout's name, size and what it is, one block each."""
    return "\n".join(
        f"{layout.name}  {layout.size_m[0]:.1f} x {layout.size_m[1]:.1f} m\n    {layout.description}"
        for layout in LAYOUTS
    )
