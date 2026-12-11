"""NPC traffic in a restroom whose lines are joined from their tails (R1d-3b).

V5 (layout_prototypes) and the user's flow sketch for it
(docs/art_references/V5動線圖.jpg): a wall inside the entrance hides the
stalls, so an NPC first walks round it to the look point and only there
picks a stall. The lines run from the stall doors towards the way in, so it
walks along under their tails to its line and up it: to its place at the
tail or, the line empty, to the door. Out of a stall it goes down beside its
own line (between it and the next), along the bottom of the room and out.
Nobody walks along in front of the stall doors.

Everything else (choosing a stall, the lines, doors, waiting for the player,
using a stall) is RestroomTraffic's: this subclass only says which way to
walk, and gives its NPCs a person's body and the prototype's speeds. Its
helpers for getting past a line or a row of people standing at a door
(07B-3a) work on lanes running across the lines, which this restroom does
not have: they are off here. R1d-3c: held up, its NPCs find another way
with A* instead (routing_walker), round the lines people stand in
(queue_space) when they can.
"""

from __future__ import annotations

from collections.abc import Mapping
from random import Random

import pygame

from body_shape import Body
from collision import Bodies
from map_data import Point
from npc import NPC
from npc_trip import NPCTrip, TripPhase
from npc_walker import NPCWalker
from queue_space import QueueSpace
from restroom_layout import Lane, QueueLine, TailJoinLayout
from restroom_traffic import RestroomTraffic, StallFilter, _rect_between, _without_repeats
from routing_walker import Router, RoutingWalker
from stall import Stall
from stall_manager import StallManager
from stall_queue import PLAYER, StallQueue
from traffic_settings import DEFAULT_TRAFFIC_SETTINGS, TrafficSettings


class TailJoinTraffic(RestroomTraffic):
    """RestroomTraffic for a restroom with a TailJoinLayout.

    ``bodies`` are the person's bodies its NPCs take, by gender, and
    ``speed_scale`` the px/s they walk for every real m/s
    (NPC.walk_speed_range).
    """

    def __init__(
        self,
        stall_manager: StallManager,
        rng: Random,
        settings: TrafficSettings = DEFAULT_TRAFFIC_SETTINGS,
        *,
        layout: TailJoinLayout,
        bodies: Mapping[str, Body],
        speed_scale: float,
    ) -> None:
        self._person_bodies = dict(bodies)
        self._speed_scale = speed_scale
        super().__init__(stall_manager, rng, settings, layout=layout)
        self._ways: TailJoinLayout = layout
        # R1d-3c: held up, its NPCs find another way with A*.
        self.queue_space = QueueSpace(self._queues.values())
        self.router = Router(self.restroom_id, self.queue_space)

    def update(
        self,
        dt: float,
        is_reserved: StallFilter = lambda stall: False,
        bodies: Bodies | None = None,
    ) -> None:
        if bodies is not None:
            self.router.prepare(self._person_bodies.values(), bodies)
        super().update(dt, is_reserved, bodies)

    # --- Who walks in ----------------------------------------------------------

    def _walk_speed_range(self, npc_type: type[NPC]) -> tuple[float, float]:
        return npc_type.walk_speed_range(self._speed_scale)

    def _dress(self, npc: NPC) -> None:
        # A new body lies across the way up and down the map: someone placed
        # at a toilet straight away faces V5's doors (the top wall).
        npc.set_body(self._person_bodies[npc.gender])

    def _walker_for(self, npc: NPC) -> NPCWalker | None:
        return RoutingWalker(npc, self.router)

    def _new_trip(self) -> NPCTrip:
        trip = super()._new_trip()
        walker = trip.walker
        assert isinstance(walker, RoutingWalker)
        walker.heading_on = lambda: self._beyond_route(trip)
        walker.instead_of_end = lambda: self._other_look_spot(trip)
        return trip

    def _other_look_spot(self, trip: NPCTrip) -> Point | None:
        """R1d-3c-1.1: walking in to the look point, the stalls can be seen as
        well from the way out level with it (past the end of the wall too):
        with someone standing at the look point, in by the way out instead."""
        ways = self._ways
        if (
            trip.phase is not TripPhase.TO_RESTROOM
            or trip.npc.location != self.restroom_id
            or not trip.waypoints
            or trip.waypoints[-1] != ways.look_point
        ):
            return None
        return ways.out_lane.level_with(ways.look_point)

    @staticmethod
    def _beyond_route(trip: NPCTrip) -> Point | None:
        """Where ``trip`` goes once its route ends: on the way to its line,
        its place in it (the route ends at the line's foot)."""
        queue = trip.queue
        if trip.phase is not TripPhase.QUEUED or queue is None:
            return None
        index = queue.position_of(trip.npc)
        return None if index is None else queue.spot(index)

    # --- Which way to walk -----------------------------------------------------

    def _arrive(self, trip: NPCTrip, is_reserved: StallFilter) -> None:
        """In at the entry: round the wall to the look point first (the
        stalls cannot be seen before)."""
        trip.waypoints = list(self._ways.way_in)

    def _route_to_door(self, trip: NPCTrip, stall: Stall) -> list[Point]:
        line = stall.queue_line
        assert line is not None
        door = stall.interaction_point
        return self._route_up(trip, line, line.across(door), door)

    def _route_to_line(self, trip: NPCTrip, queue: StallQueue, index: int) -> list[Point]:
        """To the foot of the line: the place itself is walked to from there
        (up the line), wherever it is by then. Cutting in (someone behind),
        up beside the line instead, then into the place."""
        row = queue.line
        across = row.across(queue.spot(index))
        if index + 1 < len(queue):
            across += row.approach_offset
        return self._route_up(trip, row, across, None)

    def _route_up(
        self, trip: NPCTrip, row: QueueLine, across: float, last: Point | None
    ) -> list[Point]:
        """Along ``in_lane`` to the column ``across`` of ``row`` (out from
        in among the lines down a gap first), then up it to ``last``; just
        up it when already in that column. R1d-3c-1.1: come in by the way
        out (the way in was taken), along that to the column instead."""
        here = (trip.npc.position.x, trip.npc.position.y)
        ways = self._ways
        if abs(row.across(here) - across) <= 1:
            return [] if last is None else [last]
        if abs(ways.out_lane.offset(here)) <= 1 and not ways.among_the_lines(here):
            column = ways.out_lane.level_with(row.point(row.along(here), across))
            return self._from_here(here, [column] if last is None else [column, last])
        route: list[Point] = []
        point = here
        if ways.among_the_lines(here):
            gap = self._gap_near(here)
            route += [gap.level_with(here), gap.start]
            point = gap.start
        route.append(ways.in_lane.level_with(point))
        route.append(ways.in_lane.level_with(row.point(row.along(point), across)))
        if last is not None:
            route.append(last)
        return self._from_here(here, route)

    def _exit_route(self, trip: NPCTrip) -> list[Point]:
        """Down a gap beside the lines (from in among them), along
        ``out_lane`` to its start and out."""
        here = (trip.npc.position.x, trip.npc.position.y)
        ways = self._ways
        route: list[Point] = []
        if ways.among_the_lines(here):
            gap = self._gap_near(here)
            route += [gap.level_with(here), gap.start]
        elif abs(ways.out_lane.offset(here)) > 1:
            route.append(ways.out_lane.level_with(here))
        route += [ways.out_lane.start, ways.exit]
        return self._from_here(here, route)

    def _gap_near(self, point: Point) -> Lane:
        """The way down out of the lines from ``point``: the gap it is in,
        or the one beside the line it is in line with."""
        ways = self._ways
        for _, gap in ways.exit_gaps:
            if abs(gap.offset(point)) <= 1:
                return gap
        nearest = min(
            self._queues.values(),
            key=lambda queue: abs(queue.line.across(point) - queue.line.across(queue.line.head)),
        )
        return ways.gap_for(nearest.stall.stall_id)

    @staticmethod
    def _from_here(here: Point, route: list[Point]) -> list[Point]:
        route = _without_repeats(route)
        if route and route[0] == here:
            route.pop(0)
        return route

    # --- In line ----------------------------------------------------------------

    def _step_queued(self, trip: NPCTrip, dt: float, is_reserved: StallFilter) -> None:
        self._fall_in_as_standing(trip)
        self._walk_up_to_the_line(trip)
        super()._step_queued(trip, dt, is_reserved)

    def _walk_up_to_the_line(self, trip: NPCTrip) -> None:
        """R1d-3c-1.1: still more than a place behind its own place (up from
        the line's foot), an NPC walks there like anywhere else (round
        whoever else is in the way, A* if need be). Someone of its own line
        up the same column it stops a place behind instead: the last place,
        and anyone in its line, it meets as someone in line (moving up,
        swapping with a later joiner who got there first)."""
        queue = trip.queue
        if queue is None or trip.waypoints or trip.npc.location != self.restroom_id:
            return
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

    def _fall_in_as_standing(self, trip: NPCTrip) -> None:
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

    # --- Off here --------------------------------------------------------------

    def _rethink_exit(self, trip: NPCTrip) -> None:
        """The exit is one narrow doorway: no other part of it to go for."""

    def _must_wait_to_cross(self, trip: NPCTrip) -> bool:
        """About to step from its line up to the stall door: wait while
        anyone else (the one just out of that stall, say) is still between
        the head of the line and the door. Nobody walks along in front of
        the doors here, so nobody else is coming."""
        stall = trip.stall
        bodies = self._bodies
        if (
            stall is None
            or bodies is None
            or trip.npc.location != self.restroom_id
            or trip.waypoints != [stall.interaction_point]
        ):
            return False
        line = stall.queue_line
        assert line is not None
        if abs(line.across(trip.npc.position) - line.across(stall.interaction_point)) > 1:
            return False
        front = self._ahead_of_the_line(self._queues[stall])
        return any(
            other is not trip
            and other.npc.location == self.restroom_id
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

    def _get_past_a_line(self, trip: NPCTrip) -> None:
        """Off (see the module): A* instead (R1d-3c)."""

    def _get_past_a_blocked_row(self, trip: NPCTrip) -> None:
        """Off (see the module): A* instead (R1d-3c)."""
