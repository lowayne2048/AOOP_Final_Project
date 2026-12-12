"""T1-3: people, the circles on the floor, the light and its shadows."""

import math
import os
from types import SimpleNamespace

import pytest

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_NO_SIGNAL_HANDLERS", "1")

from pygame import Vector2  # noqa: E402

from frontend3d import people3d  # noqa: E402
from frontend3d.people3d import HEIGHT_M, TURN_DEG_S, Facing, build_person, person_heading, snap_to_body  # noqa: E402
from frontend3d.world3d import PX_PER_M, to_world  # noqa: E402


def _npc(across: bool | None):
    """An NPC with a person's body lying ``across`` (None: the plain square)."""
    return SimpleNamespace(body=None if across is None else (25, 13), lies_across=bool(across))


def _walker(velocity=(0.0, 0.0), faces=None):
    return SimpleNamespace(velocity=Vector2(velocity), faces=faces)


def _turned(a: float, b: float) -> float:
    return abs((a - b + 180) % 360 - 180)


# --- facing ---------------------------------------------------------------------


def test_a_person_faces_the_way_it_walks_along_its_bodys_axis() -> None:
    facing = Facing()
    assert facing.update(_npc(True), _walker((60, 0)), 1.0) == 0.0  # east
    assert facing.update(_npc(True), _walker((-60, 0)), 1.0) == 180.0  # west
    assert facing.update(_npc(False), _walker((0, -60)), 1.0) == -90.0  # north (map y down)
    assert facing.update(_npc(False), _walker((0, 60)), 1.0) == 90.0  # south
    # Walking slantwise, it faces along the axis its body lies on (as the
    # body that collides), not the way it moves.
    assert facing.update(_npc(True), _walker((50, -40)), 1.0) == 0.0
    assert facing.update(_npc(False), _walker((50, -40)), 1.0) == -90.0
    # No person-shaped body: any way.
    loose = Facing()
    assert abs(loose.update(_npc(None), _walker((50, -50)), 1.0) - -45.0) < 1e-9


def test_standing_still_it_keeps_facing_the_way_it_last_faced() -> None:
    facing = Facing()
    facing.update(_npc(False), _walker((0, 60)), 1.0)
    assert facing.update(_npc(False), _walker((0, 0)), 1.0) == 90.0
    assert facing.update(_npc(False), _walker((0.5, -0.5)), 1.0) == 90.0  # creeping is standing
    # Never seen moving: along its body.
    assert Facing().update(_npc(False), _walker(), 0.0) == -90.0
    assert Facing().update(_npc(True), None, 0.0) == 0.0


def test_squeezing_in_sideways_it_faces_the_way_the_game_makes_it_face() -> None:
    facing = Facing()
    # Crabbing east into a line, facing the stall door to the north.
    assert facing.update(_npc(False), _walker((40, 0), faces=(0.0, -1.0)), 1.0) == -90.0
    assert facing.update(_npc(False), _walker((-40, 0), faces=(0.0, -1.0)), 1.0) == -90.0
    # Once it walks normally again, it faces the way it walks.
    assert facing.update(_npc(True), _walker((40, 0), faces=None), 1.0) == 0.0


def test_a_turn_shows_over_a_moment_the_short_way_round() -> None:
    facing = Facing()
    facing.update(_npc(False), _walker((0, -60)), 0.0)  # north
    dt = 1 / 60
    shown = facing.update(_npc(True), _walker((60, 0)), dt)  # now east
    assert _turned(shown, -90.0) == pytest.approx(TURN_DEG_S * dt)
    assert _turned(shown, 0.0) < 90.0  # towards east, not round by the west
    for _ in range(round(90 / (TURN_DEG_S * dt))):
        shown = facing.update(_npc(True), _walker((60, 0)), dt)
    assert shown == 0.0


def test_snapping_half_way_keeps_the_previous_way() -> None:
    assert snap_to_body(90.0, True, previous=180.0) == 180.0
    assert snap_to_body(90.0, True, previous=0.0) == 0.0
    assert snap_to_body(0.0, False, previous=90.0) == 90.0
    assert snap_to_body(-170.0, True) == 180.0 and snap_to_body(-10.0, True) == 0.0


# --- a person -------------------------------------------------------------------


@pytest.mark.parametrize("gender, body", [("male", (25, 13)), ("female", (20, 14))])
def test_a_person_is_as_wide_and_deep_as_its_body_and_stands_on_the_floor(gender, body) -> None:
    from panda3d.core import NodePath

    root = NodePath("root")
    person = build_person(gender, body[0] / PX_PER_M, body[1] / PX_PER_M)
    person.reparentTo(root)
    low, high = person.getTightBounds(root)
    assert high.x - low.x == pytest.approx(body[0] / PX_PER_M)  # shoulders
    assert -low.x == pytest.approx(high.x)
    assert high.y - low.y <= body[1] / PX_PER_M + 1e-6  # front to back
    assert high.y - low.y >= 0.8 * body[1] / PX_PER_M
    assert low.z == pytest.approx(0.0) and high.z == pytest.approx(HEIGHT_M[gender])
    # The hair is over the back of the head: it faces +Y.
    hair = person.find("hair").getTightBounds(root)
    head = person.find("head").getTightBounds(root)
    assert hair[0].y < head[0].y and hair[1].y < head[1].y
    turned = NodePath("turned")
    turned.reparentTo(root)
    person.reparentTo(turned)
    turned.setH(person_heading(0.0))  # facing east on the map
    hair_low, hair_high = person.find("hair").getTightBounds(root)
    head_low, head_high = person.find("head").getTightBounds(root)
    assert hair_low.x < head_low.x  # its back to the west


# --- in the game ------------------------------------------------------------------


def _frontend():
    from panda3d.core import NodePath

    from frontend3d import replay
    from frontend3d.game3d import Frontend, new_game

    frontend = Frontend(new_game(replay.LAYOUT, replay.SEED), NodePath("render"), NodePath("camera"))
    frontend.input.pointer(replay.POINTER_START)
    frontend.replay_frame = 0
    return frontend


def _play(frontend, until_frame: int) -> None:
    from frontend3d import replay

    for index, (pressed, released, pointer) in enumerate(replay.frames()):
        if index >= until_frame:
            return
        if index < frontend.replay_frame:
            continue
        frontend.replay_frame = index + 1
        for name in pressed:
            frontend.input.press(name)
        for name in released:
            frontend.input.release(name)
        frontend.input.pointer(pointer)
        frontend.step(1 / 60)


def test_people_in_the_game_face_the_way_their_walkers_go() -> None:
    frontend = _frontend()
    view = frontend.view
    checked = 0
    for frame in range(1180, 1800, 5):
        _play(frontend, frame)
        walkers = view.walkers()
        for npc in view.shown_npcs(frontend.manager.current_scene):
            facing = view.facings[npc.npc_id]
            node = view.npcs[npc.npc_id]
            assert _turned(node.getH(), person_heading(facing.shown)) < 1e-3
            walker = walkers[npc]
            if walker.faces is None and walker.velocity.length() >= people3d.STILL_PX_S:
                way = math.degrees(math.atan2(walker.velocity.y, walker.velocity.x))
                assert facing.target == snap_to_body(way, npc.lies_across)
                checked += 1
    assert checked >= 20
    # The way the game makes it face, when it does (NPCWalker.faces).
    npc = view.shown_npcs(frontend.manager.current_scene)[0]
    walkers[npc].faces = (0.0, 1.0) if not npc.lies_across else (-1.0, 0.0)
    view.sync(1.0)
    expected = 90.0 if not npc.lies_across else 180.0
    assert _turned(view.npcs[npc.npc_id].getH(), person_heading(expected)) < 1e-3


# --- the circles on the floor ---------------------------------------------------------


def test_the_circles_glow_where_the_game_says_the_player_may_line_up() -> None:
    frontend = _frontend()
    view = frontend.view
    scene = frontend.manager.current_scene
    traffic = frontend.manager.traffic[scene.stall_manager.restroom_id]

    def shown():
        return [node for node in view.spots if not node.isHidden()]

    def placed(spots) -> None:
        nodes = shown()
        assert len(nodes) == len(spots)
        for node, (x, y) in zip(nodes, spots):
            position = node.getPos(view.render)
            assert _close(position, to_world(x, y, view3d_lift()))

    real = list(traffic.player_spots())
    assert real  # each line's head, to begin with
    placed(real)
    for spots in ([(300, 260)], [(310, 250), (420, 300), (500, 330), (520, 260)], []):
        traffic.player_spots = lambda spots=spots: list(spots)
        view.sync(1 / 60)
        placed(spots)


def view3d_lift() -> float:
    from frontend3d.view3d import SPOT_LIFT_PX

    return SPOT_LIFT_PX


def _close(a, b, tolerance=1e-4) -> bool:
    return all(abs(p - q) <= tolerance for p, q in zip(a, b))


# --- renders: what hides a person, the shadows --------------------------------------


@pytest.fixture(scope="module")
def camera():
    from frontend3d.tests.tagshot import TagCamera

    camera = TagCamera()
    yield camera
    camera.close()


def test_a_closed_stall_door_hides_whoever_is_inside_and_an_open_one_shows_them(camera) -> None:
    from map_data import FP_EYE_HEIGHT
    from frontend3d.game3d import new_game
    from frontend3d.scene3d import build_scene

    manager = new_game("V5", 7)
    scene = manager.current_scene
    stall = scene.stall_manager.stalls["mens-1"]
    built = build_scene(scene.game_map.data, scene.stall_manager)
    person = build_person("male", 25 / PX_PER_M, 13 / PX_PER_M)
    person.setPos(*to_world(369, 125))
    person.setH(person_heading(90.0))  # facing the door
    camera.show_nodes({"scene": built.root, "person": person}, {"scene": (90, 90, 90), "person": (255, 0, 0)})
    try:
        seen_closed = camera.count(369, 240, FP_EYE_HEIGHT, -90.0)["person"]
        stall.door.snap_open()
        for door in built.doors.values():
            door.sync()
        seen_open = camera.count(369, 240, FP_EYE_HEIGHT, -90.0)["person"]
        assert seen_closed == 0
        assert seen_open > 200
    finally:
        built.root.removeNode()
        person.removeNode()


def _pixel(camera, point) -> tuple[int, int]:
    from panda3d.core import Point2, Point3

    from frontend3d.tests.tagshot import SIZE

    film = Point2()
    local = camera.camera.getRelativePoint(camera.render, Point3(*point))
    assert camera.camera.node().getLens().project(local, film)
    return round((film.x + 1) / 2 * (SIZE[0] - 1)), round((1 - film.y) / 2 * (SIZE[1] - 1))


def _brightness(image, at: tuple[int, int], half: int = 2) -> float:
    x, y = at
    values = [
        sum(image.getXel(px, py)) / 3
        for px in range(x - half, x + half + 1)
        for py in range(y - half, y + half + 1)
    ]
    return sum(values) / len(values)


CEILING_PX = 160


@pytest.fixture
def lit(camera):
    """A floor, a shelf 1 m over it, and (switched on and off) the slab of
    the floor above, lit as in the game."""
    from panda3d.core import NodePath

    from frontend3d.geometry import box_node
    from frontend3d.lighting3d import Lighting

    root = NodePath("lit")
    gray = (0.7, 0.7, 0.7, 1)
    root.attachNewNode(box_node("floor", (-6, -6, -0.4), (6, 6, 0), gray))
    root.attachNewNode(box_node("shelf", (-0.5, -0.5, 1.0), (0.5, 0.5, 1.1), gray))
    above = root.attachNewNode(box_node("above", (-6, -6, CEILING_PX / PX_PER_M), (6, 6, CEILING_PX / PX_PER_M + 0.4), gray))
    root.reparentTo(camera.render)
    lighting = Lighting(camera.render)
    lighting.follow(-1.0, 0.0, 0.0, CEILING_PX)
    yield SimpleNamespace(root=root, above=above, lighting=lighting)
    root.removeNode()
    camera.render.clearLight()
    camera.render.clearShader()
    for light in camera.render.findAllMatches("**/+LightNode"):
        light.removeNode()


def _look_at_the_shelf(camera):
    """The picture, the floor under the shelf, and open floor (pixels)."""
    image = camera.shot(-150, 0, 25, 0.0, -10.0)  # 3 m west of it, low down, looking east
    return image, _pixel(camera, (0, 0, 0)), _pixel(camera, (-1.2, 0.9, 0))


def test_what_stands_on_the_floor_casts_a_shadow_on_it(camera, lit) -> None:
    lit.above.hide()
    image, under, open_floor = _look_at_the_shelf(camera)
    shadowed = _brightness(image, under)
    assert shadowed < 0.75 * _brightness(image, open_floor)
    lit.lighting.set_shadows(False)
    image, under, open_floor = _look_at_the_shelf(camera)
    assert _brightness(image, under) > shadowed / 0.75
    assert _brightness(image, under) == pytest.approx(_brightness(image, open_floor), rel=0.1)


def test_the_floor_above_casts_no_shadow_on_the_floor_the_player_is_on(camera, lit) -> None:
    lit.above.hide()
    image, under, open_floor = _look_at_the_shelf(camera)
    alone = _brightness(image, open_floor), _brightness(image, under)
    lit.above.show()
    image, under, open_floor = _look_at_the_shelf(camera)
    assert _brightness(image, open_floor) == pytest.approx(alone[0], abs=0.02)
    assert _brightness(image, under) == pytest.approx(alone[1], abs=0.02)
