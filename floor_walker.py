"""How an NPC of the big map walks (M4-2): a RoutingWalker in its restroom,
and outside it one that never steps into a wall, a desk or an open door
either. Held up there it does not look for a way with A*: it asks for
another route (``other_route``: out by the other door, round by another
aisle, floor_journey) and otherwise goes round people as any NPCWalker.
"""

from __future__ import annotations

from collections.abc import Callable

import pygame

from classroom_ways import FloorGround
from collision import Bodies
from map_data import Point
from npc import NPC
from routing_walker import REROUTE_AFTER_S, RETRY_AFTER_S, STANDING_S, Router, RoutingWalker
from stall_queue import PLAYER


class FloorWalker(RoutingWalker):
    def __init__(self, npc: NPC, router: Router, ground: FloorGround) -> None:
        super().__init__(npc, router)
        self._ground = ground
        # A route from where it stands to where it is going that keeps clear
        # of whoever stands in the way (the one given too), or None.
        self.other_route: Callable[[object | None], list[Point] | None] = lambda blocker: None

    def stand_on(self, ground: FloorGround) -> None:
        """M5-1: on another floor now."""
        self._ground = ground

    def _goes_by_route(self) -> bool:
        return True

    def _outside(self) -> bool:
        return not self._in_its_room()

    def wait(self) -> None:
        """Stand this frame, waiting its turn: not held up by anyone."""
        self.blocked_s = 0.0
        self.blocked_by = None
        self.restart_progress()

    def _walks_into_wall(self, previous: pygame.Rect) -> bool:
        if self._outside():
            return self._ground.blocks(self.npc.rect) and not self._ground.blocks(previous)
        return super()._walks_into_wall(previous)

    def _on_wall(self, bodies: Bodies) -> None:
        if not self._outside():
            super()._on_wall(bodies)
            return
        self.wall_stops += 1
        if self._retry_s <= 0:
            self._take_other_route(None)

    def _find_another_way(self, blocker: object, bodies: Bodies, *, may_detour: bool) -> bool:
        if not self._outside():
            return super()._find_another_way(blocker, bodies, may_detour=may_detour)
        standing = blocker is PLAYER or bodies.still_s_of(blocker) >= STANDING_S
        if (
            not standing
            or self.blocked_s < REROUTE_AFTER_S
            or self._retry_s > 0
            or self.detour
            or self.passing_through
            or self.giving_way_s > 0
        ):
            return False
        return self._take_other_route(blocker)

    def _take_other_route(self, blocker: object | None) -> bool:
        self._retry_s = RETRY_AFTER_S
        route = self.other_route(blocker)
        if not route or route == self.waypoints:
            self.no_way += 1
            return False
        self.waypoints[:] = route
        self._leg_start = pygame.Vector2(self.npc.position)
        self.rejoining = False
        self.blocked_s = 0.0
        self.reroutes += 1
        return True
