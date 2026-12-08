import pygame

from game_map import GameMap
from map_data import MAPS, SCREEN_SIZE, Door
from map_renderer import MapRenderer
from player import Player
from scenes import SceneManager


class Game:
    def __init__(self, *, debug_stalls: bool = False) -> None:
        pygame.init()
        self.screen = pygame.display.set_mode(SCREEN_SIZE, pygame.RESIZABLE)
        pygame.display.set_caption("Toilet Waiting Simulator")
        self.clock = pygame.time.Clock()
        self.logical_surface = pygame.Surface(SCREEN_SIZE)
        self.renderer = MapRenderer()
        self.scene_manager = SceneManager(
            self.renderer,
            debug_stalls=debug_stalls,
            npc_traffic=True,
        )
        self.running = True

    def run(self) -> None:
        while self.running:
            for event in pygame.event.get():
                if event.type == pygame.QUIT:
                    self.running = False
                elif event.type == pygame.VIDEORESIZE:
                    self.screen = pygame.display.set_mode(event.size, pygame.RESIZABLE)
                elif event.type == pygame.MOUSEBUTTONDOWN:
                    self.scene_manager.handle_event(
                        event,
                        self._logical_mouse_position(event.pos),
                    )
                else:
                    self.scene_manager.handle_event(event)

            dt = self.clock.tick(60) / 1000
            logical_mouse_position = self._logical_mouse_position(pygame.mouse.get_pos())
            self.scene_manager.update(
                dt,
                pygame.key.get_pressed(),
                logical_mouse_position,
            )
            self.scene_manager.render(self.logical_surface)
            self._present_scaled()
            pygame.display.flip()

        pygame.quit()

    def _logical_mouse_position(self, position: tuple[int, int]) -> tuple[int, int]:
        width, height = self.screen.get_size()
        scale = min(width / SCREEN_SIZE[0], height / SCREEN_SIZE[1])
        scaled_width = round(SCREEN_SIZE[0] * scale)
        scaled_height = round(SCREEN_SIZE[1] * scale)
        offset_x = (width - scaled_width) // 2
        offset_y = (height - scaled_height) // 2
        return (
            round((position[0] - offset_x) / scale),
            round((position[1] - offset_y) / scale),
        )

    # Kept for the original map-transition tests and callers.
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
        self.screen.fill((0, 0, 0))
        self.screen.blit(
            scaled_surface,
            ((width - scaled_size[0]) // 2, (height - scaled_size[1]) // 2),
        )
