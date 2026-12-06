import pygame

from game_map import GameMap
from map_data import MAPS, SCREEN_SIZE, Door
from map_renderer import MapRenderer
from player import Player


class Game:
    def __init__(self) -> None:
        pygame.init()
        self.screen = pygame.display.set_mode(SCREEN_SIZE, pygame.RESIZABLE)
        pygame.display.set_caption("Toilet Waiting Simulator")
        self.clock = pygame.time.Clock()
        self.logical_surface = pygame.Surface(SCREEN_SIZE)
        self.renderer = MapRenderer()
        self.scene_name = "exterior"
        self.game_map = GameMap(MAPS[self.scene_name])
        self.player = Player(*MAPS[self.scene_name].spawn)
        self.running = True

    def run(self) -> None:
        while self.running:
            for event in pygame.event.get():
                if event.type == pygame.QUIT:
                    self.running = False
                elif event.type == pygame.KEYDOWN and event.key == pygame.K_e:
                    self._interact()

            dt = self.clock.tick(60) / 1000
            self.player.update(dt, pygame.key.get_pressed(), self.game_map)

            self.renderer.draw(self.logical_surface, self.game_map)
            self.player.draw(self.logical_surface)
            self._draw_prompt()
            self._present_scaled()
            pygame.display.flip()

        pygame.quit()

    def _interact(self) -> None:
        door = self._nearby_door()
        if door is None:
            return

        self.scene_name = door.destination
        map_data = MAPS[self.scene_name]
        self.game_map = GameMap(map_data)
        self.player.position.update(door.spawn)

    def _nearby_door(self) -> Door | None:
        player_center = pygame.Vector2(self.player.rect.center)
        for door in self.game_map.data.doors:
            if player_center.distance_to(door.rect_center) <= 58:
                return door
        return None

    def _draw_prompt(self) -> None:
        door = self._nearby_door()
        if door is None:
            return
        prompt = (
            f"E: Enter {door.label}"
            if self.scene_name == "exterior"
            else "E: Exit"
        )
        text = self.renderer.font.render(prompt, True, (30, 30, 30))
        box = text.get_rect(midbottom=(SCREEN_SIZE[0] // 2, SCREEN_SIZE[1] - 18)).inflate(24, 14)
        pygame.draw.rect(self.logical_surface, (245, 245, 235), box, border_radius=6)
        pygame.draw.rect(self.logical_surface, (65, 68, 74), box, 2, border_radius=6)
        self.logical_surface.blit(text, text.get_rect(center=box.center))

    def _present_scaled(self) -> None:
        width, height = self.screen.get_size()
        scale = min(width / SCREEN_SIZE[0], height / SCREEN_SIZE[1])
        scaled_size = (round(SCREEN_SIZE[0] * scale), round(SCREEN_SIZE[1] * scale))
        scaled_surface = pygame.transform.smoothscale(self.logical_surface, scaled_size)
        self.screen.fill((20, 20, 20))
        self.screen.blit(
            scaled_surface,
            ((width - scaled_size[0]) // 2, (height - scaled_size[1]) // 2),
        )
