"""A line of people waiting in front of one stall (Task 05C).

Members are NPCs and, at most once, the player (the ``PLAYER`` marker). The
order is who goes in next: index 0 is the front. Anyone joining normally goes
to the back; an NPC may cut in to the front. The player never cuts in.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Union

from map_data import (
    STALL_QUEUE_CAPACITY,
    STALL_QUEUE_FRONT_X,
    STALL_QUEUE_LANE_HALF_HEIGHT,
    STALL_QUEUE_SPACING,
    STALL_WALL_X,
    Point,
)

if TYPE_CHECKING:
    from npc import NPC
    from stall import Stall


class _PlayerMarker:
    """Stands for the player in a queue."""

    def __repr__(self) -> str:
        return "PLAYER"


PLAYER = _PlayerMarker()

QueueMember = Union["NPC", _PlayerMarker]


class StallQueue:
    def __init__(self, stall: Stall, capacity: int = STALL_QUEUE_CAPACITY) -> None:
        if capacity < 1:
            raise ValueError("capacity must be at least 1")
        self._stall = stall
        self._capacity = capacity
        self._members: list[QueueMember] = []

    @property
    def stall(self) -> Stall:
        return self._stall

    @property
    def capacity(self) -> int:
        return self._capacity

    @property
    def members(self) -> tuple[QueueMember, ...]:
        return tuple(self._members)

    @property
    def head(self) -> QueueMember | None:
        return self._members[0] if self._members else None

    @property
    def is_full(self) -> bool:
        return len(self._members) >= self._capacity

    def __len__(self) -> int:
        return len(self._members)

    def __contains__(self, member: object) -> bool:
        return member in self._members

    def position_of(self, member: QueueMember) -> int | None:
        try:
            return self._members.index(member)
        except ValueError:
            return None

    def join(self, member: QueueMember, *, cut_in: bool = False) -> int:
        """Add someone and return their place (0 is the front)."""
        if member in self._members:
            raise ValueError(f"{member!r} is already in this queue")
        if self.is_full:
            raise ValueError("queue is full")
        if cut_in and member is PLAYER:
            raise ValueError("the player cannot cut in")
        if cut_in:
            self._members.insert(0, member)
            return 0
        self._members.append(member)
        return len(self._members) - 1

    def remove(self, member: QueueMember) -> bool:
        if member not in self._members:
            return False
        self._members.remove(member)
        return True

    def spot(self, index: int) -> Point:
        """Where (centre) the person at ``index`` stands."""
        if not 0 <= index < self._capacity:
            raise IndexError(f"queue spot {index} out of range")
        return (
            STALL_QUEUE_FRONT_X - index * STALL_QUEUE_SPACING,
            self._stall.interaction_point[1],
        )

    def lane_contains(self, position: Point) -> bool:
        """Whether ``position`` is in the strip in front of the stall door."""
        x, y = position
        left = self.spot(self._capacity - 1)[0] - STALL_QUEUE_SPACING // 2
        _, lane_y = self._stall.interaction_point
        return (
            left <= x < STALL_WALL_X
            and abs(y - lane_y) <= STALL_QUEUE_LANE_HALF_HEIGHT
        )
