"""How the pupils walk, stand and sit (motion3d)."""

import os
from math import atan2, hypot, pi

import pytest

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_NO_SIGNAL_HANDLERS", "1")

from panda3d.core import GeomVertexReader, Point3, Thread  # noqa: E402

from frontend3d.figure3d import PARTS, Figure  # noqa: E402
from frontend3d.looks3d import HEIGHTS, Look  # noqa: E402
from frontend3d.motion3d import FULL_SPEED_M_S, SIT_S, STRAIGHT, Motion, Seat, strike  # noqa: E402

DT = 1 / 60
BODIES = {"male": (0.50, 0.26), "female": (0.40, 0.28)}


def _figure(gender="male", **says) -> Figure:
    return Figure(Look(**({"gender": gender, "height": 1.65, "style": "short_boy" if gender == "male" else "bob"} | says)), *BODIES[gender])


def _walked(motion, speed, seconds, figure=None, start=0.0):
    """Walks north (the figure faces that way); the poses, and where the
    figure is after each."""
    way, found = start, []
    for _ in range(round(seconds / DT)):
        way += speed * DT
        pose = motion.update((0.0, -way), DT, figure.lift if figure else 1.0)
        found.append((pose, way))
    return found


@pytest.mark.parametrize("gender", ["male", "female"])
@pytest.mark.parametrize("speed", [0.8, 1.4, 2.8])
def test_the_foot_on_the_floor_stays_where_it_is(gender, speed) -> None:
    """While one foot bears the weight it hardly slides, and it is on the
    floor; the steps are as many as the distance needs."""
    figure, motion = _figure(gender), Motion(gender, "a")
    _walked(motion, speed, 1.5, figure)
    start = 1.5 * speed
    feet = {name: figure.joints[f"foot_{name}"] for name in ("left", "right")}
    slid, covered, last = 0.0, 0.0, {}
    for pose, way in _walked(motion, speed, 2.0, figure, start):
        strike(figure, pose)
        for index, (name, foot) in enumerate(feet.items()):
            height, place = foot.getTightBounds(figure.node)[0].z, foot.getPos(figure.node).y + way
            assert height > -0.010  # neither through the floor
            if pose.knees[index] > 0.05 or abs(pose.thighs[index] + pose.feet[index]) > 0.05:
                last.pop(name, None)  # in the air
                continue
            assert height < 0.010
            if name in last:
                slid += abs(place - last[name])
                covered += speed * DT
            last[name] = place
    assert covered > 0.85 * 2.0 * speed and slid < 0.03 * covered


def test_steps_follow_the_distance_not_the_clock() -> None:
    def strides(speed, seconds):
        motion = Motion("male", "a")
        _walked(motion, speed, 2.0)
        turned, last = 0.0, motion.phase
        for _, _ in (_walked(motion, speed, DT, start=2.0 * speed + k * speed * DT)[0] for k in range(round(seconds / DT))):
            turned += (motion.phase - last) % (2 * pi)
            last = motion.phase
        return turned / (2 * pi)

    assert strides(FULL_SPEED_M_S, 2.0) == pytest.approx(2 * strides(FULL_SPEED_M_S, 1.0), rel=0.02)
    full = Motion("male")
    full.speed = FULL_SPEED_M_S
    assert strides(FULL_SPEED_M_S, 2.0) == pytest.approx(2.0 * FULL_SPEED_M_S / (2 * full.step_length()), rel=0.03)


def test_legs_and_arms_swing_against_each_other_and_rest_when_it_stands() -> None:
    motion = Motion("female", "a")
    poses = [pose for pose, _ in _walked(motion, 2.0, 2.0)][30:]
    assert max(pose.thighs[0] for pose in poses) > 15 and min(pose.thighs[0] for pose in poses) < -12
    for pose in poses:
        assert all(knee >= 0 for knee in pose.knees)  # never the wrong way
        if abs(pose.thighs[0] - pose.thighs[1]) > 12:
            assert (pose.thighs[0] - pose.thighs[1]) * (pose.arms[0] - pose.arms[1]) < 0
    still = [motion.update(motion.last, DT) for _ in range(240)][120:]
    assert max(abs(v) for pose in still for v in (*pose.thighs, *pose.arms, pose.lean, pose.twist)) < 4
    looks = [pose.look[0] for pose in (motion.update(motion.last, DT) for _ in range(60 * 40))]
    assert max(looks) - min(looks) > 5  # a look about now and then


def test_put_somewhere_else_it_does_not_run_there_and_with_no_time_it_holds_still() -> None:
    motion = Motion("male", "a")
    motion.update((0.0, 0.0), DT)
    phase = motion.phase
    motion.update((8.0, 3.0), DT)
    assert motion.phase == phase and motion.walking == 0.0
    _walked(motion, 2.0, 1.0, start=-3.0)
    held = motion.pose()
    assert motion.update(motion.last, 0.0) == held


def _points(node, root) -> list:
    data = node.node().getGeom(0).getVertexData().animateVertices(True, Thread.getCurrentThread())
    reader, matrix, found = GeomVertexReader(data, "vertex"), node.getMat(root), []
    while not reader.isAtEnd():
        found.append(matrix.xformPoint(Point3(reader.getData3())))
    return found


@pytest.mark.parametrize("build", ["slim", "average", "sturdy"])
def test_the_skirt_covers_the_thighs_at_every_step(build) -> None:
    """Wherever the legs are in the stride, what is above the hem is inside
    the skirt."""
    figure, folds = _figure("female", height=HEIGHTS["female"][2], build=build), 52
    root = figure.body_node

    def fold(point) -> int:
        return round(atan2(point.x / 0.19, point.y / 0.136) / (2 * pi) * folds) % folds

    for speed in (0.5, 1.4, 4.0):
        for at in range(16):
            motion = Motion("female")
            motion.walking, motion.speed, motion.phase = 1.0, speed, 2 * pi * at / 16
            strike(figure, motion.pose())
            cloth: dict[int, list] = {}
            for point in _points(root.find("**/skirt"), root):
                cloth.setdefault(fold(point), []).append((point.z, hypot(point.x, point.y)))
            checked = 0
            for side in ("left", "right"):
                for point in _points(figure.joints[f"leg_{side}"].getChild(0), root):
                    reach = []
                    for near in (-1, 0, 1):
                        rows = sorted(cloth.get((fold(point) + near) % folds, []))
                        below, above = [r for r in rows if r[0] <= point.z], [r for r in rows if r[0] >= point.z]
                        if below and above:
                            (low, a), (high, b) = below[-1], above[0]
                            reach.append(a if high == low else a + (b - a) * (point.z - low) / (high - low))
                    if reach and point.z < 0.88:
                        checked += 1
                        assert hypot(point.x, point.y) < min(reach), (speed, at, side, tuple(point))
            assert checked > 20


def test_striking_a_pose_moves_the_joints_and_the_straight_one_puts_them_back() -> None:
    figure = _figure("female")
    rest = figure.node.getTightBounds()
    motion = Motion("female", "a")
    strike(figure, _walked(motion, 2.8, 1.0, figure)[-1][0])
    moved = [name for name in PARTS if figure.joints[name].getHpr().length() > 0.5]
    assert {"trunk", "leg_left", "leg_right", "arm_left", "arm_right", "forearm_left", "forearm_right"} <= set(moved)
    strike(figure, STRAIGHT)
    for a, b in zip(figure.node.getTightBounds(), rest):
        assert (a - b).length() < 1e-4


def test_in_the_game_those_walking_step_and_the_paused_hold_still() -> None:
    from pygame import Vector2
    from types import SimpleNamespace

    from frontend3d.tests.test_figure3d import _view
    from npc import MaleNormalStudent
    from scenes import GameState

    npc = MaleNormalStudent("mens-npc-1", "")
    view, scene, _, inside = _view([npc])
    inside.append(npc)

    def walk(frames) -> None:
        for _ in range(frames):
            npc.position += Vector2(140 * DT, 0)
            view._sync_npcs(scene, DT)

    walk(40)
    joints = view.figures["mens-npc-1"].joints
    swings = []
    for _ in range(40):
        walk(1)
        swings.append(joints["leg_left"].getP())
    assert max(swings) > 15 and min(swings) < -10
    view.manager = SimpleNamespace(traffic=view.manager.traffic, state=GameState.PAUSED)
    view._sync_npcs(scene, DT)
    held = joints["leg_left"].getP(), joints["shin_right"].getP()
    for _ in range(30):
        view._sync_npcs(scene, DT)
    assert (joints["leg_left"].getP(), joints["shin_right"].getP()) == held


# --- sitting (NPC-3) ----------------------------------------------------------------

TOILET, CHAIR = Seat(0.40, 0.42), Seat(0.44, 0.30)


def _triangles(node, root) -> list:
    points, found = _points(node, root), []
    for index in range(node.node().getGeom(0).getNumPrimitives()):
        triangles = node.node().getGeom(0).getPrimitive(index).decompose()
        corners = triangles.getVertexList()
        found += [tuple(points[k] for k in corners[at:at + 3]) for at in range(0, len(corners), 3)]
    return found


def _inside(point, triangles, way: int = 0) -> bool:
    """Whether a closed surface is round ``point``: how often a line from it
    along x (``way`` 0) or y goes through it."""
    u, v = (1, 2) if way == 0 else (0, 2)
    p, q, crossed = point[u] + 1.3e-5, point[v] + 1.7e-5, 0  # (on no triangle's edge)
    for a, b, c in triangles:
        area = (b[u] - a[u]) * (c[v] - a[v]) - (b[v] - a[v]) * (c[u] - a[u])
        if abs(area) < 1e-12:
            continue
        s = ((p - a[u]) * (c[v] - a[v]) - (q - a[v]) * (c[u] - a[u])) / area
        t = ((b[u] - a[u]) * (q - a[v]) - (b[v] - a[v]) * (p - a[u])) / area
        if s >= 0 and t >= 0 and s + t <= 1 and a[way] + s * (b[way] - a[way]) + t * (c[way] - a[way]) > point[way]:
            crossed += 1
    return crossed % 2 == 1


@pytest.mark.parametrize("seat", [TOILET, CHAIR])
@pytest.mark.parametrize("gender, build", [("male", "slim"), ("male", "sturdy"), ("female", "slim"), ("female", "sturdy")])
def test_sitting_the_feet_are_on_the_floor_and_the_body_on_the_seat(gender, build, seat) -> None:
    for height in HEIGHTS[gender][2:]:
        figure, motion = _figure(gender, height=height, build=build), Motion(gender, "a")
        motion.take_up((0.0, 0.0), (0.0, 0.0), DT, seat)
        strike(figure, motion.update((0.0, 0.0), DT, figure.lift, seat=seat))
        assert motion.back == pytest.approx(seat.back)
        for side in ("left", "right"):
            low, _ = figure.joints[f"foot_{side}"].getTightBounds(figure.node)
            assert abs(low.z) < 0.012
            knee, ankle = (figure.joints[f"{part}_{side}"].getPos(figure.node) for part in ("shin", "foot"))
            assert abs(knee.y - ankle.y) < 0.03 and abs(knee.x - ankle.x) < 0.03
        # What is over the seat rests on it: neither in the air nor in it.
        under = figure.node.find("**/lap") if gender == "female" else figure.joints["trunk"].getChild(0)
        low = min(point.z for point in _points(under, figure.node) if abs(point.y) < 0.09)
        assert low == pytest.approx(seat.height, abs=0.022)


@pytest.mark.parametrize("build", ["slim", "average", "sturdy"])
def test_the_skirt_covers_the_thighs_all_the_way_down_to_the_seat(build) -> None:
    """Whatever of the thighs is not near the knee is inside the skirt, and
    the skirt is shut towards the knees."""
    figure, laps = _figure("female", height=HEIGHTS["female"][2], build=build), 0
    root = figure.body_node
    for step in range(21):
        motion = Motion("female")
        motion.take_up((0.0, 0.0), (0.0, 0.0), DT, TOILET)
        motion.sitting = step / 20
        strike(figure, motion.pose())
        lap = root.find("**/lap")
        assert lap.isEmpty() != root.find("**/skirt").isEmpty()  # one of the two
        laps += not lap.isEmpty()
        cloth = _triangles(root.find("**/skirt") if lap.isEmpty() else lap, root)
        checked = 0
        for side in ("left", "right"):
            leg = figure.joints[f"leg_{side}"].getChild(0)
            for own, point in zip(_points(leg, leg), _points(leg, root)):
                if -0.24 < own.z < -0.01:  # from the hip
                    checked += 1
                    assert _inside(point, cloth), (step, side, tuple(own), tuple(point))
        assert checked > 20
        middle = (figure.joints["leg_left"].getPos(root) + figure.joints["leg_right"].getPos(root)) / 2 + Point3(0, 0.05, 0)
        assert _inside(middle, cloth, way=1)
    assert 4 < laps < 18


def test_sitting_down_and_getting_up_take_a_moment_and_a_pause_holds_them() -> None:
    figure, motion = _figure("male"), Motion("male", "a")
    top = []

    def go(frames, seat, dt=DT) -> None:
        for _ in range(frames):
            strike(figure, motion.update((0.0, 0.0), dt, figure.lift, seat=seat))
            top.append(figure.joints["head"].getPos(figure.node).z)

    go(10, None)
    go(round(SIT_S / DT) // 2, TOILET)
    half = motion.pose(), motion.back
    assert 0.0 < motion.sitting < 1.0 and 0.0 < motion.back < TOILET.back
    go(30, TOILET, 0.0)
    assert (motion.pose(), motion.back) == half
    go(round(SIT_S / DT) // 2 + 2, TOILET)
    assert motion.sitting == 1.0 and motion.back == pytest.approx(TOILET.back)
    assert top[0] - top[-1] > 0.35
    go(round(SIT_S / DT) + 2, None)
    assert motion.sitting == 0.0 and motion.back == 0.0
    assert top[-1] == pytest.approx(top[0], abs=0.01)
    assert max(abs(a - b) for a, b in zip(top, top[1:])) < 0.03  # never at a jump


def test_coming_into_sight_whoever_sits_is_sitting_already() -> None:
    motion = Motion("female", "a")
    motion.take_up((0.0, 0.0), (0.0, 0.0), DT, TOILET)
    assert motion.update((0.0, 0.0), DT, seat=TOILET).seated == 1.0
    motion.take_up((0.0, 0.0), (0.0, 0.0), DT)
    assert motion.update((0.0, 0.0), DT).seated == 0.0
