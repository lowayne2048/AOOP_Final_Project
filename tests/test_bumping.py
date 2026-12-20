"""Task 07C-3: walking into an NPC makes it say something, by personality.
Only a new bump counts, and an NPC that just spoke keeps quiet a moment."""

import pygame
import pytest

from bumps import BUMP_COOLDOWN_S, KNOCK_BACK_RUNNING, KNOCK_BACK_WALKING
from game_map import GameMap
from map_data import HALLWAY_MAP, HOME_FLOOR, hallway_id
from npc import (
    FemaleLonerStudent,
    MaleDelinquentStudent,
    MaleNormalStudent,
)
from player import Player
from floor_scene import PlayScene
from scenes import SceneManager
from tests.big_map import go_into, stand_at

# RF-2b: on the big map, out in 2F's hallway (the old hallway is gone).
IN_THE_HALLWAY = (1000, 553)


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


def _game() -> SceneManager:
    manager = SceneManager(npc_traffic=True, rng_seed=0)
    manager.start_game("male")
    return manager


def _in_the_hallway() -> SceneManager:
    manager = _game()
    manager.player.yaw_deg = -90.0
    manager.update(0.0, _keys())  # the body turned that way
    stand_at(manager, IN_THE_HALLWAY)
    return manager


def _npc_beside_player(manager: SceneManager, location: str, dx: int = -30):
    """An NPC from the traffic, put just left of the player."""
    trip = next(trip for traffic in manager.school.traffic.values() for trip in traffic.trips)
    # No route left: it stands where it is put.
    trip.waypoints = []
    player = manager.player
    trip.npc.place(location, (player.rect.centerx + dx, player.rect.centery))
    return trip.npc


def test_bump_lines_depend_on_personality() -> None:
    assert MaleNormalStudent("a", "A").BUMP_LINE == "不好意思。"
    assert MaleDelinquentStudent("b", "B").BUMP_LINE == "撞屁啊！"
    assert FemaleLonerStudent("c", "C").BUMP_LINE == "……痛。"


def test_player_remembers_who_it_walked_into() -> None:
    player = Player(500, 600)
    wall = pygame.Rect(460, 600, 24, 24)
    far = pygame.Rect(900, 600, 24, 24)

    player.move(pygame.Vector2(-1, 0), 0.5, GameMap(HALLWAY_MAP), obstacles=[far, wall])

    assert player.bumped == [1]
    assert player.rect.left == wall.right

    player.move(pygame.Vector2(1, 0), 0.1, GameMap(HALLWAY_MAP), obstacles=[far, wall])
    assert player.bumped == []


def test_a_new_bump_speaks_once_and_then_waits_for_the_cooldown() -> None:
    manager = _game()
    npc = MaleNormalStudent("n", "N")

    assert manager.player_bumped([npc]) == ["不好意思。"]
    # Pushing on against it: nothing more.
    assert manager.player_bumped([npc]) == []
    # Stepping back and walking into it again straight away: still quiet.
    assert manager.player_bumped([]) == []
    assert manager.player_bumped([npc]) == []
    manager.player_bumped([])

    manager.bumps.cool_down(BUMP_COOLDOWN_S)
    assert manager.player_bumped([npc]) == ["不好意思。"]


def test_each_npc_has_its_own_cooldown() -> None:
    manager = _game()
    first = MaleNormalStudent("1", "One")
    second = MaleDelinquentStudent("2", "Two")

    assert manager.player_bumped([first]) == ["不好意思。"]
    assert manager.player_bumped([first, second]) == ["撞屁啊！"]


def test_walking_into_an_npc_in_the_hallway_shows_its_line() -> None:
    manager = _in_the_hallway()
    while not any(traffic.trips for traffic in manager.school.traffic.values()):
        manager.update(1 / 60, _keys())
    npc = _npc_beside_player(manager, hallway_id(HOME_FLOOR))
    scene = manager.current_scene

    for _ in range(10):
        manager.update(1 / 60, _keys(a=True))
        if scene.interaction_message is not None:
            break

    assert scene.interaction_message == npc.BUMP_LINE


def test_walking_into_an_npc_in_a_restroom_shows_its_line() -> None:
    manager = _game()
    go_into(manager, "mens")
    scene = manager.current_scene
    assert isinstance(scene, PlayScene)
    stand_at(manager, (420, 330))
    npc = MaleDelinquentStudent("bumped", "Bumped")
    npc.place("mens", (manager.player.rect.centerx - 30, manager.player.rect.centery))
    here = scene.stall_manager.restroom_id  # (the floor)
    manager.school.npcs_at = lambda location: [npc] if location == here else []

    for _ in range(10):
        scene.update(1 / 60, _keys(a=True))
        if scene.interaction_message is not None:
            break

    assert scene.interaction_message == "撞屁啊！"


def test_a_bump_adds_temporary_urgency_more_when_running() -> None:
    manager = _game()
    urgency = manager.urgency
    settings = urgency.settings
    urgency.temporary_urgency = 0

    manager.player_bumped([MaleNormalStudent("1", "One")])
    assert urgency.temporary_urgency == pytest.approx(settings.bump_walking_penalty)
    assert settings.bump_walking_penalty == 3

    manager.player_bumped([MaleNormalStudent("2", "Two")], running=True)
    assert urgency.temporary_urgency == pytest.approx(
        settings.bump_walking_penalty + settings.bump_running_penalty
    )
    assert settings.bump_running_penalty == 6


def test_pushing_on_or_bumping_again_soon_costs_nothing_more() -> None:
    manager = _game()
    urgency = manager.urgency
    npc = MaleNormalStudent("n", "N")
    manager.player_bumped([npc])
    after_first = urgency.temporary_urgency

    manager.player_bumped([npc])
    manager.player_bumped([])
    manager.player_bumped([npc])

    assert urgency.temporary_urgency == after_first


def test_bump_urgency_stays_within_the_temporary_limit() -> None:
    manager = _game()
    urgency = manager.urgency
    urgency.temporary_urgency = urgency.settings.temporary_urgency_limit - 1

    manager.player_bumped([MaleNormalStudent("n", "N")], running=True)

    assert urgency.temporary_urgency == urgency.settings.temporary_urgency_limit


def test_player_reels_for_a_moment_after_a_bump() -> None:
    manager = _in_the_hallway()
    player = manager.player
    game_map = manager.current_scene.game_map
    manager.player_bumped([MaleNormalStudent("n", "N")])
    start = player.position.copy()

    frames = 0
    while player.position == start:
        player.update(1 / 60, _keys(d=True), game_map)
        frames += 1
        assert frames < 60
    # B8: 0.5 s of reeling walking (was 0.3 s), then the next step moves.
    assert abs(frames - (round(KNOCK_BACK_WALKING[1] * 60) + 1)) <= 1


def test_running_into_an_npc_in_the_hallway_costs_more() -> None:
    manager = _in_the_hallway()
    while not any(traffic.trips for traffic in manager.school.traffic.values()):
        manager.update(1 / 60, _keys())
    _npc_beside_player(manager, hallway_id(HOME_FLOOR), dx=-40)
    manager.urgency.temporary_urgency = 0
    scene = manager.current_scene

    for _ in range(20):
        manager.update(1 / 60, _keys(a=True, LSHIFT=True))
        if scene.interaction_message is not None:
            break

    # Running there and the bump itself (the frame's own rise is tiny).
    assert manager.urgency.temporary_urgency >= manager.urgency.settings.bump_running_penalty
    assert manager.player.stagger_s > 0


# --- B8: knocked back ------------------------------------------------------------


def _into_someone(running: bool):
    """Walking (or running) left into someone in the hallway: the player
    where they stopped against them, and the manager, a frame on."""
    manager = _in_the_hallway()
    while not any(traffic.trips for traffic in manager.school.traffic.values()):
        manager.update(1 / 60, _keys())
    _npc_beside_player(manager, hallway_id(HOME_FLOOR), dx=-40)
    for _ in range(60):
        before = manager.player.position.copy()
        manager.update(1 / 60, _keys(a=True, **({"LSHIFT": True} if running else {})))
        if manager.player.stagger_s > 0:
            return manager, before
    raise AssertionError("never walked into them")


@pytest.mark.parametrize("running", [False, True])
def test_walking_into_someone_knocks_the_player_back_and_the_keys_wait(running) -> None:
    from layout_prototypes import PX_PER_M

    metres, seconds = KNOCK_BACK_RUNNING if running else KNOCK_BACK_WALKING
    manager, before = _into_someone(running)
    hit = manager.player.position.copy()
    assert manager.player.stagger_s == pytest.approx(seconds, abs=1 / 60)
    frames = 1
    while manager.player.stagger_s > 0:
        manager.update(1 / 60, _keys(a=True, **({"LSHIFT": True} if running else {})))
        frames += 1
    # Back the way it came (right), as far as it says, with the key held all the while.
    assert manager.player.position.x - hit.x == pytest.approx(metres * PX_PER_M, abs=0.5)
    assert abs(manager.player.position.y - hit.y) < 0.5
    assert abs(frames - seconds * 60) <= 2  # (the frame of the bump, a float a hair over 0)


def test_bumping_again_soon_knocks_back_again_but_costs_no_more_urgency() -> None:
    manager = _game()
    urgency = manager.urgency
    player = manager.player
    npc = MaleNormalStudent("n", "N")
    player.heading = pygame.Vector2(-1, 0)
    manager.player_bumped([npc])
    after_first = urgency.temporary_urgency
    player.stagger_s = 0.0
    manager.player_bumped([])
    manager.player_bumped([npc])  # (within the cool-down)
    assert player.stagger_s == KNOCK_BACK_WALKING[1]
    assert urgency.temporary_urgency == after_first
