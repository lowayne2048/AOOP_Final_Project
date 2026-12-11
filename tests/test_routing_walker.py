"""R1d-3c: held up in V5, an NPC finds another way with A* (routing_walker):
only after being held up for a while or at once when the way is shut by
someone standing there, never every frame; back onto its route after."""

from collections import defaultdict

import pygame
import pytest

from collision import Bodies
from game_map import GameMap
from layout_prototypes import BODIES, LAYOUTS_BY_NAME
from map_data import HALLWAY_MAPS, HOME_FLOOR, hallway_id
from map_renderer import MapRenderer
from npc import MaleNormalStudent
from npc_walker import NPCWalker
from queue_space import QueueSpace
from restroom_traffic import RestroomTraffic
from queue_space import LINE_COST
from routing_walker import (
    REROUTE_AFTER_S,
    RETRY_AFTER_S,
    STANDING_S,
    WALKER_COST,
    Router,
    RoutingWalker,
)
from scenes import SceneManager
from stall_manager import StallManager
from tail_join_traffic import TailJoinTraffic

V5 = LAYOUTS_BY_NAME["V5"]
ROOM = V5.room_id
FRAME = 1 / 60
WAYS = V5.map.npc_layout


@pytest.fixture(autouse=True)
def initialize_pygame() -> None:
    pygame.init()


@pytest.fixture
def no_look_ahead(monkeypatch):
    """The walker's own way round someone a few steps ahead (06C-3) off, so
    only A* gets anyone round."""
    monkeypatch.setattr(NPCWalker, "_plan_detour", lambda self, targets, bodies: None)


class _Room:
    """V5 with NPCs walking by RoutingWalker and, if given, the player
    standing with their centre at ``player``."""

    def __init__(self, player=None) -> None:
        self.stalls = StallManager.from_map_data(V5.map)
        self.maps = {
            ROOM: GameMap(V5.map, self.stalls),
            hallway_id(HOME_FLOOR): GameMap(HALLWAY_MAPS[HOME_FLOOR]),
        }
        self.router = Router(ROOM, QueueSpace([]))
        self.walkers: dict = {}
        self.player = None
        if player is not None:
            self.player = pygame.Rect(0, 0, 24, 24)
            self.player.center = player

    def npc(self, number: int, at, route=()) -> RoutingWalker:
        npc = MaleNormalStudent(f"{ROOM}-npc-{number}", f"N{number}", walk_speed=140)
        npc.set_body(BODIES["male"])
        npc.place(ROOM, at)
        walker = RoutingWalker(npc, self.router)
        walker.waypoints = list(route)
        self.walkers[npc] = walker
        return walker

    def bodies(self) -> Bodies:
        player = self.player
        return Bodies(
            self.walkers.keys(),
            ROOM if player is not None else None,
            (lambda: player) if player is not None else None,
            self.walkers.get,
            self.maps,
        )

    def run(self, walker: RoutingWalker, seconds: float, *, others=()) -> bool:
        for _ in range(round(seconds / FRAME)):
            bodies = self.bodies()
            for other in others:
                other.walk(FRAME, bodies)
            if walker.walk(FRAME, bodies):
                return True
            for who in self.walkers.values():
                who.record_motion(pygame.Vector2(), FRAME)
        return False


def _overlaps(rect, walker) -> bool:
    return walker.npc.rect.colliderect(rect)


# --- When it looks for another way --------------------------------------------------------


def test_held_up_by_the_player_it_finds_a_way_round_after_a_while(no_look_ahead) -> None:
    room = _Room(player=(480, 500))
    walker = room.npc(1, (420, 500), [(560, 500)])
    room.run(walker, REROUTE_AFTER_S - 0.1)
    assert walker.reroutes == 0
    assert walker.blocked_by is not None
    reached = room.run(walker, 4.0)
    assert reached
    assert walker.reroutes >= 1
    assert walker.pass_throughs == 0


def test_without_a_star_it_stays_held_up(no_look_ahead, monkeypatch) -> None:
    monkeypatch.setattr(
        RoutingWalker, "_find_another_way", lambda self, blocker, bodies, *, may_detour: False
    )
    room = _Room(player=(480, 500))
    walker = room.npc(1, (420, 500), [(560, 500)])
    assert not room.run(walker, 4.0)


def test_the_way_found_keeps_clear_of_the_player_and_rejoins_the_route(no_look_ahead) -> None:
    room = _Room(player=(480, 500))
    walker = room.npc(1, (420, 500), [(560, 500), (560, 300)])
    for _ in range(round(2.0 / FRAME)):
        walker.walk(FRAME, room.bodies())
        assert not _overlaps(room.player, walker)
        if walker.reroutes:
            break
    assert walker.reroutes == 1
    assert walker.on_found_way
    assert walker.waypoints[-1] == (560, 300)
    assert room.run(walker, 6.0)


def _frames_blocked_before_rerouting(room, walker, limit_s=1.5):
    """How many frames ``walker`` was held up before it found another way
    (None if it did not within ``limit_s``)."""
    blocked = 0
    for _ in range(round(limit_s / FRAME)):
        walker.walk(FRAME, room.bodies())
        if walker.reroutes:
            return blocked
        if walker.blocked_by is not None:
            blocked += 1
    return None


def test_someone_standing_in_the_way_shuts_it_at_once(no_look_ahead) -> None:
    room = _Room()
    stander = room.npc(2, (480, 500))
    stander.still_s = STANDING_S + 1
    walker = room.npc(1, (420, 500), [(560, 500)])
    assert _frames_blocked_before_rerouting(room, walker) <= 1


def test_someone_who_only_just_stopped_is_waited_for_a_while_first(no_look_ahead) -> None:
    room = _Room()
    stander = room.npc(2, (480, 500))
    stander.still_s = 0.0
    walker = room.npc(1, (420, 500), [(560, 500)])
    frames = _frames_blocked_before_rerouting(room, walker)
    assert frames is not None
    assert frames * FRAME >= REROUTE_AFTER_S - FRAME


def test_finding_no_way_it_waits_and_looks_again_a_moment_later(no_look_ahead, monkeypatch) -> None:
    calls = []
    monkeypatch.setattr(
        Router, "way_round", lambda self, npc, route, blocker, bodies, instead=None: calls.append(1)
    )
    room = _Room(player=(480, 500))
    walker = room.npc(1, (420, 500), [(560, 500)])
    seconds = 3.2
    room.run(walker, seconds)
    expected = int((seconds - REROUTE_AFTER_S) / RETRY_AFTER_S) + 1
    assert len(calls) == expected == walker.no_way
    assert walker.pass_throughs == 0


def test_where_it_goes_after_its_route_is_headed_for_instead(no_look_ahead) -> None:
    # The route ends at the foot of a line where the player stands; its place
    # is up the line: a way round heads straight for that.
    foot = (496.0, 500.0)
    place = (496.0, 362.0)
    room = _Room(player=foot)
    walker = room.npc(1, (420, 500), [foot])
    walker.heading_on = lambda: place
    room.run(walker, 3.0)
    assert walker.reroutes == 1
    assert walker.npc.position.distance_to(place) < 1


def test_with_someone_at_the_end_another_spot_as_good_is_headed_for(no_look_ahead) -> None:
    # R1d-3c-1.1: the look point taken, the stalls are seen from the way out.
    end = (386.0, 500.0)
    other = (386.0, 466.0)
    room = _Room(player=(380, 500))
    walker = room.npc(1, (343, 500), [end])
    walker.instead_of_end = lambda: other
    assert room.run(walker, 3.0)
    assert walker.reroutes == 1
    assert walker.npc.position == pygame.Vector2(other)


def test_with_nowhere_to_head_on_it_waits_at_the_end_of_its_route(no_look_ahead) -> None:
    foot = (496.0, 500.0)
    room = _Room(player=foot)
    walker = room.npc(1, (420, 500), [foot])
    room.run(walker, 3.0)
    assert walker.reroutes == 0


def test_on_a_way_found_it_turns_before_stepping_so_it_gets_round() -> None:
    # R1d-3c-1: someone coming up a gap, an NPC going down it stepped aside
    # to the left; the way found sets off to the lower left, past the other's
    # shoulder, which only a body already turned along it clears.
    room = _Room()
    coming = room.npc(2, (404, 412))
    walker = room.npc(1, (385, 399), [(378, 402), (378, 442), (404, 466)])
    walker._way_end = (378, 442)
    start = pygame.Vector2(walker.npc.position)
    for _ in range(10):
        walker.walk(FRAME, room.bodies())
    assert walker.npc.position.distance_to(start) > 5
    assert walker.blocked_by is None
    assert not walker.npc.rect.colliderect(coming.npc.rect)


def test_a_way_it_cannot_set_off_on_still_ends_in_passing_through(no_look_ahead, monkeypatch) -> None:
    # A way found that is no good (straight into the one in the way): it may
    # look again and again, but standing there it is stuck all the same.
    room = _Room()
    stander = room.npc(2, (480, 500))
    stander.still_s = STANDING_S + 1
    walker = room.npc(1, (440, 500), [(560, 500)])
    monkeypatch.setattr(
        Router, "way_round", lambda self, npc, route, blocker, bodies, instead=None: ([(480.0, 500.0)], [(560, 500)])
    )
    room.run(walker, 4.0)
    assert walker.reroutes >= 2
    assert walker.pass_throughs >= 1


# --- Never into a wall (R1d-3c-1.1) ---------------------------------------------------------

# Straight down from above the screen wall in front of the stalls to below it.
_OVER_THE_SCREEN = ((300, 420), [(300, 470)])


def _walk_watching_walls(monkeypatch=None, *, check=True) -> tuple[RoutingWalker, bool, int]:
    """An NPC sent straight through the screen wall: the walker, whether it
    got there, and how many frames its body was in a wall."""
    if not check:
        monkeypatch.setattr(Router, "through_walls", lambda self, npc, route, bodies: (route, 0))
    room = _Room()
    at, route = _OVER_THE_SCREEN
    walker = room.npc(1, at, route)
    room.router.prepare([walker.npc.body], room.bodies())
    in_wall = 0
    for _ in range(round(10 / FRAME)):
        if walker.walk(FRAME, room.bodies()):
            return walker, True, in_wall
        in_wall += room.router.in_a_wall(walker.npc.rect)
    return walker, False, in_wall


def test_a_route_through_a_wall_is_walked_round_it_from_the_start() -> None:
    walker, arrived, in_wall = _walk_watching_walls()
    assert arrived and in_wall == 0
    assert walker.wall_fixes == 1
    assert walker.wall_stops == 0


def test_unchecked_it_stops_at_the_wall_and_finds_a_way_round(monkeypatch) -> None:
    walker, arrived, in_wall = _walk_watching_walls(monkeypatch, check=False)
    assert in_wall == 0
    assert walker.wall_stops >= 1
    assert arrived and walker.reroutes >= 1


def test_without_the_guard_it_would_walk_through_the_wall(monkeypatch) -> None:
    monkeypatch.setattr(RoutingWalker, "_walks_into_wall", lambda self, previous: False)
    _, _, in_wall = _walk_watching_walls(monkeypatch, check=False)
    assert in_wall > 0


def test_stopped_at_a_wall_without_looking_for_a_way_it_stays_there(monkeypatch) -> None:
    monkeypatch.setattr(RoutingWalker, "_on_wall", lambda self, bodies: None)
    _, arrived, in_wall = _walk_watching_walls(monkeypatch, check=False)
    assert in_wall == 0 and not arrived


# In the way in, beside the end of the wall along the bottom, lying across
# (turned walking down to get round someone): up and to the right the wall's
# corner is in the way of a body lying either way. (M1b.1: the entrance is
# 5 px further left than it was, and so is all here.)
_BY_THE_DOORWAY = (338.21, 521.17)


def _in_the_doorway(room: _Room, route) -> RoutingWalker:
    walker = room.npc(1, _BY_THE_DOORWAY)
    walker.npc.turn_body(pygame.Vector2(1, 0), lambda rect: True)
    assert walker.npc.lies_across
    room.router.prepare([walker.npc.body], room.bodies())
    walker.waypoints = list(route)
    walker._unchecked = False  # as a way back onto its route is (07B-2)
    return walker


@pytest.mark.parametrize("going_round", [False, True])
def test_a_way_round_a_wall_that_first_steps_back_is_walked_from_its_start(going_round) -> None:
    # R1d-3c-1.1: the first point, a step back to the left, was taken as
    # passed; it walked into the corner again and again, for good. Going
    # round someone into the wall, it gives that up for the way found too.
    room = _Room()
    walker = _in_the_doorway(room, [(361, 502), (381, 500)])
    if going_round:
        walker.detour[:] = [(345.0, 521.0)]
    assert room.run(walker, 3.0)
    assert walker.wall_stops <= 2


def test_stopped_by_a_wall_it_takes_nothing_on_its_route_as_passed() -> None:
    room = _Room()
    into_the_corner = (345.0, 521.0)
    walker = _in_the_doorway(room, [into_the_corner, (295, 521)])
    walker._retry_s = 0.5
    for _ in range(3):
        walker.walk(FRAME, room.bodies())
    assert walker.wall_stops >= 1
    assert walker.waypoints[0] == into_the_corner


# --- What is in the way ---------------------------------------------------------------------


def _cost_at(obstacles, point) -> float:
    column, row = obstacles.grid.cell_of(point)
    return obstacles.cost[row * obstacles.grid.columns + column]


def _shut_at(obstacles, point) -> bool:
    column, row = obstacles.grid.cell_of(point)
    index = row * obstacles.grid.columns + column
    return not (obstacles.open(index, 0) or obstacles.open(index, 1))


def test_the_lines_people_stand_in_cost_more_to_walk_through() -> None:
    manager = SceneManager(MapRenderer(), layout=V5, npc_traffic=True, rng_seed=4)
    manager.start_game("male")
    traffic = manager.traffic[ROOM]
    queue = traffic.queues[1]
    while len(queue) < 2:
        queue.join(MaleNormalStudent(f"x{len(queue)}", "X"))
    npc = MaleNormalStudent("mover", "Mover")
    npc.set_body(BODIES["male"])
    npc.place(ROOM, (560, 500))
    obstacles = traffic.router.obstacles_for(npc, None, manager.bodies())
    assert _cost_at(obstacles, queue.spot(1)) == LINE_COST
    assert _cost_at(obstacles, queue.spot(3)) == 0
    assert _cost_at(obstacles, WAYS.in_lane.level_with((450, 0))) == 0


def test_people_standing_and_the_one_in_the_way_shut_it_people_walking_cost_more() -> None:
    room = _Room(player=(300, 480))
    mover = room.npc(1, (560, 500))
    standing = room.npc(2, (420, 500))
    walking = room.npc(3, (480, 466))
    walking.velocity = pygame.Vector2(100, 0)
    blocker = room.npc(4, (440, 380))
    blocker.velocity = pygame.Vector2(100, 0)
    obstacles = room.router.obstacles_for(mover.npc, blocker.npc, room.bodies())
    assert _shut_at(obstacles, (420, 500))
    assert _shut_at(obstacles, (440, 380))
    assert _shut_at(obstacles, (300, 480))
    assert not _shut_at(obstacles, (480, 466))
    assert _cost_at(obstacles, (480, 466)) == WALKER_COST
    assert not _shut_at(obstacles, (560, 500))


# --- Getting on ----------------------------------------------------------------------------


def test_a_route_heading_away_from_its_goal_at_first_is_not_getting_stuck() -> None:
    # Back down a gap and along to another column: further from the goal as
    # the crow flies for a while.
    room = _Room()
    walker = room.npc(1, (466, 300), [(466, 466), (560, 466), (560, 300)])
    worst = 0.0
    for _ in range(round(1.8 / FRAME)):
        walker.walk(FRAME, room.bodies())
        worst = max(worst, walker.stuck_s)
    assert worst < 0.1


def test_by_the_old_measure_it_would_be(monkeypatch) -> None:
    monkeypatch.setattr(RoutingWalker, "_track_progress", NPCWalker._track_progress)
    room = _Room()
    walker = room.npc(1, (466, 300), [(466, 466), (560, 466), (560, 300)])
    worst = 0.0
    for _ in range(round(1.8 / FRAME)):
        walker.walk(FRAME, room.bodies())
        worst = max(worst, walker.stuck_s)
    assert worst > 1.0


# --- Where it is used ----------------------------------------------------------------------


def test_only_v5s_npcs_walk_this_way() -> None:
    manager = SceneManager(MapRenderer(), layout=V5, npc_traffic=True, rng_seed=4)
    manager.start_game("male")
    keys = defaultdict(bool)
    for _ in range(120):
        manager.update(FRAME, keys)
    for room_id, traffic in manager.traffic.items():
        for trip in traffic.trips:
            if room_id == ROOM:
                assert isinstance(trip.walker, RoutingWalker)
            else:
                assert type(trip.walker) is NPCWalker
        assert isinstance(traffic, TailJoinTraffic) == (room_id == ROOM)
        assert isinstance(traffic, RestroomTraffic)


def test_v5_works_out_its_grids_before_anyone_needs_one() -> None:
    manager = SceneManager(MapRenderer(), layout=V5, npc_traffic=True, rng_seed=4)
    manager.start_game("male")
    manager.update(FRAME, defaultdict(bool))
    router = manager.traffic[ROOM].router
    assert set(router._grids) == set(BODIES.values())
    assert router.search_times == []


def test_the_debug_overlay_draws_the_lines_room_and_a_way_found() -> None:
    from debug_tools import _FOUND_WAY, _QUEUE_SPACE, DebugTools
    from map_data import SCREEN_SIZE

    manager = SceneManager(MapRenderer(), layout=V5, npc_traffic=True, rng_seed=3)
    manager.start_game("male")
    traffic = manager.traffic[ROOM]
    queue = traffic.queues[0]
    while not queue.is_full:
        queue.join(MaleNormalStudent(f"x{len(queue)}", "X"))
    trip = traffic.trips[0]
    trip.npc.place(ROOM, (420, 500))
    trip.walker.waypoints = [(420, 440), (560, 440)]
    trip.walker._way_end = (420, 440)
    surface = pygame.Surface(SCREEN_SIZE)
    manager.current_scene.render(surface)
    tools = DebugTools()
    tools.draw(surface, manager)
    offset = manager.current_scene.view_offset()
    (rect,) = traffic.queue_space.rects()
    assert surface.get_at((rect.left + offset[0], rect.centery + offset[1]))[:3] == _QUEUE_SPACE
    assert surface.get_at((490 + offset[0], 440 + offset[1]))[:3] == _FOUND_WAY
