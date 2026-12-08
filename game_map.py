from collections.abc import Iterable

import pygame

from map_data import EXTERIOR_MAP, MapData
from stall import Stall
from stall_manager import StallManager


class GameMap:
    """Collision geometry for one map; visual rendering lives in MapRenderer."""

    # How far the "someone is using this doorway" zone reaches into the aisle
    # and into the stall, on each side of the closed door.
    STALL_DOOR_HOLD_CLEARANCE = 32

    def __init__(
        self,
        data: MapData = EXTERIOR_MAP,
        stall_manager: StallManager | None = None,
    ) -> None:
        self.data = data
        self.stall_manager = stall_manager
        self.walkable_bounds = pygame.Rect(data.walkable_bounds)
        self.walls = [pygame.Rect(wall) for wall in data.walls]
        self.fixtures = [pygame.Rect(fixture.rect) for fixture in data.fixtures]

    def blocks(self, rect: pygame.Rect) -> bool:
        if (
            not self.walkable_bounds.contains(rect)
            or any(rect.colliderect(wall) for wall in self.walls)
            or any(rect.colliderect(fixture) for fixture in self.fixtures)
        ):
            return True

        return self.stall_manager is not None and any(
            stall.door.blocks_passage
            and rect.colliderect(pygame.Rect(stall.door_rect))
            for stall in self.stall_manager.stalls.values()
        )

    def can_close_stall_door(
        self,
        stall: Stall,
        blocking_rects: Iterable[pygame.Rect],
    ) -> bool:
        if (
            self.stall_manager is None
            or self.stall_manager.stalls.get(stall.stall_id) is not stall
        ):
            return False

        door_rect = pygame.Rect(stall.door_rect)
        return not any(door_rect.colliderect(rect) for rect in blocking_rects)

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
