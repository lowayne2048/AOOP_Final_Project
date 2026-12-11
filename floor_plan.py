"""One floor of the school as a single map (M1b, the big map).

The user's decisions (2026-12-11, NOTES "下一步" 8): the hallway runs along
the bottom, a parapet on its outer side; above it, side by side, from left
to right: a staircase, a restroom, six classrooms, a restroom, a staircase
(docs/art_references/V.jpg). A restroom's bottom wall faces the hallway
(V5's entrance is in it). The men's restroom is V5 (layout_prototypes);
the women's is V5 built left for right, its urinals replaced by stalls.
The restrooms alternate ends from floor to floor (map_data.LEFT_RESTROOM).
A classroom is walked into, the player starting at a desk.

M1b is a static map: no NPCs, and the stairs are not walked yet (M2). Like
the layout prototypes, its sizes live here, not in map_data.py, until the
big map replaces the game's scenes. One px is 2 cm (PX_PER_M).
"""

from __future__ import annotations

from dataclasses import dataclass

from layout_prototypes import PX_PER_M, V5_HEIGHT, WALL_THICKNESS, v5_room
from map_data import (
    FLOORS,
    LEFT_RESTROOM,
    Fixture,
    MapData,
    Point,
    RectData,
    floor_label,
    restroom_id,
)

WALL = WALL_THICKNESS  # 0.28 m
# The rooms along the hallway are this deep inside (9 m).
ROOM_DEPTH = 9 * PX_PER_M
HALLWAY_WIDTH = 3 * PX_PER_M
PARAPET = (10, 65)  # 0.2 m thick, 1.3 m high (map_data FP heights)
CEILING = round(3.2 * PX_PER_M)

# A classroom: 10 m along the hallway, 9 m deep (90 m²); a door 1.0 m
# wide at each end of its hallway wall, 0.5 m from the corner: the front
# one by the blackboard (the left wall), the back one by the cabinets.
CLASSROOM_WIDTH = 10 * PX_PER_M
CLASSROOM_DOOR = PX_PER_M
CLASSROOM_DOOR_INSET = PX_PER_M // 2
# Desks face the blackboard: six rows from the front, six columns across.
FRONT_ZONE = 2 * PX_PER_M  # the teacher's desk and the blackboard
DESK = (22, 30)  # 0.45 m front to back, 0.6 m across
CHAIR = (20, 20)  # 0.4 x 0.4 m, behind the desk
CHAIR_GAP = 4
ROW_PITCH = 55  # 1.1 m from desk to desk
ROWS = COLUMNS = 6
TEACHER_DESK = (30, 50)  # 0.6 m deep, 1.0 m wide
BLACKBOARD = (3, 200)  # on the left wall, 4 m long
CABINET_DEPTH = 22  # along the back wall, clear of the back door
CABINET_CLEAR = 80
# M1b: the player's seat (row from the front, column from the top wall),
# the same in every classroom; its chair is pulled out (not there).
PLAYER_SEAT = (3, 3)

# A staircase (a U-shaped one, two flights): 3.2 m along the hallway,
# 6.0 m deep (a 1.5 m landing at each end of 2.97 m flights); the flights
# 1.5 m wide either side of a solid wall (the user's choice for now; really
# a parapet-high one). Each flight has 12 risers of 15 cm and 11 treads of
# 27 cm (3.6 m from floor to floor). Up on the left flight, down on the
# right one, as the stairs already are (map_data).
STAIR_WIDTH = round(3.2 * PX_PER_M)
STAIR_DEPTH = 6 * PX_PER_M
LANDING = round(1.5 * PX_PER_M)
FLIGHT = round(1.5 * PX_PER_M)
STAIR_WALL = STAIR_WIDTH - 2 * FLIGHT
TREADS = 11
TREAD = 0.27 * PX_PER_M


@dataclass(frozen=True)
class FloorPlan:
    """One floor: its map and where things are on it."""

    floor: int
    map: MapData
    # The inside of each classroom, class 1 (left) to 6.
    classrooms: tuple[RectData, ...]
    # Seat centres per classroom, row by row from the front.
    seats: tuple[tuple[Point, ...], ...]
    # The inside of each restroom and staircase, left to right.
    restrooms: tuple[RectData, ...]
    stairwells: tuple[RectData, ...]

    @property
    def location_id(self) -> str:
        return floor_location(self.floor)

    def player_seat(self, class_number: int) -> Point:
        """Where the player starts in classroom ``class_number``."""
        row, column = PLAYER_SEAT
        return self.seats[class_number - 1][row * COLUMNS + column]


def floor_location(floor: int) -> str:
    """M1b: the location ID of a whole floor of the big map."""
    return f"floor-{floor_label(floor)}"


def floor_plan(floor: int) -> FloorPlan:
    if floor not in FLOORS:
        raise ValueError(f"No floor {floor}")
    builder = _Floor(floor)
    return builder.build()


class _Floor:
    def __init__(self, floor: int) -> None:
        self.floor = floor
        self.walls: list[RectData] = []
        self.fixtures: list[Fixture] = []
        self.partitions: list[RectData] = []
        self.stalls: list = []
        # Gaps in the hallway wall (x, width).
        self.openings: list[tuple[int, int]] = []
        self.top = WALL
        self.bottom = WALL + ROOM_DEPTH  # the hallway wall's top
        self.hallway_top = self.bottom + WALL
        self.parapet_top = self.hallway_top + HALLWAY_WIDTH

    def build(self) -> FloorPlan:
        x = WALL
        left_kind = LEFT_RESTROOM[self.floor]
        right_kind = "womens" if left_kind == "mens" else "mens"
        stairwells = [self.stairwell(x)]
        x += STAIR_WIDTH + WALL
        restrooms = [self.restroom(x, left_kind, mirrored=False)]
        x += restrooms[0][2] + WALL
        classrooms, seats = [], []
        for _ in range(6):
            room, room_seats = self.classroom(x)
            classrooms.append(room)
            seats.append(room_seats)
            x += CLASSROOM_WIDTH + WALL
        restrooms.append(self.restroom(x, right_kind, mirrored=True))
        x += restrooms[1][2] + WALL
        stairwells.append(self.stairwell(x))
        x += STAIR_WIDTH
        width = x + WALL
        # Between the rooms, and the outer walls; the hallway wall with its
        # openings; the parapet, and the sky beyond it.
        bounds = (0, 0, width, self.parapet_top + PARAPET[0])
        self.walls += [
            (0, 0, width, WALL),
            (0, 0, WALL, bounds[3]),
            (width - WALL, 0, WALL, bounds[3]),
        ]
        for room in [*stairwells, *restrooms, *classrooms]:
            right = room[0] + room[2]
            if right < width - WALL:
                self.walls.append((right, WALL, WALL, ROOM_DEPTH))
        start = WALL
        for gap_x, gap_width in sorted(self.openings):
            if gap_x > start:
                self.walls.append((start, self.bottom, gap_x - start, WALL))
            start = gap_x + gap_width
        self.walls.append((start, self.bottom, width - WALL - start, WALL))
        self.fixtures.append(
            Fixture("parapet", (WALL, self.parapet_top, width - 2 * WALL, PARAPET[0]), "Parapet")
        )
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
            sky=((0, bounds[3], width, 4),),
            ceiling_height=CEILING,
        )
        return FloorPlan(
            self.floor, data, tuple(classrooms), tuple(seats), tuple(restrooms), tuple(stairwells)
        )

    # --- rooms -----------------------------------------------------------------

    def restroom(self, x: int, kind: str, *, mirrored: bool) -> RectData:
        """V5 against the hallway wall, its inside top-left at ``x``; the
        room is a little less deep than the row, the rest solid."""
        top = self.bottom - V5_HEIGHT
        room, _ = v5_room(
            origin=(x, top),
            mirrored=mirrored,
            room_id=restroom_id(kind, self.floor),
            women=kind == "womens",
        )
        self.walls.append((x, WALL, room.width, top - WALL))
        self.walls += room.walls
        self.fixtures += room.fixtures
        self.partitions += room.partitions
        self.stalls += room.stalls
        gap = room.entrance_rect()
        self.openings.append((gap[0], gap[2]))
        return (x, top, room.width, room.height)

    def classroom(self, x: int) -> tuple[RectData, tuple[Point, ...]]:
        top = self.top
        middle_y = top + ROOM_DEPTH // 2
        for door_x in (x + CLASSROOM_DOOR_INSET, x + CLASSROOM_WIDTH - CLASSROOM_DOOR_INSET - CLASSROOM_DOOR):
            self.openings.append((door_x, CLASSROOM_DOOR))
        self.fixtures.append(
            Fixture("blackboard", (x, middle_y - BLACKBOARD[1] // 2, *BLACKBOARD), "Blackboard")
        )
        self.fixtures.append(
            Fixture(
                "teacher_desk",
                (x + (FRONT_ZONE - TEACHER_DESK[0]) // 2, middle_y - TEACHER_DESK[1] // 2, *TEACHER_DESK),
                "Teacher's desk",
            )
        )
        self.fixtures.append(
            Fixture(
                "cabinet",
                (x + CLASSROOM_WIDTH - CABINET_DEPTH, top, CABINET_DEPTH, ROOM_DEPTH - CABINET_CLEAR),
                "Cabinets",
            )
        )
        aisle = (ROOM_DEPTH - COLUMNS * DESK[1]) / (COLUMNS + 1)
        seats = []
        for row in range(ROWS):
            desk_x = x + FRONT_ZONE + row * ROW_PITCH
            chair_x = desk_x + DESK[0] + CHAIR_GAP
            for column in range(COLUMNS):
                desk_y = top + round(aisle * (column + 1) + DESK[1] * column)
                self.fixtures.append(Fixture("desk", (desk_x, desk_y, *DESK)))
                chair_y = desk_y + (DESK[1] - CHAIR[1]) // 2
                seats.append((chair_x + CHAIR[0] / 2, chair_y + CHAIR[1] / 2))
                if (row, column) != PLAYER_SEAT:
                    self.fixtures.append(Fixture("chair", (chair_x, chair_y, *CHAIR)))
        return (x, top, CLASSROOM_WIDTH, ROOM_DEPTH), tuple(seats)

    def stairwell(self, x: int) -> RectData:
        """Against the hallway, open to it: a landing at the hallway, the
        flights (up on the left, down on the right; not on the top and
        bottom floors) and the landing halfway up. M1b: seen, not walked."""
        top = self.bottom - STAIR_DEPTH
        self.walls.append((x, WALL, STAIR_WIDTH, top - WALL))
        self.openings.append((x, STAIR_WIDTH))
        flights_top = top + LANDING
        flights_bottom = self.bottom - LANDING
        self.walls.append((x + FLIGHT, flights_top, STAIR_WALL, flights_bottom - flights_top))
        up_x, down_x = x, x + FLIGHT + STAIR_WALL
        if self.floor < max(FLOORS):
            for step in range(1, TREADS + 1):
                near = flights_bottom - round((step - 1) * TREAD)
                far = flights_bottom - round(step * TREAD)
                self.fixtures.append(Fixture(f"stair_{step}", (up_x, far, FLIGHT, near - far), "Stairs up"))
            self.fixtures.append(
                Fixture("stair_landing", (x, top, STAIR_WIDTH, flights_top - top), "Landing")
            )
        else:
            self.walls.append((up_x, top, FLIGHT, flights_bottom - top))
        if self.floor > min(FLOORS):
            self.fixtures.append(
                Fixture("stair_down", (down_x, flights_top, FLIGHT, flights_bottom - flights_top), "Stairs down")
            )
        else:
            self.walls.append((down_x, flights_top, FLIGHT, flights_bottom - flights_top))
        return (x, top, STAIR_WIDTH, STAIR_DEPTH)
