"""Task 06C-1: people do not walk through each other."""

import itertools

import pygame
import pytest

from bumps import KNOCK_BACK_WALKING
from collision import Bodies
from layout_prototypes import PX_PER_M
from game_map import GameMap
from map_data import (
    HALLWAY_MAP,
    HOME_FLOOR,
    hallway_id,
    HALLWAY_NPC_DOOR_Y,
    HALLWAY_NPC_EASTBOUND_Y,
    HALLWAY_NPC_RESTROOM_LOWER_Y,
    HALLWAY_NPC_WESTBOUND_Y,
    RESTROOM_NPC_ENTRY,
    RESTROOM_NPC_EXIT,
    hallway_restroom_door_x,
)
from npc import (
    MaleDelinquentStudent,
    MaleLonerStudent,
    MaleNormalStudent,
)
from npc import NPC
from npc_trip import NPCTrip, TripPhase
from npc_walker import (
    EXCUSE_AFTER_S,
    HOLD_GAP,
    PASS_THROUGH_AFTER_S,
    PLAYER_HOLD_MEMORY_S,
    SLOW_DOWN_GAP,
    SLOW_DOWN_MIN_SHARE,
    SLOW_DOWN_STOP_GAP,
    held_up_by_player,
)
from restroom_traffic import RestroomTraffic
from traffic_settings import TrafficSettings
from player import Player
from scenes import SceneManager
from tests.big_map import go_into, restroom_traffic, stand_at
from stall_queue import PLAYER
from map_data import HOME_FLOOR as _HOME_FLOOR, hallway_id as _hallway_id

HALLWAY = _hallway_id(_HOME_FLOOR)  # RF-3a: no longer restroom_traffic's


@pytest.fixture(autouse=True)
def initialize_pygame_font() -> None:
    pygame.font.init()


def _keys(**held) -> dict[int, bool]:
    keys = {
        key: False
        for key in (
            pygame.K_a,
            pygame.K_d,
            pygame.K_w,
            pygame.K_s,
            pygame.K_LSHIFT,
            pygame.K_RSHIFT,
        )
    }
    for name in held:
        keys[getattr(pygame, f"K_{name}")] = True
    return keys


def _npc(location: str, point, cls=MaleNormalStudent, speed: float = 150.0):
    npc = cls(f"npc-{id(point)}-{point}", "Test", walk_speed=speed)
    npc.place(location, point)
    return npc


def _trip(npc, waypoints) -> NPCTrip:
    trip = NPCTrip(npc, 1)
    trip.waypoints = list(waypoints)
    return trip


def _player_at(center) -> Player:
    player = Player()
    player.position.update(center[0] - 12, center[1] - 12)
    return player


def _bodies(npcs, player=None, location=None) -> Bodies:
    return Bodies(
        npcs,
        location,
        (lambda: player.rect) if player is not None else None,
    )


def _overlapping(npcs) -> list:
    return [
        (a, b)
        for a, b in itertools.combinations(npcs, 2)
        if a.location is not None
        and a.location == b.location
        and a.rect.colliderect(b.rect)
    ]


# --- Bodies ---------------------------------------------------------------


def test_bodies_report_who_is_in_the_way() -> None:
    mover = _npc("mens", (400, 300))
    other = _npc("mens", (400, 270))
    elsewhere = _npc(HALLWAY, (400, 330))
    player = _player_at((430, 300))
    bodies = _bodies([mover, other, elsewhere], player, "mens")
    previous = mover.rect

    assert bodies.blocker(mover, previous.move(0, -8), previous) is other
    assert bodies.blocker(mover, previous.move(8, 0), previous) is PLAYER
    # Someone at another place is never in the way.
    assert bodies.blocker(mover, previous.move(0, 8), previous) is None
    # Passing through NPCs still stops at the player.
    assert bodies.blocker(mover, previous.move(0, -8), previous, ignore_npcs=True) is None
    assert bodies.blocker(mover, previous.move(8, 0), previous, ignore_npcs=True) is PLAYER


def test_someone_a_body_width_to_the_side_is_not_in_the_way() -> None:
    # 07B-3a.1: walking up the up aisle past the head of a line, exactly a
    # body's width to the side. The heading is a hair off straight up
    # (rounding), which must not make the head of the line count as ahead.
    head = _npc("mens", (380, 412))
    here = pygame.Vector2(404, 426.3734336166749)
    walker = _npc("mens", tuple(here))
    to_target = pygame.Vector2(404, 303) - here
    heading = to_target / to_target.length()
    assert heading.y != -1.0  # the rounding this is about

    assert _bodies([head, walker]).ahead(walker, heading, 72) is None


def test_on_a_slant_someone_further_aside_than_a_body_width_is_in_the_way() -> None:
    # 07B-3a.2 (was P3-14): bodies are squares; going down and to the left
    # at 45 degrees, someone 30 px to the side of the line is still hit.
    walker = _npc("womens", (380, 454))
    heading = pygame.Vector2(-1, 1).normalize()
    right = pygame.Vector2(-heading.y, heading.x)
    other = _npc("womens", tuple(pygame.Vector2(walker.position) + heading * 40 + right * 30))

    found = _bodies([walker, other]).ahead(walker, heading, 72)

    assert found is not None and found[0] is other
    # Straight down, the same distance to the side is clear.
    beside = _npc("womens", (380 + 30, 454 + 40))
    assert _bodies([walker, beside]).ahead(walker, pygame.Vector2(0, 1), 72) is None


def test_bodies_let_someone_already_overlapping_step_away() -> None:
    mover = _npc("mens", (400, 300))
    other = _npc("mens", (410, 300))
    bodies = _bodies([mover, other])
    previous = mover.rect

    assert bodies.blocker(mover, previous.move(-2, 0), previous) is None


def test_bodies_know_whether_a_spot_is_free() -> None:
    npc = _npc("mens", RESTROOM_NPC_ENTRY)
    player = _player_at((200, 600))
    bodies = _bodies([npc], player, HALLWAY)
    entry = npc.rect

    assert not bodies.is_free("mens", entry)
    assert bodies.is_free("womens", entry)
    assert not bodies.is_free(HALLWAY, player.rect)
    assert bodies.is_free(HALLWAY, entry)


# --- The player ------------------------------------------------------------


def test_player_cannot_walk_through_an_npc() -> None:
    game_map = GameMap(HALLWAY_MAP)
    player = _player_at((1000, 600))
    npc = _npc(HALLWAY, (1040, 600))

    player.move(pygame.Vector2(1, 0), 1.0, game_map, obstacles=[npc.rect])

    assert not player.rect.colliderect(npc.rect)
    assert npc.rect.left - player.rect.right <= 4


def test_player_overlapping_an_npc_can_step_away() -> None:
    game_map = GameMap(HALLWAY_MAP)
    player = _player_at((1000, 600))
    npc = _npc(HALLWAY, (1010, 600))
    start_x = player.position.x

    player.move(pygame.Vector2(-1, 0), 0.2, game_map, obstacles=[npc.rect])

    assert player.position.x < start_x
    assert not player.rect.colliderect(npc.rect)


def test_hallway_and_restroom_npcs_block_the_player() -> None:
    """(RF-2b: 2F's hallway and men's on the big map.)"""
    manager = SceneManager(npc_traffic=True, rng_seed=1)
    manager.start_game("male")
    go_into(manager, "mens")
    stand_at(manager, (1000, 553))  # out in the hallway
    traffic = manager.school.traffic["mens"]
    trip = traffic._set_off()
    trip.waypoints = []
    trip.npc.place(hallway_id(HOME_FLOOR), (manager.player.rect.centerx + 40, manager.player.rect.centery))

    for _ in range(60):
        manager.urgency.base_urgency = 0
        manager.current_scene.update(1 / 60, _keys(d=True))

    assert not manager.player.rect.colliderect(trip.npc.rect)
    # (B8: knocked back from it, as far as walking into someone does.)
    assert trip.npc.rect.left - manager.player.rect.right <= 4 + KNOCK_BACK_WALKING[0] * PX_PER_M

    go_into(manager, "mens")
    trip.npc.place("mens", (manager.player.rect.centerx, manager.player.rect.centery - 40))
    for _ in range(60):
        manager.current_scene.update(1 / 60, _keys(w=True))

    assert not manager.player.rect.colliderect(trip.npc.rect)


# --- NPCs waiting ---------------------------------------------------------


def test_npc_waits_behind_someone_in_a_restroom() -> None:
    ahead = _npc("mens", (400, 300))
    npc = _npc("mens", (400, 340))
    trip = _trip(npc, [(400, 100)])
    bodies = _bodies([ahead, npc])

    # 06C-3: with room it would go round; here it may not (as in a doorway).
    for _ in range(30):
        trip.walk(1 / 60, bodies, may_detour=False)

    assert not npc.rect.colliderect(ahead.rect)
    # 07B-3a.2: it stops a little short of someone standing still.
    assert npc.rect.top - ahead.rect.bottom <= HOLD_GAP + 1
    assert trip.walker.blocked_by is ahead
    assert trip.walker.blocked_s > 0
    assert trip.waypoints == [(400, 100)]

    ahead.place("mens", (300, 300))
    trip.walk(1 / 60, bodies, may_detour=False)
    assert trip.walker.blocked_by is None
    assert trip.walker.blocked_s == 0


def test_npc_stuck_behind_npcs_passes_through_after_a_while() -> None:
    ahead = _npc("mens", (400, 300))
    npc = _npc("mens", (400, 340))
    # 06C-3: it stands right on a point of the way, so there is no way round.
    trip = _trip(npc, [(400, 300), (400, 100)])
    bodies = _bodies([ahead, npc])

    frames = 0
    while not trip.walker.passing_through:
        trip.walk(1 / 60, bodies)
        frames += 1
        # Walking up to it (07B-2: slowing down on the way), then the wait.
        assert frames <= round(PASS_THROUGH_AFTER_S * 60) + 30
    assert trip.walker.pass_throughs == 1

    while npc.position.y > 200:
        trip.walk(1 / 60, bodies)
    # Clear of the other NPC again: back to normal.
    assert not trip.walker.passing_through


def test_npc_behind_someone_the_player_holds_up_waits_instead_of_passing() -> None:
    # 07A-2.1: passing through would only leave it stuck on the player too,
    # inside the one ahead.
    player = _player_at((400, 255))
    ahead = _npc("mens", (400, 300))
    npc = _npc("mens", (400, 340))
    ahead_trip = _trip(ahead, [(400, 100)])
    trip = _trip(npc, [(400, 300), (400, 160)])
    walkers = {ahead: ahead_trip.walker, npc: trip.walker}
    bodies = Bodies([ahead, npc], "mens", lambda: player.rect, walkers.get)

    for _ in range(round(3 * PASS_THROUGH_AFTER_S * 60)):
        ahead_trip.walk(1 / 60, bodies, may_detour=False)
        trip.walk(1 / 60, bodies, may_detour=False)
        assert not _overlapping([ahead, npc])

    assert ahead_trip.walker.blocked_by is PLAYER
    assert trip.walker.blocked_by is ahead
    assert trip.walker.blocked_s > PASS_THROUGH_AFTER_S
    assert trip.walker.pass_throughs == 0
    assert held_up_by_player(ahead, bodies)

    # The player steps aside: both go on.
    player.position.update(500, 500)
    for _ in range(4 * 60):
        ahead_trip.walk(1 / 60, bodies, may_detour=False)
        trip.walk(1 / 60, bodies, may_detour=False)
        assert not _overlapping([ahead, npc])
    assert npc.position.y < 300


def test_npc_the_player_stopped_a_moment_ago_still_counts_as_held_up() -> None:
    # 07C-1.1: one trying to get round the player bumps into the one behind
    # it now and then; it still counts as held up by the player.
    ahead = _npc("mens", (400, 300))
    behind = _npc("mens", (400, 340))
    ahead_trip = _trip(ahead, [(400, 100)])
    behind_trip = _trip(behind, [(400, 100)])
    walkers = {ahead: ahead_trip.walker, behind: behind_trip.walker}
    bodies = Bodies([ahead, behind], None, None, walkers.get)
    ahead_trip.walker.blocked_by = behind
    behind_trip.walker.blocked_by = ahead

    ahead_trip.walker.since_player_s = PLAYER_HOLD_MEMORY_S / 2
    assert held_up_by_player(ahead, bodies)

    ahead_trip.walker.since_player_s = PLAYER_HOLD_MEMORY_S * 2
    # Stuck on each other alone: a jam of NPCs, not the player's doing.
    assert not held_up_by_player(ahead, bodies)


def test_npc_behind_an_npc_jam_still_passes_through() -> None:
    # Only a jam the player causes is waited out; NPCs stuck on each other
    # keep their way out.
    ahead = _npc("mens", (400, 300))
    stuck_on = _npc("mens", (400, 260))
    ahead_trip = _trip(ahead, [(400, 100)])
    walkers = {ahead: ahead_trip.walker}
    bodies = Bodies([ahead, stuck_on], None, None, walkers.get)
    for _ in range(round(2 * PASS_THROUGH_AFTER_S * 60)):
        ahead_trip.walk(1 / 60, bodies, may_detour=False)
        if ahead_trip.walker.passing_through:
            break

    assert ahead_trip.walker.blocked_by is stuck_on
    assert ahead_trip.walker.passing_through
    assert not held_up_by_player(ahead, bodies)


def test_npc_never_passes_through_the_player() -> None:
    npc = _npc("mens", (400, 340))
    player = _player_at((400, 300))
    # 06C-3: the player stands right on a point of the way: no way round.
    trip = _trip(npc, [(400, 300), (400, 100)])
    bodies = _bodies([npc], player, "mens")

    for _ in range(round(10 * 60)):
        trip.walk(1 / 60, bodies)

    assert not trip.walker.passing_through
    assert trip.walker.blocked_by is PLAYER
    assert not npc.rect.colliderect(player.rect)


# --- The hallway -----------------------------------------------------------


def test_hallway_npc_steps_around_someone_standing_in_its_lane() -> None:
    standing = _npc(HALLWAY, (1000, HALLWAY_NPC_WESTBOUND_Y))
    npc = _npc(HALLWAY, (1100, HALLWAY_NPC_WESTBOUND_Y))
    trip = _trip(npc, [(800, HALLWAY_NPC_WESTBOUND_Y)])
    bodies = _bodies([standing, npc])

    for _ in range(4 * 60):
        trip.walk(1 / 60, bodies)
        assert not npc.rect.colliderect(standing.rect)

    assert trip.waypoints == []
    assert npc.position == pygame.Vector2(800, HALLWAY_NPC_WESTBOUND_Y)
    assert trip.walker.pass_throughs == 0


def test_hallway_npc_steps_around_the_player() -> None:
    player = _player_at((1000, HALLWAY_NPC_EASTBOUND_Y))
    npc = _npc(HALLWAY, (900, HALLWAY_NPC_EASTBOUND_Y))
    trip = _trip(npc, [(1100, HALLWAY_NPC_EASTBOUND_Y)])
    bodies = _bodies([npc], player, HALLWAY)

    for _ in range(4 * 60):
        trip.walk(1 / 60, bodies)
        assert not npc.rect.colliderect(player.rect)

    assert trip.waypoints == []


def test_faster_npc_gets_past_a_slower_one_in_the_same_lane() -> None:
    slow = _npc(HALLWAY, (1000, HALLWAY_NPC_WESTBOUND_Y), speed=140)
    fast = _npc(HALLWAY, (1060, HALLWAY_NPC_WESTBOUND_Y), speed=200)
    slow_trip = _trip(slow, [(200, HALLWAY_NPC_WESTBOUND_Y)])
    fast_trip = _trip(fast, [(200, HALLWAY_NPC_WESTBOUND_Y)])
    bodies = _bodies([slow, fast])

    for _ in range(3 * 60):
        fast_trip.walk(1 / 60, bodies)
        slow_trip.walk(1 / 60, bodies)
        assert not slow.rect.colliderect(fast.rect)

    assert fast.position.x < slow.position.x


# --- Doors: stepping through only onto a free spot ------------------------


def _traffic(restroom_id: str = "mens", seed: int = 2) -> RestroomTraffic:
    """RF-3a: a big-map restroom on its own."""
    return restroom_traffic(restroom_id, seed, TrafficSettings(arrival_interval_s=(999.0, 999.0)))


def test_someone_walking_by_is_not_standing_in_the_way() -> None:
    walker = _npc(HALLWAY, (500, HALLWAY_NPC_WESTBOUND_Y))
    trip = _trip(walker, [(300, HALLWAY_NPC_WESTBOUND_Y)])
    bodies = Bodies([walker], walker_of={walker: trip.walker}.get)
    rect = walker.rect.copy()

    assert bodies.someone_still_in(HALLWAY, rect)
    assert not bodies.someone_still_in(HALLWAY, rect, exclude=walker)
    trip.walker.velocity = pygame.Vector2(-150, 0)
    assert not bodies.someone_still_in(HALLWAY, rect)


def test_entry_and_exit_spots_do_not_overlap() -> None:
    entry = _npc("mens", RESTROOM_NPC_ENTRY)
    exit_ = _npc("mens", RESTROOM_NPC_EXIT)
    going_in = _npc(HALLWAY, (hallway_restroom_door_x("mens"), HALLWAY_NPC_WESTBOUND_Y))
    coming_out = _npc(HALLWAY, (hallway_restroom_door_x("mens"), HALLWAY_NPC_RESTROOM_LOWER_Y))

    assert not entry.rect.colliderect(exit_.rect)
    assert not going_in.rect.colliderect(coming_out.rect)


# --- Asking the player to step aside ---------------------------------------


@pytest.mark.parametrize(
    ("cls", "line"),
    [
        (MaleNormalStudent, "借過一下。"),
        (MaleDelinquentStudent, "擋路了啦！"),
        (MaleLonerStudent, "……借過。"),
    ],
)
def test_npc_kept_waiting_by_the_player_asks_once(cls, line) -> None:
    traffic = _traffic()
    trip = traffic._set_off()
    traffic._trips.remove(trip)
    npc = cls("excuse-test", "Test", walk_speed=150)
    trip = NPCTrip(npc, 1)
    traffic._trips.append(trip)
    # 07B-3a.2: between the rows (in front of a stall door the NPC would
    # go round behind that stall's line).
    npc.place("mens", (400, 240))
    trip.enter(TripPhase.TO_EXIT)
    # 06C-3: the player stands right where it is going: no way round.
    trip.waypoints = [(400, 200), (400, 100)]
    player = _player_at((400, 200))
    bodies = _bodies(traffic.npcs, player, "mens")

    frames = round(EXCUSE_AFTER_S * 60)
    for _ in range(frames - 2):
        traffic.update(1 / 60, bodies=bodies)
    assert traffic.take_player_notices() == []
    for _ in range(4 * 60):
        traffic.update(1 / 60, bodies=bodies)

    assert traffic.take_player_notices() == [line]


def test_hallway_excuse_is_not_saved_for_later() -> None:
    traffic = _traffic()
    trip = traffic._set_off()
    trip.npc.place(HALLWAY, (1000, 700 - 12))
    trip.waypoints = [(1000, 520)]
    # Boxed in: the player above, the floor's edge below and NPCs aside.
    player = _player_at((1000, 700 - 12 - 26))
    sides = [_npc(HALLWAY, (1000 + dx, 700 - 12)) for dx in (-24, 24)]
    bodies = _bodies([*traffic.npcs, *sides], player, HALLWAY)

    for _ in range(3 * 60):
        traffic.update(1 / 60, bodies=bodies)

    assert trip.walker.blocked_by is PLAYER
    assert traffic.take_player_notices() == []


# --- Everything together ----------------------------------------------------


def test_busy_hallway_has_nobody_on_top_of_anyone() -> None:
    manager = SceneManager(npc_traffic=True, rng_seed=5)
    manager.going_out = False  # (M5-3c: the restrooms' traffic, as it was)
    manager.start_game("female")
    # The player stands in the lane NPCs take to the restrooms.
    manager.player.position.update(1700, HALLWAY_NPC_WESTBOUND_Y - 12)

    for frame in range(90 * 60):
        manager.urgency.base_urgency = 0
        manager.update(1 / 60, _keys())
        hallway = [npc for npc in manager.school.all_npcs() if npc.location == HALLWAY]
        assert _overlapping(hallway) == [], frame
        assert not any(npc.rect.colliderect(manager.player.rect) for npc in hallway)


# --- Task 06C-3: going round early, and which way --------------------------


def _hall_bodies(npcs, trips, player=None) -> Bodies:
    by_npc = {trip.npc: trip.walker for trip in trips}
    return Bodies(
        npcs,
        HALLWAY if player is not None else None,
        (lambda: player.rect) if player is not None else None,
        by_npc.get,
        {HALLWAY: GameMap(HALLWAY_MAP)},
    )


def _velocity_tracked_walk(trips, bodies, frames: int, check) -> None:
    for _ in range(frames):
        for trip in trips:
            before = pygame.Vector2(trip.npc.position)
            trip.walk(1 / 60, bodies)
            trip.walker.velocity = (trip.npc.position - before) * 60
        check()


def test_npc_starts_going_round_before_it_reaches_someone() -> None:
    standing = _npc(HALLWAY, (1000, HALLWAY_NPC_WESTBOUND_Y))
    npc = _npc(HALLWAY, (1100, HALLWAY_NPC_WESTBOUND_Y))
    trip = _trip(npc, [(800, HALLWAY_NPC_WESTBOUND_Y)])
    bodies = _hall_bodies([standing, npc], [trip])

    while npc.position.x - standing.position.x > 48:
        trip.walk(1 / 60, bodies)

    # Two body lengths away it is already off its line, never having touched.
    assert npc.position.y != HALLWAY_NPC_WESTBOUND_Y
    assert trip.walker.blocked_s == 0


def test_two_npcs_meeting_head_on_both_keep_right() -> None:
    y = 620
    west = _npc(HALLWAY, (1100, y))
    east = _npc(HALLWAY, (900, y))
    west_trip = _trip(west, [(700, y)])
    east_trip = _trip(east, [(1300, y)])
    trips = [west_trip, east_trip]
    bodies = _hall_bodies([west, east], trips)
    lowest = {"west": y, "east": y}

    def check() -> None:
        assert not west.rect.colliderect(east.rect)
        lowest["west"] = min(lowest["west"], west.position.y)
        lowest["east"] = max(lowest["east"], east.position.y)

    _velocity_tracked_walk(trips, bodies, 4 * 60, check)

    # Walking left, its right is up the screen; walking right, down.
    assert lowest["west"] < y
    assert lowest["east"] > y
    assert west_trip.waypoints == [] and east_trip.waypoints == []
    assert west_trip.walker.pass_throughs == east_trip.walker.pass_throughs == 0


def test_head_on_at_the_edge_of_the_floor_still_gets_past() -> None:
    # As seen in play: two NPCs meeting along the very top of the floor,
    # with the player just below them.
    y = HALLWAY_NPC_DOOR_Y
    west = _npc(HALLWAY, (1100, y))
    east = _npc(HALLWAY, (900, y))
    player = _player_at((1000, y + 26))
    west_trip = _trip(west, [(700, y)])
    east_trip = _trip(east, [(1300, y)])
    trips = [west_trip, east_trip]
    bodies = _hall_bodies([west, east], trips, player)

    def check() -> None:
        assert not west.rect.colliderect(east.rect)
        for npc in (west, east):
            assert not npc.rect.colliderect(player.rect)
            assert npc.rect.top >= HALLWAY_MAP.walkable_bounds[1]

    _velocity_tracked_walk(trips, bodies, 6 * 60, check)

    assert west_trip.waypoints == [] and east_trip.waypoints == []
    assert west_trip.walker.pass_throughs == east_trip.walker.pass_throughs == 0


def test_npc_goes_round_on_the_side_with_room() -> None:
    y = HALLWAY_NPC_WESTBOUND_Y
    standing = _npc(HALLWAY, (1000, y))
    # Someone else stands just above, so the way round is below.
    above = _npc(HALLWAY, (1000, y - 26))
    npc = _npc(HALLWAY, (1100, y))
    trip = _trip(npc, [(800, y)])
    bodies = _hall_bodies([standing, above, npc], [trip])
    highest = y

    for _ in range(4 * 60):
        trip.walk(1 / 60, bodies)
        highest = min(highest, npc.position.y)
        assert not npc.rect.colliderect(standing.rect)
        assert not npc.rect.colliderect(above.rect)

    assert highest == y
    assert trip.waypoints == []


# --- 07B-2: back onto the route, and stuck means no progress ----------------


def test_npc_going_round_someone_returns_to_its_route_before_the_corner() -> None:
    # Going up a lane to a corner (then left): forced round the left side of
    # someone in the lane, it used to drop the corner and cut across
    # towards the next point (through whoever stands there, such as a line
    # for a stall). Now it gets back into the lane and turns at the corner.
    standing = _npc("mens", (404, 440))
    right_side = _npc("mens", (440, 440))
    npc = _npc("mens", (404, 500))
    trip = _trip(npc, [(404, 303), (380, 303)])
    bodies = _bodies([standing, right_side, npc])

    went_left = False
    at_corner = False
    for _ in range(4 * 60):
        trip.walk(1 / 60, bodies)
        went_left = went_left or npc.position.x < 390
        at_corner = at_corner or npc.position.distance_to((404, 303)) < 1
        assert not npc.rect.colliderect(standing.rect)
        assert not npc.rect.colliderect(right_side.rect)

    assert went_left
    assert at_corner
    assert trip.waypoints == []


def test_npc_still_getting_no_nearer_passes_through_after_a_new_blocker() -> None:
    # 07B-2: being stopped by someone else does not restart the count; only
    # getting nearer the goal does (it used to, so an NPC going round and
    # round in a crowd never got out).
    npc = _npc("mens", (400, 400))
    first = _npc("mens", (400, 400 - NPC.SIZE))
    second = _npc("mens", (600, 600))
    trip = _trip(npc, [(400, 100)])
    bodies = _bodies([npc, first, second])

    for _ in range(60):
        trip.walk(1 / 60, bodies, may_detour=False)
    assert trip.walker.blocked_by is first
    # Someone else steps in as the first one leaves, a few pixels further on.
    first.place("mens", (600, 300))
    second.place("mens", (400, npc.position.y - NPC.SIZE - 4))
    for _ in range(round((PASS_THROUGH_AFTER_S - 1 + 0.2) * 60)):
        trip.walk(1 / 60, bodies, may_detour=False)
        if trip.walker.passing_through:
            break

    assert trip.walker.pass_throughs == 1


def test_npc_catching_up_with_a_slower_one_follows_without_bumping() -> None:
    # 07B-2 (07C-2 again): no way round (``may_detour`` off), it slows to
    # the pace of the one ahead instead of walking into it every frame.
    slow = _npc(HALLWAY, (1000, HALLWAY_NPC_WESTBOUND_Y), speed=100)
    fast = _npc(HALLWAY, (1060, HALLWAY_NPC_WESTBOUND_Y), speed=200)
    slow_trip = _trip(slow, [(200, HALLWAY_NPC_WESTBOUND_Y)])
    fast_trip = _trip(fast, [(200, HALLWAY_NPC_WESTBOUND_Y)])
    bodies = _bodies([slow, fast])

    for _ in range(3 * 60):
        for trip in (slow_trip, fast_trip):
            before = pygame.Vector2(trip.npc.position)
            trip.walk(1 / 60, bodies, may_detour=False)
            trip.walker.velocity = (trip.npc.position - before) * 60
        assert fast_trip.walker.blocked_by is None
        assert not fast.rect.colliderect(slow.rect)

    gap = fast.position.x - slow.position.x - NPC.SIZE
    assert 0 <= gap <= SLOW_DOWN_GAP


def _pace_behind(ahead_speed: float, gap: float, **state) -> tuple[float, float]:
    """(pace, own speed) of an NPC walking west ``gap`` behind one going
    ``ahead_speed`` the same way."""
    ahead = _npc(HALLWAY, (1000, HALLWAY_NPC_WESTBOUND_Y))
    npc = _npc(HALLWAY, (1000 + NPC.SIZE + gap, HALLWAY_NPC_WESTBOUND_Y), speed=200)
    ahead_trip = _trip(ahead, [(200, HALLWAY_NPC_WESTBOUND_Y)])
    ahead_trip.walker.velocity = pygame.Vector2(-ahead_speed, 0)
    trip = _trip(npc, [(200, HALLWAY_NPC_WESTBOUND_Y)])
    for name, value in state.items():
        setattr(trip.walker, name, value)
    walkers = {ahead: ahead_trip.walker, npc: trip.walker}
    bodies = Bodies([ahead, npc], None, None, walkers.get)
    return trip.walker._pace(trip.waypoints, bodies), npc.walk_speed


def test_npc_slows_down_only_close_behind_someone_slower() -> None:
    pace, speed = _pace_behind(100, SLOW_DOWN_GAP + 10)
    assert pace == speed
    pace, speed = _pace_behind(100, (SLOW_DOWN_GAP + SLOW_DOWN_STOP_GAP) / 2)
    assert 100 < pace < speed
    pace, _ = _pace_behind(100, SLOW_DOWN_STOP_GAP / 2)
    assert pace == pytest.approx(100)
    # Someone as fast or faster: no need.
    pace, speed = _pace_behind(250, 2)
    assert pace == speed


def test_npc_behind_someone_standing_keeps_a_share_of_its_pace() -> None:
    # Enough to reach them and get stuck, so the ways out of a jam start.
    pace, speed = _pace_behind(0, 1)
    assert pace == pytest.approx(speed * SLOW_DOWN_MIN_SHARE)


@pytest.mark.parametrize(
    "state",
    [
        # Going round someone (stepping aside of someone coming the other
        # way, or catching up): the side step is not slowed.
        {"detour": [(1050, HALLWAY_NPC_WESTBOUND_Y - 26)]},
        # Passing through a jam: out of it at full pace.
        {"passing_through": True},
    ],
)
def test_npc_does_not_slow_down_going_round_or_through(state) -> None:
    pace, speed = _pace_behind(0, 2, **state)
    assert pace == speed


# --- 07B-3a.2: seeing ahead in a restroom ------------------------------------


def test_npc_stops_a_little_short_of_someone_standing_in_a_restroom() -> None:
    ahead = _npc("mens", (400, 300))
    npc = _npc("mens", (400, 340))
    trip = _trip(npc, [(400, 100)])
    bodies = _bodies([ahead, npc])

    for _ in range(60):
        trip.walk(1 / 60, bodies, may_detour=False)

    # Not right up against them: room to turn and go round.
    assert HOLD_GAP - 1 <= npc.rect.top - ahead.rect.bottom <= HOLD_GAP + 1
    assert trip.walker.blocked_by is ahead


def test_npc_does_not_hold_back_from_someone_beyond_where_it_stops() -> None:
    # The one ahead of its place in a line: it walks right up to its place.
    ahead = _npc("mens", (400, 300))
    npc = _npc("mens", (400, 340))
    trip = _trip(npc, [(400, 324)])
    bodies = _bodies([ahead, npc])

    for _ in range(60):
        trip.walk(1 / 60, bodies, may_detour=False)

    assert npc.position == pygame.Vector2(400, 324)


def test_walker_counts_how_long_it_has_stood_still() -> None:
    walker = NPCTrip(_npc("mens", (400, 300)), 1).walker

    walker.record_motion(pygame.Vector2(), 0.5)
    walker.record_motion(pygame.Vector2(0.5, 0), 0.25)
    assert walker.still_s == pytest.approx(0.75)
    walker.record_motion(pygame.Vector2(30, 0), 0.25)
    assert walker.still_s == 0


def test_bodies_tell_how_long_someone_has_stood_still() -> None:
    npc = _npc("mens", (400, 300))
    walker = NPCTrip(npc, 1).walker
    walker.record_motion(pygame.Vector2(), 2.0)
    player = _player_at((300, 300))
    bodies = Bodies(
        [npc], "mens", lambda: player.rect, {npc: walker}.get, player_still_s=0.5
    )

    assert bodies.still_s_of(npc) == pytest.approx(2.0)
    assert bodies.still_s_of(PLAYER) == pytest.approx(0.5)


def test_scene_manager_counts_how_long_the_player_has_stood_still() -> None:
    manager = SceneManager(npc_traffic=False)
    manager.start_game("male")

    for _ in range(30):
        manager.update(1 / 60, _keys())
    assert manager.player_still_s == pytest.approx(0.5)
    assert manager.bodies().still_s_of(PLAYER) == pytest.approx(0.5)
    manager.update(1 / 60, _keys(d=True))
    assert manager.player_still_s == 0


def test_walking_a_way_round_does_not_count_as_stuck() -> None:
    # Going round someone takes it away from its goal for a while: that is
    # not being stuck (or it would push through the next one it meets).
    npc = _npc("mens", (400, 300))
    trip = _trip(npc, [(400, 100)])
    trip.walker.detour = [(470, 300), (470, 250)]
    trip.walk(1 / 60, _bodies([npc]))
    trip.walker.stuck_s = 0.0

    for _ in range(25):
        trip.walk(1 / 60, _bodies([npc]))

    assert trip.walker.detour
    assert trip.walker.stuck_s == 0


def test_npc_held_back_counts_as_held_up_once_there() -> None:
    # Stopped short of someone, it does not creep on by rounding errors
    # (never counting as held up, so never going round them).
    # Coming at a slant, where the room left works out a hair over nothing.
    ahead = _npc("mens", (400, 300))
    npc = _npc("mens", (404, 380))
    trip = _trip(npc, [(290, 100)])
    bodies = _bodies([ahead, npc])

    for _ in range(90):
        trip.walk(1 / 60, bodies, may_detour=False)

    assert trip.walker.blocked_by is ahead
    assert trip.walker.blocked_s >= 0.5


def test_npc_does_not_hold_back_from_someone_beside_it() -> None:
    # Side by side, just touching: walking on (a hair downhill) is up to the
    # step itself, not a stop short of them.
    npc = _npc("mens", (400, 300))
    beside = _npc("mens", (407, 324))
    trip = _trip(npc, [(460, 301)])

    for _ in range(10):
        trip.walk(1 / 60, _bodies([npc, beside]), may_detour=False)

    assert npc.position.x > 403
