"""M4-1: NPCs in the six restrooms of the big map (floor_traffic).

Inside a restroom they are V5's (test_tail_join_traffic). Here: the ways
through all six (left for right, and the women's, whose first lines stand
behind the screen wall), walking in and out through the entrance with no
jump, one floor being one place for everyone on it, and the player lining up
in either restroom.
"""

import math
from collections import defaultdict

import pygame
import pytest

from collision import Bodies
from floor_plan import floor_plan, floor_location
from floor_traffic import FloorTraffic
from layout_prototypes import RUN_SPEED
from map_data import FLOORS, HOME_FLOOR, hallway_id
from map_renderer import MapRenderer
from npc import FemaleNormalStudent, MaleNormalStudent
from npc_trip import TripPhase
from scenes import SceneManager
from stall_queue import PLAYER

FRAME = 1 / 60
ROOMS = [room.room_id for floor in FLOORS for room in floor_plan(floor).npc_restrooms]


class _NoKeys:
    def __getitem__(self, key) -> bool:
        return False


def _game(seed: int = 7, gender: str = "male") -> SceneManager:
    pygame.init()
    manager = SceneManager(
        MapRenderer(), npc_traffic=True, rng_seed=seed, floor_plan=floor_plan(HOME_FLOOR)
    )
    manager.urgency_frozen = True
    manager.first_person = True
    manager.start_game(gender)
    return manager


def _here(trip) -> tuple[float, float]:
    return (trip.npc.position.x, trip.npc.position.y)


def _stand(manager: SceneManager, point) -> None:
    player = manager.player
    player.position.update(point[0] - player.rect.width / 2, point[1] - player.rect.height / 2)


# --- The restrooms ------------------------------------------------------------------------


def test_every_restroom_of_every_floor_has_its_own_npcs_and_no_others_run() -> None:
    manager = _game()
    assert len(ROOMS) == 6 and set(manager.traffic) == set(ROOMS)
    for room_id, traffic in manager.traffic.items():
        assert isinstance(traffic, FloorTraffic) and traffic.restroom_id == room_id
        women = room_id.startswith("womens")
        assert len(traffic.queues) == (5 if women else 3)
        for npc in traffic.npcs:
            assert npc.gender == ("female" if women else "male")
    # The floor's stalls, not copies of them: what an NPC does to a door the
    # player meets.
    stalls = manager.current_scene.stall_manager.stalls
    for room_id in ("mens", "womens"):
        for stall_id, stall in manager.traffic[room_id].stall_manager.stalls.items():
            assert stalls[stall_id] is stall


def test_without_traffic_the_big_map_stays_empty() -> None:
    pygame.init()
    manager = SceneManager(MapRenderer(), rng_seed=7, floor_plan=floor_plan(HOME_FLOOR))
    manager.start_game("male")
    assert manager.traffic == {} and manager.all_npcs() == []


@pytest.mark.parametrize("room_id", ROOMS)
def test_every_way_can_be_walked_by_a_persons_body(room_id: str) -> None:
    """In to each door and each place in each line (up the line, or up
    beside it to cut in) and out from each door: clear of everything."""
    manager = _game()
    traffic = manager.traffic[room_id]
    bodies = Bodies((), maps=manager._restroom_game_maps)
    ways = traffic.ways

    def at(point):
        trip = traffic._new_trip()
        trip.npc.place(room_id, point)
        return trip

    def clear(trip, route) -> bool:
        return bodies.path_clear(trip.npc, [pygame.Vector2(p) for p in [_here(trip), *route]])

    assert clear(at(ways.entry), ways.way_in)
    for queue in traffic.queues:
        stall, line = queue.stall, queue.line
        trip = at(ways.look_point)
        assert clear(trip, traffic._route_to_door(trip, stall)), stall.stall_id
        foot = traffic._route_to_line(trip, queue, 0)
        for place in range(queue.capacity):
            assert clear(trip, [*foot, line.place(place)]), (stall.stall_id, place)
        # Cutting in: the column beside the line has a foot of its own.
        beside = line.across(line.head) + line.approach_offset
        up = traffic._route_up(trip, line, beside, None)
        for place in range(queue.capacity):
            spot = line.place(place)
            assert clear(trip, [*up, line.point(line.along(spot), beside), spot]), (stall.stall_id, place)
        leaving = at(stall.interaction_point)
        route = traffic._exit_route(leaving)
        assert route[-1] == ways.exit
        assert clear(leaving, route), stall.stall_id


@pytest.mark.parametrize("room_id", ROOMS)
def test_the_way_out_ends_clear_of_the_wall_whichever_way_a_body_lies(room_id: str) -> None:
    """Coming to it on a slant (round someone), a body lies along y there:
    the doorway is part of the restroom."""
    manager = _game()
    traffic = manager.traffic[room_id]
    npc = traffic._new_trip().npc
    for across in (True, False):
        size = npc.body_size_facing((1, 0) if across else (0, 1))
        for x, y in (traffic.ways.entry, traffic.ways.exit):
            rect = pygame.Rect((0, 0), size)
            rect.center = (round(x), round(y))
            assert not manager.bodies().blocked_by_map(room_id, rect)


def test_only_the_womens_first_lines_are_behind_the_wall() -> None:
    for floor in FLOORS:
        for room in floor_plan(floor).npc_restrooms:
            behind = room.map.npc_layout.behind
            if room.room_id.startswith("mens"):
                assert behind is None
                continue
            hidden = [behind.hides(stall.queue.head) for stall in room.map.stalls]
            assert hidden == [True, True, False, False, False]


# --- A break ---------------------------------------------------------------------------------


@pytest.mark.parametrize("seed", (10, 8))
def test_a_break_on_the_big_map(seed: int) -> None:
    """Seeds 8 and 10: someone was stuck at the side wall by the women's
    last line, and in the men's doorway. Nobody jumps, stands in a wall or
    is held up for long other than in line; people get through every
    restroom."""
    manager = _game(seed)
    keys = _NoKeys()
    fastest = max(
        speed
        for kind in (MaleNormalStudent, FemaleNormalStudent)
        for speed in kind.walk_speed_range(100)
    )
    assert fastest < RUN_SPEED
    last: dict = {}
    gone: dict[str, int] = defaultdict(int)
    phases: dict[str, set] = defaultdict(set)
    seen: dict[str, set] = defaultdict(set)
    for _ in range(round(140 / FRAME)):
        manager.update(FRAME, keys)
        for room_id, traffic in manager.traffic.items():
            floor_space = manager.space_of(room_id)
            now = set(traffic.npcs)
            gone[room_id] += len(seen[room_id] - now)
            seen[room_id] = now
            for trip in traffic.trips:
                npc, walker = trip.npc, trip.walker
                phases[room_id].add(trip.phase)
                if trip not in traffic._visitors and trip not in traffic._climbing:  # M5-1
                    assert manager.space_of(npc.location) == floor_space
                here = _here(trip)
                if npc in last:
                    assert math.dist(here, last[npc]) < 4, npc.npc_id
                last[npc] = here
                if npc.location == room_id and trip.phase is not TripPhase.USING:
                    assert not traffic.router.in_a_wall(npc.rect), npc.npc_id
                if trip.phase is not TripPhase.QUEUED:
                    assert walker.blocked_s < 5 and walker.wall_stops < 60, npc.npc_id
    for room_id in ROOMS:
        assert gone[room_id] >= 3, room_id
        assert phases[room_id] >= set(TripPhase) - {TripPhase.QUEUED}, room_id


# --- One floor, one place -----------------------------------------------------------------


def test_in_the_hallway_and_in_the_restroom_are_in_each_others_way() -> None:
    inside, outside, upstairs = (MaleNormalStudent(str(n), str(n)) for n in range(3))
    floor = floor_location(HOME_FLOOR)
    inside.place("mens", (100, 100))
    outside.place(hallway_id(HOME_FLOOR), (110, 100))
    upstairs.place("mens-3F", (90, 100))
    people = [inside, outside, upstairs]
    spaces = {"mens": floor, hallway_id(HOME_FLOOR): floor, "mens-3F": floor_location(3)}
    player = pygame.Rect(500, 500, 24, 24)
    far = pygame.Rect(0, 0, 24, 24)
    together = Bodies(people, floor, lambda: player, spaces=spaces)
    assert together.blocker(inside, inside.rect, far) is outside
    assert together.overlaps_npc(inside) and together.npcs_at("mens") == [inside, outside]
    assert together.player_rect_at("mens") == player
    assert together.player_rect_at("mens-3F") is None
    apart = Bodies(people, floor, lambda: player)
    assert apart.blocker(inside, inside.rect, far) is None
    assert not apart.overlaps_npc(inside) and apart.player_rect_at("mens") is None


def test_the_player_meets_everyone_on_their_floor_and_nobody_elses() -> None:
    manager = _game()
    floor = manager.current_scene.stall_manager.restroom_id
    here = {npc for room in ("mens", "womens") for npc in manager.traffic[room].npcs}
    assert here and set(manager.npcs_at(floor)) == here
    assert {trip.restroom_id for trip in manager.current_scene.traffics()} == {"mens", "womens"}
    bodies = manager.bodies()
    assert set(bodies.npcs_at("mens")) == here == set(bodies.npcs_at("womens"))
    assert bodies.player_rect_at("womens") == manager.player.rect
    assert bodies.player_rect_at("mens-3F") is None
    manager.current_scene._change_floor(1)
    upstairs = {npc for room in ("mens-3F", "womens-3F") for npc in manager.traffic[room].npcs}
    assert set(manager.npcs_at(manager.player_location())) == upstairs


# --- The player in line ---------------------------------------------------------------------


@pytest.mark.parametrize("room_id", ("mens", "womens"))
def test_the_player_lines_up_in_either_restroom(room_id: str) -> None:
    """Into the circle of a line, and they are next: no NPC takes that
    stall; out of it into another line, and that stall is free again."""
    manager = _game()
    for traffic in manager.traffic.values():
        traffic.stop_arrivals()
    scene = manager.current_scene
    traffic = manager.traffic[room_id]
    trips = {trip.stall for trip in traffic.trips}
    free = [queue for queue in traffic.queues if queue.stall not in trips]
    first, second = free[0], free[-1]
    assert first is not second
    for queue, other in ((first, second), (second, first)):
        spot = queue.spot(0)
        assert spot in traffic.player_spots()
        _stand(manager, spot)
        manager.update(FRAME, _NoKeys())
        assert PLAYER in queue and PLAYER not in other
        assert scene.queue_place() == 1
        assert scene.is_reserved_by_player(queue.stall)
        assert not scene.is_reserved_by_player(other.stall)
