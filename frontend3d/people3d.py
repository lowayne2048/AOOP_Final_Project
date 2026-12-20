"""T1-3: which way each NPC is seen to face (what it looks like: looks3d,
figure3d).

Which way it faces is the view's own guess from the game's state, kept
here only (nothing is written back): the way the game makes it face while
it walks sideways (NPCWalker.faces, someone squeezing into a line), else the
way it walks, else the way it last faced; always along the axis its body
lies on in the game (NPC.lies_across), so what is seen is the body that
collides. Turning shows over a moment (TURN_DEG_S).

B1: whoever waits in a line for a stall (``waiting_way``, by its state)
faces the stall door when it stands, and backs into its place within the
line; else it faces the way it walks. Facing the door it is not turned to
its body's axis (a body lying across would face sideways).

NPC-3: whoever is using a stall sits on its toilet (``stall_seat``), facing
the door. In the game they stand before it all the while; only the view
moves them back.
"""

from __future__ import annotations

import math
from typing import NamedTuple

from frontend3d.motion3d import Seat
from frontend3d.world3d import PX_PER_M, heading
from map_data import FP_FIXTURE_HEIGHTS
from npc_trip import TripPhase

TURN_DEG_S = 540.0
TURNED_DEG = 40.0  # off the way it is to sit, at the most, before it sits down
HIPS_FROM_EDGE_PX = 14.0  # of a toilet, on its seat: clear of the lid behind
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


class Waiting(NamedTuple):
    """B1: the way (map x, y) to the stall door it waits for, and whether
    it is in its line (only there it backs; elsewhere it walks)."""

    way: tuple[float, float]
    in_line: bool


def waiting_way(trip, restroom_id: str) -> Waiting | None:
    """B1: how the NPC of ``trip`` waits for a stall, by its state: in line
    (``QUEUED``) in the restroom ``restroom_id``, it faces its line's stall
    door, or with no line yet the door of its stall; None: it does not wait."""
    npc = trip.npc
    if getattr(trip, "phase", None) is not TripPhase.QUEUED or getattr(npc, "body", None) is None or npc.location != restroom_id:
        return None
    queue = getattr(trip, "queue", None)
    if queue is not None:
        row = queue.line
        x, y, width, height = npc.rect
        return Waiting((-row.direction[0], -row.direction[1]), row.strip_contains((x + width / 2, y + height / 2)))
    stall = getattr(trip, "stall", None)
    if stall is None:
        return None
    return Waiting(tuple(stall.inward_direction), False)


def stall_seat(trip) -> tuple[Seat, tuple[float, float]] | None:
    """What the NPC of ``trip`` is to sit on as it is now, and which way
    (map x, y) it faces there; None: it stands."""
    stall = getattr(trip, "stall", None)
    if getattr(trip, "phase", None) is not TripPhase.USING or stall is None or stall.toilet_rect is None:
        return None
    if trip.npc.body is None:
        return None  # (the old restrooms' squares)
    left, top, across, deep = stall.toilet_rect
    out = (-stall.inward_direction[0], -stall.inward_direction[1])
    edge = (left + (1 + out[0]) * across / 2, top + (1 + out[1]) * deep / 2)
    x, y, width, height = trip.npc.rect
    before = (x + width / 2 - edge[0]) * out[0] + (y + height / 2 - edge[1]) * out[1]
    seat = Seat(FP_FIXTURE_HEIGHTS["stall"][1] / PX_PER_M, (before + HIPS_FROM_EDGE_PX) / PX_PER_M)
    return seat, out


def _backs(velocity, way: tuple[float, float]) -> bool:
    """Whether it moves away from ``way``, more than sideways."""
    return velocity.x * way[0] + velocity.y * way[1] < -abs(velocity.x * way[1] - velocity.y * way[0])


class Facing:
    """One NPC's facing as seen: where it should face (``target``) and where
    it is shown facing (``shown``, turning towards it)."""

    def __init__(self) -> None:
        self.target: float | None = None
        self.shown: float | None = None

    @property
    def turned(self) -> bool:
        """Whether it has (all but) turned the way it is to face."""
        return self.shown is not None and abs((self.target - self.shown + 180.0) % 360.0 - 180.0) <= TURNED_DEG

    def update(
        self, npc, walker, dt: float, out: tuple[float, float] | None = None, waits: Waiting | None = None
    ) -> float:
        """``out``: the way it faces on its seat, if it is to sit; ``waits``:
        the way to its stall door, if it waits in a line (B1)."""
        wanted = self.target
        to_door = False  # B1: facing its stall door, whichever way its body lies
        faces = getattr(walker, "faces", None) if walker is not None else None
        velocity = getattr(walker, "velocity", None) if walker is not None else None
        if out is not None:
            wanted = math.degrees(math.atan2(out[1], out[0]))
        elif faces is not None and (faces[0] or faces[1]):
            wanted = math.degrees(math.atan2(faces[1], faces[0]))
        elif waits is not None and (
            velocity is None
            or velocity.length() < STILL_PX_S
            or waits.in_line and _backs(velocity, waits.way)
        ):
            wanted = math.degrees(math.atan2(waits.way[1], waits.way[0]))
            to_door = True
        elif velocity is not None and velocity.length() >= STILL_PX_S:
            wanted = math.degrees(math.atan2(velocity.y, velocity.x))
        across = npc.lies_across if getattr(npc, "body", None) is not None else None
        if wanted is None:
            wanted = 0.0 if across else -90.0  # nothing yet: along the body
        self.target = wanted if to_door else snap_to_body(wanted, across, self.target)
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
