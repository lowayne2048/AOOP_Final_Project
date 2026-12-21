"""B5 (the user): the player in the other gender's restroom. Nobody seeing
them, nothing happens (they may even use a toilet there); seen by someone
in there for CAUGHT_AFTER_S on end, that one cries out CAUGHT_LINE and the
game is over (FailureReason.CAUGHT); G5-3: from SPOTTED_AFTER_S they are
told to get away (``spotted``).

Who sees: an NPC in that restroom, not inside a stall, looking within
SIGHT_DEG of the way it faces, with no wall or stall partition between
(player_sight.sees: right beside it, any way). The way an NPC faces is
the way it last moved; in line, its line's stall door (as frontend3d's
B1); one never seen moving, all round. The player inside a stall with its
door shut is seen by nobody. Only reads the game: no random draws.
"""

from __future__ import annotations

import math
from collections.abc import Iterable

import pygame

from map_data import Point, restroom_kind
from npc import NPC
from npc_trip import NPCTrip, TripPhase
from player_sight import sees

SIGHT_DEG = 120.0  # the whole of an NPC's view (the user)
# G5-3 (the user): seen SPOTTED_AFTER_S on end, they are spotted (the
# sound starts); out of everyone's sight within the next 2 s, they get away;
# seen CAUGHT_AFTER_S on end, caught (was 1 s).
SPOTTED_AFTER_S = 1.0
CAUGHT_AFTER_S = 3.0
CAUGHT_LINE = "啊啊啊！有變態～"
# A move shorter than this in a frame keeps the way it faced (px).
MOVED_PX = 0.5


def other_kind(gender: str | None) -> str:
    """The restroom kind the player of ``gender`` must keep out of."""
    return "mens" if gender == "female" else "womens"


def facing(trip: NPCTrip, moved: tuple[float, float] | None) -> tuple[float, float] | None:
    """The way the NPC of ``trip`` looks (None: all round)."""
    if trip.phase is TripPhase.QUEUED:
        queue = getattr(trip, "queue", None)
        if queue is not None:
            row = queue.line
            return (-row.direction[0], -row.direction[1])
        if trip.stall is not None:
            return tuple(trip.stall.inward_direction)  # type: ignore[return-value]
    return moved


class Watch:
    """Who in the restroom the player is in sees them, frame by frame."""

    def __init__(self) -> None:
        self._last: dict[str, Point] = {}
        self._moved: dict[str, tuple[float, float]] = {}
        self.seen_s = 0.0
        self.seen_by: NPC | None = None

    @property
    def spotted(self) -> bool:
        """G5-3: seen long enough that they are told to get away."""
        return self.seen_s >= SPOTTED_AFTER_S - 1e-9

    def clear(self) -> None:
        self._last.clear()
        self._moved.clear()
        self.seen_s = 0.0
        self.seen_by = None

    def follow(self, trips: Iterable[NPCTrip]) -> None:
        """Every frame: which way each of ``trips`` last moved."""
        for trip in trips:
            npc = trip.npc
            here = npc.rect.center
            before = self._last.get(npc.npc_id)
            if before is not None:
                dx, dy = here[0] - before[0], here[1] - before[1]
                if math.hypot(dx, dy) >= MOVED_PX:
                    self._moved[npc.npc_id] = (dx, dy)
            self._last[npc.npc_id] = (here[0], here[1])

    def watcher(
        self,
        room_id: str,
        player_at: Point,
        trips: Iterable[NPCTrip],
        walls: list[pygame.Rect],
        in_a_stall,
    ) -> NPC | None:
        """One in ``room_id`` who sees the player at ``player_at`` now;
        ``in_a_stall(point)``: whether a point is inside a stall."""
        for trip in trips:
            npc = trip.npc
            if npc.location != room_id:
                continue
            eye = npc.rect.center
            if in_a_stall(eye):
                continue
            way = facing(trip, self._moved.get(npc.npc_id))
            if way is None:
                yaw, half = 0.0, 180.0
            else:
                yaw, half = math.degrees(math.atan2(way[1], way[0])), SIGHT_DEG / 2
            if sees(eye, yaw, player_at, walls, half):
                return npc
        return None

    def update(
        self,
        dt: float,
        gender: str | None,
        room_id: str | None,
        player_at: Point,
        hidden: bool,
        trips: list[NPCTrip],
        walls: list[pygame.Rect],
        in_a_stall,
    ) -> NPC | None:
        """The one who caught the player this frame (None: not yet).
        ``room_id``: the restroom the player is in, if any; ``hidden``:
        in a stall with its door shut."""
        self.follow(trips)
        if room_id is None or hidden or restroom_kind(room_id) != other_kind(gender):
            self.seen_s, self.seen_by = 0.0, None
            return None
        npc = self.watcher(room_id, player_at, trips, walls, in_a_stall)
        if npc is None:
            self.seen_s, self.seen_by = 0.0, None
            return None
        self.seen_s += max(0.0, dt)
        self.seen_by = npc
        return npc if self.seen_s >= CAUGHT_AFTER_S - 1e-9 else None
