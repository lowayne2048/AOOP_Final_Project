"""Who is in whose way (Tasks 06C-1 and 06C-3).

Everyone is a 24x24 body, except NPCs and the player given a person's body
in the layout prototypes (R1d-1.4, R1d-3a: a rect lying along an axis).
``Bodies`` answers, for one NPC, whether a step
runs into another NPC at the same place or into the player, who stands in
its way a few steps ahead, and whether a way round them is clear of people,
walls and fixtures. It is built once a frame from everyone present and reads
live positions, so NPCs moved earlier in the same frame are seen where they
now stand; an NPC that sets off during the frame is added with ``include``.

A body the mover already overlaps does not block it (the same escape rule
the stall doors use), so two people pushed onto each other can step apart.
"""

from __future__ import annotations

import math
from collections.abc import Callable, Iterable, Mapping
from typing import TYPE_CHECKING, Union

import pygame

from stall_queue import PLAYER, _PlayerMarker

if TYPE_CHECKING:
    from classroom_ways import FloorGround
    from game_map import GameMap
    from npc import NPC
    from npc_walker import NPCWalker

Blocker = Union["NPC", _PlayerMarker]

# Points along a way round are checked this far apart.
_PATH_STEP = 6
# Pixels of rounding allowed when telling whether someone is to the side.
_LATERAL_SLACK = 0.01
# Further to the side than any two bodies standing side by side (px).
_WIDEST_APART = 48


def _side_by_side(rect: pygame.Rect, other: pygame.Rect, right: pygame.Vector2) -> float:
    """How far apart, square to a heading (``right``), the centres of two
    rects along the axes are when they just touch side by side."""
    half_width = (rect.width + other.width) / 2
    half_height = (rect.height + other.height) / 2
    if half_width == half_height:
        # Two squares the same size (everyone but in the prototypes): as
        # before R1d-3a, to the last bit.
        return half_width * (abs(right.x) + abs(right.y))
    return half_width * abs(right.x) + half_height * abs(right.y)


class Bodies:
    def __init__(
        self,
        npcs: Iterable[NPC],
        player_location: str | None = None,
        player_rect: Callable[[], pygame.Rect] | None = None,
        walker_of: Callable[[NPC], NPCWalker | None] | None = None,
        maps: Mapping[str, GameMap | FloorGround] | None = None,
        player_still_s: float = math.inf,
        spaces: Mapping[str, str] | None = None,
    ) -> None:
        """M4-1, ``spaces``: locations that are parts of one and the same
        place (a floor of the big map: its hallway and restrooms), each
        with that place's name; people at any of them are in each other's
        way. Any other location is a place of its own."""
        self._spaces = dict(spaces or {})
        self._npcs = list(npcs)
        self._player_location = player_location
        self._player_rect = player_rect
        self._walker_of = walker_of
        self._maps = dict(maps or {})
        # 07B-3a.2: how long the player has stood where they are (as long as
        # anyone can tell when nobody says).
        self._player_still_s = player_still_s

    def _place(self, location: str | None) -> str | None:
        return self._spaces.get(location, location)  # type: ignore[arg-type]

    def include(self, npc: NPC) -> None:
        if npc not in self._npcs:
            self._npcs.append(npc)

    def walker_of(self, npc: NPC) -> NPCWalker | None:
        """How an NPC is walking, if known (where it is heading, whether it
        is stuck and on whom)."""
        return None if self._walker_of is None else self._walker_of(npc)

    def velocity_of(self, blocker: Blocker) -> pygame.Vector2:
        """How fast someone is moving (px/s); the player counts as still."""
        if blocker is PLAYER:
            return pygame.Vector2()
        walker = self.walker_of(blocker)
        return pygame.Vector2(walker.velocity) if walker is not None else pygame.Vector2()

    def still_s_of(self, blocker: Blocker) -> float:
        """How long someone has stood where they are (07B-3a.2); as long as
        anyone can tell for an NPC nobody walks."""
        if blocker is PLAYER:
            return self._player_still_s
        walker = self.walker_of(blocker)
        return walker.still_s if walker is not None else math.inf

    def player_rect_at(self, location: str | None) -> pygame.Rect | None:
        if (
            location is None
            or self._place(location) != self._place(self._player_location)
            or self._player_rect is None
        ):
            return None
        return self._player_rect()

    def blocker(
        self,
        mover: NPC,
        rect: pygame.Rect,
        previous: pygame.Rect,
        *,
        ignore_npcs: bool = False,
    ) -> Blocker | None:
        """Who ``mover`` would run into by moving from ``previous`` to
        ``rect``; None when the way is clear."""
        player = self.player_rect_at(mover.location)
        if (
            player is not None
            and rect.colliderect(player)
            and not previous.colliderect(player)
        ):
            return PLAYER
        if ignore_npcs:
            return None
        reach = max(rect.width, rect.height) + 2
        x, y = rect.center
        place = self._place(mover.location)
        for other in self._npcs:
            # Cheap distance check first: most NPCs are nowhere near.
            if abs(other.position.x - x) > reach or abs(other.position.y - y) > reach:
                continue
            if other is mover or self._place(other.location) != place:
                continue
            other_rect = other.rect
            if rect.colliderect(other_rect) and not previous.colliderect(other_rect):
                return other
        return None

    def ahead(
        self,
        mover: NPC,
        heading: pygame.Vector2,
        reach: float,
    ) -> tuple[Blocker, float, float] | None:
        """The nearest person in ``mover``'s way within ``reach`` along
        ``heading``: (who, how far ahead, how far to the right of the line).
        Anyone already overlapped is left out (they are being stepped away
        from).

        07B-3a.2: bodies are rects along the axes, so on a slant someone
        further to the side than a body's width is still in the way (up to
        about 34 px at 45 degrees for two squares): how far counts goes by
        the heading and (R1d-3a) by the two bodies' shapes."""
        right = pygame.Vector2(-heading.y, heading.x)
        here = pygame.Vector2(mover.position)
        rect = mover.rect
        nearest = None
        candidates: list[tuple[Blocker, pygame.Vector2, pygame.Rect]] = []
        player = self.player_rect_at(mover.location)
        if player is not None:
            candidates.append((PLAYER, pygame.Vector2(player.center), player))
        place = self._place(mover.location)
        # Cheap distance check first (M4-2): no two bodies are in each
        # other's way from further off than this.
        x, y = here
        far = reach + _WIDEST_APART
        for other in self._npcs:
            position = other.position
            if (
                abs(position.x - x) > far
                or abs(position.y - y) > far
                or other is mover
                or self._place(other.location) != place
            ):
                continue
            candidates.append((other, pygame.Vector2(other.position), other.rect))
        for who, centre, other_rect in candidates:
            offset = centre - here
            along = offset.dot(heading)
            if along <= 0 or along > reach:
                continue
            lateral = offset.dot(right)
            # Far enough to the side is out of the way, give or take the
            # rounding in ``heading`` (07B-3a.1).
            clear = _side_by_side(rect, other_rect, right) - _LATERAL_SLACK
            if abs(lateral) >= clear or rect.colliderect(other_rect):
                continue
            if nearest is None or along < nearest[1]:
                nearest = (who, along, lateral)
        return nearest

    def map_at(self, location: str | None) -> GameMap | FloorGround | None:
        """The walls, fixtures and doors of ``location`` (R1d-3c)."""
        return self._maps.get(location) if location is not None else None

    def npcs_at(self, location: str | None) -> list[NPC]:
        """Every NPC at ``location`` (R1d-3c)."""
        place = self._place(location)
        return [npc for npc in self._npcs if self._place(npc.location) == place]

    def blocked_by_map(self, location: str | None, rect: pygame.Rect) -> bool:
        game_map = self._maps.get(location) if location is not None else None
        return game_map is not None and game_map.blocks(rect)

    def path_clear(
        self,
        mover: NPC,
        points: list[pygame.Vector2],
        *,
        ignore: Blocker | None = None,
    ) -> bool:
        """Whether ``mover`` could walk along ``points`` without touching a
        wall, a fixture or anyone other than ``ignore``."""
        location = mover.location
        player = self.player_rect_at(location)
        if ignore is PLAYER:
            player = None
        place = self._place(location)
        others = [
            other.rect
            for other in self._npcs
            if other is not mover and other is not ignore and self._place(other.location) == place
        ]
        if player is not None:
            others.append(player)
        start_rect = mover.rect
        # Someone already overlapped is being stepped away from.
        others = [other for other in others if not other.colliderect(start_rect)]
        for start, end in zip(points, points[1:]):
            stretch = pygame.Vector2(end) - pygame.Vector2(start)
            steps = max(1, int(stretch.length() // _PATH_STEP))
            # R1d-3a: a person's body turns to walk along the stretch.
            size = mover.body_size_facing((stretch.x, stretch.y))
            for step in range(1, steps + 1):
                point = pygame.Vector2(start) + stretch * (step / steps)
                rect = pygame.Rect((0, 0), size)
                rect.center = (round(point.x), round(point.y))
                if self.blocked_by_map(location, rect):
                    return False
                # A pixel to spare: actual steps round differently.
                if rect.inflate(2, 2).collidelist(others) != -1:
                    return False
        return True

    def overlaps_npc(self, mover: NPC) -> bool:
        rect = mover.rect
        place = self._place(mover.location)
        return any(
            other is not mover
            and self._place(other.location) == place
            and rect.colliderect(other.rect)
            for other in self._npcs
        )

    def is_free(self, location: str, rect: pygame.Rect) -> bool:
        """Whether nobody stands in ``rect`` at ``location`` (for placing
        someone who walks in through a door)."""
        player = self.player_rect_at(location)
        if player is not None and rect.colliderect(player):
            return False
        place = self._place(location)
        return not any(
            self._place(other.location) == place and rect.colliderect(other.rect)
            for other in self._npcs
        )

    def someone_still_in(
        self,
        location: str,
        rect: pygame.Rect,
        *,
        exclude: NPC | None = None,
    ) -> bool:
        """Whether the player or an NPC standing still (other than
        ``exclude``) is in ``rect`` at ``location`` (07C-1.2): someone
        walking by is not in the way for long."""
        player = self.player_rect_at(location)
        if player is not None and rect.colliderect(player):
            return True
        place = self._place(location)
        return any(
            other is not exclude
            and self._place(other.location) == place
            and rect.colliderect(other.rect)
            and self.velocity_of(other).length_squared() < 1
            for other in self._npcs
        )


__all__ = ["Bodies", "Blocker", "PLAYER"]
