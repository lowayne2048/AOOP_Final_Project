import pygame

from game_map import GameMap
from map_data import Fixture


class MapRenderer:
    def __init__(self) -> None:
        self.font = pygame.font.Font(None, 24)
        self.small_font = pygame.font.Font(None, 18)

    def draw(self, surface: pygame.Surface, game_map: GameMap) -> None:
        data = game_map.data
        surface.fill(data.background)

        if data.name == "Exploration":
            pygame.draw.rect(surface, (198, 218, 228), (380, 100, 170, 190))
            pygame.draw.rect(surface, (235, 211, 221), (560, 100, 170, 190))
            self._text(surface, "MEN", (465, 145), (35, 65, 75))
            self._text(surface, "WOMEN", (645, 145), (90, 45, 65))
        else:
            self._text(surface, data.name, (400, 72), (45, 55, 65))

        for wall in game_map.walls:
            pygame.draw.rect(surface, (65, 68, 74), wall)

        for fixture_data, rect in zip(data.fixtures, game_map.fixtures):
            self._draw_fixture(surface, fixture_data, rect)

        for door in data.doors:
            pygame.draw.rect(surface, (225, 190, 110), door.rect, border_radius=4)

        if data.name == "Exploration":
            for door in data.doors:
                self._text(surface, "E", door.rect_center, (55, 45, 25))
        else:
            self._text(surface, "EXIT", (400, 520), (55, 45, 25))

    def _draw_fixture(
        self,
        surface: pygame.Surface,
        fixture: Fixture,
        rect: pygame.Rect,
    ) -> None:
        colors = {
            "stall": (220, 220, 210),
            "sink": (135, 195, 205),
            "urinal": (225, 230, 230),
        }
        pygame.draw.rect(surface, colors[fixture.kind], rect, border_radius=4)
        pygame.draw.rect(surface, (75, 80, 85), rect, 2, border_radius=4)
        if fixture.kind == "stall":
            label = self.small_font.render(fixture.label, True, (45, 45, 45))
            surface.blit(label, label.get_rect(center=rect.center))

    def _text(
        self,
        surface: pygame.Surface,
        text: str,
        position: tuple[int, int],
        color: tuple[int, int, int],
    ) -> None:
        label = self.font.render(text, True, color)
        surface.blit(label, label.get_rect(center=position))
