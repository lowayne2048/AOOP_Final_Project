"""Tasks 06C-2 and 06C-3: the restroom lanes and the lines beside them."""

import itertools
import math
from random import Random

import pygame
import pytest

from collision import Bodies
from game_map import GameMap
from map_data import (
    HALLWAY_MAP,
    MAPS,
    RESTROOM_EXIT_SPAN,
    RESTROOM_NPC_DOWN_X,
    RESTROOM_NPC_ENTRY,
    RESTROOM_NPC_EXIT,
    RESTROOM_NPC_UP_X,
    STALL_QUEUE_APPROACH_OFFSET,
    STALL_QUEUE_CAPACITY,
    STALL_QUEUE_SPACING,
    classroom_door_x,
    hallway_restroom_door_x,
    HALLWAY_NPC_DOOR_Y,
)
from map_renderer import MapRenderer
from npc import MaleNormalStudent
from player import Player
from npc_trip import NPCTrip, TripPhase
from npc_walker import held_up_by_player
from restroom_traffic import (
    HALLWAY,
    LINE_PASS_AFTER_S,
    ROW_DETOUR_AFTER_S,
    RestroomTraffic,
)
from traffic_settings import TrafficSettings
from scenes import SceneManager, update_stall_doors
from stall import Availability
from stall_manager import StallManager
from stall_queue import PLAYER


@pytest.fixture(autouse=True)
def initialize_pygame_font() -> None:
    pygame.font.init()


def _body(point) -> pygame.Rect:
    rect = pygame.Rect(0, 0, 24, 24)
    rect.center = (round(point[0]), round(point[1]))
    return rect


def _traffic(restroom_id: str = "mens", seed: int = 2) -> RestroomTraffic:
    return RestroomTraffic(
        StallManager.from_map_data(MAPS[restroom_id]),
        Random(seed),
        TrafficSettings(arrival_interval_s=(999.0, 999.0)),
    )


def _bodies(traffic: RestroomTraffic, player=None, player_still_s=math.inf) -> Bodies:
    walkers = {trip.npc: trip.walker for trip in traffic.trips}
    game_map = _GAME_MAPS.get(id(traffic))
    # Keyed by id(): a new traffic can reuse a dead one's id, so check the
    # cached map is really this traffic's (07C-1.1).
    if game_map is None or game_map.stall_manager is not traffic.stall_manager:
        game_map = GameMap(MAPS[traffic.restroom_id], traffic.stall_manager)
        _GAME_MAPS[id(traffic)] = game_map
    return Bodies(
        walkers.keys(),
        traffic.restroom_id if player is not None else None,
        (lambda: player.rect) if player is not None else None,
        walkers.get,
        {traffic.restroom_id: game_map},
        player_still_s=player_still_s,
    )


_GAME_MAPS: dict = {}


def _tick(
    traffic: RestroomTraffic,
    seconds: float = 1 / 60,
    player=None,
    player_still_s=math.inf,
) -> None:
    """Run the NPCs and their stall doors, as the game does (the player
    has stood where they are for ``player_still_s``)."""
    for _ in range(max(1, round(seconds * 60))):
        bodies = _bodies(traffic, player, player_still_s)
        traffic.update(1 / 60, bodies=bodies)
        update_stall_doors(
            _GAME_MAPS[id(traffic)],
            1 / 60,
            (traffic.restroom_rects(), traffic.doors_held_open()),
            (player.rect,) if player is not None else (),
        )


def _new_trip(traffic: RestroomTraffic, point, phase: TripPhase) -> NPCTrip:
    trip = traffic._set_off()
    trip.npc.place(traffic.restroom_id, point)
    trip._phase = phase  # set up mid-trip: skip the steps before it
    trip.waypoints = []
    return trip


def _overlaps(npcs) -> list:
    return [
        (a, b)
        for a, b in itertools.combinations(npcs, 2)
        if a.location is not None
        and a.location == b.location
        and a.rect.colliderect(b.rect)
    ]


def _player_at(center) -> Player:
    player = Player()
    player.position.update(center[0] - 12, center[1] - 12)
    return player


def _run_until(
    traffic, done, seconds: float, player=None, player_still_s=math.inf, each=None
) -> None:
    """Tick until ``done()``; nobody may overlap anyone meanwhile.
    ``each()`` is called after every frame."""
    for _ in range(round(seconds * 60)):
        if done():
            return
        _tick(traffic, player=player, player_still_s=player_still_s)
        if each is not None:
            each()
        npcs = [trip.npc for trip in traffic.trips]
        assert _overlaps(npcs) == []
        if player is not None:
            assert not any(
                npc.location == traffic.restroom_id and npc.rect.colliderect(player.rect)
                for npc in npcs
            )
    raise AssertionError("not done in time")


# --- Layout ---------------------------------------------------------------


@pytest.mark.parametrize("restroom_id", ["mens", "womens"])
def test_lines_stand_clear_of_the_lanes_and_the_fixtures(restroom_id) -> None:
    traffic = _traffic(restroom_id)
    game_map = GameMap(MAPS[restroom_id], traffic.stall_manager)
    up_lane = _body((RESTROOM_NPC_UP_X, 300))
    down_lane = _body((RESTROOM_NPC_DOWN_X, 300))
    assert not up_lane.colliderect(down_lane)

    for queue in traffic.queues:
        stall = queue.stall
        # Stall doors open onto the down lane.
        assert stall.interaction_point[0] == RESTROOM_NPC_DOWN_X
        assert not game_map.blocks(_body(stall.interaction_point))
        _, door_y = stall.interaction_point
        assert not game_map.blocks(_body((RESTROOM_NPC_UP_X, door_y)))
        spots = [queue.spot(index) for index in range(STALL_QUEUE_CAPACITY)]
        for x, y in spots:
            spot = _body((x, y))
            assert spot.right <= up_lane.left
            assert not game_map.blocks(spot)
            # The way along under the line is clear too.
            below = _body((x, y + STALL_QUEUE_APPROACH_OFFSET))
            assert not game_map.blocks(below)
            assert not any(below.colliderect(_body(other)) for other in spots)
        for a, b in itertools.pairwise(spots):
            assert not _body(a).colliderect(_body(b))


@pytest.mark.parametrize("restroom_id", ["mens", "womens"])
def test_entry_exit_and_spawn_stay_out_of_each_others_way(restroom_id) -> None:
    game_map = GameMap(MAPS[restroom_id])
    entry = _body(RESTROOM_NPC_ENTRY)
    exit_ = _body(RESTROOM_NPC_EXIT)
    spawn = pygame.Rect(MAPS[restroom_id].spawn, (24, 24))

    for rect in (entry, exit_, spawn):
        assert not game_map.blocks(rect)
    assert RESTROOM_NPC_ENTRY[0] == RESTROOM_NPC_UP_X
    assert RESTROOM_NPC_EXIT[0] == RESTROOM_NPC_DOWN_X
    assert not entry.colliderect(exit_)
    # The player arrives beside the lanes, not in them.
    assert spawn.right <= _body((RESTROOM_NPC_UP_X, spawn.centery)).left


# --- Routes ---------------------------------------------------------------


def test_npc_goes_up_the_left_lane_and_across_to_the_door() -> None:
    traffic = _traffic()
    trip = _new_trip(traffic, RESTROOM_NPC_ENTRY, TripPhase.TO_RESTROOM)
    traffic._head_for_a_stall(trip, lambda stall: False)

    _, door_y = trip.stall.interaction_point
    assert trip.phase is TripPhase.TO_STALL
    assert trip.waypoints[-2:] == [(RESTROOM_NPC_UP_X, door_y), trip.stall.interaction_point]
    assert all(x == RESTROOM_NPC_UP_X for x, _ in trip.waypoints[:-1])


def test_npc_leaves_down_the_right_lane() -> None:
    traffic = _traffic()
    trip = _new_trip(traffic, (RESTROOM_NPC_DOWN_X, 142), TripPhase.TO_STALL)
    traffic._head_for_exit(trip)

    assert trip.waypoints == [RESTROOM_NPC_EXIT]


def test_npc_joining_a_line_walks_under_it_not_through_it() -> None:
    traffic = _traffic()
    stall = traffic.stall_manager.get_stall("mens-2")
    queue = traffic.queue_for(stall)
    for index in range(2):
        trip = _new_trip(traffic, queue.spot(index), TripPhase.QUEUED)
        queue.join(trip.npc)
        trip.queue = queue
    # Every other stall out of use, so the newcomer lines up here.
    for other in traffic.stall_manager.stalls.values():
        if other is not stall:
            other.set_availability(Availability.OUT_OF_ORDER)
    newcomer = _new_trip(traffic, RESTROOM_NPC_ENTRY, TripPhase.TO_RESTROOM)
    # The stall counts as taken throughout, so nobody's turn comes.
    traffic._head_for_a_stall(newcomer, lambda stall: True)

    _, door_y = stall.interaction_point
    below = door_y + STALL_QUEUE_APPROACH_OFFSET
    assert newcomer.phase is TripPhase.QUEUED
    assert (RESTROOM_NPC_UP_X, below) in newcomer.waypoints

    for _ in range(6 * 60):
        traffic.update(1 / 60, lambda stall: True, _bodies(traffic))
        assert _overlaps([trip.npc for trip in traffic.trips]) == []
    assert newcomer.npc.position == pygame.Vector2(queue.spot(2))
    assert newcomer.walker.pass_throughs == 0


# --- Two lanes: in and out at the same time ----------------------------------


def test_going_in_and_coming_out_pass_each_other_without_waiting() -> None:
    traffic = _traffic()
    leaving = _new_trip(traffic, (RESTROOM_NPC_DOWN_X, 200), TripPhase.TO_STALL)
    traffic._head_for_exit(leaving)
    coming = _new_trip(traffic, RESTROOM_NPC_ENTRY, TripPhase.TO_RESTROOM)
    coming.stall = traffic.stall_manager.get_stall("mens-1")
    coming.waypoints = traffic._route_to_door(coming, coming.stall)
    coming.enter(TripPhase.TO_STALL)

    _run_until(traffic, lambda: leaving.phase is TripPhase.TO_CLASSROOM, 5)
    assert coming.npc.position.y < 300
    assert leaving.walker.blocked_s == 0
    assert coming.walker.pass_throughs == leaving.walker.pass_throughs == 0


def test_head_of_a_line_waits_to_cross_while_someone_comes_down() -> None:
    traffic = _traffic()
    stall = traffic.stall_manager.get_stall("mens-2")
    queue = traffic.queue_for(stall)
    head = _new_trip(traffic, queue.spot(0), TripPhase.QUEUED)
    queue.join(head.npc)
    head.queue = queue
    _, door_y = stall.interaction_point
    leaving = _new_trip(traffic, (RESTROOM_NPC_DOWN_X, door_y - 60), TripPhase.TO_STALL)
    traffic._head_for_exit(leaving)

    _tick(traffic, 0.2)
    assert head.phase is TripPhase.TO_STALL
    assert head.npc.position == pygame.Vector2(queue.spot(0))

    _run_until(traffic, lambda: head.phase is not TripPhase.TO_STALL, 10)
    assert head.walker.pass_throughs == leaving.walker.pass_throughs == 0


def test_moving_up_a_line_never_passes_through_anyone() -> None:
    npc = MaleNormalStudent("line", "Line", walk_speed=150)
    npc.place("mens", (354, 300))
    ahead = MaleNormalStudent("ahead", "Ahead", walk_speed=150)
    ahead.place("mens", (380, 300))
    trip = NPCTrip(npc, 1)
    bodies = Bodies([npc, ahead])

    for _ in range(5 * 60):
        trip.walk_to(
            (380, 300), 1 / 60, bodies, may_pass_through=False, may_detour=False
        )

    assert not trip.walker.passing_through
    assert not npc.rect.colliderect(ahead.rect)


# --- Going round the player (the two cases seen in play) ----------------------


def test_npc_coming_down_goes_round_the_player_at_a_stall_door() -> None:
    traffic = _traffic()
    _, door_y = traffic.stall_manager.get_stall("mens-3").interaction_point
    player = _player_at((RESTROOM_NPC_DOWN_X, door_y))
    leaving = _new_trip(traffic, (RESTROOM_NPC_DOWN_X, 142), TripPhase.TO_STALL)
    traffic._head_for_exit(leaving)

    _run_until(traffic, lambda: leaving.phase is TripPhase.TO_CLASSROOM, 6, player)
    assert leaving.walker.pass_throughs == 0


def test_npc_going_up_goes_round_the_player_in_the_up_lane() -> None:
    traffic = _traffic()
    player = _player_at((RESTROOM_NPC_UP_X, 330))
    coming = _new_trip(traffic, RESTROOM_NPC_ENTRY, TripPhase.TO_RESTROOM)
    coming.stall = traffic.stall_manager.get_stall("mens-1")
    coming.waypoints = traffic._route_to_door(coming, coming.stall)
    coming.enter(TripPhase.TO_STALL)

    _run_until(traffic, lambda: coming.phase is not TripPhase.TO_STALL, 6, player)
    assert coming.walker.pass_throughs == 0


def test_npc_that_cannot_get_round_the_player_waits_and_asks() -> None:
    traffic = _traffic()
    stall = traffic.stall_manager.get_stall("mens-2")
    # The player stands in the doorway the NPC has to come out through.
    player = _player_at(stall.interaction_point)
    inside = _new_trip(traffic, stall.npc_use_point, TripPhase.TO_RESTROOM)
    inside.stall = stall
    traffic.stall_manager.enter_stall(inside.npc, stall)
    traffic._begin_use(inside)
    inside.npc.begin_stall_use(0.01)

    _tick(traffic, 4, player)

    assert inside.phase is TripPhase.STEPPING_OUT
    assert not inside.npc.rect.colliderect(player.rect)
    assert traffic.take_player_notices() == [inside.npc.EXCUSE_LINE]


def test_npc_held_up_at_its_classroom_door_goes_in() -> None:
    traffic = _traffic()
    trip = traffic._set_off()
    door = (classroom_door_x(trip.class_number, hallway_restroom_door_x("mens")), HALLWAY_NPC_DOOR_Y)
    trip.npc.place(HALLWAY, (door[0], door[1] + 20))
    trip._phase = TripPhase.TO_CLASSROOM  # set up mid-trip
    trip.waypoints = [door]
    standing = MaleNormalStudent("door", "Door", walk_speed=150)
    standing.place(HALLWAY, door)
    walkers = {trip.npc: trip.walker}
    bodies = Bodies([trip.npc, standing], walker_of=walkers.get)

    for _ in range(30):
        traffic.update(1 / 60, bodies=bodies)

    assert trip not in traffic.trips
    assert trip.npc.location is None


# --- Everything together ----------------------------------------------------


def _keys() -> dict[int, bool]:
    return {
        key: False
        for key in (
            pygame.K_a, pygame.K_d, pygame.K_w, pygame.K_s,
            pygame.K_LSHIFT, pygame.K_RSHIFT,
        )
    }


@pytest.mark.parametrize(
    ("seed", "where"),
    [
        (0, None),
        (1, None),
        (2, None),
        # The player standing in the way, as in play.
        (0, ("mens", (RESTROOM_NPC_DOWN_X, 142))),
        # With the player in the up lane, NPCs going round them used to cut
        # across to the next route point, through people in line (P3-3,
        # fixed in 07B-2: back onto the route first).
        (1, ("mens", (RESTROOM_NPC_UP_X, 300))),
        # 07A-2.1: NPCs used to pass into each other behind the player here
        # and stay stuck that way.
        (0, ("mens", (RESTROOM_NPC_UP_X, 300))),
        (2, ("hallway", (1700, 540))),
        # 07B-3a: the player stands where the way below the last line
        # leaves the up lane; NPCs join that line from above instead.
        (0, ("mens", (RESTROOM_NPC_UP_X, 450))),
    ],
)
def test_busy_restrooms_keep_moving_and_nobody_overlaps(seed, where) -> None:
    manager = SceneManager(MapRenderer(), npc_traffic=True, rng_seed=seed)
    manager.start_game("male")
    if where is None:
        manager.player.position.update(1500, 650)
    else:
        location, (x, y) = where
        if location != "hallway":
            door = next(d for d in HALLWAY_MAP.doors if d.destination == location)
            manager.enter_restroom(door)
        manager.player.position.update(x - 12, y - 12)

    overlapping_frames = 0
    finished = set()
    for _ in range(120 * 60):
        manager.urgency.base_urgency = 0
        manager.update(1 / 60, _keys())
        npcs = [npc for npc in manager.all_npcs() if npc.location is not None]
        if _overlaps(npcs):
            overlapping_frames += 1
        bodies = manager.bodies()
        for traffic in manager.traffic.values():
            for trip in traffic.trips:
                if trip.phase is TripPhase.TO_CLASSROOM:
                    finished.add(trip)
                # Nobody is stuck on other NPCs for long, except behind
                # someone the player holds up (07A-2.1): they wait too.
                if (
                    trip.walker.blocked_by is not None
                    and not held_up_by_player(trip.walker.blocked_by, bodies)
                ):
                    assert trip.walker.blocked_s < 5, (trip.phase, trip.npc.position)

    assert len(finished) >= 6
    assert overlapping_frames <= 30
    assert sum(traffic.pass_throughs for traffic in manager.traffic.values()) <= 2


# --- 07B-3a: joining a line from either side, and getting past one ---------


def _occupied(traffic: RestroomTraffic, stall_id: str):
    """A stall someone is in (nobody in line gets a turn), and its line."""
    stall = traffic.stall_manager.get_stall(stall_id)
    traffic.stall_manager.enter_stall(
        MaleNormalStudent(f"in-{stall_id}", "In", walk_speed=150), stall
    )
    return stall, traffic.queue_for(stall)


def _line_of(traffic: RestroomTraffic, stall_id: str, count: int):
    """``count`` NPCs standing in line for an occupied stall."""
    _, queue = _occupied(traffic, stall_id)
    trips = []
    for index in range(count):
        trip = _new_trip(traffic, (0, 0), TripPhase.QUEUED)
        queue.join(trip.npc)
        trip.queue = queue
        trip.npc.place(traffic.restroom_id, queue.spot(index))
        trips.append(trip)
    return queue, trips


def _held_up_by(traffic: RestroomTraffic, member, to_y: float, x=None):
    """Someone just below ``member`` (a line member), held up by it on the
    way across the line to ``to_y``."""
    x = member.npc.position.x if x is None else x
    crosser = _new_trip(
        traffic, (x, member.npc.position.y + NPC_SIZE), TripPhase.TO_EXIT
    )
    crosser.waypoints = [(x, to_y)]
    crosser.walker.blocked_by = member.npc
    crosser.walker.blocked_s = LINE_PASS_AFTER_S
    traffic._bodies = _bodies(traffic)
    return crosser


NPC_SIZE = 24


def test_npc_joins_a_line_from_above_when_someone_stands_below_it() -> None:
    traffic = _traffic()
    for stall_id in ("mens-1", "mens-2"):
        # Longer lines elsewhere, so the newcomer picks mens-3.
        _line_of(traffic, stall_id, 1)
    stall, queue = _occupied(traffic, "mens-3")
    _, line_y = stall.interaction_point
    # The player stands where the way below the line leaves the up lane.
    player = _player_at((RESTROOM_NPC_UP_X, line_y + STALL_QUEUE_APPROACH_OFFSET))
    newcomer = _new_trip(traffic, RESTROOM_NPC_ENTRY, TripPhase.TO_RESTROOM)
    traffic._bodies = _bodies(traffic, player)

    traffic._head_for_a_stall(newcomer, lambda stall: True)

    assert newcomer.queue is queue
    assert newcomer.waypoints[-1] == (queue.spot(0)[0], line_y - STALL_QUEUE_APPROACH_OFFSET)
    _run_until(
        traffic,
        lambda: newcomer.npc.position.distance_to(queue.spot(0)) < 1,
        10,
        player,
    )
    assert traffic.pass_throughs == 0


def test_npc_crossing_a_short_line_goes_round_its_tail() -> None:
    traffic = _traffic()
    queue, members = _line_of(traffic, "mens-2", 2)
    _, line_y = queue.stall.interaction_point
    crosser = _held_up_by(traffic, members[1], line_y - 80)

    traffic._get_past_a_line(crosser)

    tail_x = queue.spot(1)[0] - STALL_QUEUE_SPACING
    x = members[1].npc.position.x
    assert crosser.walker.detour == [
        (x, line_y + STALL_QUEUE_APPROACH_OFFSET),
        (tail_x, line_y + STALL_QUEUE_APPROACH_OFFSET),
        (tail_x, line_y - STALL_QUEUE_APPROACH_OFFSET),
    ]
    assert queue.gap_before is None


def test_npc_crossing_a_long_line_is_let_through_a_gap() -> None:
    traffic = _traffic()
    queue, members = _line_of(traffic, "mens-2", 3)
    _, line_y = queue.stall.interaction_point
    spots = [queue.spot(i) for i in range(3)]
    crosser = _held_up_by(traffic, members[1], line_y - 80)

    traffic._get_past_a_line(crosser)

    assert queue.gap_before is members[1].npc
    gap_x = spots[1][0]
    assert crosser.walker.detour == [
        (gap_x, line_y + STALL_QUEUE_APPROACH_OFFSET),
        (gap_x, line_y - STALL_QUEUE_APPROACH_OFFSET),
    ]


def test_long_line_steps_back_lets_someone_through_and_closes_up() -> None:
    traffic = _traffic()
    queue, members = _line_of(traffic, "mens-2", 3)
    _, line_y = queue.stall.interaction_point
    spots = [queue.spot(i) for i in range(3)]
    # The player stands between the lanes in front of the line: no way
    # round that end (nor, from here, round the tail).
    player = _player_at(((RESTROOM_NPC_UP_X + RESTROOM_NPC_DOWN_X) // 2, line_y))
    x = spots[1][0] + 6
    crosser = _new_trip(traffic, (x, line_y + 60), TripPhase.TO_EXIT)
    crosser.waypoints = [(x, line_y - 80)]

    _run_until(traffic, lambda: queue.gap_before is not None, 5, player)
    _run_until(traffic, lambda: crosser.npc.position.y < line_y - NPC_SIZE, 10, player)
    _run_until(traffic, lambda: queue.gap_before is None, 5, player)
    _run_until(
        traffic,
        lambda: all(
            trip.npc.position.distance_to(spot) < 1
            for trip, spot in zip(members, spots)
        ),
        5,
        player,
    )

    assert queue.members == tuple(trip.npc for trip in members)
    assert traffic.pass_throughs == 0


def test_line_with_a_wall_behind_it_does_not_step_back() -> None:
    # The women's last line ends at the sinks: no room to step back, and no
    # way round its tail either; the crosser is left to the usual ways out.
    traffic = _traffic("womens")
    queue, members = _line_of(traffic, "womens-4", STALL_QUEUE_CAPACITY)
    _, line_y = queue.stall.interaction_point
    crosser = _held_up_by(traffic, members[1], line_y - 80)

    traffic._get_past_a_line(crosser)

    assert queue.gap_before is None
    assert crosser.walker.detour == []


# --- 07B-3a.1: the player at a stall door, and rows with both aisles blocked --


def _head_of_free_stall_line(traffic: RestroomTraffic, stall_id: str) -> NPCTrip:
    """An NPC at the head of a stall's line, the stall just come free."""
    queue = traffic.queue_for(traffic.stall_manager.get_stall(stall_id))
    head = _new_trip(traffic, queue.spot(0), TripPhase.QUEUED)
    queue.join(head.npc)
    head.queue = queue
    return head


def test_head_of_the_line_waits_for_the_player_to_leave_the_door() -> None:
    # The player just came out of the stall and stands at its door.
    traffic = _traffic()
    head = _head_of_free_stall_line(traffic, "mens-2")
    stall = head.queue.stall
    spot = head.queue.spot(0)
    player = _player_at(stall.interaction_point)

    _tick(traffic, 2.0, player)

    assert head.phase is TripPhase.QUEUED
    assert head.npc.position.distance_to(spot) < 1
    assert traffic.take_player_notices() == [head.npc.EXCUSE_LINE]

    player.position.update(300 - 12, 500 - 12)
    _run_until(traffic, lambda: head.phase is TripPhase.USING, 10, player)
    assert stall.occupant is head.npc


def test_head_of_the_line_waits_while_the_player_stands_in_the_doorway() -> None:
    traffic = _traffic()
    head = _head_of_free_stall_line(traffic, "mens-2")
    _, line_y = head.queue.stall.interaction_point
    # Half out of the stall, in the doorway.
    player = _player_at((458, line_y))

    _tick(traffic, 0.5, player)

    assert head.phase is TripPhase.QUEUED


def _standing_in_the_up_aisle(traffic: RestroomTraffic, line_y: float) -> NPCTrip:
    """An NPC stopped in the up aisle level with a line: on its way across
    to the door, where the player stands (as the head of the line does)."""
    standing = _new_trip(traffic, (RESTROOM_NPC_UP_X, line_y), TripPhase.TO_EXIT)
    standing.waypoints = [(RESTROOM_NPC_DOWN_X, line_y)]
    return standing


def _blocked_row(traffic: RestroomTraffic, stall_id: str, in_line: int):
    """Both aisles blocked in front of a stall: the player at its door, an
    NPC in the up aisle beside them; ``in_line`` NPCs in its line."""
    queue, _ = _line_of(traffic, stall_id, in_line)
    _, line_y = queue.stall.interaction_point
    player = _player_at((RESTROOM_NPC_DOWN_X, line_y))
    standing = _standing_in_the_up_aisle(traffic, line_y)
    return queue, line_y, player, standing


def test_npc_going_up_goes_round_behind_a_line_whose_aisles_are_blocked() -> None:
    traffic = _traffic()
    queue, line_y, player, standing = _blocked_row(traffic, "mens-2", 2)
    # Right behind the one stopped in the up aisle (no room to step round).
    climber = _new_trip(
        traffic, (RESTROOM_NPC_UP_X, line_y + NPC_SIZE), TripPhase.TO_STALL
    )
    door = traffic.stall_manager.get_stall("mens-1").interaction_point
    climber.stall = traffic.stall_manager.get_stall("mens-1")
    climber.waypoints = [(RESTROOM_NPC_UP_X, door[1]), door]

    _run_until(traffic, lambda: climber.npc.position.y < line_y - NPC_SIZE, 10, player)

    # Behind the line, not through it.
    assert traffic.pass_throughs == 0
    _run_until(traffic, lambda: climber.phase is TripPhase.USING, 10, player)
    assert standing.npc.position == pygame.Vector2(RESTROOM_NPC_UP_X, line_y)


def test_npc_going_out_goes_round_behind_a_line_whose_aisles_are_blocked() -> None:
    traffic = _traffic()
    queue, line_y, player, _ = _blocked_row(traffic, "mens-2", 2)
    leaving = _new_trip(traffic, (RESTROOM_NPC_DOWN_X, line_y - 80), TripPhase.TO_EXIT)
    leaving.waypoints = [RESTROOM_NPC_EXIT]

    _run_until(traffic, lambda: leaving.npc.location != traffic.restroom_id, 10, player)

    assert traffic.pass_throughs == 0


def test_npcs_go_round_the_player_standing_between_the_aisles() -> None:
    # The player stands between the two aisles, a little below the last
    # men's line: in both aisles' way, and in the way of the usual spot to
    # step aside to below the line. Held up for a moment, the NPCs going up
    # and coming down go round behind the line.
    traffic = _traffic()
    queue, _ = _line_of(traffic, "mens-3", 2)
    _, line_y = queue.stall.interaction_point
    player = _player_at((419, line_y + 20))
    climber = _new_trip(traffic, (RESTROOM_NPC_UP_X, line_y + 48), TripPhase.TO_STALL)
    climber.stall = traffic.stall_manager.get_stall("mens-1")
    door = climber.stall.interaction_point
    climber.waypoints = [(RESTROOM_NPC_UP_X, door[1]), door]
    leaving = _new_trip(traffic, (RESTROOM_NPC_DOWN_X, line_y - 60), TripPhase.TO_EXIT)
    leaving.waypoints = [RESTROOM_NPC_EXIT]

    _run_until(
        traffic,
        lambda: climber.phase is TripPhase.USING
        and leaving.npc.location != traffic.restroom_id,
        10,
        player,
    )

    assert traffic.pass_throughs == 0


def test_npc_crosses_a_blocked_row_where_the_player_left_a_place_in_line() -> None:
    # The player stands between the aisles just below the last men's line,
    # which counts them in it (second); the line is full, and behind it are
    # the sinks. Their own place in the line is free: across there.
    traffic = _traffic()
    queue, _ = _line_of(traffic, "mens-3", 1)
    _, line_y = queue.stall.interaction_point
    queue.join(PLAYER)
    for index in (2, 3):
        behind = _new_trip(traffic, queue.spot(index), TripPhase.QUEUED)
        queue.join(behind.npc)
        behind.queue = queue
    assert queue.is_full
    player = _player_at((419, line_y + 20))
    # 07B-3a.2: on its way to a stall above (on its way out it would now
    # leave by the exit, straight from behind the line).
    climber = _new_trip(traffic, (RESTROOM_NPC_UP_X, line_y + 44), TripPhase.TO_STALL)
    climber.stall = traffic.stall_manager.get_stall("mens-1")
    door = climber.stall.interaction_point
    climber.waypoints = [(RESTROOM_NPC_UP_X, door[1]), door]

    _run_until(traffic, lambda: climber.npc.position.y < line_y - NPC_SIZE, 10, player)

    assert traffic.pass_throughs == 0


def test_way_round_a_blocked_row_goes_behind_its_last_one() -> None:
    traffic = _traffic()
    queue, line_y, player, standing = _blocked_row(traffic, "mens-2", 2)
    climber = _new_trip(
        traffic, (RESTROOM_NPC_UP_X, line_y + NPC_SIZE), TripPhase.TO_EXIT
    )
    climber.waypoints = [(RESTROOM_NPC_UP_X, line_y - 80)]
    climber.walker.blocked_by = standing.npc
    climber.walker.blocked_s = ROW_DETOUR_AFTER_S
    traffic._bodies = _bodies(traffic, player)

    traffic._get_past_a_blocked_row(climber)

    behind_x = queue.spot(1)[0] - STALL_QUEUE_SPACING
    assert climber.walker.detour == [
        (RESTROOM_NPC_UP_X, line_y + STALL_QUEUE_APPROACH_OFFSET),
        (behind_x, line_y + STALL_QUEUE_APPROACH_OFFSET),
        (behind_x, line_y - STALL_QUEUE_APPROACH_OFFSET),
    ]


def test_npc_waits_when_the_way_behind_a_blocked_row_is_taken() -> None:
    # The women's last line, full, ends at the sinks: no way behind it.
    traffic = _traffic("womens")
    _, line_y, player, standing = _blocked_row(traffic, "womens-4", STALL_QUEUE_CAPACITY)
    climber = _new_trip(
        traffic, (RESTROOM_NPC_UP_X, line_y + NPC_SIZE), TripPhase.TO_EXIT
    )
    climber.waypoints = [(RESTROOM_NPC_UP_X, line_y - 80)]
    climber.walker.blocked_by = standing.npc
    climber.walker.blocked_s = ROW_DETOUR_AFTER_S
    traffic._bodies = _bodies(traffic, player)

    traffic._get_past_a_blocked_row(climber)

    assert climber.walker.detour == []


def test_npc_going_to_the_blocked_door_itself_does_not_go_round() -> None:
    traffic = _traffic()
    _, line_y, player, standing = _blocked_row(traffic, "mens-2", 0)
    standing.walker.blocked_by = PLAYER
    standing.walker.blocked_s = ROW_DETOUR_AFTER_S
    traffic._bodies = _bodies(traffic, player)

    traffic._get_past_a_blocked_row(standing)

    assert standing.walker.detour == []


def test_line_with_the_player_in_it_is_gone_round_instead() -> None:
    traffic = _traffic()
    queue, members = _line_of(traffic, "mens-2", 3)
    queue.join(PLAYER)
    _, line_y = queue.stall.interaction_point
    crosser = _held_up_by(traffic, members[0], line_y - 80)

    traffic._get_past_a_line(crosser)

    assert queue.gap_before is None
    tail_x = queue.spot(3)[0] - STALL_QUEUE_SPACING
    assert crosser.walker.detour[-1] == (tail_x, line_y - STALL_QUEUE_APPROACH_OFFSET)


def test_npc_only_brushing_a_line_steps_off_it() -> None:
    traffic = _traffic()
    queue, members = _line_of(traffic, "mens-2", 3)
    _, line_y = queue.stall.interaction_point
    # Going along below the line, not across it.
    crosser = _held_up_by(traffic, members[1], line_y + 60)
    crosser.waypoints = [(200, line_y + 10)]

    traffic._get_past_a_line(crosser)

    x = members[1].npc.position.x
    assert crosser.walker.detour == [(x, line_y + STALL_QUEUE_APPROACH_OFFSET)]
    assert queue.gap_before is None


# --- 07B-3a.2: seeing ahead, and the way on from where it is ----------------


def _blocked_times(trip: NPCTrip, record: list):
    """Called each frame: note who holds ``trip`` up."""
    return lambda: record.append(trip.walker.blocked_by)


def test_npc_starts_round_a_blocked_row_before_it_gets_there() -> None:
    # The player has stood in front of a stall door for a while: someone
    # coming down the down aisle goes round behind the line on seeing them.
    traffic = _traffic()
    queue, _ = _line_of(traffic, "mens-2", 2)
    _, line_y = queue.stall.interaction_point
    player = _player_at((RESTROOM_NPC_DOWN_X, line_y))
    leaving = _new_trip(traffic, (RESTROOM_NPC_DOWN_X, line_y - 100), TripPhase.TO_EXIT)
    leaving.waypoints = [RESTROOM_NPC_EXIT]
    held_by = []

    _run_until(
        traffic,
        lambda: leaving.npc.location != traffic.restroom_id,
        10,
        player,
        each=_blocked_times(leaving, held_by),
    )

    assert traffic.pass_throughs == 0
    assert set(held_by) == {None}


def test_npc_waits_a_moment_for_a_player_who_just_stopped() -> None:
    # The same, but the player has only just stopped (they may walk on):
    # the NPC waits for them before going round.
    traffic = _traffic()
    queue, _ = _line_of(traffic, "mens-2", 2)
    _, line_y = queue.stall.interaction_point
    player = _player_at((RESTROOM_NPC_DOWN_X, line_y))
    leaving = _new_trip(traffic, (RESTROOM_NPC_DOWN_X, line_y - 100), TripPhase.TO_EXIT)
    leaving.waypoints = [RESTROOM_NPC_EXIT]
    held_by = []

    _run_until(
        traffic,
        lambda: leaving.npc.location != traffic.restroom_id,
        10,
        player,
        player_still_s=0.0,
        each=_blocked_times(leaving, held_by),
    )

    assert traffic.pass_throughs == 0
    assert held_by.count(PLAYER) >= round(ROW_DETOUR_AFTER_S * 60) - 1


def test_npc_starts_past_a_line_before_it_gets_to_it() -> None:
    # A full line whose people have stood there a while, someone in the up
    # aisle beside its head, the player at the stall door: no way round to
    # either side. Crossing the line, an NPC gets past it (a gap opens) on
    # seeing them, without walking up to them first.
    traffic = _traffic()
    queue, line_y, player, standing = _blocked_row(traffic, "mens-2", STALL_QUEUE_CAPACITY)
    standing.walker.still_s = 5.0
    for member in traffic.trips:
        if member.queue is queue:
            member.walker.still_s = 5.0
    x, _ = queue.spot(1)
    crosser = _new_trip(traffic, (x, line_y - 70), TripPhase.TO_STALL)
    crosser.stall = traffic.stall_manager.get_stall("mens-3")
    crosser.waypoints = [(x, line_y + 100)]
    held_by = []

    _run_until(
        traffic,
        lambda: crosser.npc.position.y > line_y + NPC_SIZE,
        10,
        player,
        each=_blocked_times(crosser, held_by),
    )

    assert traffic.pass_throughs == 0
    assert set(held_by) == {None}


def test_way_round_a_blocked_row_keeps_off_a_crossing_taken_the_other_way() -> None:
    traffic = _traffic()
    queue, line_y, player, _ = _blocked_row(traffic, "mens-2", 2)
    # Someone on their way up across the row behind the line, at the first
    # free place (x 328).
    first_free_x = queue.spot(2)[0]
    going_up = _new_trip(traffic, (first_free_x, line_y + 60), TripPhase.TO_STALL)
    going_up.walker.detour = [(first_free_x, line_y - STALL_QUEUE_APPROACH_OFFSET)]
    leaving = _new_trip(
        traffic, (RESTROOM_NPC_DOWN_X, line_y - NPC_SIZE - 2), TripPhase.TO_EXIT
    )
    leaving.waypoints = [RESTROOM_NPC_EXIT]
    leaving.walker.blocked_by = PLAYER
    leaving.walker.blocked_s = ROW_DETOUR_AFTER_S
    traffic._bodies = _bodies(traffic, player)

    traffic._get_past_a_blocked_row(leaving)

    assert leaving.walker.detour
    crossing_x, _ = leaving.walker.detour[-1]
    assert crossing_x == first_free_x - STALL_QUEUE_SPACING


@pytest.mark.parametrize("restroom_id", ["mens", "womens"])
def test_npc_left_of_the_aisles_goes_straight_out(restroom_id) -> None:
    # Behind the last line (round it, say): the exit is wide, so straight
    # to its nearest part rather than back over to the down aisle.
    traffic = _traffic(restroom_id)
    traffic._bodies = _bodies(traffic)
    last_y = max(stall.interaction_point[1] for stall in traffic.stall_manager.stalls.values())
    trip = _new_trip(
        traffic, (RESTROOM_NPC_UP_X - 3 * NPC_SIZE, last_y + NPC_SIZE), TripPhase.TO_RESTROOM
    )

    traffic._head_for_exit(trip)

    exit_left, _ = RESTROOM_EXIT_SPAN
    assert trip.waypoints == [(exit_left + NPC_SIZE / 2, RESTROOM_NPC_EXIT[1])]


def test_npc_in_the_aisles_goes_out_down_the_down_aisle() -> None:
    traffic = _traffic()
    traffic._bodies = _bodies(traffic)
    trip = _new_trip(traffic, (RESTROOM_NPC_DOWN_X, 200), TripPhase.TO_RESTROOM)

    traffic._head_for_exit(trip)

    assert trip.waypoints == [RESTROOM_NPC_EXIT]


def test_after_a_way_round_npc_plans_its_way_out_from_where_it_is() -> None:
    traffic = _traffic()
    traffic._bodies = _bodies(traffic)
    trip = _new_trip(traffic, (RESTROOM_NPC_UP_X - 3 * NPC_SIZE, 460), TripPhase.TO_EXIT)
    # Back onto the old way after going round: over to the down aisle.
    trip.waypoints = [(RESTROOM_NPC_DOWN_X, 460), RESTROOM_NPC_EXIT]
    trip.way_round_end = (RESTROOM_NPC_UP_X - 3 * NPC_SIZE, 460)
    # The walker has already started round someone on the old way.
    trip.walker.detour = [(RESTROOM_NPC_UP_X - 2 * NPC_SIZE, 440)]

    traffic._replan_after_way_round(trip)

    exit_left, _ = RESTROOM_EXIT_SPAN
    assert trip.waypoints == [(exit_left + NPC_SIZE / 2, RESTROOM_NPC_EXIT[1])]
    assert trip.way_round_end is None
    assert trip.walker.detour == []


def test_after_a_way_round_npc_plans_its_way_to_the_stall_from_where_it_is() -> None:
    traffic = _traffic()
    traffic._bodies = _bodies(traffic)
    stall = traffic.stall_manager.get_stall("mens-1")
    trip = _new_trip(traffic, (RESTROOM_NPC_UP_X - 3 * NPC_SIZE, 250), TripPhase.TO_STALL)
    trip.stall = stall
    trip.waypoints = [(RESTROOM_NPC_UP_X, 300), (RESTROOM_NPC_UP_X, 142), stall.interaction_point]
    trip.way_round_end = (RESTROOM_NPC_UP_X - 3 * NPC_SIZE, 250)

    traffic._replan_after_way_round(trip)

    door_x, door_y = stall.interaction_point
    assert trip.waypoints == [
        (RESTROOM_NPC_UP_X, 250), (RESTROOM_NPC_UP_X, door_y), (door_x, door_y)
    ]


def test_npc_held_up_by_the_exit_leaves_by_another_part_of_it() -> None:
    # The player stands at the foot of the down aisle, where someone beside
    # them in the up aisle would turn to go out (was P3-11).
    traffic = _traffic()
    player = _player_at((RESTROOM_NPC_DOWN_X, 470))
    leaving = _new_trip(traffic, (RESTROOM_NPC_UP_X, 478), TripPhase.TO_STALL)
    traffic._bodies = _bodies(traffic, player)
    traffic._head_for_exit(leaving)

    _run_until(traffic, lambda: leaving.npc.location != traffic.restroom_id, 3, player)

    assert traffic.pass_throughs == 0


def test_planning_the_way_on_starts_counting_progress_again() -> None:
    traffic = _traffic()
    traffic._bodies = _bodies(traffic)
    trip = _new_trip(traffic, (RESTROOM_NPC_UP_X - 3 * NPC_SIZE, 460), TripPhase.TO_EXIT)
    trip.waypoints = [(RESTROOM_NPC_DOWN_X, 460), RESTROOM_NPC_EXIT]
    trip.way_round_end = trip.npc.position.xy
    trip.walker.stuck_s = 1.2

    traffic._replan_after_way_round(trip)

    assert trip.walker.stuck_s == 0


def test_head_of_a_line_does_not_wait_for_someone_stuck_in_the_down_lane() -> None:
    # 07D-2: someone standing in the down lane, held up below, is not coming
    # down past the door: the head of the line steps across.
    traffic = _traffic()
    stall = traffic.stall_manager.get_stall("mens-2")
    queue = traffic.queue_for(stall)
    door = stall.interaction_point
    head = _new_trip(traffic, queue.spot(0), TripPhase.TO_STALL)
    head.stall = stall
    head.waypoints = [door]
    stuck = _new_trip(traffic, (RESTROOM_NPC_DOWN_X, door[1] - 40), TripPhase.TO_EXIT)
    stuck.waypoints = [RESTROOM_NPC_EXIT]
    assert traffic._must_wait_to_cross(head)

    stuck.walker.still_s = 2.0

    assert not traffic._must_wait_to_cross(head)
