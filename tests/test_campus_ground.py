"""M1c-7b: the player walks out of the home building onto the campus
(campus_ground), and walking into a wall costs urgency (the user)."""

import math

import pygame
import pytest

import campus_plan as cp
from bumps import WALL_COOLDOWN_S
from campus_ground import CampusGround, campus_ground
from floor_plan import floor_plan
from game_map import GameMap
from map_data import FLOORS
from scenes import SceneManager

FRAME_S = 1 / 60
KEYS = {key: False for key in (pygame.K_w, pygame.K_a, pygame.K_s, pygame.K_d, pygame.K_LSHIFT, pygame.K_RSHIFT)}
GROUND = min(FLOORS)


@pytest.fixture(autouse=True)
def initialize_pygame_font() -> None:
    pygame.font.init()


def _game(floor: int = GROUND, npcs: bool = False) -> SceneManager:
    manager = SceneManager(floor_plan=floor_plan(floor), npc_traffic=npcs, rng_seed=3)
    manager.first_person = True
    manager.urgency_frozen = True
    manager.start_game("male")
    return manager


def _put(manager: SceneManager, point) -> None:
    player = manager.player
    player.position.update(point[0] - player.width / 2, point[1] - player.height / 2)


def _at(x: float, y: float):
    """A campus point (m) on the ground floor's map."""
    return cp.to_map(x, y)


def _hold(manager: SceneManager, yaw: float, seconds: float, running: bool = False) -> list[bool]:
    """Walk (W) facing ``yaw`` for a while: each frame's Player.hit_wall."""
    manager.player.yaw_deg = yaw
    keys = {**KEYS, pygame.K_w: True, pygame.K_LSHIFT: running}
    hits = []
    for _ in range(round(seconds / FRAME_S)):
        manager.update(FRAME_S, keys)
        hits.append(manager.player.hit_wall)
    return hits


def _rest(manager: SceneManager, seconds: float) -> None:
    for _ in range(round(seconds / FRAME_S) + 1):
        manager.update(FRAME_S, KEYS)


def _walk(manager: SceneManager, targets) -> None:
    player = manager.player
    for target in targets:
        for _ in range(60 * 60):
            towards = pygame.Vector2(target) - pygame.Vector2(player.rect.center)
            if towards.length() < 3:
                break
            player.yaw_deg = math.degrees(math.atan2(towards.y, towards.x))
            manager.update(FRAME_S, {**KEYS, pygame.K_w: True})
        else:
            pytest.fail(f"stuck on the way to {target} at {player.rect.center}")


def _extra(manager: SceneManager) -> float:
    return manager.urgency.temporary_urgency


SOUTH, NORTH, EAST, WEST = 90.0, -90.0, 0.0, 180.0


def test_out_of_the_building_between_the_planters_and_across_the_campus() -> None:
    manager = _game()
    plan = manager.current_scene.plan
    bounds = pygame.Rect(plan.map.walkable_bounds)
    beds = sorted((pygame.Rect(f.rect) for f in plan.map.fixtures if f.kind == "planter"), key=lambda r: r.x)
    gap = (beds[0].right + beds[1].left) / 2
    _put(manager, (gap, beds[0].top - 30))
    # Out between the beds, down to the gate's way and in through the
    # clock tower's passage to the courtyard.
    _walk(manager, [(gap, bounds.bottom + 100), _at(232, 120), _at(232, 22), _at(170, 22), _at(170, 70),
                    _at(170, 22), _at(170, 2)])
    assert not bounds.contains(manager.player.rect)
    assert manager.current_scene.floor == GROUND and manager.current_scene.elevation == 0.0
    # Past the shut gate nobody goes: it is the wall.
    hits = _hold(manager, SOUTH, 2.0)  # (B8: knocked back off it, and into it again)
    assert any(hits) and manager.player.rect.bottom <= _at(170, 0)[1]


def test_the_campus_blocks_only_the_player_the_npcs_keep_to_the_building() -> None:
    manager = _game()
    game_map = manager.current_scene.game_map
    assert game_map.grounds is campus_ground()
    outside = pygame.Rect(0, 0, 24, 24)
    outside.center = _at(150, 118)  # between the green belt and the high school, nothing there
    assert game_map.blocks(outside) and not game_map.blocks_player(outside)
    # Only the ground floor has the campus round it.
    scene = manager.current_scene
    assert [floor for floor, m in scene.maps.items() if m.grounds is not None] == [GROUND]


def test_what_stands_out_there_blocks_the_player() -> None:
    ground = CampusGround()
    body = pygame.Rect(0, 0, 24, 24)
    for x, y, kind in ((140, 50, "building"), (170, 48, None), (cp.POND_MIDDLE[0], cp.POND_MIDDLE[1], "water"),
                       (*cp.TREES[0], "tree"), (*cp.TREE_PITS[0], "pit"), (150, 230, None)):
        body.center = _at(x, y)
        blocked = ground.blocks(body)
        assert blocked == (kind is not None), (x, y)
        if kind:
            assert kind in {ground.kinds[i] for i in ground.hits(body)}
    # The wall all round.
    body.center = _at(100, 0.2)
    assert ground.blocks(body) and ground.wall_hit(body)
    body.center = _at(100, 1.0)
    assert not ground.blocks(body)


def test_walking_into_a_building_or_a_tree_out_there_costs_urgency_a_shrub_not() -> None:
    manager = _game()
    _put(manager, _at(170, 111))  # north of the high school's building
    before = _extra(manager)
    hits = _hold(manager, SOUTH, 1.5)  # into its north face
    assert any(hits)
    assert _extra(manager) == pytest.approx(before + manager.urgency.settings.wall_walking_penalty)
    # M5-3a (the user): a tree's trunk too.
    x, y = cp.TREES[10]  # the green belt's
    _put(manager, _at(x, y + 1.5))
    _rest(manager, WALL_COOLDOWN_S)  # (the building's cool-down over)
    before = _extra(manager)
    hits = _hold(manager, SOUTH, 1.5)
    assert any(hits) and _extra(manager) == pytest.approx(before + manager.urgency.settings.wall_walking_penalty)
    # A shrub not.
    x, y, size = cp.belt_shrubs()[0]
    _put(manager, _at(x, y + cp.SHRUB_BLOCK * size / 2 + 1.0))
    before = _extra(manager)
    hits = _hold(manager, SOUTH, 1.5)
    assert not any(hits) and _extra(manager) == before


def test_walking_into_a_wall_head_on_costs_urgency_once_running_more() -> None:
    manager = _game(2)
    plan = manager.current_scene.plan
    x, y, w, h = plan.classrooms[2]
    settings = manager.urgency.settings
    # In the classroom, by its outer (north) wall, between the desks.
    _put(manager, (x + 40, y + 40))
    before = _extra(manager)
    hits = _hold(manager, NORTH, 2.0)  # pushing on (B8: knocked back off it, and into it again)
    assert any(hits) and _extra(manager) == pytest.approx(before + settings.wall_walking_penalty)
    # B8: knocked back off it and into it again at once: within the
    # cool-down, nothing (was: off it by the keys and back into it).
    assert any(_hold(manager, NORTH, FRAME_S)[-1] for _ in range(60))  # (into it again)
    before = _extra(manager)
    hits = _hold(manager, NORTH, 0.8)
    assert any(hits) and _extra(manager) == before
    # Later, running: more.
    _hold(manager, SOUTH, WALL_COOLDOWN_S)
    before = _extra(manager)
    _hold(manager, NORTH, 1.0, running=True)
    assert _extra(manager) == pytest.approx(before + settings.wall_running_penalty)


def test_sliding_along_a_wall_costs_nothing() -> None:
    manager = _game(2)
    x, y, w, h = manager.current_scene.plan.classrooms[2]
    _put(manager, (x + 40, y + 30))
    _hold(manager, NORTH, 1.0)
    before = _extra(manager)
    # Along it, a little towards it: the wall stops the part across.
    hits = _hold(manager, NORTH + 60.0, 1.0)
    assert not any(hits) and _extra(manager) == before


def test_the_classrooms_furniture_counts_as_a_wall_its_door_not() -> None:
    # M5-3a (the user): the desks, chairs, teacher's desk, cabinet too.
    manager = _game(2)
    plan = manager.current_scene.plan
    game_map = manager.current_scene.game_map
    for kind in ("desk", "chair", "teacher_desk", "cabinet"):
        thing = next(pygame.Rect(f.rect) for f in plan.map.fixtures if f.kind == kind)
        assert game_map.wall_hit(thing), kind
    doors = [pygame.Rect(f.rect) for f in plan.map.fixtures if f.kind == "classroom_door"]
    assert doors and not any(game_map.wall_hit(door) for door in doors)
    walls = [w for w in plan.map.walls]
    assert game_map.wall_hit(pygame.Rect(walls[0]))
    sill = next(pygame.Rect(f.rect) for f in plan.map.fixtures if f.kind == "window_sill")
    assert game_map.wall_hit(sill)


def test_the_npcs_go_on_with_the_player_out_on_the_campus() -> None:
    manager = _game(npcs=True)
    plan = manager.current_scene.plan
    bounds = pygame.Rect(plan.map.walkable_bounds)
    _put(manager, (bounds.left - 200, bounds.centery))  # west of the building
    assert not manager.current_scene.game_map.blocks_player(manager.player.rect)
    for _ in range(60 * 20):
        manager.update(FRAME_S, KEYS)
    assert manager.playing and any(t.trips for t in manager.school.traffic.values())  # (it ran on)
    assert not bounds.colliderect(manager.player.rect)


def test_the_outer_walls_of_the_ground_floor_keep_the_player_out() -> None:
    # Out on the campus nobody walks into a classroom but by its doors:
    # along the building's back and ends, the map's edge is a wall.
    game_map = GameMap(floor_plan(GROUND).map, grounds=campus_ground())
    width = game_map.walkable_bounds.width
    body = pygame.Rect(0, 0, 24, 24)
    for x in range(0, width - 24, 6):
        body.topleft = (x, -24)
        assert not game_map.blocks_player(body), x
        assert game_map.blocks_player(body.move(0, 1)), x  # the back wall (or under a window, its sill)


@pytest.mark.parametrize("running", [False, True])
def test_walking_into_a_wall_knocks_the_player_back(running) -> None:
    """B8 (the user): a wall, a desk, a tree as someone: back 20 cm and the
    keys waiting 0.5 s walking, 40 cm and 1 s running."""
    from bumps import KNOCK_BACK_RUNNING, KNOCK_BACK_WALKING
    from layout_prototypes import PX_PER_M

    metres, seconds = KNOCK_BACK_RUNNING if running else KNOCK_BACK_WALKING
    manager = _game(2)
    x, y, w, h = manager.current_scene.plan.classrooms[2]
    _put(manager, (x + 40, y + 40))
    for _ in range(120):
        if _hold(manager, NORTH, FRAME_S, running)[-1]:
            break
    player = manager.player
    hit = player.position.copy()
    assert player.stagger_s == pytest.approx(seconds, abs=FRAME_S)
    while player.stagger_s > 0:
        _hold(manager, NORTH, FRAME_S, running)
    assert player.position.y - hit.y == pytest.approx(metres * PX_PER_M, abs=0.5) and player.position.x == hit.x
