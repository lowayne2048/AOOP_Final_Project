"""R1d-3c: A* over a fine grid (walk_grid) and the room lines take up
(queue_space)."""

import random
from random import Random

import pygame
import pytest

from layout_prototypes import BODIES, LAYOUTS_BY_NAME, SPEED_SCALE
from npc import MaleNormalStudent
from queue_space import LINE_COST, LINE_HALF_WIDTH, QueueSpace
from stall_manager import StallManager
from tail_join_traffic import TailJoinTraffic
from traffic_settings import traffic_settings
from walk_grid import CELL, Obstacles, WalkGrid, clear_sight, find_path, smooth

MALE = BODIES["male"]  # 25 across the shoulders, 13 front to back
ROOM = pygame.Rect(0, 0, 200, 200)


def _grid(walls, bounds=ROOM, body=MALE) -> WalkGrid:
    rects = [pygame.Rect(wall) for wall in walls]

    def blocked(rect: pygame.Rect) -> bool:
        return not bounds.contains(rect) or rect.collidelist(rects) != -1

    return WalkGrid(bounds, body, blocked)


def _walk_is_clear(walls, start, points, body=MALE, bounds=ROOM) -> bool:
    """Every 1 px step along the path keeps the body (lying the way it
    walks) out of the walls and in bounds."""
    from body_shape import body_size, faces_across, yaw_of

    rects = [pygame.Rect(wall) for wall in walls]
    here = pygame.Vector2(start)
    for point in points:
        stretch = pygame.Vector2(point) - here
        size = body_size(body, faces_across(yaw_of(stretch.x, stretch.y), None))
        steps = max(1, int(stretch.length()))
        for step in range(1, steps + 1):
            centre = here + stretch * (step / steps)
            rect = pygame.Rect((0, 0), size)
            rect.center = (round(centre.x), round(centre.y))
            if not bounds.contains(rect) or rect.collidelist(rects) != -1:
                return False
        here = pygame.Vector2(point)
    return True


# --- The grid ---------------------------------------------------------------------------


def test_cells_touching_are_exactly_where_a_body_would_overlap() -> None:
    grid = _grid([])
    rng = random.Random(3)
    for _ in range(40):
        rect = pygame.Rect(rng.randrange(0, 180), rng.randrange(0, 180), rng.randrange(1, 40), rng.randrange(1, 40))
        size = (rng.randrange(1, 30), rng.randrange(1, 30))
        found = set(grid.cells_touching(rect, size))
        for index in range(grid.columns * grid.rows):
            x, y = grid.centre(index % grid.columns, index // grid.columns)
            body = pygame.Rect((0, 0), size)
            body.center = (x, y)
            assert (index in found) == body.colliderect(rect)


def test_a_body_fits_a_way_by_how_it_lies_when_walking_it() -> None:
    # A way 20 px wide up and down: a body walking up it lies across it
    # (25 px) and does not fit; one 30 px wide it does.
    narrow = _grid([(0, 0, 90, 200), (110, 0, 90, 200)])
    assert find_path(Obstacles(narrow), (100, 10), (100, 190)) is None
    wide = _grid([(0, 0, 85, 200), (115, 0, 85, 200)])
    path = find_path(Obstacles(wide), (100, 10), (100, 190))
    assert path is not None
    assert _walk_is_clear([(0, 0, 85, 200), (115, 0, 85, 200)], (100, 10), path)
    # Across the room the body turns: 20 px tall is enough for nobody
    # (25 px shoulders), a way 14 px tall too low for walking along y only.
    low = _grid([(0, 0, 200, 90), (0, 110, 200, 90)])
    assert find_path(Obstacles(low), (10, 100), (190, 100)) is None


def test_the_way_between_two_lines_is_wide_enough_for_a_body() -> None:
    # V5: lines 61 px apart, people 25 px across: 36 px between them.
    people = [(100 - 25 - 18, 0, 25, 200), (100 + 18, 0, 25, 200)]
    grid = _grid(people)
    path = find_path(Obstacles(grid), (100, 10), (100, 190))
    assert path is not None
    assert _walk_is_clear(people, (100, 10), path)


def test_a_wall_is_walked_round_and_the_way_is_pulled_straight() -> None:
    walls = [(60, 40, 20, 160)]
    grid = _grid(walls)
    obstacles = Obstacles(grid)
    path = find_path(obstacles, (30, 150), (170, 150))
    assert path is not None and path[-1] == (170, 150)
    straight = smooth(obstacles, (30, 150), path)
    assert len(straight) <= 5 < len(path)
    assert _walk_is_clear(walls, (30, 150), straight)
    assert all(clear_sight(obstacles, a, b) for a, b in zip([(30, 150), *straight], straight))


def test_no_way_through_is_none() -> None:
    grid = _grid([(0, 100, 200, 10)])
    assert find_path(Obstacles(grid), (100, 30), (100, 170)) is None


def test_a_shut_rect_closes_the_way_where_a_body_would_touch_it() -> None:
    grid = _grid([(0, 0, 80, 200), (120, 0, 80, 200)])
    obstacles = Obstacles(grid)
    obstacles.shut_rect(pygame.Rect(90, 90, 20, 20))
    assert find_path(obstacles, (100, 10), (100, 190)) is None


def test_a_dear_strip_is_walked_round_when_it_can_be_and_through_when_not() -> None:
    grid = _grid([])
    strip = pygame.Rect(90, 40, 20, 120)  # a line of people, up and down
    obstacles = Obstacles(grid)
    obstacles.add_cost(strip, LINE_COST)
    path = find_path(obstacles, (40, 100), (160, 100))
    assert path is not None
    assert not any(strip.collidepoint(point) for point in path)
    # Wall to wall: through it is the only way.
    obstacles = Obstacles(grid)
    obstacles.add_cost(pygame.Rect(90, 0, 20, 200), LINE_COST)
    path = find_path(obstacles, (40, 100), (160, 100))
    assert path is not None


def test_a_moved_room_finds_the_same_way_moved() -> None:
    walls = [(60, 40, 20, 160)]
    path = find_path(Obstacles(_grid(walls)), (30, 150), (170, 150))
    dx, dy = 1003, 517
    moved_walls = [(x + dx, y + dy, w, h) for x, y, w, h in walls]
    moved = find_path(
        Obstacles(_grid(moved_walls, ROOM.move(dx, dy))), (30 + dx, 150 + dy), (170 + dx, 150 + dy)
    )
    assert moved == [(x + dx, y + dy) for x, y in path]


def test_the_grid_is_fine_enough_for_v5() -> None:
    assert CELL <= 4


# --- The room lines take up -------------------------------------------------------------


def _v5_queues():
    v5 = LAYOUTS_BY_NAME["V5"]
    stalls = StallManager.from_map_data(v5.map)
    traffic = TailJoinTraffic(
        stalls, Random(1), traffic_settings(v5.room_id),
        layout=v5.map.npc_layout, bodies=BODIES, speed_scale=SPEED_SCALE,
    )
    return traffic


def test_an_empty_line_takes_up_no_room() -> None:
    traffic = _v5_queues()
    assert traffic.queue_space.rects() == []


def test_a_line_takes_up_from_its_stall_front_to_behind_its_last_place() -> None:
    traffic = _v5_queues()
    queue = traffic.queues[0]
    for number in range(2):
        queue.join(MaleNormalStudent(f"n{number}", f"N{number}"))
    (rect,) = traffic.queue_space.rects()
    line = queue.line
    last = queue.spot(1)
    assert rect.width == 2 * LINE_HALF_WIDTH
    assert rect.centerx == round(line.across(line.head))
    assert rect.top == round(line.along(line.front))
    assert rect.bottom == round(line.along(last)) + 12
    assert traffic.queue_space.contains(queue.spot(0))
    assert not traffic.queue_space.contains(queue.spot(3))
    assert not traffic.queue_space.contains((line.head[0] + 31, line.head[1]))


@pytest.mark.parametrize("offset", [(0, 0), (700, 300)])
def test_the_room_lines_take_up_moves_with_the_restroom(offset) -> None:
    v5 = LAYOUTS_BY_NAME["V5"]
    room = v5.map.translated(*offset)
    stalls = StallManager.from_map_data(room)
    traffic = TailJoinTraffic(
        stalls, Random(1), traffic_settings(v5.room_id),
        layout=room.npc_layout, bodies=BODIES, speed_scale=SPEED_SCALE,
    )
    traffic.queues[1].join(MaleNormalStudent("n", "N"))
    base = _v5_queues()
    base.queues[1].join(MaleNormalStudent("n", "N"))
    assert traffic.queue_space.rects() == [r.move(offset) for r in base.queue_space.rects()]
