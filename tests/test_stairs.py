"""M2a: the big map's stairs, walked: the three floors' staircases one over
the other, the steps under the player setting how high they are, on to the
next floor halfway up (or down) without a scene change, the view tilting by
itself along the stairs, and the eyes following the player up and down (what
is seen of them: frontend3d/tests/test_building3d.py)."""

import math

import pygame
import pytest

import walk_grid
from floor_plan import FLIGHT, LANDING, ROOF, STAIR_WALL, TREAD, floor_plan
from game_map import GameMap
from layout_prototypes import BODIES
from map_data import FLOORS, FP_EYE_HEIGHT, FP_FIXTURE_HEIGHTS, FP_FLOOR_HEIGHT, FP_RISER, restroom_id
from floor_scene import FloorScene, STAIR_PITCH_DEG
from scenes import GameState, SceneManager
from stall_manager import StallManager
from walk_grid import Obstacles, WalkGrid, find_path, smooth

FRAME_S = 1 / 60
KEYS = {key: False for key in (pygame.K_w, pygame.K_a, pygame.K_s, pygame.K_d, pygame.K_LSHIFT, pygame.K_RSHIFT)}


@pytest.fixture(autouse=True)
def initialize_pygame_font() -> None:
    pygame.font.init()


def _game(gender: str = "male") -> SceneManager:
    manager = SceneManager(floor_plan=floor_plan(2))
    manager.first_person = True
    manager.urgency_frozen = True
    manager.start_game(gender)
    return manager


class _Stairs:
    """Where things are in the left staircase (the same on every floor)."""

    def __init__(self) -> None:
        x, top, width, depth = floor_plan(2).stairwells[0]
        self.up_x = x + FLIGHT / 2
        self.down_x = x + FLIGHT + STAIR_WALL + FLIGHT / 2
        self.back = top + LANDING / 2  # the landing at the back
        self.front = top + depth - LANDING / 2  # the landing at the hallway
        self.flights = (top + LANDING, top + depth - LANDING)
        self.hallway = top + depth + 14 + 75


STAIRS = _Stairs()


def _put(manager: SceneManager, point) -> None:
    player = manager.player
    player.position.update(point[0] - player.width / 2, point[1] - player.height / 2)


def _walk(manager: SceneManager, targets, eyes: list[float] | None = None) -> list[tuple[int, float]]:
    """Walk to each target in turn; each frame's (floor, elevation) (and,
    into ``eyes``, how high the eyes are over the ground floor's floor)."""
    scene = manager.current_scene
    player = manager.player
    seen = []
    for target in targets:
        for _ in range(60 * 30):
            towards = pygame.Vector2(target) - pygame.Vector2(player.rect.center)
            if towards.length() < 3:
                break
            player.yaw_deg = math.degrees(math.atan2(towards.y, towards.x))
            manager.update(FRAME_S, {**KEYS, pygame.K_w: True})
            seen.append((scene.floor, scene.elevation))
            if eyes is not None:
                eyes.append(scene.floor * FP_FLOOR_HEIGHT + scene.fp_camera().eye_height)
        else:
            pytest.fail(f"stuck on the way to {target} at {player.rect.center}")
    return seen


def _height(entry: tuple[int, float]) -> float:
    floor, elevation = entry
    return floor * FP_FLOOR_HEIGHT + elevation


# --- The staircases ------------------------------------------------------------------


def test_the_staircases_stand_one_over_the_other_and_have_no_gaps() -> None:
    plans = {floor: floor_plan(floor) for floor in FLOORS}
    assert len({plan.stairwells for plan in plans.values()}) == 1
    x, top, width, depth = plans[2].stairwells[0]
    flights_top, flights_bottom = STAIRS.flights
    for floor, plan in plans.items():
        rects = [pygame.Rect(step.rect) for step in plan.map.steps]
        game_map = GameMap(plan.map, StallManager(plan.location_id, plan.map.stalls, any_restroom=True))
        for py in range(top + 6, flights_bottom, 3):
            for px in (STAIRS.up_x, STAIRS.down_x):
                # M2b: the top floor's flight goes on up to the roof; under
                # the ground floor's right one is open (M2b-2) to a store room.
                if flights_top <= py + 6 and px == STAIRS.down_x and floor == min(FLOORS):
                    continue
                assert any(rect.collidepoint(px, py) for rect in rects), (floor, px, py)
                body = pygame.Rect(0, 0, 20, 10)
                body.center = (px, py)
                assert not game_map.blocks(body), (floor, px, py)  # steps are walked on
    assert FP_RISER == 7.5 and round(TREAD, 1) == 13.5  # 15 cm risers, 27 cm treads


# --- Up and down ---------------------------------------------------------------------


def test_walking_up_the_stairs_goes_on_to_the_floor_above() -> None:
    manager = _game()
    scene = manager.current_scene
    assert isinstance(scene, FloorScene)
    _put(manager, (STAIRS.up_x, STAIRS.hallway))
    seen = _walk(manager, [
        (STAIRS.up_x, STAIRS.front),
        (STAIRS.up_x, STAIRS.back),  # up the left flight to the landing
        (STAIRS.down_x, STAIRS.back),  # across it
        (STAIRS.down_x, STAIRS.front),  # up the next floor's right flight
        (STAIRS.down_x, STAIRS.hallway),
    ])
    assert (scene.floor, scene.elevation) == (3, 0.0)
    assert manager.floor == 3 and manager.player_location() == "floor-3F"
    heights = [_height(entry) for entry in seen]
    assert max(heights) == 3 * FP_FLOOR_HEIGHT
    # Up a riser at a time, never down, never a jump.
    steps = [b - a for a, b in zip(heights, heights[1:])]
    assert all(0 <= step <= FP_RISER for step in steps)
    assert sum(1 for a, b in zip(seen, seen[1:]) if a[0] != b[0]) == 1
    # Halfway up, on the landing, on the left: still this floor.
    assert (2, FP_FLOOR_HEIGHT / 2) in seen


def test_walking_down_the_stairs_goes_on_to_the_floor_below() -> None:
    manager = _game()
    scene = manager.current_scene
    _put(manager, (STAIRS.down_x, STAIRS.hallway))
    seen = _walk(manager, [
        (STAIRS.down_x, STAIRS.front),
        (STAIRS.down_x, STAIRS.back),  # down the right flight
        (STAIRS.up_x, STAIRS.back),
        (STAIRS.up_x, STAIRS.front),  # down the floor below's left flight
        (STAIRS.up_x, STAIRS.hallway),
    ])
    assert (scene.floor, scene.elevation) == (1, 0.0)
    heights = [_height(entry) for entry in seen]
    steps = [b - a for a, b in zip(heights, heights[1:])]
    assert all(-FP_RISER <= step <= 0 for step in steps)
    assert min(heights) == FP_FLOOR_HEIGHT
    # On the landing: the right side is the upper floor's, the left side the lower one's.
    assert (2, -FP_FLOOR_HEIGHT / 2) in seen and (1, FP_FLOOR_HEIGHT / 2) in seen


def _push_north(manager: SceneManager, frames: int = 60) -> None:
    for _ in range(frames):
        manager.player.yaw_deg = -90.0
        manager.update(FRAME_S, {**KEYS, pygame.K_w: True})


UP_A_FLOOR = [
    (STAIRS.up_x, STAIRS.front),
    (STAIRS.up_x, STAIRS.back),
    (STAIRS.down_x, STAIRS.back),
    (STAIRS.down_x, STAIRS.front),
]


def test_the_stairs_go_on_up_to_the_roof_and_no_further() -> None:
    # M2b: the user wanted a way up to the roof (4F) from both ends.
    manager = _game()
    scene = manager.current_scene
    player = manager.player
    _put(manager, (STAIRS.up_x, STAIRS.hallway))
    _walk(manager, UP_A_FLOOR)
    assert scene.floor == 3
    heights = [_height(entry) for entry in _walk(manager, UP_A_FLOOR)]
    assert (scene.floor, scene.elevation) == (ROOF, 0.0)
    assert manager.floor == ROOF
    assert max(heights) == ROOF * FP_FLOOR_HEIGHT
    assert all(0 <= b - a <= FP_RISER for a, b in zip(heights, heights[1:]))
    assert scene.game_map.data.open_sky
    # On the roof the flight up from 3F is fenced off at its foot.
    _walk(manager, [(STAIRS.up_x, STAIRS.front)])
    start = player.rect.center
    _push_north(manager)
    assert player.rect.top >= STAIRS.flights[1] - 1 and scene.elevation == 0.0
    assert player.rect.center[0] == start[0] and scene.floor == ROOF
    # And back down again.
    _walk(manager, [(STAIRS.down_x, STAIRS.front), *reversed(UP_A_FLOOR)])
    assert (scene.floor, scene.elevation) == (3, 0.0)


def test_under_the_ground_floors_flight_up_is_open_as_far_as_the_store_room() -> None:
    # M2b: no way down from 1F. M2b-2 (the user): what is under the flight
    # up is open floor as far as a store room's shut door, high enough to
    # stand under all the way.
    manager = _game()
    scene = manager.current_scene
    player = manager.player
    _put(manager, (STAIRS.down_x, STAIRS.hallway))
    down = [(STAIRS.down_x, STAIRS.front), (STAIRS.down_x, STAIRS.back), (STAIRS.up_x, STAIRS.back),
            (STAIRS.up_x, STAIRS.front), (STAIRS.down_x, STAIRS.front)]
    _walk(manager, down)
    assert scene.floor == 1
    start = player.rect.center
    _push_north(manager)
    (store,) = [f.rect for f in scene.game_map.data.fixtures if f.kind == "store" and f.rect[0] < 1000]
    assert store[1] + store[3] <= player.rect.top <= store[1] + store[3] + 3
    assert player.rect.top < STAIRS.flights[1] - 90 and scene.elevation == 0.0
    assert player.rect.center[0] == start[0] and scene.floor == 1
    eye = FP_EYE_HEIGHT + 20  # room over the eyes
    assert FP_FIXTURE_HEIGHTS["store"][1] > eye  # the flight's underside there


def test_out_of_the_ground_floors_hallway_as_far_as_the_planter() -> None:
    # M1c-1: no parapet there: over the hallway's edge onto the walkway, to
    # the planter along it; M1c-5: at its ends to the map's edge, nothing
    # there. (RF-2a: the view from above, which reached that far too, is gone.)
    manager = _game()
    scene = manager.current_scene
    player = manager.player
    _put(manager, (STAIRS.down_x, STAIRS.hallway))
    _walk(manager, [(STAIRS.down_x, STAIRS.front), (STAIRS.down_x, STAIRS.back), (STAIRS.up_x, STAIRS.back),
                    (STAIRS.up_x, STAIRS.front), (STAIRS.up_x, STAIRS.hallway)])
    assert scene.floor == 1
    beds = [pygame.Rect(f.rect) for f in scene.plan.map.fixtures if f.kind == "planter"]
    front = min(beds, key=lambda r: r.x)
    outside = front.top - 40
    _walk(manager, [(STAIRS.up_x, outside)])
    assert player.rect.top > floor_plan(2).map.walkable_bounds[3]  # past where the upper floors end
    assert (scene.floor, scene.elevation) == (1, 0.0)
    blocked = scene.game_map.blocks
    # M1c-6f: none in front of the stairs: out to the map's edge there.
    edge = scene.plan.map.walkable_bounds[3]
    assert player.rect.right < front.left
    _walk(manager, [(STAIRS.up_x, edge - 20)])
    assert player.rect.bottom > front.bottom - 20  # past where the planter is, beside it
    body = player.rect.copy()
    body.bottom = edge
    assert not blocked(body) and blocked(body.move(0, 1))
    # In front of the classrooms the planter stops whoever walks out.
    body.left = front.left + 100
    body.bottom = front.top
    assert not blocked(body) and blocked(body.move(0, 1))
    body.midleft = (0, outside)
    assert not blocked(body) and blocked(body.move(-1, 0))


def test_going_up_a_floor_to_a_restroom_there_and_using_it_wins(monkeypatch) -> None:
    monkeypatch.setattr(walk_grid, "MAX_EXPANSIONS", 1_000_000)
    manager = _game("male")
    scene = manager.current_scene
    _put(manager, (STAIRS.up_x, STAIRS.hallway))
    _walk(manager, [(STAIRS.up_x, STAIRS.front), (STAIRS.up_x, STAIRS.back), (STAIRS.down_x, STAIRS.back),
                    (STAIRS.down_x, STAIRS.front), (STAIRS.down_x, STAIRS.hallway)])
    assert scene.floor == 3
    data = scene.plan.map
    walls = [pygame.Rect(r) for r in (*data.walls, *data.partitions, *(f.rect for f in data.fixtures))]
    grid = WalkGrid(pygame.Rect(data.walkable_bounds), BODIES["male"], walls)
    stall_id = f"{restroom_id('mens', 3)}-2"
    stall = next(s for s in data.stalls if s.stall_id == stall_id)
    start = manager.player.rect.center
    path = smooth(Obstacles(grid), start, find_path(Obstacles(grid), start, stall.interaction_point))
    _walk(manager, [*path, stall.inside_interaction_point, stall.npc_use_point])
    assert scene.current_stall() is scene.stall_manager.stalls[stall_id]
    for _ in range(3 * 60):
        manager.update(FRAME_S, KEYS)
    manager.handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_l))
    from tests.big_map import get_it_out

    get_it_out(manager)  # (G4-5a: sit down, push it all out)
    assert manager.state is GameState.SUCCESS


# --- The view ------------------------------------------------------------------------


def _stand(manager: SceneManager, point, yaw: float, seconds: float) -> None:
    _put(manager, point)
    manager.player.yaw_deg = yaw
    for _ in range(round(seconds * 60)):
        manager.update(FRAME_S, KEYS)


def test_on_the_stairs_the_view_tilts_along_half_their_slope() -> None:
    # The user: on stairs of slope A, one looks along A / 2.
    assert math.tan(math.radians(STAIR_PITCH_DEG)) == pytest.approx(0.5 * 15 / 27)
    manager = _game()
    player = manager.player
    middle = sum(STAIRS.flights) / 2
    _stand(manager, (STAIRS.up_x, middle), -90.0, 1.0)  # facing up the flight
    assert player.pitch_deg == pytest.approx(STAIR_PITCH_DEG)
    _stand(manager, (STAIRS.up_x, middle), 90.0, 1.0)  # facing down it
    assert player.pitch_deg == pytest.approx(-STAIR_PITCH_DEG)
    _stand(manager, (STAIRS.up_x, middle), 0.0, 1.0)  # across it
    assert player.pitch_deg == pytest.approx(0.0, abs=1e-6)
    _stand(manager, (STAIRS.down_x, middle), -90.0, 1.0)  # down the right flight
    assert player.pitch_deg == pytest.approx(-STAIR_PITCH_DEG)
    _stand(manager, (STAIRS.up_x, STAIRS.hallway), -90.0, 1.0)  # off the stairs: level
    assert player.pitch_deg == 0.0


def test_a_tilt_by_the_player_holds_for_a_while() -> None:
    manager = _game()
    player = manager.player
    middle = sum(STAIRS.flights) / 2
    _stand(manager, (STAIRS.up_x, middle), -90.0, 1.0)
    manager._tilt(-20.0)
    tilted = player.pitch_deg
    for _ in range(60):
        manager.update(FRAME_S, KEYS)
    assert player.pitch_deg == tilted
    for _ in range(90):
        manager.update(FRAME_S, KEYS)
    assert player.pitch_deg == pytest.approx(STAIR_PITCH_DEG)
    # Off the stairs, a tilt of the player's own is left alone.
    _stand(manager, (STAIRS.up_x, STAIRS.hallway), -90.0, 2.0)
    manager._tilt(-10.0)
    for _ in range(4 * 60):
        manager.update(FRAME_S, KEYS)
    assert player.pitch_deg == -10.0


def test_the_eyes_follow_the_steps() -> None:
    manager = _game()
    scene = manager.current_scene
    _stand(manager, (STAIRS.up_x, STAIRS.back), -90.0, 1.0)
    assert scene.elevation == FP_FLOOR_HEIGHT / 2
    assert scene.fp_camera().eye_height == pytest.approx(FP_EYE_HEIGHT + FP_FLOOR_HEIGHT / 2)


def test_the_eyes_go_on_smoothly_to_the_next_floor() -> None:
    manager = _game()
    _put(manager, (STAIRS.up_x, STAIRS.hallway))
    eyes: list[float] = []
    _walk(manager, [
        (STAIRS.up_x, STAIRS.back),
        (STAIRS.down_x, STAIRS.back),  # on to the floor above here
        (STAIRS.down_x, STAIRS.hallway),
    ], eyes)
    assert max(eyes) == pytest.approx(3 * FP_FLOOR_HEIGHT + FP_EYE_HEIGHT, abs=0.5)
    assert all(abs(b - a) <= FP_RISER for a, b in zip(eyes, eyes[1:]))
