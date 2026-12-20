"""T1-3: people, the circles on the floor, the light and its shadows."""

import math
import os
from types import SimpleNamespace

import pytest

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_NO_SIGNAL_HANDLERS", "1")

from pygame import Vector2  # noqa: E402

from frontend3d import people3d  # noqa: E402
from frontend3d.figure3d import Figure  # noqa: E402
from frontend3d.looks3d import Look  # noqa: E402
from frontend3d.people3d import TURN_DEG_S, Facing, Waiting, waiting_way, person_heading, snap_to_body, stall_seat  # noqa: E402
from frontend3d.world3d import PX_PER_M, to_world  # noqa: E402
from npc_trip import TripPhase  # noqa: E402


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


def test_waiting_in_a_line_it_faces_the_stall_door_and_backs_into_its_place() -> None:
    door = Waiting((0.0, -1.0), True)  # the stall door to the north
    facing = Facing()
    facing.update(_npc(False), _walker((0, 60)), 1.0)  # walked back from a push, south
    assert facing.update(_npc(False), _walker(), 1.0, waits=door) == -90.0  # standing: turns round
    assert facing.update(_npc(False), _walker((0, 50)), 1.0, waits=door) == -90.0  # backing south
    assert facing.update(_npc(False), _walker((0, -50)), 1.0, waits=door) == -90.0  # stepping up
    # Going across the line, it faces the way it goes.
    assert facing.update(_npc(True), _walker((50, 10)), 1.0, waits=door) == 0.0
    # Its body lying across the line: still to the door, not sideways.
    assert facing.update(_npc(True), _walker(), 1.0, waits=door) == -90.0
    # Not yet in its line (the tail, coming in): it walks, and faces the
    # door only once it stands.
    away = Waiting((0.0, -1.0), False)
    assert facing.update(_npc(False), _walker((0, 50)), 1.0, waits=away) == 90.0
    assert facing.update(_npc(False), _walker(), 1.0, waits=away) == -90.0


def test_who_waits_is_told_by_the_state_not_where_it_stands() -> None:
    line = SimpleNamespace(direction=(0, 1), strip_contains=lambda point: False)  # it stands beyond the line
    npc = SimpleNamespace(body=(25, 13), location="mens-2F", rect=(0, 0, 13, 25))
    trip = SimpleNamespace(phase=TripPhase.QUEUED, npc=npc, queue=SimpleNamespace(line=line), stall=None)
    assert waiting_way(trip, "mens-2F") == Waiting((0, -1), False)
    assert waiting_way(trip, "womens-2F") is None  # not in that restroom
    stall = SimpleNamespace(inward_direction=(1, 0))
    no_line = SimpleNamespace(phase=TripPhase.QUEUED, npc=npc, queue=None, stall=stall)
    assert waiting_way(no_line, "mens-2F") == Waiting((1, 0), False)  # its stall's door
    walking = SimpleNamespace(phase=TripPhase.TO_STALL, npc=npc, queue=None, stall=stall)
    assert waiting_way(walking, "mens-2F") is None


def test_in_the_game_whoever_stands_in_a_line_faces_its_stall_door() -> None:
    frontend = _frontend()
    view = frontend.view
    checked = 0
    for frame in range(1180, 1800, 5):
        _play(frontend, frame)
        waiting, walkers = view.waiting(), view.walkers()
        for npc in view.shown_npcs(frontend.manager.current_scene):
            facing = view.facings[npc.npc_id]
            if npc in waiting and walkers[npc].faces is None and walkers[npc].velocity.length() < people3d.STILL_PX_S:
                way = waiting[npc].way
                assert facing.target == math.degrees(math.atan2(way[1], way[0]))  # (not turned to the body)
                checked += 1
    assert checked >= 20
    # One turned its back on the door (walked back from a push) turns round.
    npc, way = next((n, w.way) for n, w in waiting.items() if walkers[n].faces is None)
    walkers[npc].velocity.update(0, 0)
    facing = view.facings[npc.npc_id]
    facing.target = facing.shown = math.degrees(math.atan2(-way[1], -way[0]))
    view.sync(1.0)
    assert _turned(view.npcs[npc.npc_id].getH(), person_heading(math.degrees(math.atan2(way[1], way[0])))) < 1e-3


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


# --- in the game ------------------------------------------------------------------


def _frontend():
    from panda3d.core import NodePath

    from frontend3d import replay
    from frontend3d.game3d import Frontend, new_game

    frontend = Frontend(replay.start_route("restroom"), NodePath("render"), NodePath("camera"))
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
        walkers, seats, waiting = view.walkers(), view.seats(), view.waiting()
        for npc in view.shown_npcs(frontend.manager.current_scene):
            facing = view.facings[npc.npc_id]
            node = view.npcs[npc.npc_id]
            assert _turned(node.getH(), person_heading(facing.shown)) < 1e-3
            walker = walkers[npc]
            if walker.faces is None and npc not in seats and npc not in waiting and walker.velocity.length() >= people3d.STILL_PX_S:
                way = math.degrees(math.atan2(walker.velocity.y, walker.velocity.x))
                assert facing.target == snap_to_body(way, npc.lies_across)
                checked += 1
    assert checked >= 20
    # The way the game makes it face, when it does (NPCWalker.faces).
    npc = next(iter(view.shown_npcs(frontend.manager.current_scene)))
    walkers[npc].faces = (0.0, 1.0) if not npc.lies_across else (-1.0, 0.0)
    view.sync(1.0)
    expected = 90.0 if not npc.lies_across else 180.0
    assert _turned(view.npcs[npc.npc_id].getH(), person_heading(expected)) < 1e-3


# --- the circles on the floor ---------------------------------------------------------


def test_the_circles_glow_where_the_game_says_the_player_may_line_up() -> None:
    frontend = _frontend()
    view = frontend.view
    scene = frontend.manager.current_scene
    traffic = frontend.manager.school.traffic["mens"]  # 2F's men's, where the player is

    def shown():
        return [node for node in view.spots if not node.isHidden()]

    def placed(spots) -> None:
        nodes = shown()
        assert len(nodes) == len(spots)
        for node, (x, y) in zip(nodes, spots):
            position = node.getPos(view.render)
            assert _close(position, to_world(x, y, view.base_height(scene) + view3d_lift()))  # on 2F

    real = view.player_spots(scene)  # both restrooms' on the floor (RF-2b)
    assert set(traffic.player_spots()) <= set(real)  # each line's head, to begin with
    placed(real)
    for other in scene.traffics():
        if other is not traffic:
            other.player_spots = lambda: []
    for spots in ([(300, 260)], [(310, 250), (420, 300), (500, 330), (520, 260)], []):
        traffic.player_spots = lambda spots=spots: list(spots)
        view.sync(1 / 60)
        placed(spots)


def view3d_lift() -> float:
    from frontend3d.view3d import SPOT_LIFT_PX

    return SPOT_LIFT_PX


def _close(a, b, tolerance=1e-4) -> bool:
    return all(abs(p - q) <= tolerance for p, q in zip(a, b))


# --- in the stalls (NPC-3) --------------------------------------------------------


def _in_a_stall(stall, gender="male"):
    """A trip of someone using ``stall``, standing where the game has them."""
    from npc import FemaleNormalStudent, MaleNormalStudent
    from layout_prototypes import BODIES

    npc = (MaleNormalStudent if gender == "male" else FemaleNormalStudent)(f"{stall.restroom_id}-npc-1", "")
    npc.set_body(BODIES[gender])
    npc.face((-stall.inward_direction[0], -stall.inward_direction[1]))
    npc.place("here", stall.npc_use_point)
    return SimpleNamespace(npc=npc, stall=stall, phase=TripPhase.USING, walker=None)


def _all_stalls() -> list:
    from floor_plan import floor_plan
    from map_data import HOME_FLOOR
    from layout_prototypes import LAYOUTS_BY_NAME
    from stall_manager import StallManager

    return [stall for data in (floor_plan(HOME_FLOOR).map, LAYOUTS_BY_NAME["V5"].map)
            for stall in StallManager("all", data.stalls, any_restroom=True).stalls.values()]


def test_whoever_uses_a_stall_sits_on_its_toilet_clear_of_the_door() -> None:
    """In every stall, the tallest too: the hips over the seat, all of them
    between the boards, behind the lid's foot, out of the door's way."""
    from frontend3d.looks3d import HEIGHTS
    from frontend3d.motion3d import Motion, strike

    stalls = _all_stalls()
    assert len(stalls) >= 11
    made = {gender: Figure(Look(gender, HEIGHTS[gender][3], style, build="sturdy"), *(size / PX_PER_M for size in body))
            for gender, style, body in (("male", "short_boy", (25, 13)), ("female", "bob", (20, 14)))}
    for stall in stalls:
        gender = "female" if "womens" in stall.restroom_id else "male"
        trip, figure, motion = _in_a_stall(stall, gender=gender), made[gender], Motion(gender, "a")
        seat, out = stall_seat(trip)
        x, y = stall.inward_direction
        assert out == (-x, -y)
        motion.take_up((0, 0), (0, 0), 0.0, seat)
        strike(figure, motion.update((0, 0), 1 / 60, figure.lift, seat=seat))
        root = figure.node
        root.setH(person_heading(math.degrees(math.atan2(out[1], out[0]))))
        rect = trip.npc.rect
        root.setPos(*to_world(rect.x + rect.width / 2, rect.y + rect.height / 2))
        root.setPos(root, 0, -motion.back, 0)
        hips = root.getPos() * PX_PER_M
        left, top, width, depth = stall.toilet_rect
        edge = (left + width / 2 + out[0] * width / 2, top + depth / 2 + out[1] * depth / 2)
        assert (hips.x - edge[0]) * out[0] + (-hips.y - edge[1]) * out[1] == pytest.approx(-14, abs=0.01)
        assert abs((hips.x - edge[0]) * out[1] + (-hips.y - edge[1]) * out[0]) < 1.1  # on its middle
        low, high = root.getTightBounds()
        inside = stall.interior_rect
        assert inside[0] < low.x * PX_PER_M and high.x * PX_PER_M < inside[0] + inside[2]
        assert inside[1] < -high.y * PX_PER_M and -low.y * PX_PER_M < inside[1] + inside[3]
        (hx, hy), reach = stall.door.hinge, stall.door.length
        for part in root.findAllMatches("**/+GeomNode"):
            a, b = part.getTightBounds(root.getParent() if root.hasParent() else root.getTop())
            for px in (a.x, b.x):
                for py in (a.y, b.y):
                    assert math.hypot(px * PX_PER_M - hx, -py * PX_PER_M - hy) > reach - 1.0, (stall.stall_id, part.getName())
        root.clearTransform()


def test_only_someone_using_a_stall_sits() -> None:
    trip = _in_a_stall(_all_stalls()[0])
    assert stall_seat(trip) is not None
    for phase in TripPhase:
        trip.phase = phase
        assert (stall_seat(trip) is not None) == (phase is TripPhase.USING)
    trip.phase, trip.npc = TripPhase.USING, SimpleNamespace(body=None)
    assert stall_seat(trip) is None  # the old restrooms' squares
    assert stall_seat(SimpleNamespace(npc=trip.npc, walker=None)) is None


@pytest.mark.parametrize("kind", ["mens", "womens"])
def test_in_the_game_they_turn_round_sit_down_and_get_up_where_the_game_has_them(kind, monkeypatch) -> None:
    from panda3d.core import NodePath

    from frontend3d.game3d import Frontend, new_game

    # (M5-3c: the restrooms' traffic, nobody going out of the building.)
    frontend = Frontend(new_game(7, "male", going_out=False), NodePath("render"), NodePath("camera"))
    manager, view = frontend.manager, frontend.view
    monkeypatch.setattr(view, "shown_npcs", view.npcs_about)
    traffic, trip = manager.school.traffic[kind], None
    for _ in range(60 * 60):
        frontend.step(1 / 60)
        trip = next((trip for trip in traffic.trips if trip.phase is TripPhase.ENTERING), None)
        if trip is not None:
            break
    stall, npc = trip.stall, trip.npc
    inward = math.degrees(math.atan2(stall.inward_direction[1], stall.inward_direction[0]))
    going_down, sat = None, False
    for _ in range(60 * 4):
        stall.door.snap_open()  # held open: to be seen all the while
        npc.begin_stall_use(5.0)
        frontend.step(1 / 60)
        motion, node = view.motions[npc.npc_id], view.npcs[npc.npc_id]
        where = Vector2(node.getX() * PX_PER_M, -node.getY() * PX_PER_M)
        middle = Vector2(npc.rect.x + npc.rect.width / 2, npc.rect.y + npc.rect.height / 2)
        assert where.distance_to(middle) == pytest.approx(motion.back * PX_PER_M, abs=0.01)
        if motion.sitting > 0 and going_down is None:
            going_down = _turned(view.facings[npc.npc_id].shown, inward)
        sat = sat or motion.sitting == 1.0
    assert sat and motion.sitting == 1.0 and motion.back > 0.3
    assert going_down >= 180 - people3d.TURNED_DEG  # round first
    assert _turned(view.facings[npc.npc_id].shown, inward) == pytest.approx(180)
    assert npc.position.distance_to(Vector2(stall.npc_use_point)) < 2  # in the game, where it always was
    npc.begin_stall_use(0.01)
    for _ in range(60 * 2):
        frontend.step(1 / 60)
    assert view.motions[npc.npc_id].sitting == 0.0


# --- renders: what hides a person, the shadows --------------------------------------


@pytest.fixture(scope="module")
def camera():
    from frontend3d.tests.tagshot import TagCamera

    camera = TagCamera()
    yield camera
    camera.close()


def test_a_closed_stall_door_hides_whoever_is_inside_and_an_open_one_shows_them(camera) -> None:
    """(RF-2b: in 2F's men's of the big map, V5 by itself being gone.)"""
    from panda3d.core import NodePath

    from map_data import FP_EYE_HEIGHT
    from frontend3d.game3d import new_game
    from frontend3d.view3d import View3D
    from frontend3d.world3d import floor_height

    manager = new_game(7, "male")
    view = View3D(NodePath("render"), NodePath("camera"), manager)
    view.sync()
    built, stall = view.scene, manager.current_scene.stall_manager.stalls["mens-1"]
    base = floor_height(2)
    person = Figure(Look("male", 1.70, "short_boy"), 25 / PX_PER_M, 13 / PX_PER_M).node
    person.setPos(*to_world(360, 63, base))  # in the stall, by its door
    person.setH(person_heading(90.0))  # facing the door
    camera.show_nodes({"scene": built.root, "person": person}, {"scene": (90, 90, 90), "person": (255, 0, 0)})
    try:
        seen_closed = camera.count(360, 178, base + FP_EYE_HEIGHT, -90.0)["person"]
        stall.door.snap_open()
        built.doors["2:mens-1"].sync()
        seen_open = camera.count(360, 178, base + FP_EYE_HEIGHT, -90.0)["person"]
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
