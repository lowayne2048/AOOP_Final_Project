"""Finding another way when held up (R1d-3c, V5 only).

An NPC in V5 walks the ways of the user's flow sketch; those stay the way
it would rather go. Held up on them for a while (``REROUTE_AFTER_S``), or
at once when whoever is in the way has stopped there (``STANDING_S``: that
way is shut), it looks for a way round with A* (walk_grid): from where it
stands to a point on its route past them, with walls, fixtures, the stall
doors, everyone standing, the one in its way and the player shut, people
walking costing a little more and the lines people stand in (queue_space)
much more. Then it walks that way and back onto its route. Finding none it
waits, and looks again a moment later (``RETRY_AFTER_S``). It never looks
for a new way every frame.
"""

from __future__ import annotations

import time
from collections.abc import Callable, Iterable

import pygame

from collision import Bodies
from map_data import Point
from npc import NPC
from npc_walker import PROGRESS_PX, STILL_SPEED, NPCWalker
from queue_space import LINE_COST, QueueSpace
from stall_queue import PLAYER
from walk_grid import Obstacles, WalkGrid, clear_sight, find_path, smooth

# Held up this long on its route, an NPC looks for another way.
REROUTE_AFTER_S = 0.5
# Whoever is in the way has stood still this long: that way is shut, look
# for another at once.
STANDING_S = 1.0
# No way found: look again after this long.
RETRY_AFTER_S = 1.0
# Back onto the route this far past whoever is in the way (two bodies).
REJOIN_PAST = 2 * NPC.SIZE
# If that spot is taken, try this much further along, up to the route's end.
REJOIN_STEP = NPC.SIZE
# Spots tried along the route before giving up (each a search).
REJOIN_TRIES = 3
# Someone walking: their place costs this many times more (they will most
# likely have moved on, but better not to head straight at them).
WALKER_COST = 4.0
# Room kept from other people's bodies (px each side): steps round
# differently from the grid.
PEOPLE_MARGIN = 1
# M5-3c (the user): ways round found with A* in the whole game in a frame
# at most (School's SearchBudget); whoever finds none left waits and asks
# again the next frame.
SEARCHES_PER_FRAME = 2


class SearchBudget:
    """How many A* searches are left this frame (shared by every Router of
    a school; a Router without one searches as often as it likes)."""

    def __init__(self, per_frame: int = SEARCHES_PER_FRAME) -> None:
        self.per_frame = per_frame
        self.left = per_frame
        self.refused = 0

    def new_frame(self) -> None:
        self.left = self.per_frame

    def take(self) -> bool:
        if self.left <= 0:
            self.refused += 1
            return False
        self.left -= 1
        return True


# The body of an NPC without a person's body (the plain square).
_SQUARE: tuple[int, int] = (NPC.SIZE, NPC.SIZE)


class Router:
    """Finds ways round people in one restroom for the NPCs walking there."""

    def __init__(self, restroom_id: str, queue_space: QueueSpace) -> None:
        self.restroom_id = restroom_id
        self.queue_space = queue_space
        self.budget: SearchBudget | None = None  # M5-3c
        self._grids: dict[tuple[int, int], WalkGrid] = {}
        # R1d-3c-1.1: walls, fixtures and the bounds of the room (no doors),
        # once its map is known.
        self._walls: Callable[[pygame.Rect], bool] | None = None
        # Each body's grid with nothing laid on it (walls only).
        self._bare: dict[tuple[int, int], Obstacles] = {}
        # How long each search took (s), for measuring.
        self.search_times: list[float] = []

    def prepare(self, people: Iterable[tuple[int, int]], bodies: Bodies) -> None:
        """Work out the grids for these bodies now (a few tens of ms each),
        not in the middle of the break."""
        for body in people:
            self._grid(body, bodies)

    def grid_for(self, npc: NPC, bodies: Bodies) -> WalkGrid | None:
        return self._grid(npc.body or _SQUARE, bodies)

    def _grid(self, body: tuple[int, int], bodies: Bodies) -> WalkGrid | None:
        grid = self._grids.get(body)
        if grid is None:
            game_map = bodies.map_at(self.restroom_id)
            if game_map is None:
                return None
            bounds = game_map.walkable_bounds

            def blocked(rect: pygame.Rect) -> bool:
                return (
                    not bounds.contains(rect)
                    or rect.collidelist(game_map.walls) != -1
                    or rect.collidelist(game_map.fixtures) != -1
                )

            self._walls = blocked
            grid = WalkGrid(bounds, body, [*game_map.walls, *game_map.fixtures])
            self._grids[body] = grid
            self._bare[body] = Obstacles(grid)
        return grid

    def in_a_wall(self, rect: pygame.Rect) -> bool:
        """Whether ``rect`` is in a wall, a fixture or out of the room (False
        while the room's map is not known yet)."""
        return self._walls is not None and self._walls(rect)

    def through_walls(self, npc: NPC, route: list[Point], bodies: Bodies) -> tuple[list[Point], int]:
        """``route`` from where ``npc`` stands, with every straight stretch
        that runs into a wall or fixture replaced by a way round it (A*,
        walls only), and how many were. A stretch with no way round is left
        (the walker will not step into the wall anyway)."""
        grid = self.grid_for(npc, bodies)
        if grid is None:
            return route, 0
        bare = self._bare[npc.body or _SQUARE]
        result: list[Point] = []
        fixed = 0
        here: Point = (npc.position.x, npc.position.y)
        lying: int | None = _lying(npc)
        for point in route:
            if clear_sight(bare, here, point):
                result.append(point)
            else:
                path = find_path(bare, here, point, lying)
                if path is None:
                    result.append(point)
                else:
                    result += smooth(bare, here, path)
                    fixed += 1
            here = point
            lying = None
        return result, fixed

    def obstacles_for(
        self, npc: NPC, blocker: object | None, bodies: Bodies
    ) -> Obstacles | None:
        """Everything in ``npc``'s way right now, laid on its grid."""
        grid = self.grid_for(npc, bodies)
        if grid is None:
            return None
        obstacles = Obstacles(grid)
        game_map = bodies.map_at(self.restroom_id)
        if game_map is not None and game_map.stall_manager is not None:
            for stall in game_map.stall_manager.stalls.values():
                # Doors open into their stalls: the panel's box is enough.
                corners = stall.door.corners
                xs = [x for x, _ in corners]
                ys = [y for _, y in corners]
                obstacles.shut_rect(
                    pygame.Rect(
                        int(min(xs)), int(min(ys)),
                        int(max(xs) - min(xs)) + 1, int(max(ys) - min(ys)) + 1,
                    )
                )
                zone = game_map.occupied_stall_zone(stall)
                if zone is not None:
                    obstacles.shut_rect(zone)
        for rect in self.queue_space.rects():
            obstacles.add_cost(rect, LINE_COST)
        mine = npc.rect
        size = max(grid.sizes[0][0], grid.sizes[0][1])
        player = bodies.player_rect_at(self.restroom_id)
        if player is not None and not player.colliderect(mine):
            obstacles.shut_rect(player.inflate(2 * PEOPLE_MARGIN, 2 * PEOPLE_MARGIN))
        for other in bodies.npcs_at(self.restroom_id):
            if other is npc:
                continue
            rect = other.rect
            if rect.colliderect(mine):
                continue  # being stepped away from
            rect = rect.inflate(2 * PEOPLE_MARGIN, 2 * PEOPLE_MARGIN)
            walking = bodies.velocity_of(other).length() >= STILL_SPEED
            if other is blocker or not walking:
                obstacles.shut_rect(rect)
            else:
                obstacles.add_cost(rect.inflate(size, size), WALKER_COST)
        return obstacles

    def way_to(self, npc: NPC, goal: Point, bodies: Bodies) -> list[Point] | None:
        """R1d-3c-2c: a way for ``npc`` from where it stands to ``goal``,
        round everyone in the way (lines cost more to cross), pulled
        straight; None if there is none."""
        started = time.perf_counter()
        try:
            obstacles = self.obstacles_for(npc, None, bodies)
            if obstacles is None:
                return None
            here = (npc.position.x, npc.position.y)
            path = find_path(obstacles, here, goal, _lying(npc))
            return None if path is None else smooth(obstacles, here, path)
        finally:
            self.search_times.append(time.perf_counter() - started)

    def way_round(
        self,
        npc: NPC,
        route: list[Point],
        blocker: object,
        bodies: Bodies,
        instead: Point | None = None,
    ) -> tuple[list[Point], list[Point]] | None:
        """A way for ``npc`` from where it stands round ``blocker`` and back
        onto ``route`` (the points still ahead), and the rest of the route
        after that; None when there is no way (or nothing to go round).
        ``instead`` (R1d-3c-1.1) is a spot that serves as well as the end of
        the route, for when someone stands there."""
        if not route:
            return None
        if blocker is None:
            return self._back_onto(npc, route, bodies)
        if blocker is PLAYER:
            player = bodies.player_rect_at(self.restroom_id)
            if player is None:
                return None
            blocker_at = pygame.Vector2(player.center)
        else:
            blocker_at = pygame.Vector2(blocker.position)  # type: ignore[attr-defined]
        # Standing where the route ends: nothing to go round, unless another
        # spot will do as well.
        if blocker_at.distance_to(route[-1]) < NPC.SIZE:
            if instead is None or blocker_at.distance_to(instead) < NPC.SIZE:
                return None
            route = [*route[:-1], instead]
        started = time.perf_counter()
        try:
            obstacles = self.obstacles_for(npc, blocker, bodies)
            if obstacles is None:
                return None
            here = (npc.position.x, npc.position.y)
            past = pygame.Vector2(here).distance_to(blocker_at) + REJOIN_PAST
            for _ in range(REJOIN_TRIES):
                rejoin, rest = _along(here, route, past)
                path = find_path(obstacles, here, rejoin, _lying(npc))
                if path is not None:
                    return smooth(obstacles, here, path), rest
                if not rest:
                    return None
                past += REJOIN_STEP
            return None
        finally:
            self.search_times.append(time.perf_counter() - started)


    def _back_onto(
        self, npc: NPC, route: list[Point], bodies: Bodies
    ) -> tuple[list[Point], list[Point]] | None:
        """R1d-3c-1.1: a wall in the way (no one): a way to the next points
        of ``route``, the first one it can reach."""
        started = time.perf_counter()
        try:
            obstacles = self.obstacles_for(npc, None, bodies)
            if obstacles is None:
                return None
            here = (npc.position.x, npc.position.y)
            for index, point in enumerate(route[:REJOIN_TRIES]):
                path = find_path(obstacles, here, point, _lying(npc))
                if path is not None:
                    return smooth(obstacles, here, path), list(route[index + 1:])
            return None
        finally:
            self.search_times.append(time.perf_counter() - started)


def _lying(npc: NPC) -> int:
    """How ``npc``'s body lies now, as walk_grid counts it."""
    return 1 if npc.lies_across else 0


def _along(here: Point, route: list[Point], distance: float) -> tuple[Point, list[Point]]:
    """The point ``distance`` along the way from ``here`` through ``route``
    (its end if the way is shorter), and the route points after it."""
    start = pygame.Vector2(here)
    for index, point in enumerate(route):
        end = pygame.Vector2(point)
        length = start.distance_to(end)
        if length >= distance and length > 0:
            spot = start + (end - start) * (distance / length)
            return (spot.x, spot.y), list(route[index:])
        distance -= length
        start = end
    return route[-1], []


class RoutingWalker(NPCWalker):
    """An NPCWalker that, held up in ``router``'s restroom, finds another
    way (see the module); anywhere else it walks as any other."""

    def __init__(self, npc: NPC, router: Router) -> None:
        # R1d-3c-1.1: a new route is checked for walls before it is walked.
        self._waypoints: list[Point] = []
        self._unchecked = False
        super().__init__(npc)
        self.router = router
        # How many times it found another way, and found none; how many
        # stretches of a new route ran into a wall and were walked round, and
        # how many steps into a wall were taken back.
        self.reroutes = 0
        self.no_way = 0
        self.wall_fixes = 0
        self.wall_stops = 0
        # Seconds before it may look for another way again.
        self._retry_s = 0.0
        # Walking a way it found (until its last point is behind it).
        self._way_end: Point | None = None
        self._walking_route = False
        # Where it goes once its route ends, if anywhere (its place up a
        # line from the line's foot): a way round someone standing at the
        # end of the route may head straight there.
        self.heading_on: Callable[[], Point | None] = lambda: None
        # R1d-3c-1.1: a spot that serves as well as the end of its route, if
        # any (seeing the stalls from the way out when someone stands at the
        # look point): taken when someone stands at the end.
        self.instead_of_end: Callable[[], Point | None] = lambda: None

    @property  # type: ignore[override]
    def waypoints(self) -> list[Point]:
        return self._waypoints

    @waypoints.setter
    def waypoints(self, points: list[Point]) -> None:
        self._waypoints = points
        self._unchecked = True

    def _in_its_room(self) -> bool:
        return self.npc.location == self.router.restroom_id

    def _goes_by_route(self) -> bool:
        """Whether it turns to each stretch before walking it, and getting on
        goes by its route (M4-2: the big map's NPCs everywhere)."""
        return self._in_its_room()

    def walk(self, dt: float, bodies: Bodies | None = None, *, may_detour: bool = True) -> bool:
        self._retry_s = max(0.0, self._retry_s - dt)
        if self._unchecked and bodies is not None and self._in_its_room():
            # A new route (ways drawn for where people are meant to be) from
            # wherever it stands now: round any wall on the way.
            self._unchecked = False
            route, fixed = self.router.through_walls(self.npc, self._waypoints, bodies)
            if fixed:
                self._waypoints[:] = route
                self.wall_fixes += fixed
        if self._way_end is not None and self._way_end not in self.waypoints:
            self._way_end = None
        self._walking_route = True
        if bodies is not None and self._goes_by_route():
            self._face_the_way(bodies)
        try:
            return super().walk(dt, bodies, may_detour=may_detour)
        finally:
            self._walking_route = False

    def _walks_into_wall(self, previous: pygame.Rect) -> bool:
        """In its restroom nobody ever steps into a wall or a fixture, nor out
        of the room (someone already in one may step out)."""
        router = self.router
        return (
            self._in_its_room()
            and router.in_a_wall(self.npc.rect)
            and not router.in_a_wall(previous)
        )

    def _on_wall(self, bodies: Bodies) -> None:
        """A step into a wall taken back: its way from here runs into it; find
        one round it to its next route points (not every frame)."""
        self.wall_stops += 1
        if not self._walking_route or self._retry_s > 0 or not self.waypoints:
            return
        found = self.router.way_round(self.npc, list(self.waypoints), None, bodies)
        self._retry_s = RETRY_AFTER_S
        if found is None:
            self.no_way += 1
            return
        way, rest = found
        self.waypoints[:] = way + rest
        self._leg_start = pygame.Vector2(self.npc.position)
        # The way starts here: none of it is behind (it may first step back).
        self.rejoining = False
        self._way_end = way[-1]
        self.reroutes += 1

    def _face_the_way(self, bodies: Bodies) -> None:
        """In its restroom, turn to the next stretch before stepping (where
        the turned body fits): ways are found and checked for a body lying
        along each stretch (walk_grid), and turning only after a step it
        would bump into the very one it is getting round, or a wall's
        corner, on the first one."""
        if self.detour or not self.waypoints:
            return
        heading = pygame.Vector2(self.waypoints[0]) - self.npc.position
        if heading.length_squared() >= 1:
            self._turn_body(heading, bodies)

    @property
    def on_found_way(self) -> bool:
        """Whether it is walking a way it found round someone."""
        return self._way_end is not None

    def _track_progress(self, dt: float, *, held: bool) -> None:
        """Getting on goes by how far it still has to walk along its route,
        not how near its goal is as the crow flies: a route that first heads
        away from the goal (back along the way in to another line) is not
        getting stuck."""
        route = self._route
        if not self._goes_by_route() or not route:
            super()._track_progress(dt, held=held)
            return
        here = pygame.Vector2(self.npc.position)
        distance = here.distance_to(route[0]) + sum(
            pygame.Vector2(a).distance_to(b) for a, b in zip(route, route[1:])
        )
        if held or distance < self._best_distance - PROGRESS_PX:
            self._best_distance = distance
            self.stuck_s = 0.0
        else:
            self.stuck_s += dt

    def _find_another_way(
        self, blocker: object, bodies: Bodies, *, may_detour: bool
    ) -> bool:
        npc = self.npc
        if (
            not (self._walking_route and may_detour)
            or npc.location != self.router.restroom_id
            or self.passing_through
            or self.detour
            or self.giving_way_s > 0
            or self._retry_s > 0
            or not self.waypoints
        ):
            return False
        shut = blocker is not PLAYER and bodies.still_s_of(blocker) >= STANDING_S
        if self.blocked_s < REROUTE_AFTER_S and not shut:
            return False
        budget = self.router.budget
        if budget is not None and not budget.take():
            return False  # (none left this frame: wait, ask again)
        route = list(self.waypoints)
        after = self.heading_on()
        if after is not None and after != route[-1]:
            route.append(after)
        found = self.router.way_round(npc, route, blocker, bodies, self.instead_of_end())
        if found is None:
            self.no_way += 1
            self._retry_s = RETRY_AFTER_S
            return False
        way, rest = found
        self.waypoints[:] = way + rest
        self._leg_start = pygame.Vector2(npc.position)
        self._way_end = way[-1]
        # Not a fresh start for getting stuck: standing where it is, a way it
        # cannot set off on still ends in passing through (the last resort);
        # walking it shortens what is left of the route, which is getting on.
        self.blocked_s = 0.0
        self.reroutes += 1
        self._retry_s = RETRY_AFTER_S
        return True


__all__ = [
    "REROUTE_AFTER_S",
    "SEARCHES_PER_FRAME",
    "SearchBudget",
    "RETRY_AFTER_S",
    "Router",
    "RoutingWalker",
    "STANDING_S",
]
