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
from collections.abc import Callable, Iterable, Mapping, Sequence
from typing import TYPE_CHECKING, Union

import pygame

from map_data import is_hallway

import npc as npc_module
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
# M5-3c: everyone looked up by squares this big (px), as they stood when
# first asked this frame: none walks further than _DRIFT in a frame.
_CELL = 128
_DRIFT = 24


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
        mates_of: Mapping[NPC, frozenset[NPC]] | None = None,
        indexed: bool = False,
        near_stairs: Sequence[pygame.Rect] = (),
    ) -> None:
        """M4-1, ``spaces``: locations that are parts of one and the same
        place (a floor of the big map: its hallway and restrooms), each
        with that place's name; people at any of them are in each other's
        way. Any other location is a place of its own. M5-3d,
        ``mates_of``: those walking together (outings' groups), never in
        each other's way. M5-3c, ``indexed``: everyone looked up by
        squares, for bodies made anew each frame (the school's): nobody
        walks far before it is made again; else everyone is looked at."""
        self._spaces = dict(spaces or {})
        self._mates = mates_of or {}
        self._npcs = list(npcs)
        self._player_location = player_location
        self._near_stairs = list(near_stairs)  # (M5-4b: worked out in full there)
        self._player_rect = player_rect
        self._walker_of = walker_of
        self._maps = dict(maps or {})
        # 07B-3a.2: how long the player has stood where they are (as long as
        # anyone can tell when nobody says).
        self._player_still_s = player_still_s
        # M5-3c: who is in which square (built when first needed).
        self._indexed = indexed
        self._cells: dict[tuple[int, int], list[int]] | None = None
        self._nowhere: list[int] = []
        self._changes = -1

    def _place(self, location: str | None) -> str | None:
        return self._spaces.get(location, location)  # type: ignore[arg-type]

    def include(self, npc: NPC) -> None:
        if npc not in self._npcs:
            self._npcs.append(npc)
            if self._cells is not None:
                self._nowhere.append(len(self._npcs) - 1)

    def _near(self, x: float, y: float, reach: float, place: str | None) -> list[NPC]:
        """M5-3c: everyone at ``place`` who may be within ``reach`` of (x, y)
        along each axis (and some more), in the order they were given (as
        all of them were looked through before: the same one is found
        first). Squares are by place (each floor's hallway is on the same
        coordinates), looked up again once anyone has gone somewhere else
        (npc.LOCATION_CHANGES)."""
        if not self._indexed:
            return self._npcs
        cells = self._cells
        if cells is None or self._changes != npc_module.LOCATION_CHANGES:
            self._changes = npc_module.LOCATION_CHANGES
            cells = self._cells = {}
            self._nowhere = []  # (may be put anywhere this frame)
            for index, npc in enumerate(self._npcs):
                if npc.location is None:
                    self._nowhere.append(index)
                else:
                    cells.setdefault(self._key(npc), []).append(index)
        far = reach + _DRIFT
        if not math.isfinite(far):
            return list(self._npcs)  # (no reach: everyone)
        found: list[int] = list(self._nowhere)
        for column in range(int((x - far) // _CELL), int((x + far) // _CELL) + 1):
            for row in range(int((y - far) // _CELL), int((y + far) // _CELL) + 1):
                found += cells.get((place, column, row), ())
        if self._nowhere:
            found = sorted(set(found))
        else:
            found.sort()
        npcs = self._npcs
        return [npcs[index] for index in found]

    def _key(self, npc: NPC) -> tuple[str | None, int, int]:
        column, row = _cell_of(npc.position)
        return self._place(npc.location), column, row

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

    def away_from_the_player(self, location: str | None, at: pygame.Vector2) -> bool:
        """M5-4b: whether ``at`` in ``location`` is in a hallway of a floor
        the player is not on (there is a player): out of their sight, so
        worked out less closely (npc_walker). Not on the stairs nor before
        them (``near_stairs``): who goes on to the player's floor comes
        there apart."""
        player = self._player_location
        if player is None or location is None or not is_hallway(location):
            return False
        if self._place(location) == self._place(player):
            return False
        return not any(rect.collidepoint(at) for rect in self._near_stairs)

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
        mates = self._mates.get(mover, ())
        for other in self._near(x, y, reach, place):
            # Cheap distance check first: most NPCs are nowhere near.
            if abs(other.position.x - x) > reach or abs(other.position.y - y) > reach:
                continue
            if other is mover or self._place(other.location) != place or other in mates:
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
        x, y = here
        hx, hy = heading
        rect = mover.rect
        nearest = None
        candidates: list[tuple[Blocker, pygame.Vector2, pygame.Rect | None]] = []
        player = self.player_rect_at(mover.location)
        if player is not None:
            candidates.append((PLAYER, pygame.Vector2(player.center), player))
        place = self._place(mover.location)
        # Cheap distance check first (M4-2): no two bodies are in each
        # other's way from further off than this.
        far = reach + _WIDEST_APART
        mates = self._mates.get(mover, ())
        for other in self._near(x, y, far, place):
            position = other.position
            px, py = position
            if (
                abs(px - x) > far
                or abs(py - y) > far
                or other is mover
                or other in mates
            ):
                continue
            # M5-3c: behind or beyond ``reach`` is never in the way (a body
            # is looked at only when it may be).
            along = (px - x) * hx + (py - y) * hy
            if along <= 0 or along > reach or self._place(other.location) != place:
                continue
            candidates.append((other, pygame.Vector2(position), None))
        for who, centre, other_rect in candidates:
            offset = centre - here
            along = offset.dot(heading)
            if along <= 0 or along > reach:
                continue
            if other_rect is None:
                other_rect = who.rect  # type: ignore[union-attr]
            lateral = offset.dot(right)
            # Far enough to the side is out of the way, give or take the
            # rounding in ``heading`` (07B-3a.1).
            clear = _side_by_side(rect, other_rect, right) - _LATERAL_SLACK
            if abs(lateral) >= clear or rect.colliderect(other_rect):
                continue
            if nearest is None or along < nearest[1]:
                nearest = (who, along, lateral)
        return nearest

    def count_ahead(self, mover: NPC, heading: pygame.Vector2, reach: float, half_width: float) -> int:
        """M5-3c: how many NPCs stand within ``reach`` ahead of ``mover``
        along ``heading``, at most ``half_width`` to either side."""
        right = pygame.Vector2(-heading.y, heading.x)
        here = pygame.Vector2(mover.position)
        place = self._place(mover.location)
        count = 0
        mates = self._mates.get(mover, ())
        for other in self._near(here.x, here.y, reach + half_width, place):
            if other is mover or self._place(other.location) != place or other in mates:
                continue
            offset = pygame.Vector2(other.position) - here
            along = offset.dot(heading)
            if 0 < along <= reach and abs(offset.dot(right)) <= half_width:
                count += 1
        return count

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
        # M5-3c: only those near enough the way to be in it (as many as
        # before: the rest never were).
        xs, ys = [point[0] for point in points], [point[1] for point in points]
        x0, x1, y0, y1 = min(xs), max(xs), min(ys), max(ys)
        reach = max(x1 - x0, y1 - y0) / 2 + 2 * _WIDEST_APART
        # (Nobody further off the way's box than _WIDEST_APART touches a
        # step along it: their bodies are looked at only otherwise.)
        left, right, top, bottom = x0 - _WIDEST_APART, x1 + _WIDEST_APART, y0 - _WIDEST_APART, y1 + _WIDEST_APART
        mates = self._mates.get(mover, ())
        others = [
            other.rect
            for other in self._near((x0 + x1) / 2, (y0 + y1) / 2, reach, place)
            if left <= other.position.x <= right
            and top <= other.position.y <= bottom
            and other is not mover
            and other is not ignore
            and other not in mates
            and self._place(other.location) == place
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


def _cell_of(point) -> tuple[int, int]:
    return int(point[0] // _CELL), int(point[1] // _CELL)


__all__ = ["Bodies", "Blocker", "PLAYER"]
