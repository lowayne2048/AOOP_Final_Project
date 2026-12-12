"""T1-3: which way each NPC is seen to face (what it looks like: looks3d,
figure3d).

Which way it faces is the view's own guess from the game's state, kept
here only (nothing is written back): the way the game makes it face while
it walks sideways (NPCWalker.faces, someone squeezing into a line), else the
way it walks, else the way it last faced; always along the axis its body
lies on in the game (NPC.lies_across), so what is seen is the body that
collides. Turning shows over a moment (TURN_DEG_S).
"""

from __future__ import annotations

import math

from frontend3d.world3d import heading

TURN_DEG_S = 540.0
STILL_PX_S = 1.0  # npc_walker.STILL_SPEED: slower than this is standing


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
