"""R1d-2a: where NPCs walk and wait in a restroom (restroom_layout), in map
coordinates, each piece with its own direction."""

import pytest

from layout_prototypes import DOOR_AISLE, LAYOUTS_BY_NAME, QUEUE_CAPACITY, QUEUE_SPACING
from map_data import (
    MAPS,
    PLAYER_SIZE,
    RESTROOM_MAPS,
    RESTROOM_NPC_DOWN_X,
    RESTROOM_NPC_ENTRY,
    RESTROOM_NPC_EXIT,
    RESTROOM_NPC_LANE_HALF_WIDTH,
    RESTROOM_NPC_UP_X,
    STALL_QUEUE_CAPACITY,
    STALL_QUEUE_FRONT_X,
    STALL_QUEUE_LANE_HALF_HEIGHT,
    STALL_QUEUE_SPACING,
    STALL_WALL_X,
)
from restroom_layout import Lane, QueueLine, queue_line_for
from stall_manager import StallManager
from stall_queue import StallQueue

REAL_STALLS = [
    pytest.param(config, id=config.stall_id)
    for room in RESTROOM_MAPS.values()
    for config in room.stalls
]
# Whole and fractional positions all over a restroom, edges included.
GRID = [
    (x + fraction, y + fraction)
    for x in range(250, 480, 3)
    for y in range(60, 540, 3)
    for fraction in (0.0, 0.25, 0.5)
]


# --- The real restrooms: the same places as before the refactor ------------------


@pytest.mark.parametrize("config", REAL_STALLS)
def test_a_real_stalls_line_stands_where_the_constants_put_it(config) -> None:
    line = config.queue
    _, line_y = config.interaction_point

    assert line.capacity == STALL_QUEUE_CAPACITY
    # One more place than it holds: where the last stands while a gap is open.
    for place in range(STALL_QUEUE_CAPACITY + 1):
        assert line.place(place) == (STALL_QUEUE_FRONT_X - place * STALL_QUEUE_SPACING, line_y)


@pytest.mark.parametrize("config", REAL_STALLS)
def test_a_real_stalls_strip_is_the_one_the_constants_drew(config) -> None:
    line = config.queue
    _, line_y = config.interaction_point
    left = STALL_QUEUE_FRONT_X - (STALL_QUEUE_CAPACITY - 1) * STALL_QUEUE_SPACING
    left -= STALL_QUEUE_SPACING // 2

    for point in GRID:
        x, y = point
        before = left <= x < STALL_WALL_X and abs(y - line_y) <= STALL_QUEUE_LANE_HALF_HEIGHT
        assert line.strip_contains(point) == before, point


def test_the_real_restrooms_lanes_entry_and_exit_are_the_constants() -> None:
    for room in RESTROOM_MAPS.values():
        ways = room.npc_layout
        assert ways.entry == RESTROOM_NPC_ENTRY and ways.exit == RESTROOM_NPC_EXIT
        for lane, x in ((ways.up_lane, RESTROOM_NPC_UP_X), (ways.down_lane, RESTROOM_NPC_DOWN_X)):
            assert lane.direction == (0, -1)  # up the room from the bottom wall
            for point in GRID:
                before = abs(point[0] - x) <= RESTROOM_NPC_LANE_HALF_WIDTH
                assert lane.contains(point) == before, point


def test_maps_without_npcs_have_no_ways_for_them() -> None:
    layout = LAYOUTS_BY_NAME["V5"]
    assert layout.map.npc_layout is None
    assert all(config.queue is None for config in layout.map.stalls)
    stall = next(iter(StallManager.from_map_data(layout.map).stalls.values()))
    with pytest.raises(ValueError):
        StallQueue(stall)
    assert MAPS["exterior"].npc_layout is None


# --- Any way round: V5's stalls along the top wall -------------------------------


def _v5_lines() -> list[QueueLine]:
    """Lines for V5's stalls built only from each stall's own geometry:
    doors along the top, the lines running down the room."""
    lines = []
    for config in LAYOUTS_BY_NAME["V5"].map.stalls:
        x, y, width, height = config.door_rect
        lines.append(
            queue_line_for(
                config.interaction_point,
                front=(x + width / 2, y + height),  # the stall front's face
                direction=(0, 1),
                side=(-1, 0),
                head_distance=DOOR_AISLE + PLAYER_SIZE // 2,
                spacing=QUEUE_SPACING,
                capacity=QUEUE_CAPACITY,
                approach_offset=QUEUE_SPACING,
                half_width=20,
            )
        )
    return lines


def test_lines_running_down_the_room_stand_where_v5_drew_them() -> None:
    layout = LAYOUTS_BY_NAME["V5"]
    for line, spots in zip(_v5_lines(), layout.queue_spots, strict=True):
        assert tuple(line.place(index) for index in range(QUEUE_CAPACITY)) == spots


def test_a_line_running_down_counts_the_strip_below_its_door() -> None:
    line = _v5_lines()[1]
    head_x, head_y = line.head
    door_y = line.front[1]

    assert line.strip_contains((head_x, door_y + 1))
    assert line.strip_contains((head_x + 20, line.place(QUEUE_CAPACITY - 1)[1]))
    assert not line.strip_contains((head_x, door_y - 1))  # inside the stall
    assert not line.strip_contains((head_x + 21, head_y))  # off to the side
    assert not line.strip_contains((head_x, line.place(QUEUE_CAPACITY)[1]))  # past the back
    # Further back along it, to the side of it.
    assert line.along(line.place(2)) > line.along(line.place(1))
    assert line.across((head_x - 5, head_y)) > line.across(line.head)


@pytest.mark.parametrize("direction", [(1, 0), (-1, 0), (0, 1), (0, -1)])
def test_a_lane_knows_its_way_and_who_is_in_it_whichever_way_it_runs(direction) -> None:
    start = (100.0, 200.0)
    lane = Lane(start, (start[0] + 300 * direction[0], start[1] + 300 * direction[1]), 13)
    across = (-direction[1], direction[0])

    assert lane.direction == direction
    for distance in (0, 13, 14, -13, -14):
        point = (start[0] + 150 * direction[0] + distance * across[0],
                 start[1] + 150 * direction[1] + distance * across[1])
        assert lane.offset(point) == distance
        assert lane.contains(point) == (abs(distance) <= 13)


def test_pieces_only_run_along_the_axes_and_lines_step_square_to_the_side() -> None:
    line = MAPS["mens"].stalls[0].queue
    with pytest.raises(ValueError):
        QueueLine(line.head, (1, 1), (0, 1), line.front, 26, 4, 26, 20)
    with pytest.raises(ValueError):
        QueueLine(line.head, (-1, 0), (1, 0), line.front, 26, 4, 26, 20)
    with pytest.raises(ValueError):
        Lane((0, 0), (10, 10), 13)


# --- Nothing pinned to where the restroom is: it can move anywhere ---------------


@pytest.mark.parametrize("offset", [(1000, 0), (0, -2048), (3200, 720)])
def test_moving_a_restroom_moves_its_lines_and_lanes_with_it(offset) -> None:
    dx, dy = offset
    room = MAPS["womens"]
    ways = room.npc_layout
    moved_ways = ways.translated(dx, dy)

    for config in room.stalls:
        line, moved = config.queue, config.queue.translated(dx, dy)
        for place in range(line.capacity + 1):
            x, y = line.place(place)
            assert moved.place(place) == (x + dx, y + dy)
        for x, y in GRID[::7]:
            assert moved.strip_contains((x + dx, y + dy)) == line.strip_contains((x, y))
    for lane, moved in ((ways.up_lane, moved_ways.up_lane), (ways.down_lane, moved_ways.down_lane)):
        assert moved.direction == lane.direction
        for x, y in GRID[::7]:
            assert moved.contains((x + dx, y + dy)) == lane.contains((x, y))
    assert moved_ways.entry == (ways.entry[0] + dx, ways.entry[1] + dy)
    assert moved_ways.exit == (ways.exit[0] + dx, ways.exit[1] + dy)
    assert moved_ways.exit_span == tuple((x + dx, y + dy) for x, y in ways.exit_span)
