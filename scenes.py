from __future__ import annotations

from collections.abc import Sequence
from enum import Enum, auto

import pygame

from camera import Camera
from game_session import Attempt, CharacterSession, FailureReason
from game_map import GameMap
from hud import (
    GameOverAction,
    GameOverPanel,
    GiveUpAction,
    PauseMenu,
    PauseMenuAction,
    UrgencyHUD,
)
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
from urgency import Activity, UrgencySystem


class GameState(Enum):
    START = auto()
    PLAYING = auto()
    PAUSED = auto()
    RESTART_CONFIRM = auto()
    GAME_OVER = auto()


class SceneManager:
    GAME_OVER_DURATION = 5.0

    def __init__(self, renderer: MapRenderer) -> None:
        self.renderer = renderer
        self.hud = UrgencyHUD()
        self.pause_menu = PauseMenu()
        self.game_over_panel = GameOverPanel()
        self.state = GameState.START
        self.character_session: CharacterSession | None = None
        self.attempt: Attempt | None = None
        self.failure_reason: FailureReason | None = None
        self.game_over_remaining = 0.0
        self.mouse_position = (-1, -1)
        self.urgency: UrgencySystem | None = None
        self.player: Player | None = None
        self.hallway_scene: HallwayScene | None = None
        self.return_position: pygame.Vector2 | None = None
        self.current_scene: StartScene | HallwayScene | RestroomScene = StartScene(self)

    def handle_event(
        self,
        event: pygame.event.Event,
        logical_mouse_position: tuple[int, int] | None = None,
    ) -> None:
        if (
            event.type in (pygame.MOUSEBUTTONDOWN, pygame.MOUSEBUTTONUP, pygame.MOUSEMOTION)
            and logical_mouse_position is not None
        ):
            self.mouse_position = logical_mouse_position

        if event.type == pygame.KEYDOWN:
            if self.state is GameState.PLAYING and event.key == pygame.K_ESCAPE:
                self.state = GameState.PAUSED
                return
            if self.state is GameState.PLAYING and event.key == pygame.K_r:
                return
            if self.state is GameState.PAUSED and event.key == pygame.K_ESCAPE:
                self.state = GameState.PLAYING
                return
            if self.state is GameState.RESTART_CONFIRM:
                if event.key == pygame.K_ESCAPE:
                    self.state = GameState.PAUSED
                elif event.key in (pygame.K_RETURN, pygame.K_KP_ENTER):
                    self.finish_attempt(FailureReason.GIVE_UP)
                return
            if self.state is GameState.GAME_OVER:
                if event.key == pygame.K_r:
                    self.retry_current_character()
                elif event.key == pygame.K_ESCAPE:
                    self.change_character()
                return

        if self.state is GameState.PAUSED:
            if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
                action = self.pause_menu.action_at(
                    self._event_logical_position(event, logical_mouse_position)
                )
                if action is PauseMenuAction.RESUME:
                    self.state = GameState.PLAYING
                elif action is PauseMenuAction.RESTART:
                    self.state = GameState.RESTART_CONFIRM
            return

        if self.state is GameState.RESTART_CONFIRM:
            if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
                action = self.pause_menu.give_up_action_at(
                    self._event_logical_position(event, logical_mouse_position)
                )
                if action is GiveUpAction.CANCEL:
                    self.state = GameState.PAUSED
                elif action is GiveUpAction.GIVE_UP:
                    self.finish_attempt(FailureReason.GIVE_UP)
            return

        if self.state is GameState.GAME_OVER:
            if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
                action = self.game_over_panel.action_at(
                    self._event_logical_position(event, logical_mouse_position)
                )
                if action is GameOverAction.RETRY:
                    self.retry_current_character()
                elif action is GameOverAction.CHANGE_CHARACTER:
                    self.change_character()
            return

        self.current_scene.handle_event(event, logical_mouse_position)

    def update(
        self,
        dt: float,
        pressed_keys: Sequence[bool],
        logical_mouse_position: tuple[int, int] | None = None,
    ) -> None:
        if logical_mouse_position is not None:
            self.mouse_position = logical_mouse_position

        if self.state is GameState.GAME_OVER:
            if not self.game_over_panel.is_over_interactive_area(self.mouse_position):
                self.game_over_remaining = max(0.0, self.game_over_remaining - max(0.0, dt))
            if self.game_over_remaining <= 1e-9:
                self.game_over_remaining = 0.0
                self.retry_current_character()
            return

        if (
            self.state is not GameState.PLAYING
            or self.player is None
            or self.urgency is None
        ):
            return

        previous_position = self.player.position.copy()
        self.current_scene.update(dt, pressed_keys)
        distance = self.player.position.distance_to(previous_position)
        actual_speed = distance / dt if dt > 0 else 0.0
        activity = self._activity_for_speed(actual_speed)
        self.urgency.update_values(dt, activity, actual_speed)
        if self.urgency.check_failure():
            self.finish_attempt(FailureReason.URGENCY)

    def render(self, surface: pygame.Surface) -> None:
        self.current_scene.render(surface)
        if self.urgency is not None:
            self.hud.draw(surface, self.urgency)
        if self.state is GameState.PAUSED:
            self.pause_menu.draw(surface)
        elif self.state is GameState.RESTART_CONFIRM:
            self.pause_menu.draw(surface)
            self.pause_menu.draw_give_up_confirmation(surface)
        elif self.state is GameState.GAME_OVER:
            if self.character_session is not None and self.failure_reason is not None:
                self.game_over_panel.draw(
                    surface,
                    self.character_session,
                    self.failure_reason,
                    self.game_over_remaining,
                    self.GAME_OVER_DURATION,
                )

    def start_new_character(self, gender: str) -> None:
        if gender not in ("male", "female"):
            raise ValueError(f"Unsupported character gender: {gender}")

        class_number = 6 if gender == "male" else 1
        self.character_session = CharacterSession(gender, class_number)
        self.attempt = None
        self.start_new_attempt()

    def start_new_attempt(self) -> None:
        if self.character_session is None:
            raise RuntimeError("Cannot start an attempt without a character session")
        if self.attempt is not None and self.attempt.active:
            raise RuntimeError("Cannot replace an active attempt")

        self.character_session.attempts_started += 1
        self.attempt = Attempt(self.character_session.attempts_started)
        self.urgency = UrgencySystem()
        gender = self.character_session.gender
        class_number = self.character_session.class_number
        player = Player(*classroom_spawn(class_number))
        player.gender = gender
        player.class_number = class_number
        player.classroom = f"{class_number}班"
        player.color = (55, 105, 190) if gender == "male" else (190, 75, 125)
        self.player = player
        self.hallway_scene = HallwayScene(self, player, self.renderer)
        self.current_scene = self.hallway_scene
        self.return_position = None
        self.failure_reason = None
        self.game_over_remaining = 0.0
        self.mouse_position = (-1, -1)
        self.state = GameState.PLAYING

    def start_game(self, gender: str) -> None:
        self.start_new_character(gender)

    def finish_attempt(self, reason: FailureReason) -> bool:
        if (
            self.character_session is None
            or self.attempt is None
            or not self.attempt.active
        ):
            return False

        self.attempt.active = False
        self.attempt.failure_reason = reason
        self.character_session.failures += 1
        self.failure_reason = reason
        self.game_over_remaining = self.GAME_OVER_DURATION
        self.state = GameState.GAME_OVER
        return True

    def retry_current_character(self) -> None:
        if self.state is not GameState.GAME_OVER or self.character_session is None:
            return
        self.start_new_attempt()

    def change_character(self) -> None:
        self.character_session = None
        self.attempt = None
        self.failure_reason = None
        self.game_over_remaining = 0.0
        self.player = None
        self.hallway_scene = None
        self.return_position = None
        self.urgency = None
        self.mouse_position = (-1, -1)
        self.current_scene = StartScene(self)
        self.state = GameState.START

    @staticmethod
    def _event_logical_position(
        event: pygame.event.Event,
        logical_mouse_position: tuple[int, int] | None,
    ) -> tuple[int, int]:
        if logical_mouse_position is not None:
            return logical_mouse_position
        return event.pos

    def _activity_for_speed(self, actual_speed: float) -> Activity:
        if actual_speed <= 0:
            return Activity.IDLE
        if (
            self.urgency is not None
            and actual_speed <= self.urgency.settings.walking_speed
        ):
            return Activity.WALKING
        return Activity.RUNNING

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
        self.hint_font = pygame.font.Font(None, 26)
        self.selected_gender = "male"
        self.buttons = {
            "male": pygame.Rect(390, 350, 220, 86),
            "female": pygame.Rect(670, 350, 220, 86),
        }

    def handle_event(
        self,
        event: pygame.event.Event,
        logical_mouse_position: tuple[int, int] | None = None,
    ) -> None:
        if event.type == pygame.KEYDOWN:
            if event.key in (pygame.K_a, pygame.K_LEFT):
                self.selected_gender = "male"
            elif event.key in (pygame.K_d, pygame.K_RIGHT):
                self.selected_gender = "female"
            elif event.key in (pygame.K_RETURN, pygame.K_KP_ENTER):
                self.manager.start_new_character(self.selected_gender)
            return
        if event.type != pygame.MOUSEBUTTONDOWN or event.button != 1:
            return
        position = logical_mouse_position if logical_mouse_position is not None else event.pos
        for gender, button in self.buttons.items():
            if button.collidepoint(position):
                self.manager.start_new_character(gender)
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
            selected = gender == self.selected_gender
            border_color = (245, 205, 110) if selected else (40, 48, 57)
            border_width = 5 if selected else 3
            pygame.draw.rect(
                surface,
                border_color,
                button,
                border_width,
                border_radius=10,
            )
            label = "Male Character" if gender == "male" else "Female Character"
            text = self.button_font.render(label, True, (255, 255, 255))
            surface.blit(text, text.get_rect(center=button.center))
        hint = self.hint_font.render(
            "A/D or Arrow Keys: Select | Enter: Confirm",
            True,
            (48, 58, 68),
        )
        surface.blit(hint, hint.get_rect(center=(SCREEN_SIZE[0] // 2, 490)))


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
