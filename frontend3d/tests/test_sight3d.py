"""M4-3: only whoever the player can see is drawn (sight3d, view3d)."""

import math
import random
from collections import defaultdict

import pygame
import pytest
from panda3d.core import Camera, NodePath, PerspectiveLens

from floor_plan import MAP_FLOORS, floor_plan
from frontend3d import replay
from frontend3d.building3d import stairwell_openings
from frontend3d.camera3d import place_camera, setup_lens
from frontend3d.game3d import Frontend, new_game
from frontend3d.motion3d import Motion
from frontend3d.sight3d import REACH_PX, Sight, clear, in_view
from frontend3d.world3d import PX_PER_M, floor_height
from map_data import FP_EYE_HEIGHT, campus_id, floor_of, hallway_id

NO_KEYS = defaultdict(bool)
WALLS = {floor: [pygame.Rect(wall) for wall in floor_plan(floor).map.walls] for floor in MAP_FLOORS}
OPENINGS = stairwell_openings(floor_plan(2))


def _sight(x, y, floor, elevation=0.0) -> Sight:
    return Sight((x, y), floor_height(floor) + FP_EYE_HEIGHT + elevation, WALLS, OPENINGS)


# --- walls -----------------------------------------------------------------------------


def test_a_wall_hides_whoever_is_wholly_behind_it() -> None:
    eye = (0, 0)
    wall = pygame.Rect(90, -60, 10, 120)
    assert not clear(eye, (200, 0), [wall])
    assert clear(eye, (200, 0), [])
    assert clear(eye, (60, 0), [wall])  # before it
    assert clear(eye, (200, 120), [wall])  # an arm past its end
    assert not clear(eye, (200, 80), [wall])
    # Two walls with a gap between them: whoever is across it, and nobody
    # hidden by the two together.
    two = [pygame.Rect(90, -60, 10, 55), pygame.Rect(90, 5, 10, 55)]
    assert clear(eye, (200, 0), two)
    assert not clear(eye, (200, 70), two)
    assert not clear(eye, (200, 0), [pygame.Rect(90, -60, 10, 60), pygame.Rect(90, 0, 10, 60)])


@pytest.mark.parametrize("seed", range(3))
def test_nobody_with_a_clear_line_to_any_of_them_is_hidden(seed) -> None:
    """Against lines of sight to points close together right across them, on
    the building's own walls."""
    rng = random.Random(seed)
    walls = WALLS[2]
    hidden = seen = 0
    while hidden < 60 or seen < 60:
        eye = (rng.uniform(20, 4200), rng.uniform(20, 620))
        person = (eye[0] + rng.uniform(-700, 700), rng.uniform(20, 620))
        body = pygame.Rect(0, 0, 14, 14)
        if any(wall.inflate(14, 14).collidepoint(spot) for wall in walls for spot in (eye, person)):
            continue
        dx, dy = person[0] - eye[0], person[1] - eye[1]
        length = math.hypot(dx, dy)
        if length < 2 * REACH_PX + body.width:
            continue
        spots = [
            (person[0] - dy / length * off, person[1] + dx / length * off)
            for off in (REACH_PX * 0.98 * step / 40 for step in range(-40, 41))
        ]
        any_clear = any(not any(_cuts(wall, eye, spot) for wall in walls) for spot in spots)
        if any_clear:
            assert clear(eye, person, walls)
            seen += 1
        elif not clear(eye, person, walls):
            hidden += 1


def _cuts(wall, a, b) -> bool:
    """Whether the line from a to b goes through the wall (exactly)."""
    enter, leave = 0.0, 1.0
    for start, end, low, high in ((a[0], b[0], wall.left, wall.right), (a[1], b[1], wall.top, wall.bottom)):
        if start == end:
            if not low <= start <= high:
                return False
            continue
        first, second = sorted(((low - start) / (end - start), (high - start) / (end - start)))
        enter, leave = max(enter, first), min(leave, second)
    return enter < leave


# --- floors ------------------------------------------------------------------------------


def test_the_other_floors_are_seen_through_the_stairs_only() -> None:
    # From the hallway nobody on another floor is seen, wherever they are.
    hallway = _sight(2300, 553, 2)
    assert hallway.sees((1900, 553), 2)
    for floor in (1, 3):
        assert not any(hallway.sees((x, 553), floor) for x in range(20, 4200, 60))
    # On the left flight up from 2F, nearly halfway: whoever is at the top
    # of the next flight on 3F, and not someone further along its hallway.
    assert _sight(143, 190, 2, 89).sees((150, 540), 3)
    assert not _sight(143, 190, 2, 89).sees((900, 540), 3)
    # And down the other way, 1F's hallway before the stairs.
    assert _sight(60, 200, 2, -89).sees((60, 540), 1)
    assert not _sight(60, 200, 2, -89).sees((900, 540), 1)
    # From the roof, not through the roof.
    assert not _sight(2300, 300, 4).sees((2300, 553), 3)


def test_from_upstairs_out_over_the_parapet_the_walkway_and_the_campus_are_seen() -> None:
    """M5-4a (a bug since M4-3: every floor's slab reached everywhere, so
    from 2F and 3F nobody below was drawn, out on the campus either)."""
    slabs = {floor: floor_plan(floor).map.walkable_bounds for floor in MAP_FLOORS if floor != min(MAP_FLOORS)}
    for floor in (2, 3):
        eye = (1200, 600)  # (in the hallway, by its parapet)
        height = floor_height(floor) + FP_EYE_HEIGHT
        building = Sight(eye, height, WALLS, OPENINGS, slabs)
        assert building.sees((1200, 1500), 1)  # out on the campus, 20 m off
        assert not Sight(eye, height, WALLS, OPENINGS).sees((1200, 1500), 1)
        # Still nobody in the hallways below, but through the stairs.
        assert not any(building.sees((x, 553), below) for x in range(300, 3900, 60) for below in range(1, floor))
    assert Sight((1200, 600), floor_height(2) + FP_EYE_HEIGHT, WALLS, OPENINGS, slabs).sees((1200, 700), 1)  # the walkway


def test_crossing_halfway_up_changes_nothing_that_is_seen() -> None:
    """The landing halfway: the same eye, counted from 2F and from 3F."""
    below, above = _sight(140, 200, 2, 90), _sight(140, 200, 3, -90)
    for floor in (1, 2, 3):
        for x in range(20, 1200, 40):
            for y in (505, 545, 585):
                assert below.sees((x, y), floor) == above.sees((x, y), floor)
    assert below.sees((150, 540), 3)


# --- the view ------------------------------------------------------------------------------


def _camera(render) -> NodePath:
    """As base.camera: a node with the camera itself under it."""
    lens = PerspectiveLens()
    setup_lens(lens, 1280 / 720)
    camera = render.attachNewNode("camera")
    camera.attachNewNode(Camera("cam", lens))
    return camera


def test_whoever_is_beside_the_view_is_not_seen_and_at_its_edge_is() -> None:
    render = NodePath("render")
    camera = _camera(render)
    lens = camera.find("**/+Camera").node().getLens()

    def seen(angle, pitch=0.0, distance=300.0) -> bool:
        place_camera(camera, 1000, 553, FP_EYE_HEIGHT, 0.0, pitch)
        turn = math.radians(angle)
        return in_view(camera, lens, render)(1000 + distance * math.cos(turn), 553 + distance * math.sin(turn), 0.0)

    assert seen(0) and seen(39) and seen(-39) and seen(43)  # (an arm in view)
    assert not seen(70) and not seen(-70) and not seen(180)
    # Looking down, those at the feet, further round than the view is wide.
    assert seen(75, -35, 45)


def _frontend() -> Frontend:
    render = NodePath("render")
    return Frontend(new_game(replay.SEED, "male"), render, _camera(render))


def _someone_in(frontend, hallway, floor):
    """The first NPC to walk in ``hallway`` (half a minute at most)."""
    for _ in range(30 * 60):
        for npc, on in frontend.view.npcs_about(frontend.manager.current_scene).items():
            if on == floor and npc.location == hallway:
                return npc
        frontend.step(1 / 60)
    raise AssertionError(f"nobody in {hallway}")


def _put(npc, x, y) -> None:
    npc.position.update(x, y)


def test_on_the_big_map_those_behind_a_wall_are_not_drawn_nor_walk() -> None:
    frontend = _frontend()
    manager, view = frontend.manager, frontend.view
    player = manager.player
    player.position.update(2300 - player.width / 2, 553 - player.height / 2)
    player.yaw_deg = 180.0
    npc = _someone_in(frontend, "hallway", 2)
    _put(npc, 2000, 540)
    view.sync(1 / 60)
    node = view.npcs[npc.npc_id]
    assert not node.isHidden()
    moved = []
    motion = view.motions[npc.npc_id]
    update = motion.update
    motion.update = lambda *args: moved.append(1) or update(*args)
    _put(npc, 2080, 300)  # in a classroom, the wall in between
    view.sync(1 / 60)
    assert node.isHidden() and not moved
    _put(npc, 2000, 540)
    player.yaw_deg = 0.0  # and behind the player's back
    view.sync(1 / 60)
    assert node.isHidden() and not moved
    player.yaw_deg = 180.0
    view.sync(1 / 60)
    assert not node.isHidden() and moved


def _in_plain_sight(manager) -> dict:
    """Everyone not shut away in a stall, asked of each restroom's traffic
    (not of the view), and the floor they are on."""
    # (M5-1: from any restroom's traffic, on any floor's hallway.)
    found = {
        npc: floor
        for room_id, traffic in manager.school.traffic.items()
        for place, floor in ((room_id, floor_of(room_id)), *((hallway_id(floor), floor) for floor in (1, 2, 3)))
        for npc in traffic.visible_npcs(place)
    }
    # M5-3c: and those going out of the building, out on the campus by the
    # ground floor.
    outings = manager.school.outings
    for npc in () if outings is None else outings.npcs():
        if npc.location == campus_id():
            found.setdefault(npc, 1)
        elif npc.location is not None:
            found.setdefault(npc, floor_of(npc.location))
    return found


def test_everyone_of_every_floor_may_be_seen_in_the_restrooms_too() -> None:
    frontend = _frontend()
    manager, view = frontend.manager, frontend.view
    rooms = set()
    for _ in range(40):
        for _ in range(60):
            manager.update(1 / 60, NO_KEYS)
        view.sync(1 / 60)
        everyone = _in_plain_sight(manager)
        assert view.npcs_about(manager.current_scene) == everyone
        rooms |= {npc.location for npc in everyone if npc.location in manager.school.traffic}
    assert rooms == set(manager.school.traffic)  # (there was someone in each of the six)


@pytest.mark.parametrize("floor", [1, 2, 3])
def test_the_player_in_a_restroom_sees_the_people_in_it(floor) -> None:
    """(M4-3 at first left out everyone in the big map's restrooms.)"""
    frontend = _frontend()
    manager, view = frontend.manager, frontend.view
    scene, player = manager.current_scene, manager.player
    if floor != scene.floor:
        scene._change_floor(floor - scene.floor)
        scene.elevation = scene.eye_elevation = 0.0
    for room in scene.plan.npc_restrooms:
        traffic = manager.school.traffic[room.room_id]
        entry = traffic._ways.entry
        for _ in range(60 * 60):
            people = [npc for npc in traffic.visible_npcs(room.room_id) if math.dist(npc.position, entry) > 60]
            if people:
                break
            frontend.step(1 / 60)
        npc = people[0]
        # A step away from them, towards the middle of the room, looking at them.
        _, _, width, height = player.rect
        away = 60 if npc.position.y < 250 else -60
        player.position.update(npc.position.x - width / 2, npc.position.y + away - height / 2)
        player.yaw_deg = math.copysign(90.0, -away)
        view.sync(1 / 60)
        assert not view.npcs[npc.npc_id].isHidden(), room.room_id


def test_someone_on_the_next_floor_is_drawn_at_its_height() -> None:
    frontend = _frontend()
    manager, view = frontend.manager, frontend.view
    scene, player = manager.current_scene, manager.player
    npc = _someone_in(frontend, "hallway-3F", 3)
    _put(npc, 150, 540)
    player.position.update(143 - player.width / 2, 190 - player.height / 2)
    player.yaw_deg = 90.0
    scene.elevation = scene.eye_elevation = 89.0
    view.sync(1 / 60)
    node = view.npcs[npc.npc_id]
    assert not node.isHidden()
    assert node.getZ() == pytest.approx(floor_height(3) / 50)


def test_coming_into_sight_they_are_in_the_middle_of_their_walk() -> None:
    dt = 1 / 60
    walking, starting = Motion("male", "a"), Motion("male", "a")
    for motion in (walking, starting):
        motion.update((0.0, 0.0), dt)
    for step in range(1, 120):
        walking.update((2.8 * dt * step, 0.0), dt)
    starting.take_up((5.0, 0.0), (2.8, 0.0), dt)
    starting.phase = walking.phase
    a, b = walking.update((2.8 * dt * 120, 0.0), dt), starting.update((5.0, 0.0), dt)
    assert b.thighs == pytest.approx(a.thighs, abs=0.5) and b.arms == pytest.approx(a.arms, abs=0.5)
    starting.take_up((9.0, 0.0), (0.0, 0.0), dt)  # seen again, standing
    assert starting.update((9.0, 0.0), dt).lean == 0.0 and starting.walking == 0.0


def test_out_of_sight_it_is_still_known_which_way_they_face() -> None:
    frontend = _frontend()
    manager, view = frontend.manager, frontend.view
    for _ in range(900):
        frontend.step(1 / 60)
    shown = view.shown_npcs(manager.current_scene)
    unseen = 0
    for npc, walker in view.walkers().items():
        if npc in shown or npc.location is None or walker.velocity.length() < 1 or walker.faces is not None:
            continue
        facing = view.facings[npc.npc_id]
        ahead = math.radians(facing.target)
        assert facing.shown == facing.target
        assert walker.velocity.x * math.cos(ahead) + walker.velocity.y * math.sin(ahead) > 0
        unseen += 1
    assert unseen >= 3


def test_on_the_stairs_they_are_drawn_as_high_as_the_steps() -> None:
    """M5-1."""
    frontend = _frontend()
    manager, view = frontend.manager, frontend.view
    scene = manager.current_scene
    npc = _someone_in(frontend, hallway_id(2), 2)
    x, top, width, depth = scene.plans[2].stairwells[0]
    view.shown_npcs = lambda scene: {npc: 2}
    for at, up in (((x + 37, top + depth - 40), 0.0), ((x + 37, top + 40), 90.0), ((x + width - 37, top + 40), -90.0)):
        _put(npc, *at)
        view._sync_npcs(scene, 1 / 60)
        assert view.npcs[npc.npc_id].getZ() * PX_PER_M == pytest.approx(floor_height(2) + up, abs=0.5)


def test_whoever_shares_the_players_stall_is_always_about(monkeypatch) -> None:
    """(RF-2a: moved here from the top-down test_stall_queue, which drew it.)
    Someone in the stall the player is in, its door shut, is not in plain
    sight, yet the view keeps them about."""
    from npc import MaleNormalStudent

    frontend = _frontend()
    manager, view = frontend.manager, frontend.view
    scene = manager.current_scene
    stall = next(s for s in scene.stall_manager.stalls.values() if s.occupant is None and s.restroom_id.startswith("mens"))
    npc = MaleNormalStudent("sharer", "Sharer")
    npc.place(stall.restroom_id, stall.npc_use_point)
    scene.stall_manager.enter_stall(npc, stall)
    x, y = stall.inside_interaction_point
    manager.player.position.update(x - manager.player.width / 2, y - manager.player.height / 2)
    assert scene.current_stall() is stall
    assert npc not in _in_plain_sight(manager)

    assert npc in view.npcs_about(scene)
    monkeypatch.setattr(type(scene), "current_stall", lambda self: None)
    assert npc not in view.npcs_about(scene)


def test_out_on_the_campus_only_those_within_a_hundred_metres_are_drawn_on_its_ground() -> None:
    """M5-3c (the user)."""
    from frontend3d.campus3d import FOOT
    from frontend3d.view3d import CAMPUS_SIGHT_PX
    from map_data import campus_id

    frontend = _frontend()
    manager, view = frontend.manager, frontend.view
    frontend.step(1 / 60)
    scene = manager.current_scene
    out = manager.school.outings.others_out()
    near, far = out[0], out[1]
    x, y = scene.fp_camera().position[:2]
    near.place(campus_id(), (x, y + CAMPUS_SIGHT_PX - 50))
    far.place(campus_id(), (x, y + CAMPUS_SIGHT_PX + 50))
    view.sight = lambda scene: lambda point, floor, up=0.0: True  # (seen, but for how far)
    shown = view.shown_npcs(scene)
    assert near in shown and far not in shown and shown[near] == 1
    assert view.on_stairs(scene, near, 1) == FOOT * PX_PER_M < 0


def test_from_the_hallway_upstairs_those_out_on_the_campus_are_drawn() -> None:
    """M5-4a: the view's floors end at the building's edge."""
    frontend = _frontend()
    manager, view = frontend.manager, frontend.view
    player = manager.player
    player.position.update(1200 - player.rect.width / 2, 600 - player.rect.height / 2)
    player.yaw_deg = 90.0  # (south, out over the parapet)
    frontend.step(1 / 60)
    scene = manager.current_scene
    assert scene.floor == 2
    someone = manager.school.outings.others[0].npc
    someone.place(campus_id(), (1200, 1500))
    assert someone in view.npcs_about(scene)
    assert someone in view.shown_npcs(scene)
