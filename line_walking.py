"""How NPCs walk in a line (RF-3b-3: from RestroomTraffic).

Up their line as people do (R1d-3c-2a): only once whoever is ahead has moved
half a place on (MOVE_UP_AFTER), at half their pace (MOVE_UP_PACE), never
closer than a place behind them; bumping into the player on the way, back to
where they stood to wait there (BACK_OFF_S). Walking up the line from its
foot they stop a place behind whoever of their line is ahead
(R1d-3c-1.1), and swap with someone who joined later but stands ahead. The
head of a line waits while the player or anyone else is between it and the
door (07B-3a.1), and someone squeezing in ahead of the head steps in
sideways, facing the door (R1d-3c-2e.3).

``LineWalking`` moves NPCs that are in a line; who stands where in it is
StallLines', when one leaves its line for the door RestroomTraffic's. It
reads the restroom's trips (a live list it never changes) and tells the
traffic what NPCs say to the player (``notify``); who is in the way this
frame (``Bodies``) comes with each call.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence

import pygame

from collision import Bodies
from map_data import Point
from npc import NPC
from npc_trip import NPCTrip, TripPhase
from npc_walker import EXCUSE_AFTER_S
from restroom_layout import QueueLine
from stall_lines import StallLines
from stall_queue import PLAYER, StallQueue

# Moving up in line (and back to its place) at this share of walking speed;
# only once whoever is ahead has moved this share of a place on.
MOVE_UP_PACE = 0.5
MOVE_UP_AFTER = 0.5
# Bumping into the player while moving up: back to its place and wait at
# least this long before trying again.
BACK_OFF_S = 1.0


def _rect_between(corner: Point, other: Point) -> pygame.Rect:
    """The rect with these two opposite corners."""
    left, right = sorted((corner[0], other[0]))
    top, bottom = sorted((corner[1], other[1]))
    return pygame.Rect(left, top, right - left, bottom - top)


class LineWalking:
    """NPCs walking in the lines of one restroom."""

    def __init__(
        self,
        *,
        restroom_id: str,
        lines: StallLines,
        trips: Sequence[NPCTrip],
        notify: Callable[[str], None],
    ) -> None:
        self._restroom_id = restroom_id
        self._lines = lines
        self._trips = trips
        self._notify = notify
        # R1d-3c-2a: NPCs moving up in line, from where; NPCs going back
        # to their place after bumping into the player, and the seconds
        # still to wait there.
        self._moving_up: dict[NPCTrip, Point] = {}
        # (where to, seconds still to wait there, standing there yet)
        self._backing: dict[NPCTrip, tuple[Point, float, bool]] = {}

    def forget_the_gone(self) -> None:
        """Forget NPCs moving up or backing off that have left their line."""
        for moving in (self._moving_up, self._backing):
            for trip in [trip for trip in moving if trip.queue is None]:
                del moving[trip]

    def fall_in_as_standing(self, trip: NPCTrip) -> None:
        """A line goes by who stands ahead: walking up its line, an NPC held
        up by someone standing ahead of it in that line who joined after it
        (and so got there first) swaps places with them. Coming up the line
        from its tail, nobody could get past them otherwise."""
        queue = trip.queue
        other = trip.walker.blocked_by
        if queue is None or trip.waypoints or other is None or other is PLAYER:
            return
        mine = queue.position_of(trip.npc)
        theirs = queue.position_of(other)
        if mine is None or theirs is None or theirs < mine:
            return
        row = queue.line
        if row.along(other.position) < row.along(trip.npc.position):
            queue.swap(trip.npc, other)

    def walk_up_to_the_line(self, trip: NPCTrip) -> None:
        """R1d-3c-1.1: still more than a place behind its own place (up from
        the line's foot), an NPC walks there like anywhere else (round
        whoever else is in the way, A* if need be). Someone of its own line
        up the same column it stops a place behind instead: the last place,
        and anyone in its line, it meets as someone in line (moving up,
        swapping with a later joiner who got there first)."""
        queue = trip.queue
        if queue is None or trip.waypoints or trip.npc.location != self._restroom_id:
            return
        if trip in self._backing:
            return  # R1d-3c-2e.1: it waits (move_up), not walks up at once
        index = queue.position_of(trip.npc)
        if index is None:
            return
        row = queue.line
        here = (trip.npc.position.x, trip.npc.position.y)
        mine = row.along(here)
        behind = row.along(queue.spot(index)) + row.spacing
        for other in queue.members:
            if other is trip.npc or other is PLAYER:
                continue
            theirs = row.along(other.position)
            if theirs < mine and abs(row.across(other.position) - row.across(here)) < NPC.SIZE:
                behind = max(behind, theirs + row.spacing)
        if mine > behind + 1:
            trip.waypoints = [row.point(behind, row.across(here))]

    def move_up(
        self, trip: NPCTrip, queue: StallQueue, index: int, dt: float, bodies: Bodies | None
    ) -> None:
        """R1d-3c-2a: up its line as people do: only once whoever is ahead
        (in the line or not, the player too) has moved half a place on, at
        half its pace, never closer than a place behind them. Bumping into
        the player on the way (they step in ahead of it), back to where it
        stood, to wait there until the way is clear. Stepping into the line from beside it is as
        before."""
        row = queue.line
        npc = trip.npc
        here = (npc.position.x, npc.position.y)
        spot = queue.spot(index)
        backing = self._backing.get(trip)
        if backing is not None:
            where, wait_s, standing = backing
            # R1d-3c-2e.1: no further back than a place behind its own place
            # as it is now (from further back it would walk up again at
            # once); held up on the way (someone moved up into where it
            # stood), it stands where it is.
            back = min(row.along(where), row.along(spot) + row.spacing)
            if back < row.along(here):
                where, standing = here, True  # never forward: it stands
            else:
                where = row.point(back, row.across(spot))
            arrived = trip.walk_to(where, dt * MOVE_UP_PACE, bodies, may_pass_through=False, may_detour=False)
            standing = standing or arrived or trip.walker.blocked_by is not None
            if standing:
                wait_s -= dt
            # R1d-3c-2e: until the player is out of its own place (not out of
            # the place ahead of it too: theirs, often).
            if not standing or wait_s > 0 or self._nearest_ahead(trip, row, here, spot, bodies, places_beyond=0)[1] is PLAYER:
                self._backing[trip] = (where, max(0.0, wait_s), standing)
                return
            del self._backing[trip]
            return
        in_its_column = abs(row.across(here) - row.across(spot)) <= 1
        if not in_its_column or row.along(here) <= row.along(spot) + 1:
            self._moving_up.pop(trip, None)
            self._step_into_line(trip, queue, index, dt, bodies)
            return
        start = self._moving_up.get(trip)
        ahead, who = self._nearest_ahead(trip, row, here, spot, bodies)
        if who is not None and who is not PLAYER and (queue.position_of(who) or -1) > index:
            # Someone who joined later stands ahead: they are ahead (as
            # fall_in_as_standing, without bumping into them first).
            queue.swap(trip.npc, who)
            return
        if start is None:
            if ahead is not None and ahead > row.along(spot) - row.spacing * MOVE_UP_AFTER:
                return  # whoever is ahead has not moved on yet
            start = self._moving_up[trip] = here
        to = row.along(spot)
        if ahead is not None:
            to = max(to, ahead + row.spacing)
        if to >= row.along(here):
            stepped_in = ahead is not None and ahead + row.spacing > row.along(here) + 1
            if who is PLAYER and stepped_in and row.along(here) < row.along(start) - 1:
                # The player stepped in ahead on its way (R1d-3c-2e: closer
                # than a place, not just where it stops a place behind them,
                # as when they stand a little back in their circle): back to
                # its place.
                del self._moving_up[trip]
                self._backing[trip] = (start, BACK_OFF_S, False)
            return
        trip.walk_to(
            row.point(to, row.across(spot)),
            dt * MOVE_UP_PACE,
            bodies,
            may_pass_through=False,
            may_detour=False,
        )

    def _step_into_line(
        self, trip: NPCTrip, queue: StallQueue, index: int, dt: float, bodies: Bodies | None
    ) -> None:
        """Into its place from beside the line: move up as places come free,
        never round or through. Not in it yet (its place moved back while it came, someone cut in):
        along beside the line to its place first, then step in (07B-3a)."""
        row = queue.line
        spot = queue.spot(index)
        here = trip.npc.position
        if (
            abs(row.across(here) - row.across(spot)) > 1
            and abs(row.along(here) - row.along(spot)) > 1
        ):
            spot = row.point(row.along(spot), row.across(here))
        trip.walk_to(
            spot,
            dt,
            bodies,
            may_pass_through=False,
            may_detour=False,
        )

    def _nearest_ahead(
        self,
        trip: NPCTrip,
        row: QueueLine,
        here: Point,
        spot: Point,
        bodies: Bodies | None,
        *,
        places_beyond: int = 1,
    ) -> tuple[float | None, object | None]:
        """How far along the line the nearest person is who stands in the
        way from ``here`` up to ``places_beyond`` places beyond ``spot``, and who
        (an NPC or PLAYER; None, None: nobody)."""
        if bodies is None:
            return None, None
        npc = trip.npc
        body = npc.rect.copy()
        body.center = (round(here[0]), round(here[1]))
        beyond = body.copy()
        bx, by = row.point(row.along(spot) - places_beyond * row.spacing, row.across(spot))
        beyond.center = (round(bx), round(by))
        way = body.union(beyond)
        others: list[tuple[pygame.Rect, object]] = [
            (other.rect, other) for other in bodies.npcs_at(self._restroom_id) if other is not npc
        ]
        player = bodies.player_rect_at(self._restroom_id)
        if player is not None:
            others.append((player, PLAYER))
        mine = row.along(here)
        ahead = [
            (row.along(rect.center), who)
            for rect, who in others
            if rect.colliderect(way) and row.along(rect.center) < mine
        ]
        if not ahead:
            return None, None
        return max(ahead, key=lambda found: found[0])

    def player_at_door_front(self, queue: StallQueue, bodies: Bodies | None) -> bool:
        """Whether the player stands on the way from the head of ``queue``
        to its stall door: anywhere from that place to the doorway."""
        if bodies is None:
            return False
        player = bodies.player_rect_at(self._restroom_id)
        if player is None:
            return False
        return self._door_front(queue).colliderect(player)

    @staticmethod
    def _door_front(queue: StallQueue) -> pygame.Rect:
        """The way from the head of ``queue`` to its stall door: from that
        place to the doorway, a body wide."""
        row = queue.line
        head = queue.spot(0)
        back = round(row.along(head)) + NPC.SIZE // 2
        doorway = row.along(row.front) - row.front_thickness
        level = round(row.across(head))
        return _rect_between(
            row.point(back, level - NPC.SIZE // 2),
            row.point(doorway, level + NPC.SIZE // 2),
        )

    def wait_for_player(self, trip: NPCTrip, dt: float) -> None:
        before = trip.waiting_for_player_s
        trip.waiting_for_player_s += dt
        if before < EXCUSE_AFTER_S <= trip.waiting_for_player_s:
            self._notify(trip.npc.EXCUSE_LINE)

    def must_wait_to_cross(self, trip: NPCTrip, bodies: Bodies | None) -> bool:
        """About to step from its line up to the stall door: wait while
        anyone else (the one just out of that stall, say) is still between
        the head of the line and the door. Nobody walks along in front of
        the doors here, so nobody else is coming."""
        stall = trip.stall
        if (
            stall is None
            or bodies is None
            or trip.npc.location != self._restroom_id
            or trip.waypoints != [stall.interaction_point]
        ):
            return False
        line = stall.queue_line
        assert line is not None
        if abs(line.across(trip.npc.position) - line.across(stall.interaction_point)) > 1:
            return False
        front = self._ahead_of_the_line(self._lines.queue_for(stall))
        return any(
            other is not trip
            and other.npc.location == self._restroom_id
            and other.npc.rect.colliderect(front)
            for other in self._trips
        )

    @staticmethod
    def _ahead_of_the_line(queue: StallQueue) -> pygame.Rect:
        """Between the head of ``queue``'s place and its stall door, a body
        wide (not the place itself: the next in line moves up into it)."""
        row = queue.line
        head = queue.spot(0)
        level = round(row.across(head))
        return _rect_between(
            row.point(round(row.along(head)) - NPC.SIZE // 2, level - NPC.SIZE // 2),
            row.point(row.along(row.front) - row.front_thickness, level + NPC.SIZE // 2),
        )

    def crab_facing(self, trip: NPCTrip) -> tuple[float, float] | None:
        """R1d-3c-2e.3 (the user's rule): squeezing in ahead of the head of
        a line, an NPC keeps facing the door it came up beside the line
        facing, and steps in sideways (as people squeezing in do, and
        facing the door it takes least room there)."""
        queue = trip.queue
        if (
            trip.phase is not TripPhase.QUEUED
            or queue is None
            or not queue.squeezed
            or queue.members[0] is not trip.npc
            or trip.npc.location != self._restroom_id
        ):
            return None
        row = queue.line
        if row.along(trip.npc.position) > row.along(queue.spot(1)) + 1:
            return None  # not up beside the line yet
        return (-row.direction[0], -row.direction[1])
