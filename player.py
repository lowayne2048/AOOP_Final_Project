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
        # Stall doors pushed during the last move, and what they did.
        self.door_contacts: list = []
        # 07C-3: indices of the ``obstacles`` walked into during the last move.
        self.bumped: list[int] = []
        # 07C-3: seconds left reeling from walking into someone (no moving).
        self.stagger_s = 0.0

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
        running: bool = False,
        obstacles: Sequence[pygame.Rect] = (),
    ) -> None:
        direction = pygame.Vector2(
            float(pressed_keys[pygame.K_d]) - float(pressed_keys[pygame.K_a]),
            float(pressed_keys[pygame.K_s]) - float(pressed_keys[pygame.K_w]),
        )
        if self.stagger_s > 0:
            self.stagger_s = max(0.0, self.stagger_s - max(0.0, dt))
            self.door_contacts = []
            self.bumped = []
            return
        speed = self.run_speed if running else self.speed
        self.move(direction, dt, game_map, speed=speed, obstacles=obstacles)

    def stagger(self, seconds: float) -> None:
        """Reel for a moment after walking into someone (07C-3)."""
        self.stagger_s = max(self.stagger_s, seconds)

    def move(
        self,
        direction: pygame.Vector2,
        dt: float,
        game_map: GameMap,
        *,
        speed: float | None = None,
        obstacles: Sequence[pygame.Rect] = (),
    ) -> None:
        """Move, stopping at walls, fixtures, doors and ``obstacles`` (other
        people). Someone already overlapped does not block, so the player
        can always step away from them."""
        self.door_contacts = []
        self.bumped = []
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
                self._push(game_map, previous, pygame.Vector2(step.x, 0))
                self.position.x -= step.x
            elif self._bumps(obstacles, previous):
                self.position.x -= step.x

            previous = self.rect
            self.position.y += step.y
            if game_map.blocks(self.rect, previous=previous):
                self._push(game_map, previous, pygame.Vector2(0, step.y))
                self.position.y -= step.y
            elif self._bumps(obstacles, previous):
                self.position.y -= step.y

    def _bumps(self, obstacles: Sequence[pygame.Rect], previous: pygame.Rect) -> bool:
        rect = self.rect
        hit = [
            index
            for index, obstacle in enumerate(obstacles)
            if rect.colliderect(obstacle) and not previous.colliderect(obstacle)
        ]
        for index in hit:
            if index not in self.bumped:
                self.bumped.append(index)
        return bool(hit)

    def _push(
        self,
        game_map: GameMap,
        previous: pygame.Rect,
        direction: pygame.Vector2,
    ) -> None:
        """Bumping into a stall door pushes it (it may or may not give)."""
        for stall, result in game_map.push_doors(self.rect, previous, direction):
            if all(stall is not pushed for pushed, _ in self.door_contacts):
                self.door_contacts.append((stall, result))

    def draw(self, surface: pygame.Surface) -> None:
        pygame.draw.rect(surface, self.color, self.rect)
