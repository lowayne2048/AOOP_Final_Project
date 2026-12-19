"""Pupils at their desks (M4-4): the player's classmates, and whoever is
back at a seat of another class while the player looks (classmates,
FloorWays.seated). Read only.

Someone sitting is two pieces, all but the head made one (``_Sitter``): a
whole class costs little more than two people walking. Only on the way
down or up (``place``) are the joints moved: from beside the chair they sit
down on it sideways and turn in to the desk, and the other way round.
"""

from __future__ import annotations

from math import acos, atan2, cos, degrees, hypot, pi, radians, sin
from random import Random

from panda3d.core import NodePath

from classmates import GET_UP_S, STAND_UP_S, TURN_OUT_S
from frontend3d import colors3d as c
from frontend3d.figure3d import WAIST_M, Figure
from frontend3d.geometry import Mesh
from frontend3d.looks3d import look_of
from frontend3d.motion3d import HIP_OVER_SEAT, LEG, ANKLE_M, Motion, Pose, Seat, mixed_pose, strike
from frontend3d.people3d import person_heading
from frontend3d.world3d import PX_PER_M, floor_height, to_world
from map_data import FP_FIXTURE_HEIGHTS

CHAIR_M, DESK_M = (FP_FIXTURE_HEIGHTS[kind][1] / PX_PER_M for kind in ("chair", "desk"))
DOING = {"listen": 30, "write": 25, "phone": 25, "sleep": 20}  # %, of those who do not chat
CHATTING = 0.55  # of those with someone beside them to chat with
HIPS_BACK_PX = 2.0  # of the chair's middle, against its back
AROUND_S = 0.35  # standing beside the chair, back at it: round to the aisle
CHANGE_S = 0.6  # from one thing done to another
TO_DESK, TO_AISLE = 0.0, 90.0  # yaws on the map: the blackboard is east
# Shoulder over the waist, upper arm, forearm (figure3d._arms, its sizes).
ARM = {"female": (1.278 - WAIST_M, 0.235, 0.212), "male": (1.362 - WAIST_M, 0.269, 0.232)}
HAND_M = 0.085
ARM_SLANT_DEG = (2.0, 8.0)  # how they hang: the upper arm back, the forearm forward


def _eased(share: float) -> float:
    share = max(0.0, min(1.0, share))
    return share * share * (3 - 2 * share)


def _arms_to(gender: str, size: float, lean: float, inward: float, ahead: float, over: float) -> tuple[float, float]:
    """(arm, elbow) for a wrist ``ahead`` of the hips and the fingers'
    middle ``over`` the desk (m, in the figure's sizes), the arms turned
    ``inward``, someone bent ``lean`` forward."""
    rise, upper, lower = ARM[gender]
    waist = CHAIR_M / size + HIP_OVER_SEAT[gender] + WAIST_M - sum(LEG[gender]) - ANKLE_M
    bent, turned = radians(lean), cos(radians(inward))
    goal = ahead, DESK_M / size + over - waist

    def at(arm: float, fore: float, along: float) -> tuple[float, float]:
        """(ahead, over the waist) of what is ``along`` the forearm."""
        y = turned * (upper * sin(arm) + along * sin(fore))
        z = rise - upper * cos(arm) - along * cos(fore)
        return y * cos(bent) + z * sin(bent), z * cos(bent) - y * sin(bent)

    # Two bones in a plane, for a mark moved until the hand is where it is
    # to be (the turn inward and the hand's own length put it off).
    y, z = goal
    for _ in range(30):
        dy, dz = y * cos(bent) - z * sin(bent), rise - (y * sin(bent) + z * cos(bent))
        far = max(abs(upper - lower) + 0.01, min(hypot(dy, dz), 0.995 * (upper + lower)))
        arm = atan2(dy, dz) - acos(max(-1.0, min(1.0, (upper**2 + far**2 - lower**2) / (2 * upper * far))))
        fore = arm + acos(max(-1.0, min(1.0, (far**2 - upper**2 - lower**2) / (2 * upper * lower))))
        y += 0.5 * (goal[0] - at(arm, fore, lower)[0])
        z += 0.5 * (goal[1] - at(arm, fore, lower + HAND_M)[1])
    return degrees(arm) + ARM_SLANT_DEG[0], degrees(fore - arm) - ARM_SLANT_DEG[0] - ARM_SLANT_DEG[1]


def desk_pose(motion: Motion, doing: str, side: int = 0) -> Pose:
    """At the desk, ``doing`` something; ``side``: -1 to chat with the one
    on the left, 1 on the right."""
    gender, size = motion.gender, motion.size
    lap = motion.seated_pose(Seat(CHAIR_M, 0.0))
    if doing == "chat":
        return Pose(**(vars(lap) | {"arms": tuple(arm - 8.0 for arm in lap.arms), "lean": 4.0, "twist": -24.0 * side, "look": (-62.0 * side, -2.0)}))
    lean, ahead, over, inward, look = {
        "listen": (3.0, 0.43, 0.032, 18.0, (0.0, 3.0)),
        "write": (15.0, 0.46, 0.032, 17.0, (0.0, -32.0)),
        "phone": (9.0, 0.34, 0.17, 25.0, (0.0, -30.0)),
        "sleep": (41.0, 0.75 if gender == "male" else 0.67, 0.040, 12.0, (0.0, -62.0)),
    }[doing]
    arm, elbow = _arms_to(gender, size, lean, inward, ahead, over)
    return Pose(**(vars(lap) | {"lean": lean, "arms": (arm, arm), "elbows": (elbow, elbow), "inward": inward, "look": look}))


def place(node: NodePath, figure: Figure, motion: Motion, seat, floor: int, since: float, at_desk: Pose, came: float = TO_AISLE) -> float:
    """``figure`` (in ``node``) ``since`` s into getting up from ``seat``:
    0 at its desk, GET_UP_S on its feet beside the chair; past that, turning
    round to the yaw it ``came`` with. Returns its yaw."""
    motion.size = figure.lift
    (chair_x, chair_y), (x, y) = seat.chair, seat.spot
    motion.seat = Seat(CHAIR_M, (y - chair_y) / PX_PER_M)
    motion.sitting = max(0.0, min(1.0, 1 - (since - TURN_OUT_S) / STAND_UP_S))
    turned = _eased(since / TURN_OUT_S)
    pose = motion.pose()
    if turned < 1:
        pose = mixed_pose(at_desk, pose, turned)
    strike(figure, pose)
    yaw = TO_DESK + (TO_AISLE - TO_DESK) * turned
    if since > GET_UP_S:
        yaw += (came - yaw) * _eased((since - GET_UP_S) / AROUND_S)
    node.setPos(*to_world(x - HIPS_BACK_PX * (1 - turned), y - motion.back * PX_PER_M, floor_height(floor)))
    node.setH(person_heading(yaw))
    return yaw


class _Sitter:
    def __init__(self, root: NodePath, npc, figure: Figure) -> None:
        self.figure, self.motion = figure, Motion(str(npc.gender), npc.npc_id)
        self.motion.size = figure.lift
        self.node = root.attachNewNode(f"seat-{npc.npc_id}")
        self.still: NodePath | None = None  # it in two pieces, doing ``doing``
        self.neck: NodePath | None = None
        self.doing: tuple[str, int] = ("listen", 0)
        self.before: Pose | None = None  # what it did, changing to ``doing``
        self.change = 0.0
        self.since = 0.0  # as place's
        self.sits = False
        self.clock = Random(npc.npc_id).uniform(0, 60)

    def sit_still(self) -> None:
        pose = desk_pose(self.motion, *self.doing)
        strike(self.figure, pose)
        self.drop()
        self.still = still = self.node.attachNewNode("still")
        whole = self.figure.node.copyTo(still)
        inner = whole.getChild(0)
        for spare in inner.getStashedChildren():  # the skirt for standing
            spare.removeNode()
        if self.doing[0] == "phone":
            inner.attachNewNode(_phone(self.motion, inner.getZ() / self.figure.lift))
        head = whole.find("**/head")
        self.neck = still.attachNewNode("neck")
        self.neck.setPos(head.getPos(still))
        head.wrtReparentTo(self.neck.attachNewNode("turned"))
        self.neck.getChild(0).flattenStrong()
        whole.flattenStrong()
        self.figure.node.detachNode()

    def drop(self) -> None:
        if self.still is not None:
            self.still.removeNode()
            self.still = self.neck = None

    def look_about(self) -> None:
        t, (doing, _) = self.clock * self.motion.pace, self.doing
        glance = sin(0.37 * t) * max(0.0, sin(0.23 * t + 1.0))
        turn, nod = {
            "listen": (24.0 * glance, 2.0 * sin(0.31 * t)), "write": (5.0 * sin(0.9 * t), 2.0 * sin(0.4 * t)),
            "phone": (3.0 * glance, 2.5 * sin(0.3 * t)), "sleep": (0.0, 0.0),
            "chat": (6.0 * sin(0.5 * t), 4.0 * sin(1.9 * t) * max(0.0, sin(0.6 * t))),
        }[doing]
        self.neck.setHpr(turn, nod, 0)


def _phone(motion: Motion, sunk: float):
    """In both hands (the figure's sizes, its body ``sunk`` m low)."""
    mesh = Mesh("phone")
    z = DESK_M / motion.size + 0.135 - sunk
    mesh.box((-0.036, 0.372, z), (0.036, 0.383, z + 0.135), c.PHONE)
    mesh.box((-0.032, 0.3705, z + 0.005), (0.032, 0.372, z + 0.130), c.PHONE_LIGHT)
    return mesh.node()


class Desks:
    def __init__(self, root: NodePath) -> None:
        self.root = root
        self.sitters: dict[object, _Sitter] = {}
        # M5-4e: each pupil's; kept for the game only for the player's class
        # (M5-4f: 1 to 2.5 MB each), the rest while they sit, walk or are to.
        self.made: dict[object, Figure] = {}
        self.fresh = True  # (a new game: they all sit already)

    def clear(self) -> None:
        for sitter in self.sitters.values():
            sitter.drop()
            sitter.node.removeNode()
        self.sitters.clear()
        self.made.clear()
        self.fresh = True

    def figure(self, npc) -> Figure:
        """What ``npc`` (a pupil) looks like: made once a game, a step at a
        time unless it is wanted whole at once (M5-4e)."""
        found = self.made.get(npc)
        if found is None:
            shoulders, depth = npc.body if npc.body is not None else npc.rect.size
            found = self.made[npc] = Figure(look_of(npc), shoulders / PX_PER_M, depth / PX_PER_M, at_once=False)
        return found

    def sitter(self, npc, figure: Figure | None = None) -> _Sitter:
        found = self.sitters.get(npc)
        if found is None:
            if figure is None:
                figure = self.figure(npc)
            else:
                self.made[npc] = figure
            figure.finish()
            found = self.sitters[npc] = _Sitter(self.root, npc, figure)
        return found

    def place_rising(self, node: NodePath, npc, motion: Motion, seat, floor: int, since: float) -> float:
        """``npc``, getting up for ``since`` s, as one of its class."""
        sitter = self.sitter(npc.looks_like)
        return place(node, sitter.figure, motion, seat, floor, since, desk_pose(sitter.motion, *sitter.doing))

    def sync(self, floor_ways, dt: float, seen, figures, out) -> None:
        """``seen(point, floor)``: whether the player sees someone there;
        ``figures(npc)``: what it looks like, if that is made; ``out``: the
        classmates on their way (or to set off)."""
        here = {}
        for floor, ways in floor_ways.items():
            for seat, npc in ways.seated.items():
                here[npc] = seat, floor, ways
        for npc in [npc for npc in self.sitters if npc not in here]:
            sitter = self.sitters[npc]
            sitter.sits = False
            sitter.node.hide()
            if npc not in out:
                sitter.drop()
                if sitter.figure.node.getParent() == sitter.node:
                    sitter.figure.node.detachNode()  # (kept, for when it is back)
                sitter.node.removeNode()
                del self.sitters[npc]
        for npc, (seat, floor, ways) in here.items():
            sitter = self.sitter(npc, figures(npc))
            visible = seen(seat.chair, floor) or seen(seat.spot, floor)
            doing = _doing(seat, npc, ways)
            if not sitter.sits:  # back
                sitter.sits, sitter.doing, sitter.before = True, doing, None
                sitter.since = 0.0 if self.fresh or not visible else GET_UP_S + AROUND_S
                sitter.drop()
            elif doing != sitter.doing:
                sitter.before, sitter.change = desk_pose(sitter.motion, *sitter.doing), 0.0
                sitter.doing = doing
                sitter.drop()
            if not visible:
                sitter.since, sitter.before = 0.0, None
                sitter.node.hide()
                if not self.fresh:
                    continue
            elif sitter.node.isHidden():
                sitter.node.show()
            sitter.clock += dt
            if sitter.still is None:
                sitter.since -= dt
                sitter.change += dt
                at_desk = desk_pose(sitter.motion, *sitter.doing)
                if sitter.before is not None and sitter.change < CHANGE_S:
                    at_desk = mixed_pose(sitter.before, at_desk, _eased(sitter.change / CHANGE_S))
                else:
                    sitter.before = None
                sitter.figure.node.reparentTo(sitter.node)
                place(sitter.node, sitter.figure, sitter.motion, seat, floor, max(0.0, sitter.since), at_desk, came=-TO_AISLE)
                if sitter.since <= 0 and sitter.before is None:
                    sitter.sit_still()
            if sitter.still is not None:
                sitter.look_about()
        self.fresh = False
        home = {npc for ways in floor_ways.values() if ways.home is not None for npc in ways.rosters[ways.home].members.values()}
        for npc in [npc for npc in self.made if npc not in self.sitters and npc not in out and npc not in home]:
            del self.made[npc]


def _doing(seat, npc, ways) -> tuple[str, int]:
    """What ``npc`` does at ``seat``: always the same, but that it chats
    only while the one it chats with is there."""
    from floor_plan import COLUMNS

    random = Random(f"doing {npc.npc_id}")
    alone = random.choices(list(DOING), list(DOING.values()))[0]
    if seat.class_number != ways.home:
        return "listen", 0
    # Pairs across an aisle: columns 1 and 2, 3 and 4, 5 and 6.
    column = seat.index % COLUMNS
    side = 1 if column % 2 == 0 else -1
    beside = seat.index + side
    chats = Random(f"chat {seat.class_number} {min(seat.index, beside)}").random() < CHATTING
    if chats and any(other.index == beside and other.class_number == seat.class_number for other in ways.seated):
        return "chat", side
    return alone, 0


__all__ = ["Desks", "desk_pose", "place"]
