"""How an NPC walks among other people (06C, 07A-2.1, 07C-1.1; 07B-1: from
npc_traffic.py).

An ``NPCWalker`` moves one NPC along a list of points without walking into
anyone: seeing someone in its way a few steps ahead it goes round them if
there is room, face to face with another stuck NPC one of them steps aside,
and stuck in a jam of NPCs for long enough it passes through them (never
through the player, and never when the jam is the player's doing). It knows
nothing of restrooms or stalls; the trip decides where to go.
"""

from __future__ import annotations

import math

import pygame

from collision import Bodies
from map_data import Point, is_hallway
from npc import NPC
from stall_queue import PLAYER

# Blocked by other NPCs for this long, an NPC may pass through NPCs (never
# the player) until it is clear of them: the way out of a jam.
PASS_THROUGH_AFTER_S = 1.5
# 07C-1.1: stopped by the player this recently, an NPC still counts as held
# up by them.
PLAYER_HOLD_MEMORY_S = 0.5
# Blocked by the player for this long, an NPC asks them to step aside.
EXCUSE_AFTER_S = 1.0
# Task 06C-3: how far ahead an NPC looks for someone in its way (three
# bodies), how far it moves aside to pass them, and when a way round that
# got blocked is given up for another.
LOOK_AHEAD = 72
DETOUR_OFFSETS = (26, 52)
REPLAN_AFTER_S = 0.4
# Someone moving across an NPC's way at least this fast is let through.
CROSSING_SPEED = 30
# Two NPCs stuck face to face with no way round: after this long one of
# them steps back out of the other's way and waits there this long.
GIVE_WAY_AFTER_S = 0.3
GIVE_WAY_HOLD_S = 0.8


def _standing_on_the_way_to(bodies: Bodies, blocker: object, end: Point) -> bool:
    """Whether ``blocker`` is an NPC standing still on its way to ``end``:
    waiting at that door, or already lined up behind someone who is."""
    if blocker is PLAYER:
        return False
    walker = bodies.walker_of(blocker)
    if walker is None:
        return False
    if walker.waypoints:
        return walker.blocked_s > 0 and walker.waypoints[-1] == end
    return blocker.position == pygame.Vector2(end)


def held_up_by_player(blocker: object, bodies: Bodies) -> bool:
    """Whether ``blocker`` is stuck behind the player, directly or behind
    others who are (07A-2.1). Passing through it would only end up stuck
    on the player too, inside it; better to wait behind it.

    07C-1.1: someone the player stopped a moment ago still counts, so one
    trying to get round the player (and bumping into the one behind it in
    between) does not flicker in and out of it."""
    seen: set[int] = set()
    while blocker is not None and id(blocker) not in seen:
        if blocker is PLAYER:
            return True
        seen.add(id(blocker))
        walker = bodies.walker_of(blocker)
        if walker is None:
            return False
        if walker.since_player_s <= PLAYER_HOLD_MEMORY_S:
            return True
        blocker = walker.blocked_by
    return False


def _drop_passed(targets: list[Point], position: pygame.Vector2) -> None:
    """Drop route points that lie behind ``position``: already past the
    point, along the stretch that follows it (after going round someone)."""
    while len(targets) > 1:
        point = pygame.Vector2(targets[0])
        following = pygame.Vector2(targets[1]) - point
        if following.length_squared() == 0 or (point - position).dot(following) >= -1:
            return
        targets.pop(0)


class NPCWalker:
    """Moves one NPC along its route and remembers how that is going."""

    def __init__(self, npc: NPC) -> None:
        self.npc = npc
        # The route still ahead, set by whoever decides where to go.
        self.waypoints: list[Point] = []
        # Task 06C-1: how long the NPC has been stuck, and on whom.
        self.blocked_s = 0.0
        self.blocked_by: object | None = None
        # 07A-2.1: how long it has been stuck in a jam of NPCs alone; time
        # spent behind someone the player holds up does not count.
        self.jammed_s = 0.0
        # 07C-1.1: seconds since the player last stopped it.
        self.since_player_s = math.inf
        # Passing through other NPCs to get out of a jam.
        self.passing_through = False
        self.pass_throughs = 0
        # Already asked the player to step aside this time.
        self.excused = False
        # Task 06C-3: a way round someone ahead, walked before the route.
        self.detour: list[Point] = []
        # Coming back from a way round: skip route points already passed.
        self.rejoining = False
        # Standing aside to let someone past (seconds left).
        self.giving_way_s = 0.0
        # How fast and where it moved last frame (for others to see).
        self.velocity = pygame.Vector2()

    def walk(
        self,
        dt: float,
        bodies: Bodies | None = None,
        *,
        may_detour: bool = True,
    ) -> bool:
        """Follow the waypoints; True once the last one is reached.

        With ``bodies`` the NPC does not walk into anyone: seeing someone
        in its way a few steps ahead, it goes around them if there is room
        (``may_detour``), and otherwise waits.
        """
        self._follow(self.waypoints, dt, bodies, may_detour=may_detour)
        return not self.waypoints

    def walk_to(
        self,
        point: Point,
        dt: float,
        bodies: Bodies | None = None,
        *,
        may_pass_through: bool = True,
        may_detour: bool = True,
    ) -> bool:
        """Walk towards one point; True once there.

        ``may_pass_through`` False: never get out of a jam by passing
        through NPCs, just wait (moving up in a line).
        """
        targets = [point]
        self._follow(
            targets,
            dt,
            bodies,
            may_pass_through=may_pass_through,
            may_detour=may_detour,
        )
        return not targets

    def _follow(
        self,
        targets: list[Point],
        dt: float,
        bodies: Bodies | None,
        *,
        may_pass_through: bool = True,
        may_detour: bool = True,
    ) -> None:
        npc = self.npc
        if self.giving_way_s > 0 and not self.detour:
            # Stepped aside: let them pass first.
            self.giving_way_s = max(0.0, self.giving_way_s - dt)
            return
        if self.rejoining:
            _drop_passed(targets, npc.position)
            self.rejoining = False
        if bodies is not None and may_detour:
            self._plan_detour(targets, bodies)
        elif not may_detour:
            self.detour.clear()
        self.since_player_s += dt
        start = npc.position.copy()
        previous = npc.rect
        saved = list(targets)
        saved_detour = list(self.detour)
        budget = npc.walk_speed * dt
        while budget > 0 and (self.detour or targets):
            points = self.detour if self.detour else targets
            budget = npc.walk_towards(points[0], budget)
            if npc.position == pygame.Vector2(points[0]):
                points.pop(0)
                if points is self.detour and not self.detour:
                    # Round them: back onto the route, past what is behind.
                    _drop_passed(targets, npc.position)
        if bodies is None or npc.position == start:
            return

        blocker = bodies.blocker(
            npc, npc.rect, previous, ignore_npcs=self.passing_through
        )
        off_route = bool(saved_detour) and bodies.blocked_by_map(npc.location, npc.rect)
        if blocker is None and not off_route:
            self._moved(bodies)
            return
        npc.position.update(start)
        targets[:] = saved
        self.detour[:] = saved_detour
        if off_route:
            self.detour.clear()
            self.rejoining = True
        if blocker is None:
            return
        # Behind someone waiting at the same door in the hallway: line up
        # instead of going through them.
        lining_up = is_hallway(npc.location) and _standing_on_the_way_to(
            bodies, blocker, saved[-1] if saved else tuple(npc.position)
        )
        if blocker is not self.blocked_by:
            self.blocked_s = 0.0
            self.jammed_s = 0.0
            self.excused = False
        self.blocked_s += dt
        self.blocked_by = blocker
        if blocker is PLAYER:
            self.since_player_s = 0.0
        if blocker is PLAYER or held_up_by_player(blocker, bodies):
            self.jammed_s = 0.0
        else:
            self.jammed_s += dt
        if self.detour and self.blocked_s >= REPLAN_AFTER_S:
            # The way round (or aside) filled up: think again.
            self.detour.clear()
            self.rejoining = True
            self.giving_way_s = 0.0
        if (
            may_detour
            and not self.detour
            and self.blocked_s >= GIVE_WAY_AFTER_S
            and self._gives_way_to(blocker, bodies)
        ):
            self._step_aside(blocker, saved[0] if saved else None, bodies)
        if (
            blocker is not PLAYER
            and may_pass_through
            and not lining_up
            and self.jammed_s >= PASS_THROUGH_AFTER_S
            and not self.passing_through
        ):
            self.passing_through = True
            self.pass_throughs += 1

    def _moved(self, bodies: Bodies) -> None:
        self.blocked_s = 0.0
        self.jammed_s = 0.0
        self.blocked_by = None
        self.excused = False
        if self.passing_through and not bodies.overlaps_npc(self.npc):
            self.passing_through = False

    def _gives_way_to(self, blocker: object, bodies: Bodies) -> bool:
        """Face to face with another NPC that is stuck on this one, the one
        with the smaller id steps aside (so exactly one of them does)."""
        if blocker is PLAYER:
            return False
        other = bodies.walker_of(blocker)
        return (
            other is not None
            and other.blocked_by is self.npc
            and self.npc.npc_id < blocker.npc_id
        )

    def _step_aside(
        self, blocker: object, target: Point | None, bodies: Bodies
    ) -> None:
        """Back off to a free spot off the other's way, then wait there."""
        if target is None:
            return
        npc = self.npc
        position = pygame.Vector2(npc.position)
        to_target = pygame.Vector2(target) - position
        if to_target.length_squared() == 0:
            return
        heading = to_target.normalize()
        right = pygame.Vector2(-heading.y, heading.x)
        other = pygame.Vector2(blocker.position)
        for back in (0, NPC.SIZE, 2 * NPC.SIZE, 3 * NPC.SIZE):
            for offset in DETOUR_OFFSETS:
                for side in (1, -1):
                    behind = position - heading * back
                    spot = behind + right * side * offset
                    # Clear of the line the other one walks along.
                    if abs((spot - other).dot(right)) < NPC.SIZE:
                        continue
                    # Straight back first, then aside.
                    path = [position, behind, spot] if back else [position, spot]
                    if bodies.path_clear(npc, path):
                        self.detour = [tuple(point) for point in path[1:]]
                        self.rejoining = True
                        self.giving_way_s = GIVE_WAY_HOLD_S
                        return

    def _plan_detour(self, targets: list[Point], bodies: Bodies) -> None:
        """Seeing someone in the way a few steps ahead, pick a way round.

        Someone coming the other way: both keep to their own right, so they
        never pick the same side. Someone standing or slower: whichever side
        has room, nearest first. Someone crossing, or waiting at the same
        door: no way round, wait for them.
        """
        npc = self.npc
        position = pygame.Vector2(npc.position)
        # Route points already reached (it stopped right on one) are done.
        while len(targets) > 1 and position.distance_to(targets[0]) < 1:
            targets.pop(0)
        if self.detour or not targets:
            return
        to_target = pygame.Vector2(targets[0]) - position
        distance = to_target.length()
        if distance < 1:
            return
        heading = to_target / distance
        right = pygame.Vector2(-heading.y, heading.x)
        found = bodies.ahead(npc, heading, min(LOOK_AHEAD, distance + NPC.SIZE))
        if found is None:
            return
        blocker, along, lateral = found
        if _standing_on_the_way_to(bodies, blocker, targets[-1]):
            return
        target_point = heading * distance
        # Standing where this NPC is going: nothing to go round. (A corner
        # on the way only counts if they stand right on it.)
        near = NPC.SIZE if len(targets) == 1 else NPC.SIZE / 2
        if (heading * along + right * lateral).distance_to(target_point) < near:
            return
        velocity = bodies.velocity_of(blocker)
        along_speed = velocity.dot(heading)
        if abs(velocity.dot(right)) > CROSSING_SPEED and along_speed > -CROSSING_SPEED:
            return
        if along_speed >= npc.walk_speed * 0.8:
            return
        if along_speed < -CROSSING_SPEED:
            # Coming the other way: keep right.
            order = [(1, offset) for offset in DETOUR_OFFSETS]
            order += [(-1, offset) for offset in DETOUR_OFFSETS]
        else:
            first = -1 if lateral > 2 else 1
            order = [
                (side, offset)
                for offset in DETOUR_OFFSETS
                for side in (first, -first)
            ]
        for side, offset in order:
            shift = right * (lateral + side * offset)
            beside = position + heading * max(0.0, along - NPC.SIZE) + shift
            past = position + heading * (along + NPC.SIZE + 4) + shift
            if bodies.path_clear(npc, [position, beside, past], ignore=blocker):
                self.detour = [tuple(beside), tuple(past)]
                return
