from dataclasses import dataclass, replace
from typing import Literal

from gender import Gender
from restroom_layout import Lane, NpcLayout, QueueLine, RestroomLayout, queue_line_for


RectData = tuple[int, int, int, int]
Point = tuple[int, int]


# R1d-2b: every piece of a map can be moved (``translated``) as it is, for
# the one big map to come. Directions (a door's ``inward_direction``, a
# door's ``arrival_yaw_deg``) stay; points that belong to another map (where
# a door or a stair takes you) stay too.


def _moved_point(point: Point, dx: int, dy: int) -> Point:
    return (point[0] + dx, point[1] + dy)


def _moved_rect(rect: RectData, dx: int, dy: int) -> RectData:
    x, y, width, height = rect
    return (x + dx, y + dy, width, height)


def _moved_optional_point(point: Point | None, dx: int, dy: int) -> Point | None:
    return None if point is None else _moved_point(point, dx, dy)


def _moved_optional_rect(rect: RectData | None, dx: int, dy: int) -> RectData | None:
    return None if rect is None else _moved_rect(rect, dx, dy)


@dataclass(frozen=True)
class Fixture:
    kind: str
    rect: RectData
    label: str = ""

    def translated(self, dx: int, dy: int) -> "Fixture":
        return replace(self, rect=_moved_rect(self.rect, dx, dy))


@dataclass(frozen=True)
class Step:
    """M2a: somewhere to stand above or below the floor (a stair's tread, a
    landing; floor_plan): walked over, never in the way. Its top is how high
    whoever stands on it is; it is drawn as a box between the two heights
    FP_FIXTURE_HEIGHTS gives its kind."""

    kind: str
    rect: RectData

    @property
    def height(self) -> float:
        return FP_FIXTURE_HEIGHTS[self.kind][1]

    def translated(self, dx: int, dy: int) -> "Step":
        return replace(self, rect=_moved_rect(self.rect, dx, dy))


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
    # R1d-2: the line of people waiting for this stall (None: no NPCs).
    queue: QueueLine | None = None

    def translated(self, dx: int, dy: int) -> "StallConfig":
        return replace(
            self,
            door_rect=_moved_rect(self.door_rect, dx, dy),
            interaction_point=_moved_point(self.interaction_point, dx, dy),
            hinge_position=_moved_optional_point(self.hinge_position, dx, dy),
            inside_interaction_point=_moved_optional_point(
                self.inside_interaction_point, dx, dy
            ),
            interior_rect=_moved_optional_rect(self.interior_rect, dx, dy),
            toilet_rect=_moved_optional_rect(self.toilet_rect, dx, dy),
            npc_use_point=_moved_optional_point(self.npc_use_point, dx, dy),
            queue=None if self.queue is None else self.queue.translated(dx, dy),
        )


@dataclass(frozen=True)
class Door:
    rect: RectData
    destination: str
    spawn: Point
    label: str
    # R1c: which way the player faces on arriving through this door (first
    # person; degrees on the map, -90 = up). Restroom entrances are at the
    # bottom, so up faces into the room.
    arrival_yaw_deg: float = -90.0

    @property
    def rect_center(self) -> Point:
        x, y, width, height = self.rect
        return (x + width // 2, y + height // 2)

    def translated(self, dx: int, dy: int) -> "Door":
        """Moved; ``spawn`` is in the destination's map and stays."""
        return replace(self, rect=_moved_rect(self.rect, dx, dy))


@dataclass(frozen=True)
class StairEntrance:
    """One way onto a staircase from a hallway (07A-1): walking into
    ``rect`` takes the player to ``to_floor``, where they appear with the
    top-left of their body at ``arrival``."""

    rect: RectData
    from_floor: int
    to_floor: int
    arrival: Point

    @property
    def goes_up(self) -> bool:
        return self.to_floor > self.from_floor

    def translated(self, dx: int, dy: int) -> "StairEntrance":
        """Moved; ``arrival`` is on the other floor and stays."""
        return replace(self, rect=_moved_rect(self.rect, dx, dy))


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
    # Ways onto the stairs (hallways only).
    stairs: tuple[StairEntrance, ...] = ()
    # R1d-1.1: stall partitions and front panels. They block like walls,
    # but in first person they stand on a gap and stop short of the ceiling
    # (FP_PARTITION_HEIGHTS), so the room is seen over and under them.
    partitions: tuple[RectData, ...] = ()
    # R1d-2: where NPCs walk in a restroom (None: no NPCs here).
    npc_layout: NpcLayout | None = None
    # M1b (the big map): open sides, seen in first person as sky from the
    # floor up (beyond a parapet); outside the walkable area, so they never
    # block. And the ceiling's height here (None: FP_CEILING_HEIGHT).
    sky: tuple[RectData, ...] = ()
    ceiling_height: int | None = None
    # Fixtures seen in first person but never in anyone's way, not drawn
    # from above: over everyone's head (M1b.1: a door's frame and the vent
    # over it).
    scenery: tuple[Fixture, ...] = ()
    # M2a: the stairs and landings of the big map's staircases.
    steps: tuple[Step, ...] = ()
    # M2b: nothing over this map but the sky (the roof: no ceiling).
    open_sky: bool = False

    def translated(self, dx: int, dy: int) -> "MapData":
        """The same map ``dx``, ``dy`` further on (R1d-2b)."""
        return replace(
            self,
            walkable_bounds=_moved_rect(self.walkable_bounds, dx, dy),
            walls=tuple(_moved_rect(wall, dx, dy) for wall in self.walls),
            fixtures=tuple(fixture.translated(dx, dy) for fixture in self.fixtures),
            doors=tuple(door.translated(dx, dy) for door in self.doors),
            spawn=_moved_point(self.spawn, dx, dy),
            stalls=tuple(stall.translated(dx, dy) for stall in self.stalls),
            stairs=tuple(stair.translated(dx, dy) for stair in self.stairs),
            partitions=tuple(_moved_rect(part, dx, dy) for part in self.partitions),
            npc_layout=(
                None if self.npc_layout is None else self.npc_layout.translated(dx, dy)
            ),
            sky=tuple(_moved_rect(rect, dx, dy) for rect in self.sky),
            scenery=tuple(fixture.translated(dx, dy) for fixture in self.scenery),
            steps=tuple(step.translated(dx, dy) for step in self.steps),
        )


SCREEN_SIZE = (1280, 720)
RESTROOM_VIEW_SIZE = (800, 600)

# R1b, the first-person view: heights above the floor in map px (one px is
# about 2 cm, a body of 24 px about 0.5 m). Walls reach the ceiling; stall
# partitions and doors stand between FP_PARTITION_HEIGHTS (R1d-1.1).
# Fixtures are boxes between two heights, seen over: kind -> (bottom, top).
# "stall" is a stall's toilet.
FP_CEILING_HEIGHT = 150
FP_CEILING_HEIGHT = 150
FP_EYE_HEIGHT = 80
# M2a: the big map's floors are 3.6 m apart, 24 risers of 15 cm.
FP_FLOOR_HEIGHT = 180
FP_RISER = FP_FLOOR_HEIGHT / 24
# M2b-2: a flight in the map's px: a tread 0.27 m deep, 11 of them (whole
# px); its underside is one smooth slope (the user), this far straight under
# the line of the nosings: it meets the landings' undersides (10 px slabs).
FP_TREAD = 13.5
FP_FLIGHT = 150
FP_SOFFIT = FP_RISER + 10
# M2b-2: the store room under the ground floor's flight and landing: its
# front stands this far out from the landing (2 m high there).
FP_STORE = 44
# R1d-1.1: stall partitions, front panels and doors (stall doors and the
# tool closet's): from 16 cm off the floor to 2.2 m (R1d-1.2). A metal
# foot under the front end of each partition fills the gap below it.
FP_PARTITION_HEIGHTS = (8, 110)
FP_FIXTURE_HEIGHTS = {
    "stall": (0, 20),
    # R1d-1.4: the tank at the back of a floor-standing toilet (0.8 m).
    "toilet_tank": (0, 40),
    "sink": (0, 42),
    "urinal": (15, 60),
    "partition_foot": (0, FP_PARTITION_HEIGHTS[0]),
    # R1d-1 (layout prototypes). A window is a thin box just off the wall,
    # seen on it: 0.64 x 0.48 m, its top just under the partitions' (R1d-1.2).
    "urinal_accessible": (5, 62),
    "urinal_screen": (15, 75),
    "sink_screen": (15, 75),
    "rail": (35, 60),
    "faucet": (42, 50),
    "mirror": (50, 90),
    "window": (81, 105),
    "closet_door": FP_PARTITION_HEIGHTS,
    # V5: a wall inside the entrance, short of the ceiling (2.4 m).
    "screen_wall": (0, 120),
    # M1b, the big map: a classroom's desks (0.76 m), chairs (seat 0.45 m),
    # the teacher's desk (1.0 m), the blackboard (0.9 to 2.1 m) and the
    # cabinets at the back (1.2 m); the hallway's parapet (1.3 m).
    "desk": (0, 38),
    "chair": (0, 22),
    "teacher_desk": (0, 50),
    "blackboard": (45, 105),
    "cabinet": (0, 60),
    "parapet": (0, 65),
    # M1b.1: a classroom window (floor_plan): the sill to 1.0 m, the wall
    # over it from 2.9 m to the 3.2 m ceiling, the frame between.
    "window_sill": (0, 50),
    "window_lintel": (145, 160),
    "window_mullion": (50, 145),
    "window_transom": (119, 122),
    # M1b.1: a classroom door 2.4 m high, as the window's top: a thicker
    # frame over it, then a vent as the window's (the wall over it is a
    # window_lintel).
    "door_header": (120, 125),
    "classroom_door": (0.5, 119),  # M1c-2
    # M1c-4: a restroom's window, 2.3 to 2.8 m up.
    "vent_sill": (0, 116),
    "vent_lintel": (140, 160),
    "door_mullion": (125, 145),
    # M2a, M2b: a staircase (floor_plan), 15 cm risers. Each tread is a box
    # a riser deep; under them (M2b-2) the flight's slab, sloping as it
    # does (FP_FIXTURE_RISES; its top 2 px clear of the steps' corners); the landings are 0.2 m slabs. Up from this
    # floor to the landing halfway up; down from it to the landing halfway
    # down.
    **{f"stair_up_{step}": ((step - 1) * FP_RISER, step * FP_RISER) for step in range(1, 12)},
    "landing_up": (FP_FLOOR_HEIGHT / 2 - 10, FP_FLOOR_HEIGHT / 2),
    "stair_slab_up": (FP_RISER - FP_SOFFIT, -2),
    **{f"stair_down_{step}": ((-step - 1) * FP_RISER, -step * FP_RISER) for step in range(1, 12)},
    "landing_down": (-FP_FLOOR_HEIGHT / 2 - 10, -FP_FLOOR_HEIGHT / 2),
    "stair_slab_down": (-FP_SOFFIT, -FP_RISER - 2),
    # M2b: the low walls round the well between the flights. M2b-2 (the
    # user: they may leave 1.1 m for it): one line all the way round, from
    # flight to flight: 1.15 m over the floor and the landings across the
    # well's ends, smooth slopes between, 1.0 to 1.15 m over the nosings;
    # from the flights' undersides, the ground floor's from the floor.
    "well_wall_up": (FP_RISER - FP_SOFFIT, 57.5),
    "well_wall_ground": (0, 57.5),
    "well_wall_down": (-FP_SOFFIT, 57.5),
    "well_wall_front": (0, 57.5),
    "well_wall_landing_up": (FP_FLOOR_HEIGHT / 2, FP_FLOOR_HEIGHT / 2 + 57.5),
    "well_wall_landing_down": (-FP_FLOOR_HEIGHT / 2, -FP_FLOOR_HEIGHT / 2 + 57.5),
    # M2b-2 (the user, docs/art_references/一樓樓梯參考.jpg): the ground
    # floor has no way down; under the flight from the landing up to the
    # floor above it is open as far as a store room, up to that flight's
    # underside, with a small steel door painted blue (shut: only seen).
    "store": (0, FP_FLOOR_HEIGHT - FP_SOFFIT - 11 * FP_RISER * (FP_FLIGHT - FP_STORE) / FP_FLIGHT),
    "store_door": (0, 90),
    "store_door_jamb": (0, 94),
    "store_door_header": (90, 94),
    "store_door_window": (58, 80),
    "store_door_knob": (42, 46),
    # On the roof: round the way down, parapets on the staircase's walls
    # (1.3 m, as the hallway's) and a low wall (1.1 m) along its front.
    "stair_parapet": (0, 65),
    "roof_guard": (0, 57.5),
    "roof_parapet": (0, 65),  # M1c-5: along the roof's edges
    # M2b-2: the staircase's outer side, open over a parapet 1.3 m high as
    # the hallway's: level along the landings, along the flights a slope
    # (FP_FIXTURE_RISES) over the line of the nosings; down to the flight's
    # underside.
    "stair_parapet_up": (-FP_SOFFIT, 65),
    "stair_parapet_down": (-FP_SOFFIT, 65),
    "stair_parapet_landing": (FP_FLOOR_HEIGHT / 2 - FP_SOFFIT, FP_FLOOR_HEIGHT / 2 + 65),
    "stair_parapet_landing_down": (-FP_FLOOR_HEIGHT / 2 - FP_SOFFIT, -FP_FLOOR_HEIGHT / 2 + 65),
    # M1c-1: outside the ground floor: the walkway along the hallway (as
    # high as its floor), and the brick planters round it (0.45 m) with the
    # stone on their edge and the earth in them.
    "walkway": (-3, 0),
    "planter": (0, 22),
    "planter_edge": (22, 24),
    "planter_earth": (24, 24.5),
}
# M2b-2: kinds that slope along the map's y: how much higher their far end
# (the smaller y) is than the near one, FP_FIXTURE_HEIGHTS': (bottom, top).
# The stairs' slope is a riser in a tread: 12 of them (the parapets and the
# slab up, which reaches a tread in under the landing) climb from floor to
# landing. The slab down meets the landing's underside where the steps end.
FP_FIXTURE_RISES = {
    "stair_slab_up": (12 * FP_RISER, 12 * FP_RISER),
    "stair_slab_down": (-11 * FP_RISER, -11 * FP_RISER),
    "stair_parapet_up": (12 * FP_RISER, 12 * FP_RISER),
    "stair_parapet_down": (-12 * FP_RISER, -12 * FP_RISER),
    "well_wall_up": (FP_FLIGHT * FP_RISER / FP_TREAD, FP_FLOOR_HEIGHT / 2),
    "well_wall_ground": (0, FP_FLOOR_HEIGHT / 2),
    "well_wall_down": (-11 * FP_RISER, -FP_FLOOR_HEIGHT / 2),
    "store": (0, -11 * FP_RISER * FP_STORE / FP_FLIGHT),
}

STALL_WALL_X = 450
STALL_WALL_THICKNESS = 14
STALL_RIGHT_X = 726
STALL_DOOR_WIDTH = 64
STALL_INSIDE_INTERACTION_OFFSET = 24
RESTROOM_BOTTOM_WALL_Y = 526

# NPC routes in a restroom (centre points), 06C-3: two lanes run up along
# the stall wall between the lines and the stall doors. Going up (in) uses
# the left one, coming down (out) the right one, which passes right in front
# of every stall door. Both restrooms share this.
RESTROOM_NPC_UP_X = 404
RESTROOM_NPC_DOWN_X = 430
# Half the width of a lane: someone this close to its line is in it.
RESTROOM_NPC_LANE_HALF_WIDTH = 13
# The entry is the foot of the up lane and the exit the foot of the down
# lane, so someone coming in and someone going out never meet there.
RESTROOM_NPC_ENTRY = (RESTROOM_NPC_UP_X, 500)
RESTROOM_NPC_EXIT = (RESTROOM_NPC_DOWN_X, 514)
# 07B-3a.2: the exit door spans these x (it is wide: an NPC need not leave
# by the foot of the down lane).
RESTROOM_EXIT_SPAN = (340, 460)
STALL_NPC_USE_X = 600

# Queues: a line in front of each stall door, running left from beside the
# up lane, so people waiting never stand in a lane (06C-3). The women's last
# stall has sinks beside its line, which leaves room for four people (the
# last one just touching them); every stall uses the same limit.
STALL_QUEUE_FRONT_X = 380
STALL_QUEUE_SPACING = 26
# Someone joining the back of a line walks along this far below it, then
# steps up into place, instead of through the people already waiting.
STALL_QUEUE_APPROACH_OFFSET = 26
STALL_QUEUE_CAPACITY = 4
# Half the height of the strip in front of a stall counted as its queue.
STALL_QUEUE_LANE_HALF_HEIGHT = 20


def _stall_queue_line(interaction_point: Point) -> QueueLine:
    """R1d-2: the line in front of a real restroom's stall: running left
    from STALL_QUEUE_FRONT_X, level with the stall's interaction point;
    people walk round it below (towards the entrance)."""
    return queue_line_for(
        interaction_point,
        front=(STALL_WALL_X, interaction_point[1]),
        direction=(-1, 0),
        side=(0, 1),
        head_distance=STALL_WALL_X - STALL_QUEUE_FRONT_X,
        spacing=STALL_QUEUE_SPACING,
        capacity=STALL_QUEUE_CAPACITY,
        approach_offset=STALL_QUEUE_APPROACH_OFFSET,
        half_width=STALL_QUEUE_LANE_HALF_HEIGHT,
        front_thickness=STALL_WALL_THICKNESS,
    )


# R1d-2: the real restrooms' ways for NPCs (both alike): the lanes run up
# from the bottom wall to just under the top wall (the top wall is 14 px
# thick from y 60, and 16 px more is left clear).
RESTROOM_NPC_LAYOUT = RestroomLayout(
    up_lane=Lane(
        (RESTROOM_NPC_UP_X, RESTROOM_BOTTOM_WALL_Y),
        (RESTROOM_NPC_UP_X, 74 + 16),
        RESTROOM_NPC_LANE_HALF_WIDTH,
    ),
    down_lane=Lane(
        (RESTROOM_NPC_DOWN_X, RESTROOM_BOTTOM_WALL_Y),
        (RESTROOM_NPC_DOWN_X, 74 + 16),
        RESTROOM_NPC_LANE_HALF_WIDTH,
    ),
    entry=RESTROOM_NPC_ENTRY,
    exit=RESTROOM_NPC_EXIT,
    exit_span=(
        (RESTROOM_EXIT_SPAN[0], RESTROOM_NPC_EXIT[1]),
        (RESTROOM_EXIT_SPAN[1], RESTROOM_NPC_EXIT[1]),
    ),
)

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
        Door((440, 276, 60, 14), "mens", (352, 464), "Men's restroom"),
        Door((610, 276, 60, 14), "womens", (352, 464), "Women's restroom"),
    ),
    spawn=(100, 300),
)


def _restroom_walls(stall_count: int) -> tuple[RectData, ...]:
    """The outer walls, and the block closing the last stall: full height."""
    walls: list[RectData] = [
        (60, 60, 680, 14),
        (60, 60, 14, 480),
        (726, 60, 14, 480),
        (60, RESTROOM_BOTTOM_WALL_Y, 280, 14),
        (460, RESTROOM_BOTTOM_WALL_Y, 280, 14),
    ]
    return tuple(walls) + (_stall_walls(stall_count)[1],)


def _restroom_partitions(stall_count: int) -> tuple[RectData, ...]:
    """The stall fronts and the partitions between stalls (R1d-1.1)."""
    return tuple(_stall_walls(stall_count)[0])


def _partition_feet(stall_count: int) -> tuple[Fixture, ...]:
    """A metal foot where each partition between two stalls meets the stall
    fronts (R1d-1.2): the two stalls share it."""
    start_y = 75
    stall_height = 405 // stall_count
    return tuple(
        Fixture(
            "partition_foot",
            (STALL_WALL_X + 3, start_y + (index + 1) * stall_height + 2, 8, 8),
        )
        for index in range(stall_count - 1)
    )


def _stall_walls(stall_count: int) -> tuple[list[RectData], RectData]:
    """The stall fronts and partitions, and the block below the last stall."""
    walls: list[RectData] = []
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
    # Close the last stall: fill from its bottom down to the outer wall, so
    # the doorway is the only way in and no dead-end pocket is left under
    # the stall row.
    bottom = start_y + stall_count * stall_height
    fill = (
        STALL_WALL_X,
        bottom,
        STALL_RIGHT_X - STALL_WALL_X,
        RESTROOM_BOTTOM_WALL_Y - bottom,
    )
    return walls, fill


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
        interaction_point = (RESTROOM_NPC_DOWN_X, door_center_y)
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
                interaction_point=interaction_point,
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
                queue=_stall_queue_line(interaction_point),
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


# Floors (07A-1): every floor has the same hallway, six classrooms, a men's
# restroom at the left end, a women's at the right and two staircases. The
# player's classroom is on HOME_FLOOR; its places keep the plain ids
# ("hallway", "mens", "womens") and the other floors add their floor
# ("hallway-3F", "mens-1F").
FLOORS = (1, 2, 3)
HOME_FLOOR = 2
RESTROOM_KINDS = ("mens", "womens")
# 07A-2: the school alternates the restrooms from floor to floor, so each
# end of the hallway has a men's restroom on some floor. The restroom at
# the left end of each floor's hallway (the other kind is at the right).
LEFT_RESTROOM = {1: "womens", 2: "mens", 3: "womens"}
# Where each end's restroom door is in the hallway.
HALLWAY_LEFT_RESTROOM_DOOR = (70, 510, 84, 56)
HALLWAY_RIGHT_RESTROOM_DOOR = (3046, 510, 84, 56)


def floor_label(floor: int) -> str:
    return f"{floor}F"


def hallway_id(floor: int) -> str:
    return "hallway" if floor == HOME_FLOOR else f"hallway-{floor_label(floor)}"


# M5-3c: out of the home building, on the campus (the ground floor's map px).
CAMPUS_ID = "campus"


def campus_id() -> str:
    return CAMPUS_ID


def restroom_id(kind: str, floor: int) -> str:
    if kind not in RESTROOM_KINDS:
        raise ValueError(f"Unknown restroom kind: {kind!r}")
    return kind if floor == HOME_FLOOR else f"{kind}-{floor_label(floor)}"


def _restroom_map(kind: str, floor: int) -> MapData:
    room_id = restroom_id(kind, floor)
    # The player appears a little above the exit (24 px clear of it), to the
    # left of the lanes so they do not stand in anyone's way.
    exit_spawn = (458, 286) if kind == "mens" else (628, 286)
    exit_left, exit_right = RESTROOM_EXIT_SPAN
    exit_door = Door(
        (exit_left, 512, exit_right - exit_left, 28), hallway_id(floor), exit_spawn, "Exit"
    )
    if kind == "mens":
        return MapData(
            name="Men's restroom",
            background=(198, 218, 228),
            walkable_bounds=(60, 60, 680, 480),
            walls=_restroom_walls(3),
            partitions=_restroom_partitions(3),
            fixtures=(
                *_stalls(3),
                Fixture("urinal", (105, 145, 38, 42), "Urinal"),
                Fixture("urinal", (105, 220, 38, 42), "Urinal"),
                Fixture("urinal", (105, 295, 38, 42), "Urinal"),
                Fixture("urinal", (105, 370, 38, 42), "Urinal"),
                Fixture("sink", (105, 445, 55, 32), "Sink"),
                Fixture("sink", (170, 445, 55, 32), "Sink"),
                Fixture("sink", (235, 445, 55, 32), "Sink"),
                *_partition_feet(3),
            ),
            doors=(exit_door,),
            spawn=(352, 464),
            stalls=_stall_configs(room_id, 3),
            gender=Gender.MALE,
            npc_layout=RESTROOM_NPC_LAYOUT,
        )
    return MapData(
        name="Women's restroom",
        background=(235, 211, 221),
        walkable_bounds=(60, 60, 680, 480),
        walls=_restroom_walls(4),
        partitions=_restroom_partitions(4),
        fixtures=(
            *_stalls(4),
            Fixture("sink", (105, 390, 55, 32), "Sink"),
            Fixture("sink", (170, 390, 55, 32), "Sink"),
            Fixture("sink", (235, 390, 55, 32), "Sink"),
            *_partition_feet(4),
        ),
        doors=(exit_door,),
        spawn=(352, 464),
        stalls=_stall_configs(room_id, 4),
        gender=Gender.FEMALE,
        npc_layout=RESTROOM_NPC_LAYOUT,
    )


# Every restroom of every floor, by id.
RESTROOM_MAPS = {
    restroom_id(kind, floor): _restroom_map(kind, floor)
    for floor in FLOORS
    for kind in RESTROOM_KINDS
}
MENS_RESTROOM_MAP = RESTROOM_MAPS[restroom_id("mens", HOME_FLOOR)]
WOMENS_RESTROOM_MAP = RESTROOM_MAPS[restroom_id("womens", HOME_FLOOR)]

MAPS = {
    "exterior": EXTERIOR_MAP,
    "mens": MENS_RESTROOM_MAP,
    "womens": WOMENS_RESTROOM_MAP,
}


def restroom_kind(room_id: str) -> str:
    """"mens" or "womens", for a restroom on any floor."""
    kind = room_id.split("-")[0]
    if kind not in RESTROOM_KINDS:
        raise ValueError(f"Not a restroom: {room_id!r}")
    return kind


def is_hallway(location: str | None) -> bool:
    return location is not None and location in (hallway_id(floor) for floor in FLOORS)


def floor_of(location: str) -> int:
    """The floor a hallway or restroom id is on."""
    for floor in FLOORS:
        if location == hallway_id(floor) or location in (
            restroom_id(kind, floor) for kind in RESTROOM_KINDS
        ):
            return floor
    raise ValueError(f"Unknown location: {location!r}")


HALLWAY_WORLD_SIZE = (3200, 720)
# The hallway floor runs from the foot of the classroom wall (drawn at
# y=500) to the bottom of the screen; people walk anywhere on it.
HALLWAY_FLOOR_TOP = 504
HALLWAY_FLOOR_BOTTOM = 716
CLASSROOM_CENTERS = tuple((number, 560 + (number - 1) * 416) for number in range(1, 7))
# 07C-1: every classroom has two doors, this far either side of its centre:
# the front door on the left, the back door on the right (which is which
# does not matter to the game yet).
CLASSROOM_DOOR_OFFSET = 120
CLASSROOM_DOOR_WIDTH = 72
STAIR_POSITIONS = (300, 2900)
# Each staircase (drawn 92 px wide above the floor) has two ways on, side
# by side at the foot of the wall: up on the left half, down on the right.
# They are only a strip at the very top of the floor, so walking along the
# hallway does not take anyone onto the stairs: the player walks up into
# them (W). Someone arriving from another floor appears this far below the
# way back, like leaving a restroom.
STAIR_HALF_WIDTH = 46
STAIR_ENTRANCE_HEIGHT = 8
STAIR_ARRIVAL_GAP = 24
PLAYER_SIZE = 24


def _stair_entrance_rect(stair_x: int, *, up: bool) -> RectData:
    left = stair_x - STAIR_HALF_WIDTH if up else stair_x + 2
    return (left, HALLWAY_FLOOR_TOP, STAIR_HALF_WIDTH - 2, STAIR_ENTRANCE_HEIGHT)


def _stair_arrival(stair_x: int, *, up: bool) -> Point:
    """Top-left of the player arriving by going ``up`` (or down): just below
    the way back down (or up) on the floor they reach."""
    x, y, width, height = _stair_entrance_rect(stair_x, up=not up)
    return (x + (width - PLAYER_SIZE) // 2, y + height + STAIR_ARRIVAL_GAP)


def _stair_entrances(floor: int) -> tuple[StairEntrance, ...]:
    entrances = []
    for stair_x in STAIR_POSITIONS:
        for up in (True, False):
            to_floor = floor + 1 if up else floor - 1
            if to_floor not in FLOORS:
                continue
            entrances.append(
                StairEntrance(
                    _stair_entrance_rect(stair_x, up=up),
                    floor,
                    to_floor,
                    _stair_arrival(stair_x, up=up),
                )
            )
    return tuple(entrances)


def _hallway_restroom_doors(floor: int) -> tuple[Door, ...]:
    left = LEFT_RESTROOM[floor]
    right = next(kind for kind in RESTROOM_KINDS if kind != left)
    doors = []
    for kind, rect in ((left, HALLWAY_LEFT_RESTROOM_DOOR), (right, HALLWAY_RIGHT_RESTROOM_DOOR)):
        spawn = MENS_RESTROOM_MAP.spawn if kind == "mens" else WOMENS_RESTROOM_MAP.spawn
        label = "Men's restroom" if kind == "mens" else "Women's restroom"
        doors.append(Door(rect, restroom_id(kind, floor), spawn, label))
    # The men's door first on every floor.
    return tuple(sorted(doors, key=lambda door: restroom_kind(door.destination) != "mens"))


def _hallway_map(floor: int) -> MapData:
    return MapData(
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
        doors=_hallway_restroom_doors(floor),
        spawn=(CLASSROOM_CENTERS[0][1] - 12, 526),
        stairs=_stair_entrances(floor),
    )


HALLWAY_MAPS = {floor: _hallway_map(floor) for floor in FLOORS}
HALLWAY_MAP = HALLWAY_MAPS[HOME_FLOOR]


# NPCs in the hallway (centre y). They step out of a classroom just below
# its door, then keep to the lane for their direction (06C-3): walking left
# on the upper one, right on the lower one, so everyone keeps to their own
# right and the two directions never meet head on.
HALLWAY_NPC_DOOR_Y = 516
HALLWAY_NPC_WESTBOUND_Y = 540
HALLWAY_NPC_EASTBOUND_Y = 590
# At a restroom door NPCs go in and come out at two spots, the upper one
# level with the westbound lane and the lower one just below it; whoever
# arrives on one lane goes in at its spot and the others come out at the
# other spot, so the two never stand on each other.
HALLWAY_NPC_RESTROOM_UPPER_Y = HALLWAY_NPC_WESTBOUND_Y
HALLWAY_NPC_RESTROOM_LOWER_Y = 566


def classroom_doors_x(class_number: int) -> tuple[int, int]:
    """Centres of a classroom's front (left) and back (right) doors."""
    center_x = CLASSROOM_CENTERS[class_number - 1][1]
    return (center_x - CLASSROOM_DOOR_OFFSET, center_x + CLASSROOM_DOOR_OFFSET)


def classroom_door_x(class_number: int, toward_x: float) -> int:
    """The door of a classroom nearer to ``toward_x`` (the front door when
    both are as near)."""
    front, back = classroom_doors_x(class_number)
    return back if abs(back - toward_x) < abs(front - toward_x) else front


def hallway_restroom_door_x(room_id: str) -> int:
    for hallway in HALLWAY_MAPS.values():
        for door in hallway.doors:
            if door.destination == room_id:
                return door.rect_center[0]
    raise KeyError(f"No hallway door leads to {room_id!r}")


def classroom_spawn(class_number: int) -> Point:
    """Where the player starts: just out of the back door (07C-1)."""
    back_x = classroom_doors_x(class_number)[1]
    return (back_x - 12, 526)
