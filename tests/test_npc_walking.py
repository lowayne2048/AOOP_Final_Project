"""Task 05B: NPCs walk from a classroom to a stall and back."""

from random import Random

import pygame
import pytest

from game_map import GameMap
from map_data import (
    HALLWAY_MAP,
    HALLWAY_NPC_DOOR_Y,
    HALLWAY_NPC_EASTBOUND_Y,
    HALLWAY_NPC_WESTBOUND_Y,
    MENS_RESTROOM_MAP,
    RESTROOM_NPC_ENTRY,
    WOMENS_RESTROOM_MAP,
    classroom_door_x,
    hallway_restroom_door_x,
)
from map_renderer import MapRenderer
from npc_trip import TripPhase
from restroom_traffic import HALLWAY, RestroomTraffic
from traffic_settings import TrafficSettings
from scenes import GameState, RestroomScene, SceneManager, update_stall_doors
from stall import Availability, DoorState, LockState
from stall_manager import StallManager


@pytest.fixture(autouse=True)
def initialize_pygame_font() -> None:
    pygame.font.init()


MAPS = {"mens": MENS_RESTROOM_MAP, "womens": WOMENS_RESTROOM_MAP}
ALL_STALLS = [
    (restroom_id, config.stall_id)
    for restroom_id, map_data in MAPS.items()
    for config in map_data.stalls
]
FULL_TRIP = [
    TripPhase.TO_RESTROOM,
    TripPhase.TO_STALL,
    TripPhase.OPENING_DOOR,
    TripPhase.ENTERING,
    TripPhase.USING,
    TripPhase.OPENING_TO_LEAVE,
    TripPhase.STEPPING_OUT,
    TripPhase.TO_EXIT,
    TripPhase.TO_CLASSROOM,
]


class World:
    """One restroom's traffic with its doors, run frame by frame like the game."""

    def __init__(self, restroom_id: str = "mens", seed: int = 1, **settings) -> None:
        settings.setdefault("arrival_interval_s", (999.0, 999.0))
        self.traffic = RestroomTraffic(
            StallManager.from_map_data(MAPS[restroom_id]),
            Random(seed),
            TrafficSettings(**settings),
        )
        self.stalls = self.traffic.stall_manager
        self.game_map = GameMap(MAPS[restroom_id], self.stalls)
        self.reserved = lambda stall: False
        self.player_rects: tuple[pygame.Rect, ...] = ()
        self.on_frame = lambda: None

    def tick(self, dt: float = 1 / 60) -> None:
        self.traffic.update(dt, self.reserved)
        update_stall_doors(
            self.game_map,
            dt,
            (self.traffic.restroom_rects(), self.traffic.doors_held_open()),
            self.player_rects,
        )
        self.on_frame()

    def run(self, seconds: float) -> None:
        for _ in range(round(seconds * 60)):
            self.tick()

    def run_until(self, condition, limit_s: float = 120) -> None:
        for _ in range(round(limit_s * 60)):
            if condition():
                return
            self.tick()
        raise AssertionError("condition not reached in time")

    def send_one(self):
        self.traffic._next_arrival_s = 0.001
        self.tick()
        self.traffic._next_arrival_s = 999.0
        return self.traffic.trips[-1]


def _only_stall_free(world: World, stall_id: str) -> None:
    for stall in world.stalls.stalls.values():
        if stall.stall_id != stall_id:
            stall.set_availability(Availability.OUT_OF_ORDER)


# --- Setting off ---------------------------------------------------------------


@pytest.mark.parametrize("restroom_id", ["mens", "womens"])
def test_npc_sets_off_from_a_classroom_door_towards_its_restroom(restroom_id: str) -> None:
    world = World(restroom_id)

    trip = world.send_one()
    npc = trip.npc

    assert trip.phase is TripPhase.TO_RESTROOM
    assert npc.location == HALLWAY
    # 06C-1: out of the classroom door first, then along a lane; 06C-3:
    # the lane for the way it walks (upper going left, lower going right).
    # 07C-1: by the classroom door nearer the restroom.
    door_x = hallway_restroom_door_x(restroom_id)
    start_x = classroom_door_x(trip.class_number, door_x)
    lane_y = HALLWAY_NPC_WESTBOUND_Y if door_x < start_x else HALLWAY_NPC_EASTBOUND_Y
    assert npc.position.x == start_x
    assert npc.position.y == HALLWAY_NPC_DOOR_Y
    before = abs(npc.position.x - door_x)
    world.run(1.0)
    assert abs(npc.position.x - door_x) < before
    assert npc.position.y == lane_y


def test_npcs_come_from_every_classroom_and_walk_slower_than_the_player() -> None:
    world = World(seed=3)
    trips = [world.send_one() for _ in range(80)]

    assert {trip.class_number for trip in trips} == {1, 2, 3, 4, 5, 6}
    assert all(140 <= trip.npc.walk_speed <= 200 for trip in trips)


def test_npc_walks_at_its_own_speed() -> None:
    world = World()
    trip = world.send_one()
    npc = trip.npc
    # 06C-1: measure along the lane, past the turn out of the classroom door.
    world.run_until(
        lambda: npc.position.y in (HALLWAY_NPC_WESTBOUND_Y, HALLWAY_NPC_EASTBOUND_Y)
    )
    start = npc.position.copy()

    world.run(1.0)

    assert npc.position.distance_to(start) == pytest.approx(npc.walk_speed, rel=0.02)


# --- The whole trip ------------------------------------------------------------


@pytest.mark.parametrize(("restroom_id", "stall_id"), ALL_STALLS)
def test_full_trip_to_every_stall_stays_clear_of_walls_and_doors(
    restroom_id: str,
    stall_id: str,
) -> None:
    world = World(restroom_id, seed=7)
    _only_stall_free(world, stall_id)
    trip = world.send_one()
    npc = trip.npc
    phases = [trip.phase]
    stall = world.stalls.get_stall(stall_id)

    def check() -> None:
        if trip.phase is not phases[-1]:
            phases.append(trip.phase)
        if npc.location != restroom_id:
            return
        rect = npc.rect
        assert world.game_map.walkable_bounds.contains(rect)
        assert not any(rect.colliderect(wall) for wall in world.game_map.walls)
        assert not any(rect.colliderect(fixture) for fixture in world.game_map.fixtures)
        for other in world.stalls.stalls.values():
            assert not other.door.intersects_rect(rect), trip.phase

    world.on_frame = check
    world.run_until(lambda: npc not in world.traffic.npcs, 300)

    assert phases == FULL_TRIP
    assert npc.location is None
    assert npc.position.x == classroom_door_x(
        trip.class_number, hallway_restroom_door_x(restroom_id)
    )
    assert stall.occupant is None
    assert npc.current_stall is None
    world.run(3)
    assert stall.door_state is DoorState.CLOSED
    assert stall.lock_state is LockState.UNLOCKED


def test_npc_enters_the_restroom_at_the_entrance_and_picks_a_stall_there() -> None:
    world = World()
    trip = world.send_one()
    npc = trip.npc

    world.run_until(lambda: npc.location == "mens", 60)

    assert trip.phase is TripPhase.TO_STALL
    assert trip.stall is not None
    assert npc.position.distance_to(RESTROOM_NPC_ENTRY) <= npc.walk_speed / 60 + 1e-6
    assert trip.stall.occupant is None  # not taken until it reaches the door


def test_stall_is_taken_when_the_npc_reaches_its_door() -> None:
    world = World()
    trip = world.send_one()
    world.run_until(lambda: trip.phase is TripPhase.OPENING_DOOR, 60)
    stall = trip.stall

    assert stall.occupant is trip.npc
    assert stall.is_near_interaction_point(trip.npc.position)
    assert stall.door_state in (DoorState.OPENING, DoorState.OPEN)
    # Knocking now gets an answer.
    assert stall.knock().npc_reaction is not None


def test_npc_only_walks_in_once_the_door_is_fully_open() -> None:
    world = World()
    trip = world.send_one()
    world.run_until(lambda: trip.phase is TripPhase.OPENING_DOOR, 60)
    stall = trip.stall

    world.run_until(lambda: trip.phase is TripPhase.ENTERING, 5)

    assert stall.door.is_fully_open


def test_door_closes_behind_the_npc_once_it_is_inside() -> None:
    for seed in range(20):
        world = World(seed=seed)
        trip = world.send_one()
        world.run_until(lambda: trip.phase is TripPhase.USING, 60)
        stall = trip.stall
        assert stall.is_inside(trip.npc.position)
        assert stall.lock_state is LockState.UNLOCKED  # door still open

        world.run(3)

        assert stall.door_state is DoorState.CLOSED


def test_some_npcs_lock_and_lock_only_with_the_door_closed() -> None:
    locked = 0
    for seed in range(30):
        world = World(seed=seed)
        trip = world.send_one()

        def check() -> None:
            if trip.stall is not None and trip.stall.lock_state is LockState.LOCKED:
                assert trip.stall.door.is_fully_closed

        world.on_frame = check
        world.run_until(lambda: trip.phase is TripPhase.USING, 60)
        world.run(3)
        locked += trip.stall.lock_state is LockState.LOCKED

    assert 0 < locked < 30


def test_npc_leaving_holds_its_door_open_until_it_is_out() -> None:
    world = World(seed=2, initial_occupancy=(1.0, 1.0))
    world.traffic.populate_initial()
    stall = world.stalls.get_stall("mens-1")
    trip = world.traffic.trip_of(stall.occupant)
    trip.npc.begin_stall_use(0.01)

    world.run_until(lambda: trip.phase is TripPhase.STEPPING_OUT, 5)
    assert stall in world.traffic.doors_held_open()

    while trip.phase is TripPhase.STEPPING_OUT:
        assert stall.door.is_fully_open
        world.tick()

    assert stall.occupant is None
    world.run(3)
    assert stall.door_state is DoorState.CLOSED


def test_npc_inside_a_closed_stall_is_hidden_but_visible_while_walking() -> None:
    world = World()
    trip = world.send_one()
    npc = trip.npc

    assert npc in world.traffic.visible_npcs(HALLWAY)
    world.run_until(lambda: npc.location == "mens", 60)
    assert npc in world.traffic.visible_npcs("mens")
    world.run_until(lambda: trip.phase is TripPhase.USING, 30)
    assert npc in world.traffic.visible_npcs("mens")  # door not shut yet
    world.run(3)
    assert trip.stall.door.is_fully_closed
    assert npc not in world.traffic.visible_npcs("mens")
    assert npc not in world.traffic.visible_npcs(HALLWAY)


# --- Changing plans --------------------------------------------------------------


def test_npc_turns_back_when_no_stall_is_free() -> None:
    world = World()
    for stall in world.stalls.stalls.values():
        stall.set_availability(Availability.OUT_OF_ORDER)
    trip = world.send_one()
    npc = trip.npc

    world.run_until(lambda: npc.location == "mens", 60)
    assert trip.phase is TripPhase.TO_EXIT
    world.run_until(lambda: npc not in world.traffic.npcs, 60)
    assert npc.current_stall is None


def test_npc_picks_another_stall_when_the_player_takes_its_target() -> None:
    world = World(seed=4)
    trip = world.send_one()
    world.run_until(lambda: trip.phase is TripPhase.TO_STALL, 60)
    target = trip.stall
    world.reserved = lambda stall: stall is target

    world.tick()

    assert trip.phase is TripPhase.TO_STALL
    assert trip.stall is not None and trip.stall is not target
    world.run_until(lambda: trip.phase is TripPhase.USING, 30)
    assert target.occupant is None


def test_npc_lines_up_when_the_player_takes_the_only_free_stall() -> None:
    # 05C: instead of turning back (05B), it waits in line for the stall.
    world = World(seed=4)
    _only_stall_free(world, "mens-2")
    trip = world.send_one()
    world.run_until(lambda: trip.phase is TripPhase.TO_STALL, 60)
    stall = world.stalls.get_stall("mens-2")
    world.reserved = lambda candidate: candidate is stall

    world.tick()

    assert trip.phase is TripPhase.QUEUED
    assert trip.queue.stall is stall
    world.run(30)
    assert stall.occupant is None
    assert trip.phase is TripPhase.QUEUED


def test_npc_keeps_its_stall_once_it_has_started_opening_the_door() -> None:
    world = World()
    trip = world.send_one()
    world.run_until(lambda: trip.phase is TripPhase.OPENING_DOOR, 60)
    stall = trip.stall
    world.reserved = lambda candidate: candidate is stall

    world.run_until(lambda: trip.phase is TripPhase.USING, 10)

    assert stall.occupant is trip.npc


def test_npc_still_goes_in_when_its_door_was_opened_meanwhile() -> None:
    world = World(seed=5)
    _only_stall_free(world, "mens-1")
    trip = world.send_one()
    world.run_until(lambda: trip.phase is TripPhase.TO_STALL, 60)
    stall = world.stalls.get_stall("mens-1")
    stall.pull_door()

    world.run_until(lambda: trip.phase is TripPhase.USING, 30)

    assert stall.occupant is trip.npc


def test_two_npcs_never_head_for_the_same_stall() -> None:
    world = World(seed=6, arrival_interval_s=(0.3, 0.6))

    def check() -> None:
        targets = [trip.stall for trip in world.traffic.trips if trip.stall is not None]
        assert len(targets) == len(set(targets))

    world.on_frame = check
    world.run(120)


def test_doors_stop_short_of_a_player_standing_in_a_doorway_for_an_npc() -> None:
    world = World(seed=8)
    _only_stall_free(world, "mens-1")
    trip = world.send_one()
    world.run_until(lambda: trip.phase is TripPhase.USING, 60)
    stall = world.stalls.get_stall("mens-1")
    # The player steps into the doorway before the door has shut.
    x, y = stall.door_rect[0], stall.door_rect[1] + 20
    world.player_rects = (pygame.Rect(x - 4, y, 24, 24),)

    def check() -> None:
        for rect in (*world.player_rects, trip.npc.rect):
            assert not stall.door.intersects_rect(rect)

    world.on_frame = check
    world.run(3)
    assert not stall.door.is_fully_closed


# --- Determinism and long runs ---------------------------------------------------


def test_same_seed_gives_the_same_walks() -> None:
    def history(seed: int) -> list:
        world = World("womens", seed, arrival_interval_s=(2.0, 6.0))
        world.traffic.populate_initial()
        frames = []
        world.on_frame = lambda: frames.append(
            tuple(
                (trip.npc.npc_id, trip.phase, round(trip.npc.position.x, 3), round(trip.npc.position.y, 3))
                for trip in world.traffic.trips
            )
        )
        world.run(90)
        return frames

    assert history(11) == history(11)
    assert history(11) != history(12)


@pytest.mark.parametrize("restroom_id", ["mens", "womens"])
def test_busy_restroom_keeps_everyone_clear_of_walls_and_doors(restroom_id: str) -> None:
    world = World(restroom_id, seed=9, arrival_interval_s=(1.0, 3.0))
    world.traffic.populate_initial()
    finished = set()

    def check() -> None:
        for trip in world.traffic.trips:
            npc = trip.npc
            if npc.location != restroom_id:
                continue
            rect = npc.rect
            assert not any(rect.colliderect(wall) for wall in world.game_map.walls)
            assert not any(rect.colliderect(f) for f in world.game_map.fixtures)
            for stall in world.stalls.stalls.values():
                assert not stall.door.intersects_rect(rect)
        for stall in world.stalls.stalls.values():
            if stall.occupant is not None:
                assert world.traffic.trip_of(stall.occupant).stall is stall

    seen = set()

    def record() -> None:
        check()
        current = world.traffic.npcs
        finished.update(seen - current)
        seen.update(current)

    world.on_frame = record
    world.run(180)

    assert len(finished) >= 10


# --- In the game -----------------------------------------------------------------


def _keys() -> dict[int, bool]:
    return {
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


def _game(seed: int = 21) -> SceneManager:
    manager = SceneManager(MapRenderer(), npc_traffic=True, rng_seed=seed)
    manager.start_game("male")
    manager.urgency.base_urgency = 0
    return manager


def _play(manager: SceneManager, seconds: float) -> None:
    for _ in range(round(seconds * 60)):
        manager.urgency.base_urgency = 0
        manager.update(1 / 60, _keys())


def test_npcs_show_up_in_the_hallway_and_the_restroom_on_screen() -> None:
    manager = _game()
    screen = pygame.Surface((1280, 720))
    _play(manager, 20)

    assert manager.visible_npcs(HALLWAY)
    manager.render(screen)

    door = next(door for door in HALLWAY_MAP.doors if door.destination == "mens")
    manager.enter_restroom(door)
    _play(manager, 60)
    manager.render(screen)
    assert isinstance(manager.current_scene, RestroomScene)


def test_npcs_walk_while_the_player_is_in_the_other_place() -> None:
    manager = _game()
    door = next(door for door in HALLWAY_MAP.doors if door.destination == "womens")
    manager.enter_restroom(door)
    _play(manager, 20)
    hallway_npcs = {
        npc: npc.position.copy() for npc in manager.visible_npcs(HALLWAY)
    }
    _play(manager, 2)

    assert hallway_npcs
    assert any(npc.position != start for npc, start in hallway_npcs.items())


def test_pause_freezes_walking_npcs() -> None:
    manager = _game()
    _play(manager, 20)
    walkers = {
        trip.npc: trip.npc.position.copy()
        for traffic in manager.traffic.values()
        for trip in traffic.trips
    }
    manager.state = GameState.PAUSED

    _play(manager, 10)

    assert walkers
    assert all(npc.position == start for npc, start in walkers.items())


def test_restroom_on_screen_doors_treat_npcs_as_obstacles() -> None:
    manager = _game(seed=4)
    door = next(door for door in HALLWAY_MAP.doors if door.destination == "mens")
    manager.enter_restroom(door)
    scene = manager.current_scene
    traffic = manager.traffic["mens"]

    for _ in range(240 * 60):
        manager.urgency.base_urgency = 0
        manager.update(1 / 60, _keys())
        for rect in traffic.restroom_rects():
            for stall in scene.stall_manager.stalls.values():
                assert not stall.door.intersects_rect(rect)
