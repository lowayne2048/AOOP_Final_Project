"""R1b: the first-person view of a restroom (debug key 7)."""

import statistics

import pygame
import pytest

from debug_tools import FRAME_S, DebugTools
from map_data import HALLWAY_MAP
from map_renderer import MapRenderer
from scenes import FP_TURN_DEG_S, RestroomScene, SceneManager


@pytest.fixture(autouse=True)
def initialize_pygame_font() -> None:
    pygame.font.init()


def _keys(**held) -> dict[int, bool]:
    keys = {
        key: False
        for key in (
            pygame.K_a, pygame.K_d, pygame.K_w, pygame.K_s,
            pygame.K_LSHIFT, pygame.K_RSHIFT, pygame.K_LEFT, pygame.K_RIGHT,
        )
    }
    for name, down in held.items():
        keys[getattr(pygame, f"K_{name}")] = down
    return keys


def _game(where: str = "mens", **kwargs) -> SceneManager:
    manager = SceneManager(MapRenderer(), rng_seed=3, **kwargs)
    manager.start_game("male")
    manager.urgency.base_urgency = 0
    if where != "hallway":
        door = next(d for d in HALLWAY_MAP.doors if d.destination == where)
        manager.enter_restroom(door)
    return manager


def _look(manager: SceneManager, centre, yaw: float) -> pygame.Surface:
    """Stand the player's centre at ``centre``, look along ``yaw`` and
    return the first-person view (before it is scaled up)."""
    player = manager.player
    player.position.update(centre[0] - player.width // 2, centre[1] - player.height // 2)
    player.yaw_deg = yaw
    # The view the pixel rows below were worked out for.
    manager.fp_fov_deg, manager.fp_horizon = 70.0, 0.5
    manager.render(pygame.Surface((1280, 720)))
    return manager.fp_renderer.view


def _is_door_colour(colour) -> bool:
    return colour.r - colour.b > 40


def test_key_7_switches_the_view() -> None:
    manager = _game()
    tools = DebugTools()

    assert tools.handle_key(pygame.K_7, manager)
    assert manager.first_person
    tools.handle_key(pygame.K_7, manager)
    assert not manager.first_person


def test_the_hallway_stays_top_down() -> None:
    manager = _game("hallway")
    top_down = pygame.Surface((1280, 720))
    manager.render(top_down)

    manager.first_person = True
    first_person = pygame.Surface((1280, 720))
    manager.render(first_person)

    assert pygame.image.tobytes(first_person, "RGB") == pygame.image.tobytes(top_down, "RGB")


def test_the_arrow_keys_turn_the_first_person_view_only() -> None:
    manager = _game()
    manager.turn_view(1.0, _keys(RIGHT=True))
    assert manager.player.yaw_deg == -90

    manager.first_person = True
    start = manager.player.position.copy()
    manager.turn_view(1.0, _keys(RIGHT=True))

    assert manager.player.yaw_deg == pytest.approx(-90 + FP_TURN_DEG_S)
    assert manager.player.yaw_deg != pytest.approx(-90)
    assert manager.player.position == start


def test_a_shut_door_fills_the_view_and_an_open_one_shows_the_stall() -> None:
    manager = _game()
    manager.first_person = True
    scene = manager.current_scene
    assert isinstance(scene, RestroomScene)
    stall = scene.stall_manager.get_stall("mens-1")
    door_x, door_y, _, door_height = stall.door_rect
    centre = (400, door_y + door_height / 2)

    shut = _look(manager, centre, 0).get_at((160, 90))
    stall.door._angle_deg = stall.door.max_open_angle_deg
    open_ = _look(manager, centre, 0).get_at((160, 90))

    assert _is_door_colour(shut)
    assert not _is_door_colour(open_)


def test_stall_doors_and_partitions_stop_short_of_floor_and_ceiling() -> None:
    """R1d-1.1: from the aisle a stall door is seen whole, with the stall
    behind it showing above and under it; partitions block like walls."""
    manager = _game()
    manager.first_person = True
    scene = manager.current_scene
    stall = scene.stall_manager.get_stall("mens-2")
    door_x, door_y, _, door_height = stall.door_rect
    # 4 m back, so the whole door is in view.
    view = _look(manager, (door_x - 200, door_y + door_height / 2), 0)

    rows = [row for row in range(180) if _is_door_colour(view.get_at((160, row)))]
    assert rows and rows == list(range(rows[0], rows[-1] + 1))
    assert 0 < rows[0] and rows[-1] < 179
    assert not _is_door_colour(view.get_at((160, rows[0] - 2)))
    assert not _is_door_colour(view.get_at((160, rows[-1] + 2)))
    data = scene.game_map.data
    assert data.partitions
    assert all(scene.game_map.blocks(pygame.Rect(rect)) for rect in data.partitions)


def test_fixtures_are_low_so_the_wall_behind_shows_above_them() -> None:
    manager = _game()
    manager.first_person = True
    stall = manager.current_scene.stall_manager.get_stall("mens-1")
    stall.door._angle_deg = stall.door.max_open_angle_deg
    toilet_x, toilet_y, _, toilet_height = stall.toilet_rect
    # Through the open door, straight at the toilet's face, far enough off
    # for it to be in the picture.
    view = _look(manager, (300, toilet_y + toilet_height - 8), 0)

    above = view.get_at((160, 120))   # the back wall of the stall
    toilet = view.get_at((160, 137))  # the toilet's face

    assert sum(toilet[:3]) > sum(above[:3]) + 60
    assert not _is_door_colour(above)


def _snapshot(manager: SceneManager):
    return [
        (trip.npc.npc_id, tuple(trip.npc.position), trip.phase)
        for traffic in manager.traffic.values()
        for trip in traffic.trips
    ], tuple(manager.player.position), manager.rng.getstate()


def test_drawing_in_first_person_changes_nothing_in_the_game() -> None:
    plain = _game(npc_traffic=True)
    viewed = _game(npc_traffic=True)
    viewed.first_person = True
    surface = pygame.Surface((1280, 720))
    for frame in range(60 * 20):
        for manager in (plain, viewed):
            manager.urgency.base_urgency = 0
            manager.update(FRAME_S, _keys(w=frame < 30))
            manager.render(surface)

    assert _snapshot(viewed) == _snapshot(plain)
    assert any(traffic.trips for traffic in viewed.traffic.values())


def test_a_first_person_frame_is_quick_enough() -> None:
    manager = _game(npc_traffic=True)
    manager.first_person = True
    surface = pygame.Surface((1280, 720))
    times = []
    for _ in range(60):
        manager.update(FRAME_S, _keys())
        manager.render(surface)
        times.append(manager.fp_renderer.last_draw_ms)

    # Generous: tests run side by side; measured about 1.3 ms alone.
    assert statistics.median(times) < 12
