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
    return WalkGrid(bounds, body, [pygame.Rect(wall) for wall in walls])


def _walk_is_clear(walls, start, points, body=MALE, bounds=ROOM, lying=None) -> bool:
    """Every 1 px step along the path keeps the body (lying the way it
    walks, turning as body_shape turns it, from ``lying`` if given) out of
    the walls and in bounds."""
    from body_shape import body_size, faces_across, yaw_of

    rects = [pygame.Rect(wall) for wall in walls]
    here = pygame.Vector2(start)
    across = None if lying is None else bool(lying)
    for point in points:
        stretch = pygame.Vector2(point) - here
        across = faces_across(yaw_of(stretch.x, stretch.y), across)
        size = body_size(body, across)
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
    # A handful of corners (more near the slants: a body there has to fit
    # either way it may lie), far fewer than cells.
    assert len(straight) <= 8 and 3 * len(straight) < len(path)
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


@pytest.mark.parametrize("seed", range(6))
def test_every_way_found_is_walkable_by_a_body_turning_as_it_walks(seed) -> None:
    # R1d-3c-1.1: in narrow corners an NPC pressed into a wall on ways found
    # for a body that turned on the spot or kept lying the other way.
    rng = Random(seed)
    walls = [
        (rng.randrange(10, 170), rng.randrange(10, 170), rng.randrange(6, 40), rng.randrange(6, 40))
        for _ in range(7)
    ]
    grid = _grid(walls)
    obstacles = Obstacles(grid)
    tried = 0
    for _ in range(400):
        if tried == 12:
            break
        start = (rng.randrange(15, 185) + 0.5, rng.randrange(15, 185) + 0.5)
        goal = (rng.randrange(15, 185), rng.randrange(15, 185))
        lying = rng.randrange(2)
        body = pygame.Rect((0, 0), MALE[::-1] if lying else MALE)
        body.center = (round(start[0]), round(start[1]))
        if grid.blocked(body):
            continue
        path = find_path(obstacles, start, goal, lying)
        if path is None:
            continue
        tried += 1
        for way in (path, smooth(obstacles, start, path)):
            assert _walk_is_clear(walls, start, way, lying=lying), (start, goal, lying, way)
    assert tried == 12


def test_a_goal_shut_off_is_known_to_have_no_way_without_a_search(monkeypatch) -> None:
    # R1d-3c-1.1: two people and a wall shutting off a corner used to be
    # searched room-wide, every second, a few hundred ms each time.
    import types

    import walk_grid

    walls = [(0, 120, 120, 10), (120, 120, 10, 80)]
    obstacles = Obstacles(_grid(walls))

    def no_search(heap):
        raise AssertionError("searched")

    monkeypatch.setattr(
        walk_grid, "heapq", types.SimpleNamespace(heapify=lambda heap: None, heappop=no_search, heappush=None)
    )
    assert find_path(obstacles, (170, 30), (60, 170)) is None


@pytest.mark.parametrize("seed", range(4))
def test_knowing_a_goal_shut_off_never_loses_a_way(seed, monkeypatch) -> None:
    import walk_grid

    rng = Random(seed)
    walls = [
        (rng.randrange(10, 170), rng.randrange(10, 170), rng.randrange(6, 40), rng.randrange(6, 40))
        for _ in range(9)
    ]
    obstacles = Obstacles(_grid(walls))
    for _ in range(4):
        obstacles.shut_rect(pygame.Rect(rng.randrange(0, 180), rng.randrange(0, 180), 14, 14))
    cases = []
    for _ in range(40):
        start = (rng.randrange(15, 185) + 0.5, rng.randrange(15, 185) + 0.5)
        goal = (rng.randrange(15, 185), rng.randrange(15, 185))
        cases.append((start, goal, rng.randrange(2)))
    found = [find_path(obstacles, *case) for case in cases]
    monkeypatch.setattr(walk_grid, "CUT_OFF_CELLS", 0)
    assert found == [find_path(obstacles, *case) for case in cases]


# --- M4-3: the grid and the search worked out faster, the same -------------------------


@pytest.mark.parametrize("body", [(25, 13), (20, 14), (24, 24)])
def test_the_grid_is_free_just_where_a_body_would_be_clear_of_everything(body) -> None:
    from floor_plan import floor_plan

    room = floor_plan(1).npc_restrooms[1].map
    walls = [pygame.Rect(wall) for wall in (*room.walls, *room.partitions, *(thing.rect for thing in room.fixtures))]
    grid = WalkGrid(pygame.Rect(room.walkable_bounds), body, walls)
    for lying in (0, 1):
        for index in range(grid.columns * grid.rows):
            rect = pygame.Rect((0, 0), grid.sizes[lying])
            row, column = divmod(index, grid.columns)
            rect.center = grid.centre(column, row)
            assert bool(grid.free[lying][index]) is not grid.blocked(rect)
            if row in (0, grid.rows - 1) or column in (0, grid.columns - 1):
                assert not grid.free[lying][index]  # (what find_path counts on)


def _least_cost(obstacles: Obstacles, start_cell, goal_cell) -> float | None:
    """What the cheapest way from cell to cell costs, by the rules of
    ``find_path``, asking ``open`` of every step (no estimate, no tables)."""
    import heapq

    grid = obstacles.grid
    columns = grid.columns

    def opens(cell, lying) -> bool:
        return obstacles.open(cell[1] * columns + cell[0], lying)

    def turns(cell, lying) -> bool:
        near = max(abs(cell[0] - start_cell[0]), abs(cell[1] - start_cell[1])) <= 1
        return bool(grid.free[lying][cell[1] * columns + cell[0]]) if near else opens(cell, lying)

    if not (opens(goal_cell, 0) or opens(goal_cell, 1)):
        return None
    best = {}
    # (It sets off straight to a cell next to it, whoever stands there.)
    todo = [
        (pygame.Vector2(dx, dy).length(), (start_cell[0] + dx, start_cell[1] + dy), lying)
        for dx in (-1, 0, 1)
        for dy in (-1, 0, 1)
        for lying in (0, 1)
        if grid.free[lying][(start_cell[1] + dy) * columns + start_cell[0] + dx]
        and grid.walks_clear(grid.centre(*start_cell), grid.centre(start_cell[0] + dx, start_cell[1] + dy), lying)
    ]
    heapq.heapify(todo)
    while todo:
        so_far, cell, lying = heapq.heappop(todo)
        if (cell, lying) in best:
            continue
        best[cell, lying] = so_far
        if cell == goal_cell:
            return so_far
        for dx in (-1, 0, 1):
            for dy in (-1, 0, 1):
                there = (cell[0] + dx, cell[1] + dy)
                if (dx, dy) == (0, 0) or not (0 <= there[0] < columns and 0 <= there[1] < grid.rows):
                    continue
                if dx and dy:
                    then = lying
                    ok = all(opens(c, way) for c in (there, (there[0], cell[1]), (cell[0], there[1])) for way in (0, 1))
                else:
                    then = 1 if dx else 0
                    ok = (then == lying or turns(cell, then)) and opens(there, then)
                if ok:
                    length = 2**0.5 if dx and dy else 1.0
                    extra = obstacles.cost[there[1] * columns + there[0]]
                    heapq.heappush(todo, (so_far + length * (1.0 + extra), there, then))
    return None


def test_a_search_finds_the_cheapest_way_there_is() -> None:
    """The steps ``find_path`` really took (not pulled straight) cost what
    the cheapest way costs."""
    rng = random.Random(5)
    found = 0
    room = pygame.Rect(0, 0, 120, 120)  # (narrow: where it turns matters)
    for _ in range(250):
        spots = lambda count: [(rng.randrange(0, 110), rng.randrange(0, 110)) for _ in range(count)]  # noqa: E731
        grid = _grid([(*spot, rng.choice((6, 30)), rng.choice((6, 30))) for spot in spots(3)], bounds=room)
        obstacles = Obstacles(grid)
        for spot in spots(3):
            obstacles.shut_rect(pygame.Rect(spot, rng.choice(((27, 15), (15, 27)))))
        for spot in spots(5):
            obstacles.add_cost(pygame.Rect(spot, (40, 40)), rng.choice((0.2, 0.5, 1.0, LINE_COST)))
        cells = [(rng.randrange(3, grid.columns - 3), rng.randrange(3, grid.rows - 3)) for _ in range(2)]
        start, goal = (grid.centre(*cell) for cell in cells)
        if cells[0] == cells[1] or not all(grid.free[lying][cells[0][1] * grid.columns + cells[0][0]] for lying in (0, 1)):
            continue
        least = _least_cost(obstacles, *cells)
        way = find_path(obstacles, start, goal)
        assert (way is None) == (least is None)
        if way is None:
            continue
        found += 1
        cost, here = 0.0, cells[0]
        for point in way:
            there = grid.cell_of(point)
            step = max(abs(there[0] - here[0]), abs(there[1] - here[1]))
            assert step <= 1
            extra = obstacles.cost[there[1] * grid.columns + there[0]]
            if point is way[0]:  # (setting off)
                extra = 0.0
            cost += pygame.Vector2(here).distance_to(there) * (1.0 + extra)
            here = there
        assert cost == pytest.approx(least)
    assert found >= 20
