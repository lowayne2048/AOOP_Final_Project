from dataclasses import dataclass
from typing import Literal

from gender import Gender


RectData = tuple[int, int, int, int]
Point = tuple[int, int]


@dataclass(frozen=True)
class Fixture:
    kind: str
    rect: RectData
    label: str = ""


@dataclass(frozen=True)
class StallConfig:
    stall_id: str
    restroom_id: str
    door_rect: RectData
    interaction_point: Point
    interaction_radius: float = 55.0
    hinge_position: tuple[float, float] | None = None
    hinge_side: Literal["start", "end"] = "start"
    inward_direction: Point = (1, 0)
    inside_interaction_point: Point | None = None
    interior_rect: RectData | None = None
    toilet_rect: RectData | None = None
    # Where an NPC stands (centre) while using the stall: beside the toilet
    # and clear of the door's swing, so the door can close behind it.
    npc_use_point: Point | None = None


@dataclass(frozen=True)
class Door:
    rect: RectData
    destination: str
    spawn: Point
    label: str

    @property
    def rect_center(self) -> Point:
        x, y, width, height = self.rect
        return (x + width // 2, y + height // 2)


@dataclass(frozen=True)
class MapData:
    name: str
    background: tuple[int, int, int]
    walkable_bounds: RectData
    walls: tuple[RectData, ...]
    fixtures: tuple[Fixture, ...]
    doors: tuple[Door, ...]
    spawn: Point
    stalls: tuple[StallConfig, ...] = ()
    # Who may use this restroom's stalls; None for maps that are not restrooms.
    gender: Gender | None = None


SCREEN_SIZE = (1280, 720)
RESTROOM_VIEW_SIZE = (800, 600)

STALL_WALL_X = 450
STALL_WALL_THICKNESS = 14
STALL_RIGHT_X = 726
STALL_DOOR_WIDTH = 64
STALL_INSIDE_INTERACTION_OFFSET = 24
RESTROOM_BOTTOM_WALL_Y = 526

# NPC routes in a restroom (centre points). NPCs walk fixed lines: in through
# the entrance, along the aisle between the sinks and the stall row, then
# sideways to a stall door. Both restrooms share this layout.
RESTROOM_NPC_AISLE_X = 400
RESTROOM_NPC_ENTRY = (400, 498)
RESTROOM_NPC_EXIT = (400, 512)
STALL_NPC_USE_X = 600

# Queues: a line in front of each stall door, running left from the aisle.
# The front spot is on the aisle, clear of the doorway, so the door can shut
# while people wait. The women's last stall has sinks beside its line, which
# leaves room for four people; every stall uses the same limit.
STALL_QUEUE_FRONT_X = RESTROOM_NPC_AISLE_X
STALL_QUEUE_SPACING = 32
STALL_QUEUE_CAPACITY = 4
# Half the height of the strip in front of a stall counted as its queue.
STALL_QUEUE_LANE_HALF_HEIGHT = 20

EXTERIOR_MAP = MapData(
    name="Exploration",
    background=(205, 215, 195),
    walkable_bounds=(60, 60, 680, 480),
    walls=(
        (380, 100, 170, 14),
        (536, 100, 14, 190),
        (380, 276, 60, 14),
        (500, 276, 50, 14),
        (380, 100, 14, 176),
        (560, 100, 170, 14),
        (716, 100, 14, 190),
        (560, 276, 50, 14),
        (670, 276, 60, 14),
        (560, 100, 14, 176),
    ),
    fixtures=(),
    doors=(
        Door((440, 276, 60, 14), "mens", (388, 464), "Men's restroom"),
        Door((610, 276, 60, 14), "womens", (388, 464), "Women's restroom"),
    ),
    spawn=(100, 300),
)


def _restroom_walls(stall_count: int) -> tuple[RectData, ...]:
    walls: list[RectData] = [
        (60, 60, 680, 14),
        (60, 60, 14, 480),
        (726, 60, 14, 480),
        (60, RESTROOM_BOTTOM_WALL_Y, 280, 14),
        (460, RESTROOM_BOTTOM_WALL_Y, 280, 14),
    ]

    start_y = 75
    stall_height = 405 // stall_count
    for index in range(stall_count):
        top = start_y + index * stall_height
        bottom = start_y + (index + 1) * stall_height
        door_start = top + (bottom - top - STALL_DOOR_WIDTH) // 2
        door_end = door_start + STALL_DOOR_WIDTH
        walls.extend(
            (
                (STALL_WALL_X, top, STALL_WALL_THICKNESS, door_start - top),
                (
                    STALL_WALL_X,
                    door_end,
                    STALL_WALL_THICKNESS,
                    bottom - door_end,
                ),
            )
        )
        if index < stall_count - 1:
            walls.append((STALL_WALL_X, bottom, STALL_RIGHT_X - STALL_WALL_X, 12))
        else:
            # Close the last stall: fill from its bottom down to the outer
            # wall, so the doorway is the only way in and no dead-end pocket
            # is left under the stall row.
            walls.append(
                (
                    STALL_WALL_X,
                    bottom,
                    STALL_RIGHT_X - STALL_WALL_X,
                    RESTROOM_BOTTOM_WALL_Y - bottom,
                )
            )

    return tuple(walls)


def _stall_configs(restroom_id: str, stall_count: int) -> tuple[StallConfig, ...]:
    start_y = 75
    stall_height = 405 // stall_count
    configs = []
    for index in range(stall_count):
        top = start_y + index * stall_height
        bottom = start_y + (index + 1) * stall_height
        door_start = top + (bottom - top - STALL_DOOR_WIDTH) // 2
        door_center_y = door_start + STALL_DOOR_WIDTH // 2
        hinge_line_x = STALL_WALL_X + STALL_WALL_THICKNESS // 2
        configs.append(
            StallConfig(
                stall_id=f"{restroom_id}-{index + 1}",
                restroom_id=restroom_id,
                door_rect=(
                    STALL_WALL_X,
                    door_start,
                    STALL_WALL_THICKNESS,
                    STALL_DOOR_WIDTH,
                ),
                interaction_point=(430, door_center_y),
                inside_interaction_point=(
                    STALL_WALL_X
                    + STALL_WALL_THICKNESS
                    + STALL_INSIDE_INTERACTION_OFFSET,
                    door_center_y,
                ),
                interior_rect=(
                    hinge_line_x,
                    top,
                    STALL_RIGHT_X - hinge_line_x,
                    bottom - top,
                ),
                toilet_rect=_toilet_rect(index, stall_count),
                npc_use_point=(STALL_NPC_USE_X, door_center_y),
            )
        )
    return tuple(configs)


def _toilet_rect(index: int, stall_count: int) -> RectData:
    start_y = 75
    stall_height = 405 // stall_count
    return (650, start_y + index * stall_height + 28, 42, 30)


def _stalls(stall_count: int) -> tuple[Fixture, ...]:
    return tuple(
        Fixture(
            "stall",
            _toilet_rect(index, stall_count),
            f"Stall {index + 1}",
        )
        for index in range(stall_count)
    )


MENS_RESTROOM_MAP = MapData(
    name="Men's restroom",
    background=(198, 218, 228),
    walkable_bounds=(60, 60, 680, 480),
    walls=_restroom_walls(3),
    fixtures=(
        *_stalls(3),
        Fixture("urinal", (105, 145, 38, 42), "Urinal"),
        Fixture("urinal", (105, 220, 38, 42), "Urinal"),
        Fixture("urinal", (105, 295, 38, 42), "Urinal"),
        Fixture("urinal", (105, 370, 38, 42), "Urinal"),
        Fixture("sink", (105, 445, 55, 32), "Sink"),
        Fixture("sink", (170, 445, 55, 32), "Sink"),
        Fixture("sink", (235, 445, 55, 32), "Sink"),
    ),
    doors=(Door((340, 512, 120, 28), "exterior", (458, 286), "Exit"),),
    # The player appears here, a little above the exit (24 px clear of it).
    spawn=(388, 464),
    stalls=_stall_configs("mens", 3),
    gender=Gender.MALE,
)

WOMENS_RESTROOM_MAP = MapData(
    name="Women's restroom",
    background=(235, 211, 221),
    walkable_bounds=(60, 60, 680, 480),
    walls=_restroom_walls(4),
    fixtures=(
        *_stalls(4),
        Fixture("sink", (105, 390, 55, 32), "Sink"),
        Fixture("sink", (170, 390, 55, 32), "Sink"),
        Fixture("sink", (235, 390, 55, 32), "Sink"),
    ),
    doors=(Door((340, 512, 120, 28), "exterior", (628, 286), "Exit"),),
    # The player appears here, a little above the exit (24 px clear of it).
    spawn=(388, 464),
    stalls=_stall_configs("womens", 4),
    gender=Gender.FEMALE,
)

MAPS = {
    "exterior": EXTERIOR_MAP,
    "mens": MENS_RESTROOM_MAP,
    "womens": WOMENS_RESTROOM_MAP,
}

HALLWAY_WORLD_SIZE = (3200, 720)
# The hallway floor runs from the foot of the classroom wall (drawn at
# y=500) to the bottom of the screen; people walk anywhere on it.
HALLWAY_FLOOR_TOP = 504
HALLWAY_FLOOR_BOTTOM = 716
CLASSROOM_CENTERS = tuple((number, 560 + (number - 1) * 416) for number in range(1, 7))
STAIR_POSITIONS = (300, 2900)

HALLWAY_MAP = MapData(
    name="School hallway",
    background=(220, 226, 232),
    walkable_bounds=(
        0,
        HALLWAY_FLOOR_TOP,
        HALLWAY_WORLD_SIZE[0],
        HALLWAY_FLOOR_BOTTOM - HALLWAY_FLOOR_TOP,
    ),
    walls=(),
    fixtures=(),
    doors=(
        Door((70, 510, 84, 56), "mens", MENS_RESTROOM_MAP.spawn, "Men's restroom"),
        Door((3046, 510, 84, 56), "womens", WOMENS_RESTROOM_MAP.spawn, "Women's restroom"),
    ),
    spawn=(CLASSROOM_CENTERS[0][1] - 12, 526),
)


# NPCs walk the hallway on the same line as the player (centre y).
HALLWAY_NPC_Y = 538


def classroom_door_x(class_number: int) -> int:
    return CLASSROOM_CENTERS[class_number - 1][1]


def hallway_restroom_door_x(restroom_id: str) -> int:
    for door in HALLWAY_MAP.doors:
        if door.destination == restroom_id:
            return door.rect_center[0]
    raise KeyError(f"No hallway door leads to {restroom_id!r}")


def classroom_spawn(class_number: int) -> Point:
    center_x = CLASSROOM_CENTERS[class_number - 1][1]
    return (center_x - 12, 526)
