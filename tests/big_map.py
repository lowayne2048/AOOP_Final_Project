"""RF-2b: the game on the big map, for tests (the old hallway, its
restrooms and V5 by itself are gone): the player on the home floor (2F),
just inside one of its restrooms, no NPCs unless asked for.

Both of 2F's restrooms are V5 (the women's left for right); the men's is
where V5 by itself stood, moved by ``V5_TO_MENS``.
"""

from __future__ import annotations

from random import Random

import pygame

from floor_plan import FloorRestroom, floor_plan
from layout_prototypes import BODIES, SPEED_SCALE
from map_data import HOME_FLOOR, floor_of
from restroom_traffic import RestroomTraffic
from floor_scene import FloorScene
from scenes import SceneManager
from stall_manager import StallManager
from traffic_settings import TrafficSettings, traffic_settings

# Where V5 by itself was, in 2F's men's (its room was at 217, 76; the men's is at 208, 14).
V5_TO_MENS = (-9, -62)
# Just inside each restroom of 2F (the player's middle), where V5 by itself
# had the player start, facing the stalls.
ENTRANCES = {"mens": (305, 414), "womens": (3941, 414)}
ROOMS = {"mens": floor_plan(HOME_FLOOR).restrooms[0], "womens": floor_plan(HOME_FLOOR).restrooms[1]}


def npc_restroom(room_id: str = "mens") -> FloorRestroom:
    """RF-3a: one restroom of the big map, for its NPCs (``.map``: its own
    walls, fixtures, stalls and ways)."""
    return next(room for room in floor_plan(floor_of(room_id)).npc_restrooms if room.room_id == room_id)


def restroom_traffic(
    room_id: str = "mens", seed: int = 1, settings: TrafficSettings | None = None
) -> RestroomTraffic:
    """RF-3a: a big-map restroom's traffic on its own (no floor, no scene):
    its NPCs come in at the entry and are gone once out."""
    room = npc_restroom(room_id)
    return RestroomTraffic(
        StallManager.from_map_data(room.map),
        Random(seed),
        traffic_settings(room_id) if settings is None else settings,
        layout=room.map.npc_layout,
        bodies=BODIES,
        speed_scale=SPEED_SCALE,
    )


def start_in_restroom(
    restroom: str = "mens", gender: str = "male", **options
) -> tuple[SceneManager, FloorScene]:
    """A new game (``options`` for SceneManager), the player just inside
    ``restroom`` of 2F facing its stalls."""
    manager = SceneManager(**options)
    manager.start_game(gender)
    scene = manager.current_scene
    assert isinstance(scene, FloorScene)
    go_into(manager, restroom)
    return manager, scene


def go_into(manager: SceneManager, restroom: str) -> None:
    """The player (at once) just inside ``restroom`` of 2F, facing its stalls."""
    manager.player.yaw_deg = -90.0
    manager.update(0.0, keys())  # the body turned that way
    stand_at(manager, ENTRANCES[restroom])


def stand_at(manager: SceneManager, point: tuple[float, float]) -> None:
    """The player's middle at ``point``."""
    player = manager.player
    player.position.update(point[0] - player.width / 2, point[1] - player.height / 2)


def keys(*held: int) -> dict[int, bool]:
    pressed = {key: False for key in (pygame.K_a, pygame.K_d, pygame.K_w, pygame.K_s)}
    for key in held:
        pressed[key] = True
    return pressed


def run(manager: SceneManager, seconds: float, *held: int) -> None:
    for _ in range(round(seconds * 60)):
        manager.update(1 / 60, keys(*held))


def press(manager: SceneManager, key: int) -> None:
    manager.handle_event(pygame.event.Event(pygame.KEYDOWN, {"key": key}))


def stalls_of(scene: FloorScene, restroom: str) -> list:
    """The StallConfigs of ``restroom`` on the scene's floor."""
    return [config for config in scene.game_map.data.stalls if config.stall_id.startswith(f"{restroom}-")]


def get_it_out(manager: SceneManager) -> int:
    """G4-5a: E by the toilet sits down, then a push (E) each PUSH_GAP_S
    until it is all out (or the game is no longer on); how many pushes."""
    from defecation import PUSH_GAP_S
    from scenes import GameState

    manager.handle_event(pygame.event.Event(pygame.KEYDOWN, {"key": pygame.K_e}))
    assert manager.defecation is not None
    pushes = 0
    while manager.defecation is not None and manager.state is GameState.PLAYING:
        manager.update(PUSH_GAP_S, keys())
        manager.handle_event(pygame.event.Event(pygame.KEYDOWN, {"key": pygame.K_e}))
        pushes += 1
    return pushes
