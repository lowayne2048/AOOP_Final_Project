import math
from collections.abc import Sequence

import pygame

from game_map import GameMap


class Player:
    def __init__(
        self,
        x: float = 100,
        y: float = 100,
        width: int = 24,
        height: int = 24,
        speed: float = 220,
        run_speed: float = 360,
    ) -> None:
        self.position = pygame.Vector2(x, y)
        self.width = width
        self.height = height
        self.speed = speed
        self.run_speed = run_speed
        self.color = (55, 105, 190)
        self.gender: str | None = None
        self.class_number: int | None = None
        self.classroom: str | None = None

    @property
    def rect(self) -> pygame.Rect:
        return pygame.Rect(
            round(self.position.x),
            round(self.position.y),
            self.width,
            self.height,
        )

    def update(
        self,
        dt: float,
        pressed_keys: Sequence[bool],
        game_map: GameMap,
        *,
        horizontal_only: bool = False,
        running: bool = False,
    ) -> None:
        direction = pygame.Vector2(
            float(pressed_keys[pygame.K_d]) - float(pressed_keys[pygame.K_a]),
            0.0
            if horizontal_only
            else float(pressed_keys[pygame.K_s]) - float(pressed_keys[pygame.K_w]),
        )
        speed = self.run_speed if running else self.speed
        self.move(direction, dt, game_map, speed=speed)

    def move(
        self,
        direction: pygame.Vector2,
        dt: float,
        game_map: GameMap,
        *,
        speed: float | None = None,
    ) -> None:
        if dt <= 0 or direction.length_squared() == 0:
            return

        direction = direction.normalize()
        displacement = direction * (self.speed if speed is None else speed) * dt
        steps = max(1, math.ceil(max(abs(displacement.x), abs(displacement.y)) / 4))
        step = displacement / steps

        for _ in range(steps):
            previous = self.rect
            self.position.x += step.x
            if game_map.blocks(self.rect, previous=previous):
                self.position.x -= step.x

            previous = self.rect
            self.position.y += step.y
            if game_map.blocks(self.rect, previous=previous):
                self.position.y -= step.y

    def draw(self, surface: pygame.Surface) -> None:
        pygame.draw.rect(surface, self.color, self.rect)
