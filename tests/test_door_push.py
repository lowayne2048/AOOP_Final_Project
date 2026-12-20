"""Task 05D: doors are pushed open by walking into them, and NPCs only know
what they can see, so they try closed doors the same way."""

import pygame
import pytest

from game_map import GameMap
from floor_plan import floor_plan
from map_data import HOME_FLOOR, MENS_RESTROOM_MAP, RESTROOM_NPC_UP_X
from npc import MaleNPC, MaleNormalStudent
from npc_trip import TripPhase
from player import Player
import restroom_choice
from restroom_choice import ChoiceSettings
from floor_scene import PlayScene
from scenes import GameState, SceneManager
from stall import Availability, DoorState, LockState
from stall_manager import StallManager
from test_npc_walking import _only_stall_free
from test_stall_queue import QueueWorld
from tests.big_map import go_into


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


# RF-2b: in 2F's restrooms of the big map (the old ones are gone), whose
# stalls all open to the north: "w" walks into a stall, "s" out of it.
def _restroom(restroom_id: str = "mens", **kwargs) -> tuple[SceneManager, PlayScene]:
    manager = SceneManager(**kwargs)
    manager.start_game("male" if restroom_id == "mens" else "female")
    go_into(manager, restroom_id)
    manager.urgency.base_urgency = 0
    return manager, manager.current_scene


def _in_the_doorway(stall) -> tuple[float, float]:
    """In front of the door, in the middle of the opening it leaves when
    fully open (its panel takes 2 px on the hinge side)."""
    x, y = stall.interaction_point
    return (x + 2, y) if stall.door.hinge[0] < x else (x - 2, y)


def _stand(player: Player, point) -> None:
    player.position.update(point[0] - player.width // 2, point[1] - player.height // 2)


def _walk(manager: SceneManager, key: str, seconds: float) -> None:
    for _ in range(round(seconds * 60)):
        manager.urgency.base_urgency = 0
        manager.update(1 / 60, _keys(**{key: True}))


def _wait(manager: SceneManager, seconds: float) -> None:
    for _ in range(round(seconds * 60)):
        manager.urgency.base_urgency = 0
        manager.update(1 / 60, _keys())


# --- The player pushes doors ----------------------------------------------------


@pytest.mark.parametrize(
    ("restroom_id", "stall_id"),
    [
        ("mens" if config.stall_id.startswith("mens") else "womens", config.stall_id)
        for config in floor_plan(HOME_FLOOR).map.stalls
    ],
)
def test_walking_into_an_unlocked_door_pushes_it_open_and_lets_the_player_in(
    restroom_id: str,
    stall_id: str,
) -> None:
    manager, scene = _restroom(restroom_id)
    stall = scene.stall_manager.get_stall(stall_id)
    _stand(manager.player, _in_the_doorway(stall))

    _walk(manager, "w", 1.0)

    assert stall.is_inside(manager.player.rect.center)
    assert scene.interaction_message is None


def test_pushing_only_holds_the_player_up_for_a_moment() -> None:
    manager, scene = _restroom()
    stall = scene.stall_manager.get_stall("mens-2")
    _stand(manager.player, _in_the_doorway(stall))
    frames = 0
    while not stall.is_inside(manager.player.rect.center):
        _walk(manager, "w", 1 / 60)
        frames += 1
        assert frames < 60

    assert frames < 45  # well under a second from the door point


def test_player_can_push_a_closing_door_back_open() -> None:
    manager, scene = _restroom()
    stall = scene.stall_manager.get_stall("mens-1")
    _stand(manager.player, _in_the_doorway(stall))
    _walk(manager, "w", 0.25)  # door pushed, player in the doorway (at walking speed)
    _wait(manager, 0.3)
    assert stall.door.is_fully_open

    # Standing still there: the door swings shut until it touches the player
    # (the player does not hold it open)...
    _wait(manager, 1.5)
    assert stall.door_state is DoorState.BLOCKED
    assert not stall.door.intersects_rect(manager.player.rect)

    # ...and walking into it pushes it open again; no key needed.
    _walk(manager, "w", 1.2)
    assert stall.is_inside(manager.player.rect.center)


def _door_resting_on_the_player():
    """The player in mens-1's doorway, its door swung shut onto them."""
    manager, scene = _restroom()
    stall = scene.stall_manager.get_stall("mens-1")
    _stand(manager.player, _in_the_doorway(stall))
    _walk(manager, "w", 0.25)
    _wait(manager, 1.8)
    assert stall.door_state is DoorState.BLOCKED
    assert 0 < stall.door.angle_deg < 90
    return manager, stall


def test_player_can_push_a_door_ajar_open_walking_up_into_its_face() -> None:
    # 07D-1: the door slants, its face turned towards the aisle below it.
    manager, stall = _door_resting_on_the_player()

    _walk(manager, "w", 0.3)

    assert stall.door.is_fully_open


def test_walking_down_away_from_a_door_ajar_does_not_push_it() -> None:
    manager, stall = _door_resting_on_the_player()
    angle = stall.door.angle_deg

    _walk(manager, "s", 0.3)

    assert stall.door.angle_deg < angle


def test_door_opens_square_to_its_panel() -> None:
    stall = StallManager.from_map_data(MENS_RESTROOM_MAP).get_stall("mens-1")
    door = stall.door

    assert door.opening_direction() == pytest.approx(stall.inward_direction)
    door.snap_open()
    # Wide open it lies across the stall: pushed on along the stall wall.
    _, far_a, far_b, _ = door.corners
    far_end = (pygame.Vector2(far_a) + pygame.Vector2(far_b)) / 2
    assert pygame.Vector2(door.opening_direction()).dot(
        far_end - pygame.Vector2(door.hinge)
    ) == pytest.approx(0, abs=1e-6)
    assert door.opening_direction() == pytest.approx((0, -1), abs=0.02)


def test_door_is_not_pushed_from_inside_the_stall() -> None:
    manager, scene = _restroom()
    stall = scene.stall_manager.get_stall("mens-1")
    _stand(manager.player, stall.inside_interaction_point)

    _walk(manager, "s", 0.5)

    # It opens inwards: from inside it is pulled (F), not pushed.
    assert stall.door.is_fully_closed
    assert stall.is_inside(manager.player.rect.center)


def test_pushing_a_locked_door_says_so_and_does_not_give() -> None:
    manager, scene = _restroom()
    stall = scene.stall_manager.get_stall("mens-1")
    stall.lock_door()
    _stand(manager.player, _in_the_doorway(stall))

    _walk(manager, "w", 0.5)

    assert scene.interaction_message == "It's locked."
    assert stall.door.is_fully_closed
    assert manager.player.rect.top >= stall.door_rect[1] + stall.door_rect[3]  # still outside


def test_pushing_an_out_of_order_door_says_so_and_does_not_give() -> None:
    manager, scene = _restroom()
    stall = scene.stall_manager.get_stall("mens-1")
    stall.set_availability(Availability.OUT_OF_ORDER)
    _stand(manager.player, _in_the_doorway(stall))

    _walk(manager, "w", 0.5)

    assert scene.interaction_message == "Out of order."
    assert stall.door.is_fully_closed


def test_pushing_an_occupied_unlocked_door_opens_it_on_the_npc_but_keeps_the_player_out() -> None:
    manager, scene = _restroom()
    stall = scene.stall_manager.get_stall("mens-1")
    npc = MaleNormalStudent("npc-in", "Inside")
    scene.stall_manager.enter_stall(npc, stall)
    _stand(manager.player, _in_the_doorway(stall))

    _walk(manager, "w", 1.0)

    assert scene.interaction_message == "欸！有人啦！"
    assert stall.door.angle_deg > 0
    assert not stall.is_inside(manager.player.rect.center)
    assert stall.occupant is npc


def test_game_map_only_pushes_doors_walked_into_inwards() -> None:
    stall_manager = StallManager.from_map_data(MENS_RESTROOM_MAP)
    game_map = GameMap(MENS_RESTROOM_MAP, stall_manager)
    stall = stall_manager.get_stall("mens-1")
    door_x, door_y, _, height = stall.door_rect
    before = pygame.Rect(door_x - 24, door_y + height // 2 - 12, 24, 24)
    into = before.move(4, 0)

    assert game_map.push_doors(into, before, pygame.Vector2(-1, 0)) == []
    assert stall.door.is_fully_closed

    [(pushed, result)] = game_map.push_doors(into, before, pygame.Vector2(1, 0))
    assert pushed is stall
    assert result.success
    assert stall.door_state is DoorState.OPENING


def test_game_map_does_not_push_a_shut_door_walked_along() -> None:
    stall_manager = StallManager.from_map_data(MENS_RESTROOM_MAP)
    game_map = GameMap(MENS_RESTROOM_MAP, stall_manager)
    stall = stall_manager.get_stall("mens-1")
    door_x, door_y, _, height = stall.door_rect
    # Overlapping the panel's edge, walking up or down along it.
    before = pygame.Rect(door_x - 20, door_y + height + 2, 24, 24)
    into = before.move(0, -4)
    assert stall.door.intersects_rect(into)

    assert game_map.push_doors(into, before, pygame.Vector2(0, -1)) == []
    assert stall.door.is_fully_closed


def test_prompts_no_longer_offer_f_outside() -> None:
    manager, scene = _restroom()
    stall = scene.stall_manager.get_stall("mens-1")

    _stand(manager.player, stall.interaction_point)
    outside = scene.key_hint()
    _stand(manager.player, stall.inside_interaction_point)
    inside = scene.key_hint()

    assert outside == "K: Knock"  # B6
    assert "P: Open Door" in inside
    assert not any("Pull" in hint for hint in (outside, inside))


# --- NPCs only know what they can see -------------------------------------------


def _send_and_wait(world: QueueWorld, phase: TripPhase, limit_s: float = 60):
    trip = world.send_one()
    world.run_until(lambda: trip.phase is phase, limit_s)
    return trip


def test_npc_goes_for_a_visibly_empty_stall_before_trying_closed_doors() -> None:
    world = QueueWorld(seed=1)
    open_stall = world.stalls.get_stall("mens-3")
    trip = world.send_one()
    # Keep its door open (as if just left) until the NPC has come in and
    # looked (RF-3a: at the look point).
    while trip.phase is TripPhase.TO_RESTROOM:
        open_stall.door.snap_open()
        world.tick()

    assert trip.stall is open_stall


def test_npc_pushes_a_closed_door_and_backs_off_when_someone_is_inside() -> None:
    world = QueueWorld(seed=2)
    _only_stall_free(world, "mens-1")
    stall = world.stalls.get_stall("mens-1")
    inside = MaleNPC("inside", "Inside")
    world.stalls.enter_stall(inside, stall)
    trip = world.send_one()

    world.run_until(lambda: trip.phase is TripPhase.QUEUED, 60)

    # It did not know: it walked up and tried the door first.
    assert stall in trip.known_taken
    assert trip.queue.stall is stall
    assert stall.occupant is inside
    assert not stall.door.is_fully_closed  # just pushed open on the occupant


def test_npc_cannot_see_another_npc_inside_behind_a_shut_door() -> None:
    # 07D-2: an NPC using the stall (its trip set on it) does not show
    # through the shut door: a newcomer tries the door before lining up.
    world = QueueWorld(seed=2)
    _only_stall_free(world, "mens-1")
    stall = world.stalls.get_stall("mens-1")
    world.traffic.place_in_stall(stall, 999.0)
    assert stall.door.is_fully_closed
    trip = world.send_one()

    world.run_until(lambda: trip.phase is TripPhase.QUEUED, 60)

    assert stall in trip.known_taken
    assert trip.queue.stall is stall


def test_npc_sees_someone_walking_to_a_stall() -> None:
    world = QueueWorld(seed=2)
    stall = world.stalls.get_stall("mens-1")
    going = world.send_one()
    going.stall = stall
    going.npc.place("mens", (RESTROOM_NPC_UP_X, 300))
    trip = world.send_one()

    assert world.traffic._looks(trip, stall, lambda _: False) == "taken"


def test_npc_finds_a_locked_door_will_not_give() -> None:
    world = QueueWorld(seed=3)
    _only_stall_free(world, "mens-2")
    stall = world.stalls.get_stall("mens-2")
    world.stalls.enter_stall(MaleNPC("inside", "Inside"), stall)
    stall.lock_door()
    trip = world.send_one()

    world.run_until(lambda: trip.phase is TripPhase.QUEUED, 60)

    assert stall in trip.known_taken
    assert stall.door.is_fully_closed
    assert stall.lock_state is LockState.LOCKED


def test_npc_tries_every_closed_door_before_lining_up() -> None:
    world = QueueWorld(seed=4)
    for stall in world.stalls.stalls.values():
        world.stalls.enter_stall(MaleNPC(f"in-{stall.stall_id}", "Inside"), stall)
    trip = world.send_one()

    world.run_until(lambda: trip.phase is TripPhase.QUEUED, 90)

    assert trip.known_taken == set(world.stalls.stalls.values())


def test_npc_does_not_try_a_stall_with_a_line() -> None:
    world = QueueWorld(seed=5)
    _only_stall_free(world, "mens-1")
    stall = world.stalls.get_stall("mens-1")
    world.stalls.enter_stall(MaleNPC("inside", "Inside"), stall)
    world.traffic.queue_for(stall).join(MaleNPC("waiting", "Waiting"))
    trip = world.send_one()

    world.run_until(lambda: trip.phase is not TripPhase.TO_RESTROOM, 60)  # (RF-3a: past the look point)

    # A line means someone is in there: no need to try the door.
    assert trip.phase is TripPhase.QUEUED
    assert stall not in trip.known_taken
    assert stall.door.is_fully_closed


def test_npc_pushes_open_the_door_of_a_player_hiding_unlocked() -> None:
    world = QueueWorld(seed=6)
    _only_stall_free(world, "mens-1")
    stall = world.stalls.get_stall("mens-1")
    world.player_pos = stall.npc_use_point
    world.run(1)
    assert stall.door.is_fully_closed
    trip = world.send_one()

    world.run_until(lambda: trip.phase is TripPhase.QUEUED, 60)

    assert stall in trip.known_taken
    assert stall.occupant is None
    assert world.traffic.take_player_notices() == ["有人推開了門！"]
    assert world.traffic.take_player_notices() == []


def test_player_hiding_behind_a_locked_door_is_left_alone() -> None:
    world = QueueWorld(seed=7)
    _only_stall_free(world, "mens-1")
    stall = world.stalls.get_stall("mens-1")
    world.player_pos = stall.npc_use_point
    world.run(1)
    stall.lock_door()
    trip = world.send_one()

    world.run_until(lambda: trip.phase is TripPhase.QUEUED, 60)

    assert stall.door.is_fully_closed
    assert world.traffic.take_player_notices() == []


def test_npc_still_cannot_get_into_the_players_stall_when_it_opens_the_door() -> None:
    world = QueueWorld(seed=8)
    _only_stall_free(world, "mens-1")
    stall = world.stalls.get_stall("mens-1")
    world.player_pos = stall.npc_use_point
    world.run(1)
    trip = world.send_one()

    world.run(60)

    assert stall.occupant is None
    assert trip.phase is TripPhase.QUEUED


def test_game_tells_the_player_when_an_npc_pushes_their_door(monkeypatch) -> None:
    # (M5-2b: the one sent off goes to this floor's restroom, not the nearest.)
    monkeypatch.setattr(restroom_choice, "SETTINGS", ChoiceSettings(nearest_above=1.0))
    manager, scene = _restroom(npc_traffic=True, rng_seed=9)
    traffic = manager.school.traffic["mens"]
    for stall in scene.stall_manager.stalls.values():
        if stall.stall_id != "mens-1":
            stall.set_availability(Availability.OUT_OF_ORDER)
    stall = scene.stall_manager.get_stall("mens-1")
    _stand(manager.player, stall.npc_use_point)
    _wait(manager, 1)
    traffic.arrivals.set_next_in(999)
    trip = traffic._set_off()

    messages = set()
    frames_after = 0
    for _ in range(60 * 60):
        manager.urgency.base_urgency = 0
        manager.update(1 / 60, _keys())
        if scene.interaction_message:
            messages.add(scene.interaction_message)
        if trip.phase is TripPhase.QUEUED:
            frames_after += 1
            if frames_after > 30:
                break

    assert "有人推開了門！" in messages
    assert manager.state is GameState.PLAYING


def test_npc_walking_to_a_stall_thinks_again_when_someone_comes_out() -> None:
    # 07D-2: it may walk up to a stall someone is in (it cannot see them);
    # seeing them open the door to come out, it no longer heads for the door.
    world = QueueWorld(seed=2)
    stall = world.stalls.get_stall("mens-1")
    world.traffic.place_in_stall(stall, 999.0)
    trip = world.send_one()
    trip.stall = stall
    assert world.traffic._still_worth_trying(trip, lambda _: False)

    stall.door.snap_open()

    assert not world.traffic._still_worth_trying(trip, lambda _: False)
