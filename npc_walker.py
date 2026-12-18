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
from random import Random

import pygame

from collision import Bodies
from map_data import Point, is_hallway
from npc import NPC
from stall_queue import PLAYER

# Getting no nearer its goal for this long while blocked by other NPCs, an
# NPC may pass through NPCs (never the player) until it is clear of them:
# the way out of a jam.
PASS_THROUGH_AFTER_S = 1.5
# M5-4b (the user): in the hallway (and on the stairs) of a floor the
# player is not on, nobody looks ahead (no ways round, no slowing behind
# others, no waiting in a crowd): held up this long, one walks on through
# (not at once: as long about it as where the player is).
AWAY_THROUGH_S = 1.0
# 07B-2: getting at least this much nearer the goal counts as progress.
PROGRESS_PX = 8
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
# 07B-2: round someone, an NPC heads back onto its route at the point this
# far ahead of where it stands level with it, instead of cutting across to
# the next route point (Reynolds' path following: seek the path, not the
# next corner).
REJOIN_AHEAD = NPC.SIZE
# 07B-2 (07C-2 again): closer than this gap behind a slower NPC, an NPC
# slows towards that one's pace; within the last few pixels the collision
# stops it. It keeps a share of its own pace, so it still bumps into
# someone standing still and the ways out of a jam still start.
SLOW_DOWN_GAP = 24
SLOW_DOWN_STOP_GAP = 4
SLOW_DOWN_MIN_SHARE = 0.25
# 07B-3a.2: in a restroom an NPC stops this far short of someone standing
# still in its way instead of walking into them (the hallway is wide enough
# to go round).
HOLD_GAP = 8
# Moving slower than this (px/s) counts as standing still.
STILL_SPEED = 1.0
# Less room than this (px) to walk before holding back counts as none (or
# it would creep up by rounding errors without ever counting as held up).
HOLD_MIN_STEP = 0.5
# M5-3c (the user: as people do): in a crowd in the hallway, a classroom or
# on the stairs an NPC with someone right in front of it waits where it is,
# looking for no way round and not passing through anyone: "a crowd" is
# CROWD_COUNT or more within CROWD_REACH ahead (CROWD_HALF_WIDTH to either
# side), or someone in front held up themselves. Once the way in front is
# clear it sets off after a moment of its own (CROWD_REACTION_S, by its id),
# so not everyone at once. Two face to face are not a crowd (they give way).
# Waited CROWD_GIVE_UP_S without getting free, it goes on as before (round,
# or at last through).
CROWD_WAITING = True
CROWD_REACH = 100
CROWD_HALF_WIDTH = 40
CROWD_COUNT = 3
CROWD_FRONT = 6  # "right in front": this close past touching (px)
CROWD_REACTION_S = (0.2, 0.6)
CROWD_GIVE_UP_S = 5.0
CROWD_AGAIN_S = 2.0  # (after giving up: not a waiter again so soon)
# Someone in front walking this fast (px/s, any way) is followed or walked
# round as before, not waited for: only a crowd that stands makes anyone
# wait.
CROWD_FLOWING = 20.0
# Walking at least this part of its speed, not held up: nobody can be
# standing just in front (no need to look; it is held up first).
CROWD_FREE = 0.5
CROWD_LOOK_S = 0.1  # (waiting: how often it looks whether the way is clear)
# M5-3g: only behind one going its way (their headings this close, a cosine):
# one across its way, or coming at it, or with nowhere to go, it goes round
# as before (two streams crossing, each waiting on the other, jammed whole).
CROWD_SAME_WAY = 0.5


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


def _going_my_way(bodies: Bodies, who: object, heading: pygame.Vector2) -> bool:
    """M5-3g: whether ``who`` is heading where ``heading`` goes (to its
    next point; anyone with none, the player too, is not)."""
    walker = None if who is PLAYER else bodies.walker_of(who)
    points = None if walker is None else (getattr(walker, "detour", None) or walker.waypoints)
    if not points:
        return False
    theirs = pygame.Vector2(points[0]) - who.position  # type: ignore[attr-defined]
    return theirs.length_squared() >= 1 and theirs.normalize().dot(heading) >= CROWD_SAME_WAY


def _held_up_by(bodies: Bodies, blocker: object, npc: NPC) -> bool:
    """Whether ``blocker`` is held up by ``npc`` itself."""
    walker = None if blocker is PLAYER else bodies.walker_of(blocker)
    return walker is not None and walker.blocked_by is npc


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


class NPCWalker:
    """Moves one NPC along its route and remembers how that is going."""

    def __init__(self, npc: NPC) -> None:
        self.npc = npc
        # The route still ahead, set by whoever decides where to go.
        self.waypoints: list[Point] = []
        # Task 06C-1: how long the NPC has been stuck, and on whom.
        self.blocked_s = 0.0
        self.blocked_by: object | None = None
        # 07B-2: how long it has got no nearer its goal (by PROGRESS_PX):
        # stuck in a jam, or going round and round without getting past.
        # Time spent held up by the player does not count (07A-2.1).
        self.stuck_s = 0.0
        self._goal: Point | None = None
        self._best_distance = math.inf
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
        # 07B-2: the stretch of route being walked, from ``_leg_start`` to
        # the next route point (``_route`` tells a new route from this one).
        self._route: list[Point] | None = None
        self._leg_start: pygame.Vector2 | None = None
        # How fast and where it moved last frame (for others to see).
        self.velocity = pygame.Vector2()
        # 07B-3a.2: how long it has stood where it is.
        self.still_s = 0.0
        # R1d-3c-2e.3: the way its body keeps facing whichever way it walks
        # (sideways, like a crab), or None to face the way it walks.
        self.faces: tuple[float, float] | None = None
        # M5-3c: waiting in a crowd (how long, this time), till it sets off
        # (after its own moment), and how often and how long at most it has.
        self.crowd_wait_s = 0.0
        self._setting_off_s = 0.0
        self._crowd_again_s = 0.0
        self._reaction_s = Random(f"react {npc.npc_id}").uniform(*CROWD_REACTION_S)
        self._look_s = 0.0
        self._front: tuple[object, float, float] | None = None
        self.crowd_waits = 0
        self.longest_crowd_wait_s = 0.0
        # M5-3c: on its way back to class (gives way, face to face, to one
        # on its way out).
        self.homeward = False

    def record_motion(self, velocity: pygame.Vector2, dt: float) -> None:
        """How fast it moved this frame (for others to see)."""
        self.velocity = velocity
        if velocity.length() < STILL_SPEED:
            self.still_s += dt
        else:
            self.still_s = 0.0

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
        if targets is not self._route:
            # A new route: its first stretch starts here.
            self._route = targets
            self._leg_start = pygame.Vector2(npc.position)
        goal = targets[-1] if targets else None
        if goal != self._goal:
            self._goal = goal
            self._best_distance = math.inf
            self.stuck_s = 0.0
        if self.giving_way_s > 0 and not self.detour:
            # Stepped aside: let them pass first.
            self.giving_way_s = max(0.0, self.giving_way_s - dt)
            return
        if self.rejoining:
            self._drop_passed(targets)
            self.rejoining = False
        away = bodies is not None and bodies.away_from_the_player(npc.location, npc.position)
        if away:
            self.detour.clear()
            self.crowd_wait_s = 0.0
        elif bodies is not None and self._waits_in_a_crowd(targets, bodies, dt):
            return
        if bodies is not None and may_detour and not away:
            self._plan_detour(targets, bodies)
        elif not may_detour:
            self.detour.clear()
        self.since_player_s += dt
        start = npc.position.copy()
        previous = npc.rect
        saved = list(targets)
        saved_detour = list(self.detour)
        budget = (npc.walk_speed if away else self._pace(targets, bodies)) * dt
        if bodies is not None and not is_hallway(npc.location):
            holding, room = self._room_ahead(targets, bodies, budget)
            if holding is not None and room < HOLD_MIN_STEP:
                # Someone standing just ahead: wait here, short of them.
                self._on_blocked(
                    holding, saved, dt, bodies,
                    may_detour=may_detour, may_pass_through=may_pass_through,
                )
                return
            budget = min(budget, room)
        while budget > 0 and (self.detour or targets):
            points = self.detour if self.detour else targets
            budget = npc.walk_towards(points[0], budget)
            if npc.position == pygame.Vector2(points[0]):
                reached = points.pop(0)
                if points is targets:
                    self._leg_start = pygame.Vector2(reached)
                elif not self.detour:
                    # Round them: back onto the route, past what is behind.
                    self._rejoin(targets, bodies)
        if npc.position == start:
            return
        if bodies is None:
            npc.turn_body(npc.position - start if self.faces is None else self.faces, lambda rect: True)
            return

        blocker = bodies.blocker(
            npc, npc.rect, previous, ignore_npcs=self.passing_through
        )
        off_route = bool(saved_detour) and bodies.blocked_by_map(npc.location, npc.rect)
        walled = self._walks_into_wall(previous)
        if blocker is None and not off_route and not walled:
            self._turn_body(npc.position - start, bodies)
            self._moved(bodies)
            # 07B-3a.2: walking a way round is not being stuck.
            if not saved_detour:
                self._track_progress(dt, held=False)
            return
        npc.position.update(start)
        targets[:] = saved
        self.detour[:] = saved_detour
        if off_route or (walled and saved_detour):
            # A way round someone into a wall is given up: back onto the route.
            self.detour.clear()
            self.rejoining = True
        if walled:
            self._on_wall(bodies)
            return
        if blocker is None:
            self._track_progress(dt, held=False)
            return
        if away:
            self._held_away(blocker, saved, dt, bodies, may_pass_through=may_pass_through)
            return
        self._on_blocked(
            blocker, saved, dt, bodies,
            may_detour=may_detour, may_pass_through=may_pass_through,
        )

    def _held_away(
        self, blocker: object, saved: list[Point], dt: float, bodies: Bodies, *, may_pass_through: bool
    ) -> None:
        """M5-4b: held up out of the player's sight: it waits, AWAY_THROUGH_S
        at most, then walks on through (not through the player, nor through
        a line at a door)."""
        if blocker is not self.blocked_by:
            self.blocked_s = 0.0
        self.blocked_s += dt
        self.blocked_by = blocker
        self._track_progress(dt, held=blocker is PLAYER)
        lining_up = _standing_on_the_way_to(
            bodies, blocker, saved[-1] if saved else tuple(self.npc.position)
        ) and not _held_up_by(bodies, blocker, self.npc)
        if (
            blocker is not PLAYER
            and may_pass_through
            and not lining_up
            and self.blocked_s >= AWAY_THROUGH_S
            and not self.passing_through
        ):
            self.passing_through = True
            self.pass_throughs += 1

    def _waits_in_a_crowd(self, targets: list[Point], bodies: Bodies, dt: float) -> bool:
        """M5-3c: whether it stands this frame, waiting in a crowd (see
        CROWD_WAITING)."""
        self._crowd_again_s = max(0.0, self._crowd_again_s - dt)
        npc = self.npc
        points = self.detour if self.detour else targets
        if (
            not CROWD_WAITING
            or self.passing_through
            or not points
            or not is_hallway(npc.location)
            or (self._crowd_again_s > 0 and self.crowd_wait_s == 0)
        ):
            return self._done_waiting()
        if (
            self.crowd_wait_s == 0
            and self.blocked_s == 0
            and self.velocity.length_squared() >= (CROWD_FREE * self.npc.walk_speed) ** 2
        ):
            return False  # (walking freely: nobody stands in front)
        here = pygame.Vector2(npc.position)
        to_point = pygame.Vector2(points[0]) - here
        if to_point.length_squared() < 1:
            return self._done_waiting()
        heading = to_point.normalize()
        if self.crowd_wait_s > 0 and self._look_s > dt:
            # Waiting: it looks again every CROWD_LOOK_S (as seen last).
            self._look_s -= dt
            front = self._front
        else:
            self._look_s = CROWD_LOOK_S
            front = bodies.ahead(npc, heading, NPC.SIZE + CROWD_FRONT)
            if front is not None and bodies.velocity_of(front[0]).length() >= CROWD_FLOWING:
                front = None  # (walking: followed, or walked round)
            if front is not None and not _going_my_way(bodies, front[0], heading):
                front = None  # (M5-3g: across its way: round them, as before)
            self._front = front
        if self.crowd_wait_s > 0:
            if front is None:  # clear in front: off after a moment
                self._setting_off_s += dt
                if self._setting_off_s >= self._reaction_s:
                    return self._done_waiting()
            else:
                self._setting_off_s = 0.0
            self.crowd_wait_s += dt
            self.longest_crowd_wait_s = max(self.longest_crowd_wait_s, self.crowd_wait_s)
            if front is not None and self.crowd_wait_s >= CROWD_GIVE_UP_S:
                self._crowd_again_s = CROWD_AGAIN_S
                self.stuck_s = max(self.stuck_s, PASS_THROUGH_AFTER_S)
                return self._done_waiting()
            self._stand(front[0] if front is not None else self.blocked_by, dt)
            return True
        if front is None:
            return False
        who = front[0]
        if who is PLAYER or _held_up_by(bodies, who, npc):
            return False  # (the player: as before; face to face: they give way)
        theirs = bodies.walker_of(who)
        held = theirs is not None and (theirs.blocked_s > 0 or getattr(theirs, "crowd_wait_s", 0) > 0)
        if not held and bodies.count_ahead(npc, heading, CROWD_REACH, CROWD_HALF_WIDTH) < CROWD_COUNT:
            return False
        self.crowd_waits += 1
        self.crowd_wait_s = dt
        self._setting_off_s = 0.0
        self.detour.clear()
        self._stand(who, dt)
        return True

    def _stand(self, blocker: object | None, dt: float) -> None:
        """Waiting in a crowd: held up (others see it so), not stuck."""
        if blocker is not None and blocker is not self.blocked_by:
            self.blocked_s = 0.0
        self.blocked_by = blocker
        self.blocked_s += dt
        self.restart_progress()

    def _done_waiting(self) -> bool:
        self.crowd_wait_s = 0.0
        self._setting_off_s = 0.0
        return False

    def _room_ahead(
        self, targets: list[Point], bodies: Bodies, budget: float
    ) -> tuple[object | None, float]:
        """Someone standing still in the way on this stretch, and how far
        the NPC may still walk to stop ``HOLD_GAP`` short of them (07B-3a.2);
        (None, inf) when nobody is. Someone beyond the point it is walking
        to (the one ahead of its place in a line, say) is not in the way,
        nor is someone already beside it."""
        points = self.detour if self.detour else targets
        if not points or self.passing_through:
            return None, math.inf
        here = pygame.Vector2(self.npc.position)
        to_point = pygame.Vector2(points[0]) - here
        distance = to_point.length()
        if distance < 1:
            return None, math.inf
        heading = to_point / distance
        found = bodies.ahead(self.npc, heading, NPC.SIZE + HOLD_GAP + budget)
        if found is None:
            return None, math.inf
        who, along, _ = found
        if (
            along < NPC.SIZE
            or distance <= along - NPC.SIZE
            or bodies.velocity_of(who).length() >= STILL_SPEED
        ):
            # Beside it rather than ahead (the step itself is checked), past
            # where it stops, or walking on.
            return None, math.inf
        return who, along - NPC.SIZE - HOLD_GAP

    def _on_blocked(
        self,
        blocker: object,
        saved: list[Point],
        dt: float,
        bodies: Bodies,
        *,
        may_detour: bool,
        may_pass_through: bool,
    ) -> None:
        """Held up by ``blocker`` this frame (walked into them, or stopped
        short of them): how long, by whom, and the ways out."""
        npc = self.npc
        # Behind someone waiting at the same door in the hallway: line up
        # instead of going through them. (M5-2c-1.1: not behind one held up
        # by this one: two who are each in the other's way are no line. The
        # doors of two floors may be at the same point.)
        lining_up = (
            is_hallway(npc.location)
            and _standing_on_the_way_to(bodies, blocker, saved[-1] if saved else tuple(npc.position))
            and not _held_up_by(bodies, blocker, npc)
        )
        if blocker is not self.blocked_by:
            self.blocked_s = 0.0
            self.excused = False
        self.blocked_s += dt
        self.blocked_by = blocker
        if blocker is PLAYER:
            self.since_player_s = 0.0
        self._track_progress(
            dt, held=blocker is PLAYER or held_up_by_player(blocker, bodies)
        )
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
        if self._find_another_way(blocker, bodies, may_detour=may_detour):
            return
        if (
            blocker is not PLAYER
            and may_pass_through
            and not lining_up
            and self.stuck_s >= PASS_THROUGH_AFTER_S
            and not self.passing_through
        ):
            self.passing_through = True
            self.pass_throughs += 1

    def _walks_into_wall(self, previous: pygame.Rect) -> bool:
        """R1d-3c-1.1: whether this step took the body into a wall, a fixture
        or out of the room (from clear of them). Never here: routes are
        trusted; the routing walker (V5) checks."""
        return False

    def _on_wall(self, bodies: Bodies) -> None:
        """R1d-3c-1.1: a step into a wall was taken back; what next (the
        routing walker finds a way round)."""

    def _find_another_way(
        self, blocker: object, bodies: Bodies, *, may_detour: bool
    ) -> bool:
        """R1d-3c: a way round ``blocker`` other than going round it right
        here, taken; True if one was (nothing else to do this frame). None
        here: the routing walker (V5) has one."""
        return False

    def _drop_passed(self, targets: list[Point]) -> None:
        """Drop route points already passed (after going round someone)."""
        position = self.npc.position
        while len(targets) > 1:
            point = pygame.Vector2(targets[0])
            following = pygame.Vector2(targets[1]) - point
            if following.length_squared() == 0 or not self._passed(
                point, following, position
            ):
                return
            targets.pop(0)
            self._leg_start = point

    def _passed(
        self,
        point: pygame.Vector2,
        following: pygame.Vector2,
        position: pygame.Vector2,
    ) -> bool:
        """Whether ``position`` is past the route point ``point``.

        07B-2: going by the stretch that leads to it, not only the one that
        follows it: someone off to the side of a corner but well short of
        it has not passed it (it used to cut across from there).
        """
        past_following = (point - position).dot(following) < -1
        incoming = (
            point - self._leg_start if self._leg_start is not None else None
        )
        if incoming is None or incoming.length_squared() == 0:
            return past_following
        remaining = (point - position).dot(incoming.normalize())
        return remaining <= 1 or (past_following and remaining <= NPC.SIZE)

    def _rejoin(self, targets: list[Point], bodies: Bodies | None) -> None:
        """Round someone: back onto the stretch of route being walked, a
        little ahead, before going on (07B-2). With someone still on the
        way back (a slower NPC being overtaken), keep alongside a little
        longer first."""
        self._drop_passed(targets)
        if self.giving_way_s > 0 or not targets or self._leg_start is None:
            return
        start = self._leg_start
        leg = pygame.Vector2(targets[0]) - start
        length = leg.length()
        if length < 1:
            return
        unit = leg / length
        offset = pygame.Vector2(self.npc.position) - start
        along = offset.dot(unit)
        if (offset - unit * along).length() <= 2:
            return
        ahead = along + REJOIN_AHEAD
        if ahead >= length:
            # Nearly there: straight to the route point.
            return
        point = start + unit * max(0.0, ahead)
        here = pygame.Vector2(self.npc.position)
        if bodies is not None and not bodies.path_clear(self.npc, [here, point]):
            alongside = here + unit * REJOIN_AHEAD
            if along + 2 * REJOIN_AHEAD >= length:
                return
            point = alongside
        self.detour = [(point.x, point.y)]

    def _pace(self, targets: list[Point], bodies: Bodies | None) -> float:
        """How fast to walk this frame: slower close behind a slower NPC.

        Not while passing through a jam, nor while going round someone
        (stepping aside of someone coming the other way or catching up is
        not slowed)."""
        npc = self.npc
        speed = npc.walk_speed
        if bodies is None or self.passing_through or self.detour or not targets:
            return speed
        to_target = pygame.Vector2(targets[0]) - npc.position
        if to_target.length_squared() < 1:
            return speed
        heading = to_target.normalize()
        found = bodies.ahead(npc, heading, NPC.SIZE + SLOW_DOWN_GAP)
        if found is None or found[0] is PLAYER:
            return speed
        blocker, along, _ = found
        their_pace = max(0.0, bodies.velocity_of(blocker).dot(heading))
        if their_pace >= speed:
            return speed
        gap = along - NPC.SIZE
        share = (gap - SLOW_DOWN_STOP_GAP) / (SLOW_DOWN_GAP - SLOW_DOWN_STOP_GAP)
        share = min(1.0, max(0.0, share))
        pace = their_pace + (speed - their_pace) * share
        return max(speed * SLOW_DOWN_MIN_SHARE, pace)

    def restart_progress(self) -> None:
        """A new way planned from here (07B-3a.2): count getting no nearer
        the goal from now on."""
        self._best_distance = math.inf
        self.stuck_s = 0.0

    def _track_progress(self, dt: float, *, held: bool) -> None:
        """Count the time without getting nearer the goal (07B-2)."""
        if self._goal is None:
            return
        distance = self.npc.position.distance_to(self._goal)
        if held or distance < self._best_distance - PROGRESS_PX:
            self._best_distance = distance
            self.stuck_s = 0.0
        else:
            self.stuck_s += dt

    def _turn_body(self, moved: pygame.Vector2, bodies: Bodies) -> None:
        """R1d-3a: a person-shaped body turns to the way it walked, unless
        turned it would be in a wall or newly in someone."""
        npc = self.npc
        if npc.body is None:
            return
        before = npc.rect
        npc.turn_body(
            moved if self.faces is None else self.faces,
            lambda rect: not bodies.blocked_by_map(npc.location, rect)
            and bodies.blocker(npc, rect, before, ignore_npcs=self.passing_through) is None,
        )

    def _moved(self, bodies: Bodies) -> None:
        self.blocked_s = 0.0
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
        if other is None or other.blocked_by is not self.npc:
            return False
        # M5-3c (the user): one on its way back gives way to one on its way
        # out; else the smaller id.
        theirs = getattr(other, "homeward", False)
        if self.homeward != theirs:
            return self.homeward
        return self.npc.npc_id < blocker.npc_id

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
            self._leg_start = pygame.Vector2(targets.pop(0))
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
