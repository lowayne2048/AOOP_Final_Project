"""T1-3: NPCs as simple people, facing the way the game has them face.

A person is a few boxes (legs or a skirt, a body, arms, a head with hair
over its back): no model files, no animation. It stands on the middle of
the NPC's body (NPC.rect) as wide and as deep as that body, its feet on the
floor, facing local +Y (Panda3D heading 0).

Which way it faces is the view's own guess from the game's state, kept
here only (nothing is written back): the way the game makes it face while
it walks sideways (NPCWalker.faces, someone squeezing into a line), else the
way it walks, else the way it last faced; always along the axis its body
lies on in the game (NPC.lies_across), so what is seen is the body that
collides. Turning shows over a moment (TURN_DEG_S).
"""

from __future__ import annotations

import math

from panda3d.core import NodePath

from frontend3d.geometry import box_node
from frontend3d.world3d import heading

HEIGHT_M = {"male": 1.70, "female": 1.60}
TURN_DEG_S = 540.0
STILL_PX_S = 1.0  # npc_walker.STILL_SPEED: slower than this is standing

SKIN = (222, 188, 160)
HAIR = (38, 32, 30)
SHIRT = (236, 236, 230)
TROUSERS = (44, 52, 76)
SKIRT = (52, 58, 92)
SHOES = (32, 32, 34)


def _rgba(color) -> tuple[float, float, float, float]:
    return (color[0] / 255, color[1] / 255, color[2] / 255, 1.0)


def build_person(gender: str, shoulders_m: float, depth_m: float) -> NodePath:
    """A person ``shoulders_m`` wide and ``depth_m`` deep, feet at the
    origin, facing +Y; the parts' names say what they are."""
    root = NodePath(f"person-{gender}")
    height = HEIGHT_M.get(str(gender), 1.65)
    s = height / 1.70  # everything up the body scales with the height
    half_w, half_d = shoulders_m / 2, depth_m / 2
    arm = shoulders_m * 0.16
    torso = half_w - arm
    leg = torso * 0.45

    def part(name, low, high, color) -> None:
        root.attachNewNode(box_node(name, low, high, _rgba(color)))

    female = str(gender) == "female"
    hip = 0.80 * s
    shoulder = 1.40 * s
    if female:
        part("legs", (-leg * 1.6, -half_d * 0.5, 0.06), (leg * 1.6, half_d * 0.5, 0.45 * s), SKIN)
        part("skirt", (-torso * 1.05, -half_d * 0.8, 0.42 * s), (torso * 1.05, half_d * 0.8, hip), SKIRT)
    else:
        part("leg_left", (-torso * 0.9, -half_d * 0.6, 0.06), (-torso * 0.9 + leg * 1.6, half_d * 0.6, hip), TROUSERS)
        part("leg_right", (torso * 0.9 - leg * 1.6, -half_d * 0.6, 0.06), (torso * 0.9, half_d * 0.6, hip), TROUSERS)
    part("shoes", (-torso * 0.9, -half_d * 0.6, 0.0), (torso * 0.9, half_d * 0.9, 0.06), SHOES)
    part("body", (-torso, -half_d * 0.8, hip), (torso, half_d * 0.8, shoulder), SHIRT)
    part("arm_left", (-half_w, -half_d * 0.5, 0.85 * s), (-torso, half_d * 0.5, shoulder - 0.02), SHIRT)
    part("arm_right", (torso, -half_d * 0.5, 0.85 * s), (half_w, half_d * 0.5, shoulder - 0.02), SHIRT)
    head = min(0.11, torso * 0.75)
    neck = shoulder + 0.04 * s
    part("head", (-head, -head, neck), (head, head, height - 0.02), SKIN)
    # Hair over the top and down the back (longer for girls): which way the
    # face is, from any side.
    back = neck + (0.0 if female else 0.12 * s)
    part("hair", (-head - 0.01, -head - 0.02, back), (head + 0.01, head * 0.2, height), HAIR)
    return root


def snap_to_body(yaw_deg: float, across: bool | None, previous: float | None = None) -> float:
    """``yaw_deg`` turned to the nearer way along the body's axis (across:
    east or west; else north or south). None: no person-shaped body, any
    way. Exactly half way it keeps ``previous`` if that is along it."""
    if across is None:
        return yaw_deg
    along = math.cos(math.radians(yaw_deg)) if across else math.sin(math.radians(yaw_deg))
    if abs(along) < 1e-9 and previous is not None:
        return snap_to_body(previous, across)
    if across:
        return 0.0 if along >= 0 else 180.0
    return 90.0 if along >= 0 else -90.0


class Facing:
    """One NPC's facing as seen: where it should face (``target``) and where
    it is shown facing (``shown``, turning towards it)."""

    def __init__(self) -> None:
        self.target: float | None = None
        self.shown: float | None = None

    def update(self, npc, walker, dt: float) -> float:
        wanted = self.target
        faces = getattr(walker, "faces", None) if walker is not None else None
        velocity = getattr(walker, "velocity", None) if walker is not None else None
        if faces is not None and (faces[0] or faces[1]):
            wanted = math.degrees(math.atan2(faces[1], faces[0]))
        elif velocity is not None and velocity.length() >= STILL_PX_S:
            wanted = math.degrees(math.atan2(velocity.y, velocity.x))
        across = npc.lies_across if getattr(npc, "body", None) is not None else None
        if wanted is None:
            wanted = 0.0 if across else -90.0  # nothing yet: along the body
        self.target = snap_to_body(wanted, across, self.target)
        if self.shown is None:
            self.shown = self.target
        else:
            turn = (self.target - self.shown + 180.0) % 360.0 - 180.0
            step = TURN_DEG_S * max(0.0, dt)
            self.shown = self.target if abs(turn) <= step else self.shown + math.copysign(step, turn)
        return self.shown


def person_heading(yaw_deg: float) -> float:
    """Panda3D heading of a person built facing +Y, facing map yaw."""
    return heading(yaw_deg)
