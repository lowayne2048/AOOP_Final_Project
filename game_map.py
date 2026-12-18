from collections.abc import Iterable, Sequence

import pygame

from campus_ground import CampusGround
from map_data import EXTERIOR_MAP, MapData
from render_geometry import Segment, door_segments, static_segments
from stall import InteractionResult, Stall
from stall_manager import StallManager


# M1c-7b (the user: walking into a wall costs urgency): what in a building
# is a wall's face besides its walls: the walls under and over windows, the
# parapets, the low walls by the stairs, a restroom's screen wall, the store
# room under the stairs. Not the furniture, the doors, the stall partitions
# (only walls in the restrooms' own sense), the planters, the rails.
WALL_LIKE = ("window_sill", "window_lintel", "vent_sill", "vent_lintel", "parapet", "roof_parapet",
             "roof_guard", "stair_parapet", "well_wall", "screen_wall", "store")
# M5-3a (the user): walking into the classroom's furniture costs urgency as
# a wall does (its door not: it swings open).
CLASSROOM_FURNITURE = ("desk", "chair", "teacher_desk", "cabinet", "blackboard")


def _wall_like(kind: str) -> bool:
    return any(kind == name or kind.startswith(name + "_") for name in WALL_LIKE)


class GameMap:
    """Collision geometry for one map (frontend3d draws it)."""

    # How far the "someone is using this doorway" zone reaches into the aisle
    # and into the stall, on each side of the closed door.
    STALL_DOOR_HOLD_CLEARANCE = 32

    def __init__(
        self,
        data: MapData = EXTERIOR_MAP,
        stall_manager: StallManager | None = None,
        grounds: CampusGround | None = None,
    ) -> None:
        self.data = data
        self.stall_manager = stall_manager
        self.walkable_bounds = pygame.Rect(data.walkable_bounds)
        # Stall partitions block like walls (R1d-1.1: only the first-person
        # view tells them apart).
        self.walls = [pygame.Rect(wall) for wall in (*data.walls, *data.partitions)]
        self.fixtures = [pygame.Rect(fixture.rect) for fixture in data.fixtures]
        self._static_segments = static_segments(data)
        # M1c-7b: walls the player can walk into (the partitions not).
        self._wall_faces = [pygame.Rect(wall) for wall in data.walls] + [
            pygame.Rect(f.rect) for f in data.fixtures if _wall_like(f.kind) or f.kind in CLASSROOM_FURNITURE
        ]
        # M1c-7b: on the ground floor, the campus round the building (the
        # player only: ``blocks_player``).
        self.grounds = grounds

    def render_segments(self) -> tuple[Segment, ...]:
        """Every face there is to see (R1a; the tests look along them): walls, fixtures
        and the way out, then each stall door at its current angle."""
        return self._static_segments + door_segments(self.stall_manager)

    def blocks(
        self,
        rect: pygame.Rect,
        *,
        previous: pygame.Rect | None = None,
    ) -> bool:
        """Whether ``rect`` collides with walls, fixtures or a stall door.

        Doors use their real rotated panel. When ``previous`` (the mover's
        rect before this step) already overlaps a door, that door is ignored
        so the mover can step out instead of being trapped. This only happens
        when a door is opened onto someone, e.g. from inside a stall.
        """
        if (
            not self.walkable_bounds.contains(rect)
            or any(rect.colliderect(wall) for wall in self.walls)
            or any(rect.colliderect(fixture) for fixture in self.fixtures)
        ):
            return True

        if self.stall_manager is None:
            return False
        for stall in self.stall_manager.stalls.values():
            if stall.door.intersects_rect(rect) and not (
                previous is not None and stall.door.intersects_rect(previous)
            ):
                return True
            zone = self.occupied_stall_zone(stall)
            if (
                zone is not None
                and rect.colliderect(zone)
                and not (previous is not None and previous.colliderect(zone))
            ):
                return True
        return False

    def blocks_player(self, rect: pygame.Rect, *, previous: pygame.Rect | None = None) -> bool:
        """``blocks`` for the player, who (M1c-7b) may walk out past the
        map's edge onto the campus (``grounds``) where there is one. The
        NPCs keep to the map (``blocks``)."""
        if self.grounds is None or self.walkable_bounds.contains(rect):
            return self.blocks(rect, previous=previous)
        inside = rect.clip(self.walkable_bounds)
        if inside.width and inside.height and self.blocks(inside, previous=previous):
            return True
        return self.grounds.blocks(rect)

    def wall_hit(self, rect: pygame.Rect) -> bool:
        """M1c-7b: whether ``rect`` is in something walking into which
        costs urgency: the map's walls, WALL_LIKE, its edge, the classroom's
        furniture (M5-3a; not a door); out on the campus, a building, the
        campus wall, a tree."""
        if self.grounds is not None and not self.walkable_bounds.contains(rect):
            inside = rect.clip(self.walkable_bounds)
            if inside.width and inside.height and inside.collidelist(self._wall_faces) != -1:
                return True
            return self.grounds.wall_hit(rect)
        return not self.walkable_bounds.contains(rect) or rect.collidelist(self._wall_faces) != -1

    def push_doors(
        self,
        rect: pygame.Rect,
        previous: pygame.Rect,
        direction: pygame.Vector2,
    ) -> list[tuple[Stall, InteractionResult]]:
        """Push every stall door a mover walks into from the aisle side.

        ``rect`` is where the mover tried to go, ``previous`` where it was,
        ``direction`` its movement. A door is pushed when the mover runs
        into its panel the way it opens (doors open inwards; 07D-1: a door
        ajar slants, so walking along the aisle into its face pushes it too).
        Returns what each pushed door did.
        """
        if self.stall_manager is None:
            return []
        results = []
        for stall in self.stall_manager.stalls.values():
            opening = pygame.Vector2(stall.door.opening_direction())
            if (
                direction.dot(opening) > 0
                and stall.door.intersects_rect(rect)
                and not stall.door.intersects_rect(previous)
            ):
                results.append((stall, stall.push_door()))
        return results

    @staticmethod
    def occupied_stall_zone(stall: Stall) -> pygame.Rect | None:
        """The doorway and inside of a stall someone has taken, else None.

        Nobody can follow an NPC into its stall: from the moment it starts
        opening the door until it has stepped out, this area is shut to the
        player. Someone already standing in it can still step out.
        """
        if stall.occupant is None or stall.interior_rect is None:
            return None
        return pygame.Rect(stall.door_rect).union(pygame.Rect(stall.interior_rect))

    def can_close_stall_door(
        self,
        stall: Stall,
        blocking_rects: Iterable[pygame.Rect],
    ) -> bool:
        """Whether the door panel is currently clear of every given rect."""
        if (
            self.stall_manager is None
            or self.stall_manager.stalls.get(stall.stall_id) is not stall
        ):
            return False

        return not any(stall.door.intersects_rect(rect) for rect in blocking_rects)

    def should_hold_stall_door_open(
        self,
        stall: Stall,
        nearby_rects: Iterable[pygame.Rect],
    ) -> bool:
        """Whether someone stands in or right next to the stall's doorway."""
        if (
            self.stall_manager is None
            or self.stall_manager.stalls.get(stall.stall_id) is not stall
        ):
            return False

        zone = pygame.Rect(stall.door_rect).inflate(
            2 * self.STALL_DOOR_HOLD_CLEARANCE,
            0,
        )
        return any(zone.colliderect(rect) for rect in nearby_rects)


def update_stall_doors(
    game_map: GameMap,
    dt: float,
    npc_context: tuple[list[pygame.Rect], set[Stall]],
    extra_rects: Sequence[pygame.Rect] = (),
) -> None:
    """Advance every stall door of a restroom.

    Everyone present (the player, if given, and NPCs) is an obstacle a
    closing door stops short of. An NPC in a doorway, or walking out through
    its door, keeps that door open: NPCs do not push doors aside, so it must
    not swing shut in front of them. The player does not hold doors (05D):
    a door closes until it touches them, and they push it open again by
    walking into it.
    """
    if game_map.stall_manager is None:
        return
    npc_rects, held = npc_context
    rects = (*extra_rects, *npc_rects)
    for stall in game_map.stall_manager.stalls.values():
        hold_open = stall in held or game_map.should_hold_stall_door_open(
            stall,
            npc_rects,
        )
        stall.update_door(dt, hold_open=hold_open, obstacles=rects)
