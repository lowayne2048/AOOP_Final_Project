"""The ways NPCs walk in one restroom (RF-3b-1: from RestroomTraffic).

V5 (R1d-3b, the user's flow sketch docs/art_references/V5動線圖.jpg): in
round the wall to the look point, along under the tails of the lines to
one's own and up it, out of a stall down beside one's own line (between it
and the next), along the bottom of the room and out. Nobody walks along in
front of the stall doors. Everything is read from the restroom's layout
(``TailJoinLayout``) and its lines, never from fixed numbers, and compared
by projections (``along``, ``across``), so a restroom may face any way.

``RestroomRoutes`` only plans: it says which points to walk through and
never moves anyone (that is the walkers'), nor decides where anyone goes
(that is RestroomTraffic's).
"""

from __future__ import annotations

from collections.abc import Sequence

from collision import Bodies
from map_data import Point
from npc import NPC
from restroom_layout import Lane, QueueLine, TailJoinLayout
from routing_walker import Router
from stall import Stall
from stall_queue import StallQueue


def without_repeats(points: list[Point]) -> list[Point]:
    result: list[Point] = []
    for point in points:
        if not result or result[-1] != point:
            result.append(point)
    return result


class RestroomRoutes:
    """Routes through one restroom with a TailJoinLayout.

    ``queues`` are its stalls' lines (only read: where they are),
    ``router`` finds a way round people standing (A*, R1d-3c) and
    ``widest`` is the widest person's shoulders (px).
    """

    def __init__(
        self,
        ways: TailJoinLayout,
        queues: Sequence[StallQueue],
        router: Router,
        widest: float,
    ) -> None:
        self.ways = ways
        self._queues = tuple(queues)
        self._router = router
        self._widest = widest

    def way_in(self) -> list[Point]:
        """In at the entry: round the wall to the look point first (the
        stalls cannot be seen before)."""
        return list(self.ways.way_in)

    def to_line(
        self, npc: NPC, queue: StallQueue, index: int, bodies: Bodies | None
    ) -> list[Point]:
        """To the foot of the line: the place itself is walked to from there
        (up the line), wherever it is by then. Cutting in (someone behind),
        up beside the line instead, then into the place. R1d-3c-2c: from in
        among the lines (changing its mind on the way to a door), straight
        back to its place behind the last one, not down to the way in first:
        round people standing and behind any line in the way (A*: going
        through one costs far more)."""
        row = queue.line
        spot = queue.spot(index)
        across = row.across(spot)
        if index + 1 < len(queue):
            across += row.approach_offset
        here = (npc.position.x, npc.position.y)
        if self.ways.among_the_lines(here) and bodies is not None:
            way = self._router.way_to(npc, row.point(row.along(spot), across), bodies)
            if way is not None:
                return way
        return self.up(here, row, across, None)

    def to_door(self, here: Point, stall: Stall) -> list[Point]:
        line = stall.queue_line
        assert line is not None
        door = stall.interaction_point
        return self.up(here, line, line.across(door), door)

    def out(self, here: Point) -> list[Point]:
        """Down a gap beside the lines (from in among them), along
        ``out_lane`` to its start and out."""
        ways = self.ways
        route: list[Point] = []
        if ways.among_the_lines(here):
            gap = self._gap_near(here)
            route += [gap.level_with(here), *ways.down(gap)]
        elif abs(ways.out_lane.offset(here)) > 1:
            route.append(ways.out_lane.level_with(here))
        route += [ways.out_lane.start, ways.exit]
        return self._from_here(here, route)

    def along_the_doors(self, here: Point, stall: Stall, other: Stall) -> list[Point]:
        """From the door of ``stall`` to that of ``other``: along halfway
        between the doors and the heads of the lines."""
        row = stall.queue_line
        assert row is not None
        door = other.interaction_point
        between = (row.along(stall.interaction_point) + row.along(row.head)) / 2
        return self._from_here(
            here,
            [
                row.point(between, row.across(here)),
                row.point(between, row.across(door)),
                door,
            ],
        )

    def just_out_of(self, row: QueueLine, door: Point) -> Point:
        """Level with ``door``, just out of its doorway: a body there clear
        of the stall front facing either way."""
        return row.point(row.along(row.front) + self._widest / 2 + 1, row.across(door))

    def up(
        self, here: Point, row: QueueLine, across: float, last: Point | None
    ) -> list[Point]:
        """Along ``in_lane`` to the column ``across`` of ``row`` (out from
        in among the lines down a gap first), then up it to ``last``; just
        up it when already in that column. R1d-3c-1.1: come in by the way
        out (the way in was taken), along that to the column instead."""
        ways = self.ways
        if abs(row.across(here) - across) <= 1:
            return [] if last is None else [last]
        if abs(ways.out_lane.offset(here)) <= 1 and not ways.among_the_lines(here):
            column = ways.up_to(row.point(row.along(here), across), ways.out_lane)
            return self._from_here(here, [*column] if last is None else [*column, last])
        route: list[Point] = []
        point = here
        if ways.among_the_lines(here):
            gap = self._gap_near(here)
            route += [gap.level_with(here), *ways.down(gap)]
            point = route[-1]
        route.append(ways.in_lane.level_with(point))
        route += ways.up_to(row.point(row.along(point), across), ways.in_lane)
        if last is not None:
            route.append(last)
        return self._from_here(here, route)

    def _gap_near(self, point: Point) -> Lane:
        """The way down out of the lines from ``point``: the gap it is in,
        or the one beside the line it is in line with."""
        ways = self.ways
        for _, gap in ways.exit_gaps:
            if abs(gap.offset(point)) <= 1:
                return gap
        nearest = min(
            self._queues,
            key=lambda queue: abs(queue.line.across(point) - queue.line.across(queue.line.head)),
        )
        return ways.gap_for(nearest.stall.stall_id)

    @staticmethod
    def _from_here(here: Point, route: list[Point]) -> list[Point]:
        route = without_repeats(route)
        if route and route[0] == here:
            route.pop(0)
        return route
