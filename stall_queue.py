"""A line of people waiting in front of one stall (Task 05C).

Members are NPCs and, at most once, the player (the ``PLAYER`` marker). The
order is who goes in next: index 0 is the front. Anyone joining normally goes
to the back; an NPC may cut in to the front. The player never cuts in.

07B-3a: a line can open a gap for someone to cross it: one member and those
behind it each stand one place further back until the gap is closed. The
order does not change.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Union

from map_data import Point
from restroom_layout import QueueLine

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
    """Who waits for one stall, in order. Where they stand is the stall's
    line (``Stall.queue_line``, R1d-2), whichever way it runs."""

    def __init__(self, stall: Stall, capacity: int | None = None) -> None:
        line = stall.queue_line
        if line is None:
            raise ValueError(f"Stall {stall.stall_id!r} has no queue line")
        if capacity is None:
            capacity = line.capacity
        if capacity < 1:
            raise ValueError("capacity must be at least 1")
        self._stall = stall
        self._line: QueueLine = line
        self._capacity = capacity
        self._members: list[QueueMember] = []
        # 07B-3a: the member a gap is open in front of, if any.
        self._gap_before: QueueMember | None = None

    @property
    def stall(self) -> Stall:
        return self._stall

    @property
    def line(self) -> QueueLine:
        return self._line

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
        if member is self._gap_before:
            self._gap_before = None
        return True

    def swap(self, first: QueueMember, second: QueueMember) -> None:
        """Swap two members' places (R1d-3b: whoever got to the line first
        stands ahead, whatever the order they joined it in)."""
        i, j = self._members.index(first), self._members.index(second)
        self._members[i], self._members[j] = second, first

    @property
    def gap_before(self) -> QueueMember | None:
        """The member a gap is open in front of (07B-3a), or None."""
        return self._gap_before

    def can_open_gap(self, member: QueueMember) -> bool:
        """Whether a gap can open in front of ``member``: everyone stepping
        back is an NPC (the player is not moved), and no gap is open yet."""
        index = self.position_of(member)
        return (
            index is not None
            and self._gap_before is None
            and PLAYER not in self._members[index:]
        )

    def open_gap(self, member: QueueMember) -> None:
        """``member`` and everyone behind it step one place back."""
        if not self.can_open_gap(member):
            raise ValueError(f"cannot open a gap in front of {member!r}")
        self._gap_before = member

    def close_gap(self) -> None:
        self._gap_before = None

    def spot(self, index: int) -> Point:
        """Where (centre) the person at ``index`` stands: one place further
        back while a gap is open in front of them."""
        if not 0 <= index < self._capacity:
            raise IndexError(f"queue spot {index} out of range")
        place = index
        if self._gap_before is not None:
            gap_index = self.position_of(self._gap_before)
            if gap_index is not None and index >= gap_index:
                place += 1
        return self._place_point(place)

    def gap_point(self) -> Point | None:
        """The middle of the open gap (where its member stood), or None."""
        if self._gap_before is None:
            return None
        index = self.position_of(self._gap_before)
        assert index is not None
        return self._place_point(index)

    def _place_point(self, place: int) -> Point:
        return self._line.place(place)

    def lane_contains(self, position: Point) -> bool:
        """Whether ``position`` is in the strip in front of the stall door."""
        return self._line.strip_contains(position, self._capacity)
