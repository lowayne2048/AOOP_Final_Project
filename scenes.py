from __future__ import annotations

from collections.abc import Sequence

import pygame

from camera import Camera
from game_map import GameMap
from map_data import (
    HALLWAY_MAP,
    MapData,
    MENS_RESTROOM_MAP,
    RESTROOM_VIEW_SIZE,
    SCREEN_SIZE,
    WOMENS_RESTROOM_MAP,
    Door,
    classroom_spawn,
)
from map_renderer import MapRenderer
from player import Player


class SceneManager:
    def __init__(self, renderer: MapRenderer) -> None:
        self.renderer = renderer
        self.player: Player | None = None
        self.hallway_scene: HallwayScene | None = None
        self.return_position: pygame.Vector2 | None = None
        self.current_scene: StartScene | HallwayScene | RestroomScene = StartScene(self)

    def handle_event(
        self,
        event: pygame.event.Event,
        logical_mouse_position: tuple[int, int] | None = None,
    ) -> None:
        self.current_scene.handle_event(event, logical_mouse_position)

    def update(self, dt: float, pressed_keys: Sequence[bool]) -> None:
        self.current_scene.update(dt, pressed_keys)

    def render(self, surface: pygame.Surface) -> None:
        self.current_scene.render(surface)

    def start_game(self, gender: str) -> None:
        if gender not in ("male", "female"):
            raise ValueError(f"Unsupported character gender: {gender}")

        class_number = 6 if gender == "male" else 1
        player = Player(*classroom_spawn(class_number))
        player.gender = gender
        player.class_number = class_number
        player.classroom = f"{class_number}班"
        player.color = (55, 105, 190) if gender == "male" else (190, 75, 125)
        self.player = player
        self.hallway_scene = HallwayScene(self, player, self.renderer)
        self.current_scene = self.hallway_scene

    def enter_restroom(self, door: Door) -> None:
        if self.player is None or self.hallway_scene is None:
            return
        self.return_position = self.player.position.copy()
        restroom_map = MENS_RESTROOM_MAP if door.destination == "mens" else WOMENS_RESTROOM_MAP
        self.player.position.update(door.spawn)
        self.current_scene = RestroomScene(self, self.player, self.renderer, restroom_map)

    def return_to_hallway(self) -> None:
        if self.player is None or self.hallway_scene is None:
            return
        if self.return_position is not None:
            self.player.position.update(self.return_position)
        self.current_scene = self.hallway_scene


class StartScene:
    def __init__(self, manager: SceneManager) -> None:
        self.manager = manager
        self.title_font = pygame.font.Font(None, 64)
        self.button_font = pygame.font.Font(None, 38)
        self.buttons = {
            "male": pygame.Rect(390, 350, 220, 86),
            "female": pygame.Rect(670, 350, 220, 86),
        }

    def handle_event(
        self,
        event: pygame.event.Event,
        logical_mouse_position: tuple[int, int] | None = None,
    ) -> None:
        if event.type != pygame.MOUSEBUTTONDOWN or event.button != 1:
            return
        position = logical_mouse_position if logical_mouse_position is not None else event.pos
        for gender, button in self.buttons.items():
            if button.collidepoint(position):
                self.manager.start_game(gender)
                return

    def update(self, dt: float, pressed_keys: Sequence[bool]) -> None:
        pass

    def render(self, surface: pygame.Surface) -> None:
        surface.fill((226, 235, 239))
        title = self.title_font.render("Toilet Waiting Simulator", True, (38, 51, 62))
        surface.blit(title, title.get_rect(center=(SCREEN_SIZE[0] // 2, 235)))
        for gender, button in self.buttons.items():
            color = (75, 126, 181) if gender == "male" else (181, 91, 132)
            pygame.draw.rect(surface, color, button, border_radius=10)
            pygame.draw.rect(surface, (40, 48, 57), button, 3, border_radius=10)
            label = "Male Character" if gender == "male" else "Female Character"
            text = self.button_font.render(label, True, (255, 255, 255))
            surface.blit(text, text.get_rect(center=button.center))


class HallwayScene:
    def __init__(self, manager: SceneManager, player: Player, renderer: MapRenderer) -> None:
        self.manager = manager
        self.player = player
        self.renderer = renderer
        self.game_map = GameMap(HALLWAY_MAP)
        self.camera = Camera(HALLWAY_MAP.walkable_bounds[2], SCREEN_SIZE[0])
        self.camera.center_on(self.player.rect.centerx)

    def handle_event(
        self,
        event: pygame.event.Event,
        logical_mouse_position: tuple[int, int] | None = None,
    ) -> None:
        if event.type == pygame.KEYDOWN and event.key == pygame.K_e:
            door = self.nearby_door()
            if door is not None:
                self.manager.enter_restroom(door)

    def update(self, dt: float, pressed_keys: Sequence[bool]) -> None:
        running = bool(pressed_keys[pygame.K_LSHIFT] or pressed_keys[pygame.K_RSHIFT])
        self.player.update(
            dt,
            pressed_keys,
            self.game_map,
            horizontal_only=True,
            running=running,
        )
        self.camera.follow(self.player.rect.centerx, dt)

    def render(self, surface: pygame.Surface) -> None:
        self.renderer.draw_hallway(surface, self.game_map, self.camera.x)
        rect = self.player.rect.move(-round(self.camera.x), 0)
        pygame.draw.rect(surface, self.player.color, rect)
        label = (
            f"Class {self.player.class_number}"
            if self.player.class_number is not None
            else ""
        )
        if label:
            text = self.renderer.small_font.render(label, True, (25, 30, 35))
            surface.blit(text, text.get_rect(midbottom=(rect.centerx, rect.top - 4)))
        door = self.nearby_door()
        if door is not None:
            self._draw_prompt(surface, f"E: Enter {door.label}")

    def nearby_door(self) -> Door | None:
        center = pygame.Vector2(self.player.rect.center)
        for door in self.game_map.data.doors:
            if center.distance_to(door.rect_center) <= 78:
                return door
        return None

    def _draw_prompt(self, surface: pygame.Surface, prompt: str) -> None:
        text = self.renderer.font.render(prompt, True, (30, 30, 30))
        box = text.get_rect(midbottom=(SCREEN_SIZE[0] // 2, SCREEN_SIZE[1] - 18)).inflate(24, 14)
        pygame.draw.rect(surface, (245, 245, 235), box, border_radius=6)
        pygame.draw.rect(surface, (65, 68, 74), box, 2, border_radius=6)
        surface.blit(text, text.get_rect(center=box.center))


class RestroomScene:
    def __init__(
        self,
        manager: SceneManager,
        player: Player,
        renderer: MapRenderer,
        restroom_map: MapData,
    ) -> None:
        self.manager = manager
        self.player = player
        self.renderer = renderer
        self.game_map = GameMap(restroom_map)
        self.surface = pygame.Surface(RESTROOM_VIEW_SIZE)

    def handle_event(
        self,
        event: pygame.event.Event,
        logical_mouse_position: tuple[int, int] | None = None,
    ) -> None:
        if event.type == pygame.KEYDOWN and event.key == pygame.K_e:
            if self.nearby_exit():
                self.manager.return_to_hallway()

    def update(self, dt: float, pressed_keys: Sequence[bool]) -> None:
        self.player.update(dt, pressed_keys, self.game_map)

    def render(self, surface: pygame.Surface) -> None:
        self.renderer.draw(self.surface, self.game_map)
        self.player.draw(self.surface)
        surface.fill((0, 0, 0))
        offset = (
            (SCREEN_SIZE[0] - RESTROOM_VIEW_SIZE[0]) // 2,
            (SCREEN_SIZE[1] - RESTROOM_VIEW_SIZE[1]) // 2,
        )
        surface.blit(self.surface, offset)
        if self.nearby_exit():
            text = self.renderer.font.render("E: Exit", True, (30, 30, 30))
            box = text.get_rect(midbottom=(SCREEN_SIZE[0] // 2, SCREEN_SIZE[1] - 18)).inflate(24, 14)
            pygame.draw.rect(surface, (245, 245, 235), box, border_radius=6)
            pygame.draw.rect(surface, (65, 68, 74), box, 2, border_radius=6)
            surface.blit(text, text.get_rect(center=box.center))

    def nearby_exit(self) -> bool:
        center = pygame.Vector2(self.player.rect.center)
        return any(
            center.distance_to(door.rect_center) <= 58
            for door in self.game_map.data.doors
        )
