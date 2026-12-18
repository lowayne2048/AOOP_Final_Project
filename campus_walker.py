"""How people walk out on the campus (M5-3c, the user).

Nobody works out a way round anyone beforehand: they walk straight on, and
they do run into things. Someone on a route (``waypoints``: the home
building's pupils, campus_plan's fixed routes) stops a moment, steps a
little aside and walks on along it; someone walking about an area
(``wander``) turns a random way, like Brownian motion, now and then
standing a while (chatting, looking on).

Positions are the ground floor's map px (campus_ground's). What a step runs
into is told by ``blocked`` (the campus and the home building) and
``in_the_way`` (whoever else is out there, the player): both given, so this
knows nothing of who else there is. Random numbers are the walker's own.
"""

from __future__ import annotations

import math
from collections.abc import Callable
from random import Random

import pygame

from map_data import Point
from npc import NPC

PX_PER_M = 50
# Run into something on a route: stand this long, then step this far aside.
PAUSE_S = (0.3, 0.8)
STEP_ASIDE_PX = (0.5 * PX_PER_M, 1.2 * PX_PER_M)
# Walking about: each leg this long, and after one, now and then a stand.
LEG_PX = (2.0 * PX_PER_M, 8.0 * PX_PER_M)
STAND_CHANCE = 0.45
STAND_S = (1.5, 6.0)
# Held up on a route this long without getting on (people in its way the
# whole time): it walks on through them (never through the player or a wall).
THROUGH_AFTER_S = 6.0
ARRIVED_PX = 2.0
# Someone ahead walking (or meaning to) within about 60 degrees of its own
# way is followed; walking this fast (px/s), at their pace.
SAME_WAY = 0.5
FOLLOW_SPEED = 20.0
# Slower walking about than walking somewhere.
STROLL = 0.6

Rect = tuple[int, int, int, int]


class CampusWalker:
    """One NPC walking out on the campus."""

    def __init__(
        self,
        npc: NPC,
        rng: Random,
        blocked: Callable[[pygame.Rect], bool],
        in_the_way: Callable[[NPC, pygame.Rect, pygame.Rect], object | None],
        velocity_of: Callable[[NPC], pygame.Vector2] = lambda npc: pygame.Vector2(),
        heading_of: Callable[[NPC], pygame.Vector2] = lambda npc: pygame.Vector2(),
    ) -> None:
        self.npc = npc
        self._velocity_of = velocity_of
        self._heading_of = heading_of
        self._rng = rng
        self._blocked = blocked
        self._in_the_way = in_the_way
        self.waypoints: list[Point] = []
        self.area: pygame.Rect | None = None  # walking about in it (map px)
        self.velocity = pygame.Vector2()
        # Which way it means to walk along its route, held up or not (zero
        # walking about).
        self.heading = pygame.Vector2()
        self.faces: tuple[float, float] | None = None
        self.still_s = 0.0
        self.pause_s = 0.0
        self.held_s = 0.0  # on a route, since it last got on
        self.bumps = 0  # how often it ran into something
        self.passed_through = 0
        self._through = False
        self._best = math.inf
        self._aside: Point | None = None  # the spot it is stepping aside to
        self.following = False  # behind someone walking the same way
        # (As an NPCWalker to those in the building it meets at a door, in
        # the frame it goes in: never held up by them, nor the player.)
        self.blocked_by: object | None = None
        self.since_player_s = math.inf

    @property
    def blocked_s(self) -> float:
        return self.pause_s

    # --- What it does -----------------------------------------------------------

    def follow(self, route: list[Point]) -> None:
        """Walk ``route`` (map px), no longer about an area."""
        self.area = None
        self._aside = None
        self.waypoints = list(route)
        self.pause_s = 0.0
        self._restart()

    def wander(self, area: pygame.Rect) -> None:
        """Walk about ``area`` (map px) from now on."""
        self.area = pygame.Rect(area)
        self.waypoints = []
        self._restart()

    def _restart(self) -> None:
        self.held_s = 0.0
        self._through = False
        self._best = math.inf

    @property
    def wandering(self) -> bool:
        return self.area is not None

    # --- A frame ----------------------------------------------------------------

    def walk(self, dt: float) -> bool:
        """``dt`` s on; True once at the end of its route (never while
        walking about)."""
        before = pygame.Vector2(self.npc.position)
        done = self._step(dt)
        moved = (self.npc.position - before) / dt if dt > 0 else pygame.Vector2()
        self.velocity = moved
        self.still_s = self.still_s + dt if moved.length() < 1.0 else 0.0
        return done

    def _step(self, dt: float) -> bool:
        if self.pause_s > 0:
            self.pause_s -= dt
            if self.area is None and self.waypoints:
                self._held(dt)  # (standing after a bump is being held up)
            return False
        if not self.waypoints:
            if self.area is None:
                return True
            self._next_leg()
            if self.pause_s > 0 or not self.waypoints:
                return False
        target = pygame.Vector2(self.waypoints[0])
        here = pygame.Vector2(self.npc.position)
        offset = target - here
        distance = offset.length()
        if distance <= ARRIVED_PX:
            self.npc.position.update(target)
            if self.waypoints.pop(0) == self._aside:
                self._aside = None  # (aside and back is no getting on)
            else:
                self._restart()
            return not self.waypoints and self.area is None
        speed = self.npc.walk_speed * (STROLL if self.area is not None else 1.0)
        step = min(distance, speed * dt)
        heading = offset / distance
        self.heading = pygame.Vector2() if self.area is not None else self._route_heading(here)
        aside = self._aside is not None and self.waypoints[0] == self._aside
        if not self._move(here + heading * step, heading, turn=not aside):
            self._held(dt)
            return False
        if self.area is None:  # (getting on along its route, aside or not)
            left = pygame.Vector2(self._next_on_route()).distance_to(self.npc.position)
            if left < self._best - 1.0:
                self._best = left
                self.held_s = 0.0
            else:
                self.held_s += dt
        return False

    def _next_on_route(self) -> Point:
        """Where it walks next along its route (past a spot aside)."""
        if self._aside is not None and len(self.waypoints) > 1 and self.waypoints[0] == self._aside:
            return self.waypoints[1]
        return self.waypoints[0]

    def _route_heading(self, here: pygame.Vector2) -> pygame.Vector2:
        """Which way its route goes from ``here`` (not a step aside)."""
        offset = pygame.Vector2(self._next_on_route()) - here
        return offset.normalize() if offset.length_squared() > 1 else pygame.Vector2()

    def _move(self, to: pygame.Vector2, heading: pygame.Vector2, *, turn: bool = True) -> bool:
        """Step to ``to`` (turned along ``heading``; a step aside facing on
        the way it was going) unless something is in the way there."""
        npc = self.npc
        previous = npc.rect
        size = npc.body_size_facing((heading.x, heading.y)) if turn else previous.size
        rect = pygame.Rect((0, 0), size)
        rect.center = (round(to.x), round(to.y))
        if self._blocked(rect) and not self._blocked(previous):
            self._bumped(None)
            return False
        who = self._in_the_way(npc, rect, previous)
        self.following = False
        if who is not None and not (self._through and not isinstance(who, str)):
            if self._walks_ahead(who, heading):
                self.following = True  # (no bump: it keeps behind them)
                if self._velocity_of(who).length() > FOLLOW_SPEED:
                    self.held_s = 0.0  # (getting on: theirs is its pace)
            else:
                self._bumped(who)
            return False
        npc.position.update(to)
        if turn:
            npc.face((heading.x, heading.y))
        return True

    def _walks_ahead(self, who: object, heading: pygame.Vector2) -> bool:
        """On a route, whether ``who`` ahead walks (or means to walk, held
        up themselves: a line out of a door) the same way; then one keeps
        behind them, as anyone would: no way round them is sought."""
        if self.area is not None or isinstance(who, str) or not isinstance(who, NPC):
            return False
        if (pygame.Vector2(who.position) - self.npc.position).dot(heading) <= 0:
            return False  # (beside or behind: not followed)
        velocity = self._velocity_of(who)
        if velocity.length() > FOLLOW_SPEED:
            return velocity.normalize().dot(heading) > SAME_WAY
        return self._heading_of(who).dot(heading) > SAME_WAY

    def _bumped(self, who: object | None) -> None:
        """Run into something (``who``: someone; None: a thing)."""
        self.bumps += 1
        if self.area is not None:  # turn a random way
            self._leg(self._rng.uniform(0.0, 2 * math.pi))
            return
        self.pause_s = self._rng.uniform(*PAUSE_S)
        self._step_aside()

    def _held(self, dt: float) -> None:
        if self.area is not None:
            return
        self.held_s += dt
        if self.held_s >= THROUGH_AFTER_S and not self._through:
            self._through = True  # (never the player: in_the_way says "player")
            self.passed_through += 1

    def _step_aside(self) -> None:
        """A little to the left or right of the way it was going, if there
        is room; then on along the route."""
        if not self.waypoints:
            return
        here = pygame.Vector2(self.npc.position)
        ahead = self._route_heading(here)  # (aside of its route, not of a step aside)
        if ahead.length_squared() < 1e-6:
            return
        side = pygame.Vector2(-ahead.y, ahead.x) * self._rng.uniform(*STEP_ASIDE_PX)
        if self._rng.random() < 0.5:
            side = -side
        if self._aside is not None and self.waypoints[0] == self._aside:
            self.waypoints.pop(0)  # (one spot aside at a time: this one instead)
            self._aside = None
            if not self.waypoints:
                return
        for way in (side, -side):
            spot = here + way
            rect = pygame.Rect((0, 0), self.npc.rect.size)
            rect.center = (round(spot.x), round(spot.y))
            if not self._blocked(rect):
                self._aside = (spot.x, spot.y)
                self.waypoints.insert(0, self._aside)
                return

    def _next_leg(self) -> None:
        """Walking about: stand a while, or off a random way."""
        if self._rng.random() < STAND_CHANCE:
            self.pause_s = self._rng.uniform(*STAND_S)
            return
        self._leg(self._rng.uniform(0.0, 2 * math.pi))

    def _leg(self, angle: float) -> None:
        """Off at ``angle`` for a leg, as far as the area goes."""
        area = self.area
        assert area is not None
        here = pygame.Vector2(self.npc.position)
        way = pygame.Vector2(math.cos(angle), math.sin(angle)) * self._rng.uniform(*LEG_PX)
        x = min(max(here.x + way.x, area.left), area.right)
        y = min(max(here.y + way.y, area.top), area.bottom)
        self.waypoints = [(x, y)]


__all__ = ["CampusWalker", "THROUGH_AFTER_S"]
