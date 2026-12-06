import pygame

from map_data import EXTERIOR_MAP, MapData


class GameMap:
    """Collision geometry for one map; visual rendering lives in MapRenderer."""

    def __init__(self, data: MapData = EXTERIOR_MAP) -> None:
        self.data = data
        self.walkable_bounds = pygame.Rect(data.walkable_bounds)
        self.walls = [pygame.Rect(wall) for wall in data.walls]
        self.fixtures = [pygame.Rect(fixture.rect) for fixture in data.fixtures]

    def blocks(self, rect: pygame.Rect) -> bool:
        return (
            not self.walkable_bounds.contains(rect)
            or any(rect.colliderect(wall) for wall in self.walls)
            or any(rect.colliderect(fixture) for fixture in self.fixtures)
        )
