"""P2-5 (the user): the player never cuts in.

At a door with NPCs lined up for it, or one of them on its way in, an
unseen wall keeps the player out of the doorway, open door or not
(``StallLines.guards``, ``Player.move``): walking into it, the one with the
place says so (each in their own way, at most every SAY_EVERY_S, and
always as they shove). On the
ground between the door and the line's head they may walk, across along
the aisle in front of the doors too; but standing there, ahead of the line,
for CUT_IN_S, the one with the place shoves them aside, out of it: along
the aisle to the nearer side that is free, else back behind the head. A
rough one (an NPC that ``SHOVES_HARD``) shoves farther, and it costs the
urgency walking into someone does (``SceneManager.player_shoved``; not a
bump: no achievement).
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import TYPE_CHECKING

import pygame

from game_map import GameMap
from player import Player

if TYPE_CHECKING:
    from npc import NPC
    from stall_lines import Guard

SAY_EVERY_S = 3.0
CUT_IN_S = 1.5  # (the user: "a second or two")
SHOVE_S = 0.4
# px past the guard's edge the player ends up; a rough shove this much more
CLEAR_BY = 2
HARD_SHOVE_EXTRA = 20
_FREE_STEP = 4  # px between the places checked on the way


class NoCutting:
    """What the one with the place says, and when and where to they shove
    the player aside."""

    def __init__(self) -> None:
        self.quiet_s = 0.0  # till the next line
        self.ahead_of: Guard | None = None  # whose line the player stands ahead of
        self.ahead_s = 0.0  # since how long

    def update(
        self,
        dt: float,
        player: Player,
        guards: Sequence[Guard],
        game_map: GameMap,
        obstacles: Sequence[pygame.Rect],
    ) -> tuple[str | None, NPC | None]:
        """After the player's move this frame: what is said (None: nothing)
        and who shoved them hard (None: nobody)."""
        dt = max(0.0, dt)
        self.quiet_s = max(0.0, self.quiet_s - dt)
        line = None
        if player.held_back:
            line = self._say(guards[player.held_back[0]].speaker)
        ahead_of = None
        if player.shove_s == 0:
            ahead_of = next((guard for guard in guards if player.rect.colliderect(guard.rect)), None)
        if ahead_of is None or self.ahead_of is None or ahead_of.stall is not self.ahead_of.stall:
            self.ahead_s = 0.0
        else:
            self.ahead_s += dt
        self.ahead_of = ahead_of
        if ahead_of is None or self.ahead_s < CUT_IN_S:
            return line, None
        self.ahead_of, self.ahead_s = None, 0.0
        speaker = ahead_of.speaker
        hard = speaker.SHOVES_HARD
        way, distance = shove_way(ahead_of, player.rect, game_map, obstacles)
        distance += HARD_SHOVE_EXTRA if hard else 0
        player.shove((way.x * distance, way.y * distance), SHOVE_S)
        self.quiet_s = SAY_EVERY_S  # shoving, they always say it
        return speaker.NO_CUTTING_LINE, speaker if hard else None

    def _say(self, speaker: NPC) -> str | None:
        if self.quiet_s > 0:
            return None
        self.quiet_s = SAY_EVERY_S
        return speaker.NO_CUTTING_LINE


def shove_way(
    guard: Guard,
    rect: pygame.Rect,
    game_map: GameMap,
    obstacles: Sequence[pygame.Rect] = (),
) -> tuple[pygame.Vector2, float]:
    """Which way (a unit vector) and how far (px) to shove the player at
    ``rect`` off ``guard``'s ground: along the doors, the nearer side whose
    way is clear of walls and people; neither clear, away from the door."""
    sides = []
    for sign in (1, -1):
        way = pygame.Vector2(guard.across) * sign
        sides.append((_to_clear(guard.rect, rect, way) + CLEAR_BY, sign, way))
    for distance, _, way in sorted(sides, key=lambda side: side[:2]):
        if _is_free(rect, way, distance, game_map, obstacles):
            return way, distance
    away = pygame.Vector2(guard.away)
    return away, _to_clear(guard.rect, rect, away) + CLEAR_BY


def _to_clear(ground: pygame.Rect, rect: pygame.Rect, way: pygame.Vector2) -> float:
    """How far ``rect`` goes ``way`` (along x or y) to be off ``ground``."""
    if way.x > 0:
        return max(0, ground.right - rect.left)
    if way.x < 0:
        return max(0, rect.right - ground.left)
    if way.y > 0:
        return max(0, ground.bottom - rect.top)
    return max(0, rect.bottom - ground.top)


def _is_free(
    rect: pygame.Rect,
    way: pygame.Vector2,
    distance: float,
    game_map: GameMap,
    obstacles: Sequence[pygame.Rect],
) -> bool:
    """Whether ``rect`` can go ``distance`` ``way`` without running into a
    wall, a door or someone it is not already touching."""
    others = [obstacle for obstacle in obstacles if not rect.colliderect(obstacle)]
    travelled = 0.0
    while travelled < distance:
        travelled = min(distance, travelled + _FREE_STEP)
        moved = rect.move(round(way.x * travelled), round(way.y * travelled))
        if game_map.blocks_player(moved) or moved.collidelist(others) != -1:
            return False
    return True
