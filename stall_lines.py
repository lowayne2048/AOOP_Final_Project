"""The stalls' lines in one restroom and the player in them (RF-3b-2:
from RestroomTraffic).

Each stall has its line (``StallQueue``); NPCs and the player stand in the
same lines. The player joins one only by stepping into the glowing circle at
its next place (R1d-3c-2d), always at the back, and keeps their place while
on its circle, a little beside it for PLAYER_HOLD_S (R1d-3c-2a), or at the
place they left for MOVE_UP_GRACE_S after the one ahead moved up
(R1d-3c-2e). A place counts as taken only once someone stands in it: NPCs
still on their way to a line hold no place the player may not take.
P2-5: the player never cuts in: at a door with NPCs lined up for it, or
one of them on its way in, an unseen wall keeps them out of the doorway, and
standing between its line and the door they are soon shoved aside
(``guards``, no_cutting; across, along the aisle in front of the doors, they
go freely), unless they got there first (``_at_door``).

``StallLines`` keeps the lines and decides who stands where in them; it moves
nobody (RestroomTraffic walks the NPCs, the player walks themselves). It
reads the restroom's trips (a live list it never changes) and tells the
traffic through two callbacks: an NPC turned away from a full line by the
player picks again (``turn_away``), and what NPCs say to the player
(``notify``).
"""

from __future__ import annotations

import math
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass, replace

import pygame

from map_data import Point
from npc import NPC
from npc_trip import NPCTrip, TripPhase
from stall import Availability, Stall
from stall_queue import PLAYER, StallQueue

# R1d-3c-2a: the player stepping out of their line keeps their place this
# long, as long as they stay this far beside it (a shoulder's width more
# than the strip counted as the line).
PLAYER_HOLD_S = 1.0
PLAYER_DRIFT = 25
# R1d-3c-2d: the glowing circle on the floor where the player may line up
# (a line's next place): standing with their centre this near it joins.
PLAYER_SPOT_RADIUS = 14
# R1d-3c-2e: the one ahead moved up: the player may still stand at the
# place they left this long, to step up to the new one.
MOVE_UP_GRACE_S = 3.0
# G4-11 (the user): off their place this long, the one behind says they
# will move up; this long after, they do (back on it before then: kept).
# The player first in line going into its stall leaves it saying nothing.
SAY_AFTER_S, TAKE_AFTER_S = 3.0, 2.0


@dataclass(frozen=True)
class Guard:
    """P2-5: ``stall``'s doorway (``wall``, map px: the closed door's
    place, open or not), which the player may not go into, and the ground in
    front of it (``rect``) on which they cut in ahead of its line; ``away``,
    the way its line runs from the door; ``across``, the way along the
    doors; ``speaker``, who has the place: the line's head, or the one on
    its way in."""

    stall: Stall
    wall: pygame.Rect
    rect: pygame.Rect
    away: tuple[int, int]
    across: tuple[int, int]
    speaker: NPC


class StallLines:
    """The lines of one restroom's stalls, and the player's place in them."""

    def __init__(
        self,
        stalls: Iterable[Stall],
        *,
        restroom_id: str,
        squeeze_cut_ins: bool,
        trips: Sequence[NPCTrip],
        turn_away: Callable[[NPCTrip], None],
        notify: Callable[[str], None],
    ) -> None:
        self._queues = {
            stall: StallQueue(stall, squeeze_cut_ins=squeeze_cut_ins) for stall in stalls
        }
        self._restroom_id = restroom_id
        self._trips = trips
        self._turn_away = turn_away
        self._notify = notify
        self._player_position: Point | None = None
        # R1d-3c-2a: since when the player has stood out of their line (None
        # while in it).
        self._player_out_since: float | None = None
        self._said = False  # G4-11: the one behind has said they will move up
        # G5-3: how often the player has got a place in a line, and lost one
        # (not by going in at its head), for the sounds (frontend3d.sound3d)
        self.joined = 0
        self.lost = 0
        # R1d-3c-2e: where the player's place in line was last frame, and
        # the place they may still stand at since the one ahead moved up
        # (since when). Where, not which: someone squeezing in ahead or going
        # in from there moves nobody.
        self._player_place_was: tuple[StallQueue, Point] | None = None
        self._moved_up_from: tuple[Point, float] | None = None
        # R1d-3c-2e: NPCs in line that have stood at their place (the
        # circle moves on behind someone only once they stand there).
        self._settled: set[NPC] = set()
        # P2-5: the stall whose door the player got to first (first in its
        # line, nobody lined up for it, or out of it): kept, guarded or not,
        # till they step away from its door.
        self._at_door: Stall | None = None

    @property
    def player_position(self) -> Point | None:
        """Where the player was last (None: not in this restroom)."""
        return self._player_position

    def queue_for(self, stall: Stall) -> StallQueue:
        return self._queues[stall]

    @property
    def queues(self) -> tuple[StallQueue, ...]:
        return tuple(self._queues.values())

    def player_place(self) -> tuple[Stall, int] | None:
        """The stall the player is lined up for and their place (0 = next)."""
        for queue in self._queues.values():
            index = queue.position_of(PLAYER)
            if index is not None:
                return queue.stall, index
        return None

    def guards(self, position: Point | None) -> list[Guard]:
        """P2-5 (the user): each stall with NPCs lined up for it, or one of
        them on its way in (its turn), keeps the player out of its doorway,
        and (no_cutting) soon off the ground from its door to just short of
        its line's head (the half place someone squeezing in stands at,
        too); not the player's own line's when they are its head, nor one
        whose door they got to first (``_at_door``) or that they stand
        inside (``position``)."""
        found = []
        for stall in self._queues:
            row = stall.queue_line
            if row is None or stall is self._at_door or (position is not None and stall.is_inside(position)):
                continue
            speaker = self._ahead_at(stall)
            if speaker is not None:
                wall = _doorway(stall, row.direction)
                found.append(Guard(stall, wall, _door_front(row), row.direction, row.side, speaker))
        return found

    def _going_in(self, stall: Stall) -> NPC | None:
        """The NPC on its way into ``stall`` (its turn), if any."""
        return next((trip.npc for trip in self._trips if trip.stall is stall and trip.has_turn), None)

    def _ahead_at(self, stall: Stall) -> NPC | None:
        """P2-5: the NPC on its way into ``stall`` (its turn), or else the
        NPC first in its line (None: nobody, or the player, is)."""
        going_in = self._going_in(stall)
        if going_in is not None:
            return going_in
        head = self._queues[stall].head
        return head if isinstance(head, NPC) else None

    def _door_kept(self, position: Point | None) -> Stall | None:
        """P2-5: the stall at whose door the player stands (inside it, or in
        front of it a body's depth either way) having got there first: they
        were there already, or it is unguarded, or they are first in its
        line, or inside it."""
        if position is None:
            return None
        for stall in self._queues:
            row = stall.queue_line
            if row is None:
                continue
            inside = stall.is_inside(position)
            near = _door_front(row).inflate(2 * PLAYER_SPOT_RADIUS, 2 * PLAYER_SPOT_RADIUS)
            if not (inside or near.collidepoint(position)):
                continue
            if (
                inside
                or stall is self._at_door
                or self._queues[stall].head is PLAYER
                or self._ahead_at(stall) is None
            ):
                return stall
        return None

    def update_player(self, position: Point | None, now: float) -> None:
        """R1d-3c-2d: the player joins a line only by stepping into the
        circle at its next place (player_spots), always at the back, out of
        another line if they were in one. R1d-3c-2e: in it, they stay only
        on their own place's circle (and, MOVE_UP_GRACE_S after the one
        ahead moved up, on the place they left); R1d-3c-2a: a little off
        it, not into another line, they keep their place for PLAYER_HOLD_S.
        Giving it up, the one behind says so before moving up."""
        self._player_position = position
        self._at_door = self._door_kept(position)
        mine = next((queue for queue in self._queues.values() if PLAYER in queue), None)
        if position is None:
            if mine is not None:
                mine.remove(PLAYER)
                self.lost += 1
            self._out_of_line()
            return
        joining = next(
            (
                queue
                for queue in self._queues.values()
                if queue is not mine and self._at_next_place(queue, position)
            ),
            None,
        )
        if joining is not None:
            if mine is not None:
                mine.remove(PLAYER)
            self._out_of_line()
            turned_away = self._last_on_the_way(joining) if joining.is_full else None
            if turned_away is not None:
                joining.remove(turned_away.npc)
                turned_away.queue = None
            joining.join(PLAYER)
            self.joined += 1
            if turned_away is not None:
                self._turn_away(turned_away)
            place = self._next_place_before(joining)
            self._player_place_was = (joining, joining.spot(place))
            return
        if mine is None:
            self._out_of_line()
            return
        index = mine.position_of(PLAYER)
        assert index is not None
        spot = mine.spot(index)
        was = self._player_place_was
        row = mine.line
        if was is not None and was[0] is mine and row.along(spot) < row.along(was[1]):
            self._moved_up_from = (was[1], now)
        self._player_place_was = (mine, spot)
        if math.dist(position, self._place_now(mine, index)) <= PLAYER_SPOT_RADIUS:
            self._player_out_since, self._said = None, False
            return
        stall = mine.stall
        if index == 0 and (stall.is_inside(position) or stall.is_near_interaction_point(position)):
            mine.remove(PLAYER)  # G4-11: going in, nobody says a thing
            self._out_of_line()
            return
        if any(other is not mine and other.lane_contains(position) for other in self._queues.values()):
            self._give_up_place(mine)
            return
        # G4-11 (the user): said after SAY_AFTER_S off it, taken TAKE_AFTER_S after
        if self._player_out_since is None:
            self._player_out_since = now
        out_s = now - self._player_out_since
        if out_s >= SAY_AFTER_S + TAKE_AFTER_S:
            mine.remove(PLAYER)
            self.lost += 1
            self._out_of_line()
        elif out_s >= SAY_AFTER_S and not self._said:
            self._said = True
            members = mine.members
            behind = members[index + 1] if index + 1 < len(members) else None
            if isinstance(behind, NPC):
                self._notify(behind.MOVE_UP_LINE)

    def player_spots(self) -> list[Point]:
        """R1d-3c-2d: where the circles glow (R1d-3c-2e.1: never on someone
        still to move up, _place_now): each line's next place
        (R1d-3c-2e: behind whoever stands in it, the player too, not yet
        behind someone on their way), and in the player's own line their
        place while they do not stand on it. Then, with nobody standing
        behind them, only theirs: the next place is behind it anyway."""
        spots: list[Point] = []
        position = self._player_position
        for queue in self._queues.values():
            index = queue.position_of(PLAYER)
            away = False
            if index is not None:
                spot = self._place_now(queue, index)
                away = position is None or math.dist(position, spot) > PLAYER_SPOT_RADIUS
                if away:
                    spots.append(spot)
            if self._has_room(queue):
                place = self._next_place(queue)
                if not (away and index is not None and place == index + 1):
                    spots.append(self._place_now(queue, place))
        return [spot for spot in spots if not self._on_someone(spot)]

    def player_reserves(self, stall: Stall, position: Point) -> bool:
        """Whether the player, standing at ``position``, holds this stall.

        They do when inside it, when they are next in its line, or when at
        its door with nobody lined up ahead. Standing at the door does not
        get them past NPCs already waiting: the player never cuts in.
        """
        if stall.is_inside(position):
            return True
        if any(trip.stall is stall and trip.has_turn for trip in self._trips):
            # Someone ahead of the player is on their way in.
            return False
        queue = self._queues[stall]
        if queue.head is PLAYER:
            return True
        return len(queue) == 0 and stall.is_near_interaction_point(position)

    def note_who_stands_in_line(self) -> None:
        for trip in self._trips:
            queue = trip.queue
            index = None if queue is None else queue.position_of(trip.npc)
            if queue is None or index is None or trip.phase is not TripPhase.QUEUED:
                self._settled.discard(trip.npc)
            elif any(
                math.dist(trip.npc.position, place) <= PLAYER_SPOT_RADIUS
                for place in (queue.spot(index), self._place_now(queue, index))
            ):
                # At its place, or (R1d-3c-2e.1) a place behind whoever is
                # ahead of it, waiting for them to move up.
                self._settled.add(trip.npc)
        self._settled &= {trip.npc for trip in self._trips}

    def _keeps_player_place(self, position: Point | None, now: float) -> bool:
        queue = next((queue for queue in self._queues.values() if PLAYER in queue), None)
        if queue is None or position is None:
            return False
        if any(other is not queue and other.lane_contains(position) for other in self._queues.values()):
            return False
        if self._player_out_since is None:
            self._player_out_since = now
        if now - self._player_out_since >= PLAYER_HOLD_S:
            return False
        line = queue.line
        beside = replace(line, half_width=line.half_width + PLAYER_DRIFT)
        return beside.strip_contains(position, queue.capacity)

    def _give_up_place(self, queue: StallQueue) -> None:
        """The player leaves ``queue``: whoever is next behind them says
        they will move up (then does, R1d-3c-2a)."""
        index = queue.position_of(PLAYER)
        members = queue.members
        behind = members[index + 1] if index is not None and index + 1 < len(members) else None
        queue.remove(PLAYER)
        self.lost += 1
        self._out_of_line()
        if isinstance(behind, NPC):
            self._notify(behind.MOVE_UP_LINE)

    def _out_of_line(self) -> None:
        self._player_out_since = None
        self._said = False
        self._player_place_was = None
        self._moved_up_from = None

    def _next_place(self, queue: StallQueue) -> int:
        """R1d-3c-2e: the next place of ``queue`` someone may take: behind
        everyone from its head who stands in it (the player, NPCs that
        have stood at their place), ahead of anyone still on their way.
        Someone squeezed in at the front takes no place."""
        place = 0
        for member in queue.members:
            squeezed = place == 0 and queue.squeezed
            if member is not PLAYER and member not in self._settled and not squeezed:
                break
            place += 1
        return place

    def join_point(self, queue: StallQueue) -> Point | None:
        """G4-9: the circle the player steps into to join ``queue`` at its
        back (None: no room in it)."""
        if not self._has_room(queue):
            return None
        return self._place_now(queue, self._next_place(queue))

    def _next_place_before(self, queue: StallQueue) -> int:
        """The player just joined ``queue`` at its back: ahead of anyone
        still on their way to it (R1d-3c-2e: they stood there first)."""
        place = queue.position_of(PLAYER)
        assert place is not None
        members = queue.members
        while (
            place > 0
            and members[place - 1] is not PLAYER
            and members[place - 1] not in self._settled
            and not (place == 1 and queue.squeezed)
        ):
            queue.swap(PLAYER, members[place - 1])
            members = queue.members
            place -= 1
        return place

    def _has_room(self, queue: StallQueue) -> bool:
        """R1d-3c-2e.3 (the user's rule): whether a place of ``queue`` is
        still free to stand in: full of people standing in it (someone
        squeezed in takes none), not of anyone on their way (its circle goes
        only once they stand in it)."""
        if queue.stall.availability is not Availability.AVAILABLE:
            return False
        return self._next_place(queue) - queue.squeezed < queue.capacity

    def _last_on_the_way(self, queue: StallQueue) -> NPCTrip | None:
        """The last of ``queue`` still on their way to it (their place the
        player took first, in a full line)."""
        members = queue.members
        for member in reversed(members[1:] if queue.squeezed else members):
            if member is not PLAYER and member not in self._settled:
                return next((trip for trip in self._trips if trip.npc is member), None)
        return None

    def _at_next_place(self, queue: StallQueue, position: Point) -> bool:
        """Whether ``position`` is in the circle at the next place of
        ``queue``, one the player may join."""
        if not self._has_room(queue):
            return False
        spot = self._place_now(queue, self._next_place(queue))
        return math.dist(position, spot) <= PLAYER_SPOT_RADIUS

    def _place_now(self, queue: StallQueue, index: int) -> Point:
        """R1d-3c-2e.1: where place ``index`` of ``queue`` is as the line
        stands now (its circle, for the player): the place, or further back,
        a place behind whoever is ahead in the line as they stand in it, when
        they are not at their own place yet (they move up a while after the
        line does, R1d-3c-2a); behind the player's own place if theirs."""
        row = queue.line
        spot = queue.spot(index)
        along = row.along(spot)
        if index > 0 and not (index == 1 and queue.squeezed):
            ahead = queue.members[index - 1]
            if ahead is PLAYER:
                along = max(along, row.along(self._place_now(queue, index - 1)) + row.spacing)
            else:
                where = (ahead.position.x, ahead.position.y)
                lags = row.along(where) - row.along(queue.spot(index - 1)) > PLAYER_SPOT_RADIUS
                # R1d-3c-2e.2: in its column, however far back (held up two
                # places back, the last of the line stands past its strip).
                in_its_column = abs(row.across(where) - row.across(row.head)) <= row.half_width
                if ahead.location == self._restroom_id and in_its_column and lags:
                    along = max(along, row.along(where) + row.spacing)
        return row.point(along, row.across(spot))

    def _on_someone(self, spot: Point) -> bool:
        """R1d-3c-2e.1: whether a circle at ``spot`` would lie on an NPC
        (one on their way to it, one still to move up in front of it)."""
        x, y = spot
        for trip in self._trips:
            rect = trip.npc.rect
            if trip.npc.location != self._restroom_id:
                continue
            nearest_x = min(max(x, rect.left), rect.right)
            nearest_y = min(max(y, rect.top), rect.bottom)
            if math.hypot(x - nearest_x, y - nearest_y) < PLAYER_SPOT_RADIUS:
                return True
        return False


def _door_front(row) -> pygame.Rect:
    """P2-5: the ground from the stall front (its thickness in) to half a
    place short of the head of ``row``, as wide as the strip of the line."""
    near = row.along(row.front) - row.front_thickness
    far = row.along(row.head) - row.spacing / 2
    middle = row.across(row.head)
    corners = [row.point(along, middle + side * row.half_width) for along in (near, far) for side in (-1, 1)]
    xs, ys = [x for x, _ in corners], [y for _, y in corners]
    left, top = math.floor(min(xs)), math.floor(min(ys))
    return pygame.Rect(left, top, math.ceil(max(xs)) - left, math.ceil(max(ys)) - top)


def _doorway(stall: Stall, away: tuple[int, int]) -> pygame.Rect:
    """P2-5: where ``stall``'s door stands closed, a pixel more toward the
    aisle (``away``): walking into it the player touches no door."""
    corners = stall.door.corners_at(0)
    xs, ys = [x for x, _ in corners], [y for _, y in corners]
    left, top = math.floor(min(xs)), math.floor(min(ys))
    wall = pygame.Rect(left, top, math.ceil(max(xs)) - left, math.ceil(max(ys)) - top)
    return wall.union(wall.move(away))
