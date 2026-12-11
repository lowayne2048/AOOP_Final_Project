"""Task 05C: lines in front of stalls. The player never cuts in; NPCs may."""

import pygame
import pytest

from game_map import GameMap
from gender import Gender
from map_data import (
    HALLWAY_MAP,
    MENS_RESTROOM_MAP,
    STALL_QUEUE_CAPACITY,
    STALL_QUEUE_FRONT_X,
    STALL_QUEUE_SPACING,
    WOMENS_RESTROOM_MAP,
)
from map_renderer import MapRenderer
from npc import (
    FemaleDelinquentStudent,
    FemaleLonerStudent,
    FemaleNormalStudent,
    MaleDelinquentStudent,
    MaleLonerStudent,
    MaleNPC,
    MaleNormalStudent,
)
from npc_trip import TripPhase
from scenes import RestroomScene, SceneManager, _ordinal
from stall import Availability
from stall_manager import StallManager
from stall_queue import PLAYER, StallQueue
from test_npc_walking import World, _only_stall_free


@pytest.fixture(autouse=True)
def initialize_pygame_font() -> None:
    pygame.font.init()


MAPS = {"mens": MENS_RESTROOM_MAP, "womens": WOMENS_RESTROOM_MAP}
ALL_STALLS = [
    (restroom_id, config.stall_id)
    for restroom_id, map_data in MAPS.items()
    for config in map_data.stalls
]


def _queue(stall_id: str = "mens-1") -> StallQueue:
    manager = StallManager.from_map_data(MENS_RESTROOM_MAP)
    return StallQueue(manager.get_stall(stall_id))


def _npc(name: str = "npc") -> MaleNPC:
    return MaleNPC(name, name)


# --- StallQueue ------------------------------------------------------------------


def test_queue_keeps_arrival_order() -> None:
    queue = _queue()
    first, second = _npc("a"), _npc("b")

    assert queue.join(first) == 0
    assert queue.join(second) == 1
    assert queue.join(PLAYER) == 2

    assert queue.members == (first, second, PLAYER)
    assert queue.head is first
    assert queue.position_of(PLAYER) == 2
    assert queue.remove(first)
    assert queue.head is second
    assert queue.position_of(PLAYER) == 1
    assert not queue.remove(first)


def test_queue_has_a_capacity() -> None:
    queue = _queue()
    for index in range(STALL_QUEUE_CAPACITY):
        queue.join(_npc(str(index)))

    assert queue.is_full
    with pytest.raises(ValueError, match="full"):
        queue.join(_npc("late"))


def test_nobody_can_join_twice() -> None:
    queue = _queue()
    npc = _npc()
    queue.join(npc)

    with pytest.raises(ValueError, match="already"):
        queue.join(npc)


def test_npc_can_cut_in_to_the_front_ahead_of_the_player() -> None:
    queue = _queue()
    queue.join(PLAYER)
    queue.join(_npc("b"))
    cutter = _npc("cutter")

    assert queue.join(cutter, cut_in=True) == 0

    assert queue.head is cutter
    assert queue.position_of(PLAYER) == 1


def _squeezing_queue() -> StallQueue:
    manager = StallManager.from_map_data(MENS_RESTROOM_MAP)
    return StallQueue(manager.get_stall("mens-1"), squeeze_cut_ins=True)


def test_squeezing_in_a_cutter_stands_half_a_place_ahead_and_nobody_steps_back() -> None:
    # R1d-3c-2e (V5, the user's rule): someone cutting in squeezes in.
    queue = _squeezing_queue()
    line = queue.line
    queue.join(_npc("a"))
    queue.join(PLAYER)
    before = [queue.spot(index) for index in range(2)]
    cutter = _npc("cutter")

    assert queue.join(cutter, cut_in=True) == 0

    assert queue.squeezed
    assert queue.position_of(PLAYER) == 2
    assert [queue.spot(1), queue.spot(2)] == before
    assert line.along(queue.spot(0)) == line.along(line.head) - line.spacing / 2
    assert line.across(queue.spot(0)) == line.across(line.head)
    # Gone in, nobody moves up either.
    queue.remove(cutter)
    assert not queue.squeezed
    assert [queue.spot(0), queue.spot(1)] == before


def test_squeezing_in_takes_no_place_and_only_one_at_a_time() -> None:
    queue = _squeezing_queue()
    for index in range(queue.capacity - 1):
        queue.join(_npc(f"n{index}"))
    queue.join(_npc("cutter"), cut_in=True)
    assert not queue.is_full
    second = _npc("second")
    assert queue.join(second, cut_in=True) == queue.capacity
    assert queue.is_full
    assert queue.spot(queue.capacity) == queue.line.place(queue.capacity - 1)


def test_squeezing_in_with_nobody_in_line_is_just_joining() -> None:
    queue = _squeezing_queue()
    queue.join(_npc("cutter"), cut_in=True)
    assert not queue.squeezed
    assert queue.spot(0) == queue.line.place(0)


def test_player_cannot_cut_in() -> None:
    queue = _queue()
    queue.join(_npc())

    with pytest.raises(ValueError, match="cannot cut in"):
        queue.join(PLAYER, cut_in=True)
    assert PLAYER not in queue


def test_queue_spots_run_left_from_the_aisle_in_front_of_the_door() -> None:
    queue = _queue("mens-2")
    _, door_y = queue.stall.interaction_point

    assert queue.spot(0) == (STALL_QUEUE_FRONT_X, door_y)
    assert queue.spot(1) == (STALL_QUEUE_FRONT_X - STALL_QUEUE_SPACING, door_y)
    with pytest.raises(IndexError):
        queue.spot(STALL_QUEUE_CAPACITY)


def test_queue_lane_is_the_strip_in_front_of_its_own_door() -> None:
    queue = _queue("mens-2")
    x, y = queue.stall.interaction_point

    assert queue.lane_contains((x, y))
    for index in range(STALL_QUEUE_CAPACITY):
        assert queue.lane_contains(queue.spot(index))
    assert not queue.lane_contains(queue.stall.npc_use_point)  # inside the stall
    assert not queue.lane_contains((x, y + 60))  # another stall's line
    assert not queue.lane_contains((150, y))  # far over by the urinals


@pytest.mark.parametrize(("restroom_id", "stall_id"), ALL_STALLS)
def test_every_queue_spot_is_clear_and_keeps_out_of_the_doorway(
    restroom_id: str,
    stall_id: str,
) -> None:
    stall_manager = StallManager.from_map_data(MAPS[restroom_id])
    game_map = GameMap(MAPS[restroom_id], stall_manager)
    stall = stall_manager.get_stall(stall_id)
    queue = StallQueue(stall)

    for index in range(STALL_QUEUE_CAPACITY):
        rect = pygame.Rect(0, 0, 24, 24)
        rect.center = queue.spot(index)
        assert not game_map.blocks(rect)
        # Waiting people never hold the door open, so it shuts on whoever
        # is inside and they can lock it.
        for other in stall_manager.stalls.values():
            assert not game_map.should_hold_stall_door_open(other, (rect,))
            other.door.snap_open()
            assert not other.door.intersects_rect(rect)


# --- Cutting in by personality -------------------------------------------------------


@pytest.mark.parametrize(
    ("male_type", "female_type", "chance"),
    [
        (MaleNormalStudent, FemaleNormalStudent, 0.05),
        (MaleDelinquentStudent, FemaleDelinquentStudent, 0.5),
        (MaleLonerStudent, FemaleLonerStudent, 0.0),
    ],
)
def test_cut_in_chance_comes_from_personality(male_type, female_type, chance) -> None:
    assert male_type.CUT_IN_CHANCE == chance
    assert female_type.CUT_IN_CHANCE == chance


# --- NPCs in line ----------------------------------------------------------------------


class QueueWorld(World):
    """A restroom with traffic where the player may stand somewhere."""

    def __init__(self, *args, **kwargs) -> None:
        super().__init__(*args, **kwargs)
        self.player_pos = None
        self.reserved = self._player_reserves

    def _player_reserves(self, stall) -> bool:
        return self.player_pos is not None and self.traffic.player_reserves(
            stall,
            self.player_pos,
        )

    def tick(self, dt: float = 1 / 60) -> None:
        self.traffic.update_player(self.player_pos)
        if self.player_pos is not None:
            rect = pygame.Rect(0, 0, 24, 24)
            rect.center = self.player_pos
            self.player_rects = (rect,)
        else:
            self.player_rects = ()
        super().tick(dt)


def _occupy_all(world: World, stay_s: float = 999.0) -> None:
    """Every usable stall has someone inside for a long time."""
    world.traffic._settings = world.traffic._settings.__class__(
        **{**world.traffic._settings.__dict__, "initial_occupancy": (1.0, 1.0)}
    )
    world.traffic.populate_initial()
    for trip in world.traffic.trips:
        trip.npc.begin_stall_use(stay_s)


def _fill_queue(world: World, stall_id: str, count: int) -> list[MaleNPC]:
    queue = world.traffic.queue_for(world.stalls.get_stall(stall_id))
    members = [_npc(f"{stall_id}-waiting-{index}") for index in range(count)]
    for member in members:
        queue.join(member)
    return members


def test_npc_lines_up_when_no_stall_is_free() -> None:
    world = QueueWorld(seed=1)
    _occupy_all(world)
    trip = world.send_one()

    # 07D-2: nobody inside can be seen through the shut doors, so it tries
    # them first, and lines up only once it knows they are all taken.
    world.run_until(lambda: trip.phase is TripPhase.QUEUED, 60)

    assert trip.known_taken == set(world.traffic.stall_manager.stalls.values())
    assert trip.queue.position_of(trip.npc) == 0
    world.run(5)
    assert trip.npc.position == pygame.Vector2(trip.queue.spot(0))


def test_npc_picks_the_shortest_line() -> None:
    world = QueueWorld(seed=2)
    _occupy_all(world)
    _fill_queue(world, "mens-1", 2)
    _fill_queue(world, "mens-2", 1)
    _fill_queue(world, "mens-3", 2)
    trip = world.send_one()

    world.run_until(lambda: trip.npc.location == "mens", 60)

    assert trip.queue.stall.stall_id == "mens-2"
    assert trip.queue.position_of(trip.npc) in (0, 1)  # may cut in


def test_npc_goes_back_when_every_line_is_full() -> None:
    world = QueueWorld(seed=3)
    _occupy_all(world)
    for stall_id in ("mens-1", "mens-2", "mens-3"):
        _fill_queue(world, stall_id, STALL_QUEUE_CAPACITY)
    trip = world.send_one()

    world.run_until(lambda: trip.npc.location == "mens", 60)

    assert trip.phase is TripPhase.TO_EXIT
    world.run_until(lambda: trip.npc not in world.traffic.npcs, 60)


def test_first_in_line_goes_in_when_the_stall_frees_and_the_rest_move_up() -> None:
    world = QueueWorld(seed=4, arrival_interval_s=(0.5, 0.5))
    _only_stall_free(world, "mens-1")
    stall = world.stalls.get_stall("mens-1")
    world.run_until(lambda: stall.occupant is not None, 60)
    inside = stall.occupant
    inside.begin_stall_use(999)
    queue = world.traffic.queue_for(stall)
    world.run_until(lambda: len(queue) >= 3, 60)
    world.traffic._next_arrival_s = 999.0
    first, second = queue.members[0], queue.members[1]
    world.run(10)  # everyone reaches their spot

    inside.begin_stall_use(0.01)
    world.run_until(lambda: stall.occupant is first, 20)

    assert queue.head is second
    world.run(2)
    assert second.position == pygame.Vector2(queue.spot(0))
    trip = world.traffic.trip_of(first)
    world.run_until(lambda: trip.phase is TripPhase.USING, 20)


def test_a_cutting_npc_goes_to_the_front(monkeypatch) -> None:
    monkeypatch.setattr(MaleDelinquentStudent, "CUT_IN_CHANCE", 1.0)
    world = QueueWorld(
        seed=5,
        npc_types={Gender.MALE: ((MaleDelinquentStudent, 1.0),)},
    )
    _occupy_all(world)
    waiting = _fill_queue(world, "mens-1", 2)
    _fill_queue(world, "mens-2", 3)
    _fill_queue(world, "mens-3", 3)
    trip = world.send_one()

    world.run_until(lambda: trip.npc.location == "mens", 60)

    queue = world.traffic.queue_for(world.stalls.get_stall("mens-1"))
    assert queue.members == (trip.npc, *waiting)


def test_a_loner_never_cuts_in() -> None:
    world = QueueWorld(
        seed=6,
        npc_types={Gender.MALE: ((MaleLonerStudent, 1.0),)},
    )
    _occupy_all(world)
    for _ in range(STALL_QUEUE_CAPACITY):
        trip = world.send_one()
        world.run_until(lambda: trip.phase is TripPhase.QUEUED, 60)
        assert trip.queue.members[-1] is trip.npc


def test_a_line_means_someone_is_inside() -> None:
    world = QueueWorld("womens", seed=7, arrival_interval_s=(1.0, 2.0))
    world.traffic.populate_initial()
    empty_with_line = {}
    seen_lines = []

    def check() -> None:
        claimed = {trip.stall for trip in world.traffic.trips if trip.stall is not None}
        for queue in world.traffic.queues:
            stall = queue.stall
            if len(queue) and stall.occupant is None and stall not in claimed:
                empty_with_line[stall] = empty_with_line.get(stall, 0) + 1
                # Only for the moment between one person leaving and the
                # next in line setting off.
                assert empty_with_line[stall] <= 1
            else:
                empty_with_line[stall] = 0
            if len(queue):
                seen_lines.append(len(queue))

    world.on_frame = check
    world.run(180)

    assert seen_lines and max(seen_lines) >= 2


# --- The player in line ---------------------------------------------------------------


def _stand_at_door(world: QueueWorld, stall_id: str) -> None:
    world.player_pos = world.stalls.get_stall(stall_id).interaction_point


def test_player_joins_a_line_by_standing_in_front_of_the_stall() -> None:
    world = QueueWorld()
    _occupy_all(world)
    stall = world.stalls.get_stall("mens-2")
    queue = world.traffic.queue_for(stall)
    waiting = _fill_queue(world, "mens-2", 2)

    world.player_pos = queue.spot(3)
    world.tick()

    assert queue.members == (*waiting, PLAYER)
    assert world.traffic.player_place() == (stall, 2)


def test_player_who_walks_up_to_the_door_still_goes_to_the_back() -> None:
    world = QueueWorld()
    _occupy_all(world)
    stall = world.stalls.get_stall("mens-1")
    waiting = _fill_queue(world, "mens-1", 2)

    _stand_at_door(world, "mens-1")
    world.tick()

    queue = world.traffic.queue_for(stall)
    assert queue.members == (*waiting, PLAYER)
    assert not world.traffic.player_reserves(stall, world.player_pos)


def test_player_leaves_the_line_by_stepping_away() -> None:
    world = QueueWorld()
    _occupy_all(world)
    queue = world.traffic.queue_for(world.stalls.get_stall("mens-1"))
    _stand_at_door(world, "mens-1")
    world.tick()
    assert PLAYER in queue

    world.player_pos = (200, 300)
    world.tick()

    assert PLAYER not in queue
    assert world.traffic.player_place() is None


def test_player_cannot_join_a_full_line() -> None:
    world = QueueWorld()
    _occupy_all(world)
    queue = world.traffic.queue_for(world.stalls.get_stall("mens-1"))
    _fill_queue(world, "mens-1", STALL_QUEUE_CAPACITY)

    _stand_at_door(world, "mens-1")
    world.tick()

    assert PLAYER not in queue


def test_player_is_never_in_a_line_for_an_unusable_stall() -> None:
    world = QueueWorld()
    stall = world.stalls.get_stall("mens-1")
    stall.set_availability(Availability.OUT_OF_ORDER)

    _stand_at_door(world, "mens-1")
    world.tick()

    assert world.traffic.player_place() is None


def test_npcs_ahead_of_the_player_go_first_even_past_the_player_at_the_door() -> None:
    world = QueueWorld(seed=8)
    _only_stall_free(world, "mens-1")
    stall = world.stalls.get_stall("mens-1")
    trip = world.send_one()
    world.run_until(lambda: trip.phase is TripPhase.USING, 60)
    trip.npc.begin_stall_use(999)
    second = world.send_one()
    world.run_until(lambda: second.phase is TripPhase.QUEUED, 60)
    world.run(5)

    _stand_at_door(world, "mens-1")
    world.tick()
    queue = world.traffic.queue_for(stall)
    assert queue.members == (second.npc, PLAYER)

    trip.npc.begin_stall_use(0.01)
    world.run_until(lambda: stall.occupant is second.npc, 20)

    assert queue.head is PLAYER


def test_player_first_in_line_gets_the_stall_and_npcs_wait() -> None:
    world = QueueWorld(seed=9)
    _only_stall_free(world, "mens-1")
    stall = world.stalls.get_stall("mens-1")
    trip = world.send_one()
    world.run_until(lambda: trip.phase is TripPhase.USING, 60)
    trip.npc.begin_stall_use(999)

    _stand_at_door(world, "mens-1")
    world.tick()
    second = world.send_one()
    world.run_until(lambda: second.phase is TripPhase.QUEUED, 60)
    queue = world.traffic.queue_for(stall)
    assert queue.members == (PLAYER, second.npc)

    trip.npc.begin_stall_use(0.01)
    world.run_until(lambda: trip.npc not in world.traffic.npcs, 60)
    world.run(5)

    assert stall.occupant is None
    assert second.phase is TripPhase.QUEUED
    assert world.traffic.player_reserves(stall, world.player_pos)

    # The player wanders off: the next one in line goes in.
    world.player_pos = (200, 300)
    world.run_until(lambda: stall.occupant is second.npc, 10)


def test_player_first_at_a_free_stall_keeps_it_from_a_newcomer() -> None:
    world = QueueWorld(seed=10)
    _only_stall_free(world, "mens-1")
    stall = world.stalls.get_stall("mens-1")
    _stand_at_door(world, "mens-1")
    world.tick()
    assert world.traffic.queue_for(stall).head is PLAYER

    trip = world.send_one()
    world.run_until(lambda: trip.phase is TripPhase.QUEUED, 60)
    world.run(20)

    assert stall.occupant is None
    assert world.traffic.queue_for(stall).members == (PLAYER, trip.npc)


def test_player_inside_the_stall_is_out_of_the_line() -> None:
    world = QueueWorld()
    stall = world.stalls.get_stall("mens-1")
    _stand_at_door(world, "mens-1")
    world.tick()

    world.player_pos = stall.npc_use_point
    world.tick()

    assert world.traffic.player_place() is None
    assert world.traffic.player_reserves(stall, world.player_pos)


# --- In the game ----------------------------------------------------------------------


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


def test_ordinal_places() -> None:
    assert [_ordinal(n) for n in (1, 2, 3, 4, 11, 12, 13, 21, 22)] == [
        "1st", "2nd", "3rd", "4th", "11th", "12th", "13th", "21st", "22nd",
    ]


def test_game_puts_the_player_in_line_and_shows_the_place() -> None:
    manager = SceneManager(MapRenderer(), npc_traffic=True, rng_seed=5)
    manager.start_game("male")
    door = next(door for door in HALLWAY_MAP.doors if door.destination == "mens")
    manager.enter_restroom(door)
    scene = manager.current_scene
    assert isinstance(scene, RestroomScene)
    stall = scene.stall_manager.get_stall("mens-3")
    traffic = manager.traffic["mens"]
    waiting = _npc("someone")
    traffic.queue_for(stall).join(waiting)
    x, y = stall.interaction_point
    manager.player.position.update(x - 12, y - 12)

    manager.update(1 / 60, _keys())

    assert traffic.queue_for(stall).members[:2] == (waiting, PLAYER)
    assert scene.queue_place() == 2
    assert not scene.is_reserved_by_player(stall)
    manager.render(pygame.Surface((1280, 720)))

    manager.return_to_hallway()
    manager.update(1 / 60, _keys())
    assert traffic.player_place() is None


# --- After the first play test: more people, nobody follows an NPC in, lines -----


def test_default_traffic_is_busier_and_starts_nearly_empty() -> None:
    from traffic_settings import TrafficSettings

    settings = TrafficSettings()
    assert settings.arrival_interval_s == (5.0, 12.0)
    assert settings.initial_occupancy == (0.0, 0.3)


def _player_rect_at(point) -> pygame.Rect:
    rect = pygame.Rect(0, 0, 24, 24)
    rect.center = point
    return rect


def test_occupied_stall_is_shut_to_the_player_from_door_to_toilet() -> None:
    stall_manager = StallManager.from_map_data(MENS_RESTROOM_MAP)
    game_map = GameMap(MENS_RESTROOM_MAP, stall_manager)
    stall = stall_manager.get_stall("mens-1")
    stall.door.snap_open()
    doorway = _player_rect_at((stall.door_rect[0] + 7, stall.interaction_point[1]))
    inside = _player_rect_at(stall.npc_use_point)
    outside = _player_rect_at((stall.interaction_point[0] - 30, stall.interaction_point[1]))

    assert GameMap.occupied_stall_zone(stall) is None
    assert not game_map.blocks(doorway)

    stall_manager.enter_stall(_npc(), stall)

    assert game_map.blocks(doorway, previous=outside)
    assert game_map.blocks(inside, previous=outside)
    assert not game_map.blocks(outside)
    # Someone already standing in it can still step out.
    assert not game_map.blocks(doorway, previous=inside)


def test_player_cannot_follow_an_npc_into_its_stall() -> None:
    from player import Player

    world = QueueWorld(seed=11)
    _only_stall_free(world, "mens-1")
    stall = world.stalls.get_stall("mens-1")
    trip = world.send_one()
    world.run_until(lambda: trip.phase is TripPhase.ENTERING, 60)
    x, y = stall.interaction_point
    player = Player(x - 12, y - 12)

    for _ in range(90):
        player.move(pygame.Vector2(1, 0), 1 / 60, world.game_map)
        world.tick()

    assert not stall.is_inside(player.rect.center)
    assert not player.rect.colliderect(pygame.Rect(stall.door_rect))


def test_npc_sharing_the_players_stall_is_always_drawn(monkeypatch) -> None:
    manager = SceneManager(MapRenderer(), npc_traffic=True, rng_seed=1)
    manager.start_game("male")
    door = next(door for door in HALLWAY_MAP.doors if door.destination == "mens")
    manager.enter_restroom(door)
    scene = manager.current_scene
    traffic = manager.traffic["mens"]
    stall = next(s for s in scene.stall_manager.stalls.values() if s.occupant is None)
    trip = traffic._set_off()
    trip.npc.place("mens", stall.npc_use_point)
    trip.stall = stall
    scene.stall_manager.enter_stall(trip.npc, stall)
    trip.enter(TripPhase.USING)
    assert stall.door.is_fully_closed
    assert trip.npc not in manager.visible_npcs("mens")
    x, y = stall.inside_interaction_point
    manager.player.position.update(x - 12 + 40, y - 12)
    drawn = []
    monkeypatch.setattr(
        manager.renderer,
        "draw_npc",
        lambda surface, rect, gender: drawn.append(rect),
    )

    manager.render(pygame.Surface((1280, 720)))

    assert trip.npc.rect in drawn


@pytest.mark.parametrize(
    ("npc_types", "knock", "door_opened"),
    [
        ((MaleNormalStudent, FemaleNormalStudent), "有人，等一下！", "欸！有人啦！"),
        ((MaleDelinquentStudent, FemaleDelinquentStudent), "催什麼催？", "你在幹嘛？"),
        ((MaleLonerStudent, FemaleLonerStudent), "……有人。", "等、等一下！"),
    ],
)
def test_personality_reactions(npc_types, knock, door_opened) -> None:
    for npc_type in npc_types:
        npc = npc_type("npc", "Someone")
        assert npc.on_knock().message == knock
        assert npc.on_door_opened().message == door_opened


def test_message_font_can_draw_chinese() -> None:
    renderer = MapRenderer()
    font = renderer.message_font

    # The default pygame font draws every Chinese character as the same box.
    assert font is not renderer.font
    widths = {font.size(character)[0] for character in "有人催什麼"}
    assert font.size("有人，等一下！")[0] > font.size("No")[0]
    assert all(width > 10 for width in widths)


# --- 07B-3a: a gap for someone to cross the line --------------------------------


def test_line_opens_a_gap_by_stepping_back_and_keeps_its_order() -> None:
    queue = _queue("mens-2")
    members = [_npc(f"n{i}") for i in range(3)]
    for member in members:
        queue.join(member)
    before = [queue.spot(i) for i in range(3)]

    queue.open_gap(members[1])

    assert queue.members == tuple(members)
    assert queue.spot(0) == before[0]
    assert queue.spot(1) == (before[1][0] - STALL_QUEUE_SPACING, before[1][1])
    assert queue.spot(2) == (before[2][0] - STALL_QUEUE_SPACING, before[2][1])
    assert queue.gap_point() == before[1]

    queue.close_gap()
    assert [queue.spot(i) for i in range(3)] == before
    assert queue.gap_point() is None


def test_full_line_can_still_step_back() -> None:
    queue = _queue("mens-2")
    members = [_npc(f"n{i}") for i in range(STALL_QUEUE_CAPACITY)]
    for member in members:
        queue.join(member)
    queue.open_gap(members[0])

    last = queue.spot(STALL_QUEUE_CAPACITY - 1)
    assert last[0] == STALL_QUEUE_FRONT_X - STALL_QUEUE_CAPACITY * STALL_QUEUE_SPACING
    # The strip that counts as the line does not move.
    assert queue.lane_contains((STALL_QUEUE_FRONT_X, last[1]))


def test_gap_closes_when_the_one_it_is_for_leaves_the_line() -> None:
    queue = _queue()
    first, second = _npc("a"), _npc("b")
    queue.join(first)
    queue.join(second)
    queue.open_gap(second)

    queue.remove(second)

    assert queue.gap_before is None


def test_player_is_never_asked_to_step_back() -> None:
    queue = _queue()
    first, second = _npc("a"), _npc("b")
    queue.join(first)
    queue.join(PLAYER)
    queue.join(second)

    assert not queue.can_open_gap(first)
    assert queue.can_open_gap(second)
    with pytest.raises(ValueError):
        queue.open_gap(first)
    queue.open_gap(second)
    # One gap at a time.
    assert not queue.can_open_gap(second)
