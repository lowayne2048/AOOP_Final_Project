import math
from collections.abc import Sequence

import pygame

from body_shape import body_size, faces_across as _faces_across
from game_map import GameMap


# M1c-7b: walking into a wall counts (costs urgency) when the way the
# player goes is this much across it: more than 45 degrees off along it
# (sliding along a wall, or exactly 45 degrees, does not).
HEAD_ON = 0.72


def facing_vector(yaw_deg: float) -> tuple[float, float]:
    """The unit vector a yaw points along, exact at every right angle (so
    facing up the map moves exactly as the map keys do)."""
    turns = yaw_deg / 90.0
    if turns == round(turns):
        return ((1.0, 0.0), (0.0, 1.0), (-1.0, 0.0), (0.0, -1.0))[round(turns) % 4]
    angle = math.radians(yaw_deg)
    return (math.cos(angle), math.sin(angle))


def held(pressed_keys: Sequence[bool], key: int) -> bool:
    """Whether ``key`` is held. A key the mapping does not list is not held
    (tests pass a dict of only the keys they use)."""
    try:
        return bool(pressed_keys[key])
    except (KeyError, IndexError):
        return False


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
        # M1c-7b: whether the last move went head on into a wall
        # (GameMap.wall_hit, HEAD_ON).
        self.hit_wall = False
        # P2-5: indices of the ``guards`` that held the player back during
        # the last move; seconds left being shoved aside (no moving), and how
        # fast (px/s on the map).
        self.held_back: list[int] = []
        self.shove_s = 0.0
        self._shove_velocity = pygame.Vector2()
        # R1c: which way the player faces in the first-person view, in
        # degrees on the map (x right, y down): -90 is up the map.
        self.yaw_deg = -90.0
        # M1a: how far up (positive) or down the player looks, in degrees
        # (first person only).
        self.pitch_deg = 0.0
        # R1d-1.4: a body the shape of a person (across the shoulders, front
        # to back, px) turned to the axis the player faces, or None for the
        # plain square (width x height as given).
        self.body: tuple[int, int] | None = None
        self._square = (width, height)
        self._facing_across = False  # facing left or right on the map

    @property
    def rect(self) -> pygame.Rect:
        return pygame.Rect(
            round(self.position.x),
            round(self.position.y),
            self.width,
            self.height,
        )

    def set_body(self, body: tuple[int, int] | None) -> None:
        """Take a person-shaped body (across, front to back) turned to the
        way the player faces, or the plain square again (None); the centre
        stays where it is."""
        self.body = body
        if body is not None:
            self._facing_across = _faces_across(self.yaw_deg, None)
        self._resize(*self._body_size())

    def _body_size(self) -> tuple[int, int]:
        if self.body is None:
            return self._square
        return body_size(self.body, self._facing_across)

    def _resize(self, width: int, height: int) -> None:
        centre = self.position + pygame.Vector2(self.width, self.height) / 2
        self.width, self.height = width, height
        self.position = centre - pygame.Vector2(width, height) / 2

    def turn_body(self, game_map: GameMap, obstacles: Sequence[pygame.Rect] = ()) -> None:
        """Turn a person-shaped body to the axis the player now faces
        (R1d-1.4), about its centre, unless that would put it into a wall,
        a door or someone; then it turns once there is room."""
        if self.body is None:
            return
        across = _faces_across(self.yaw_deg, self._facing_across)
        if across == self._facing_across:
            return
        before = (self.position.copy(), self.width, self.height, self._facing_across)
        self._facing_across = across
        self._resize(*self._body_size())
        rect = self.rect
        if game_map.blocks_player(rect) or rect.collidelist(list(obstacles)) >= 0:
            self.position, self.width, self.height, self._facing_across = before

    def update(
        self,
        dt: float,
        pressed_keys: Sequence[bool],
        game_map: GameMap,
        *,
        running: bool = False,
        obstacles: Sequence[pygame.Rect] = (),
        facing_deg: float | None = None,
        guards: Sequence[tuple[pygame.Rect, tuple[int, int]]] = (),
    ) -> None:
        """Move by WASD. With ``facing_deg`` (R1c, first person) the keys
        move relative to that facing: W forward, S back, A and D sideways;
        without it they move along the map (W up, D right). Facing up the
        map (-90) both give the same move."""
        strafe = float(pressed_keys[pygame.K_d]) - float(pressed_keys[pygame.K_a])
        ahead = float(pressed_keys[pygame.K_w]) - float(pressed_keys[pygame.K_s])
        if facing_deg is None:
            direction = pygame.Vector2(strafe, -ahead)
        else:
            forward_x, forward_y = facing_vector(facing_deg)
            direction = pygame.Vector2(
                forward_x * ahead - forward_y * strafe,
                forward_y * ahead + forward_x * strafe,
            )
        self.turn_body(game_map, obstacles)
        if self.shove_s > 0:
            self._shoved(dt, game_map, obstacles)
            return
        if self.stagger_s > 0:
            self.stagger_s = max(0.0, self.stagger_s - max(0.0, dt))
            self.door_contacts = []
            self.bumped = []
            self.held_back = []
            self.hit_wall = False
            return
        speed = self.run_speed if running else self.speed
        self.move(direction, dt, game_map, speed=speed, obstacles=obstacles, guards=guards)

    def stagger(self, seconds: float) -> None:
        """Reel for a moment after walking into someone (07C-3)."""
        self.stagger_s = max(self.stagger_s, seconds)

    def shove(self, by: tuple[float, float], seconds: float) -> None:
        """P2-5: be shoved ``by`` (map px) over ``seconds``, not moving
        oneself meanwhile (walls and people still stop it)."""
        if seconds <= 0 or not any(by):
            return
        self._shove_velocity = pygame.Vector2(by) / seconds
        self.shove_s = seconds

    def _shoved(self, dt: float, game_map: GameMap, obstacles: Sequence[pygame.Rect]) -> None:
        """P2-5: one frame of being shoved. Shoved into someone or a wall is
        not the player walking into them (no bump, no wall hit)."""
        step = min(max(0.0, dt), self.shove_s)
        self.shove_s = max(0.0, self.shove_s - step)
        if step > 0:
            velocity = self._shove_velocity
            self.move(velocity.normalize(), step, game_map, speed=velocity.length(), obstacles=obstacles)
        self.bumped = []
        self.hit_wall = False

    def move(
        self,
        direction: pygame.Vector2,
        dt: float,
        game_map: GameMap,
        *,
        speed: float | None = None,
        obstacles: Sequence[pygame.Rect] = (),
        guards: Sequence[tuple[pygame.Rect, tuple[int, int]]] = (),
    ) -> None:
        """Move, stopping at walls, fixtures, doors and ``obstacles`` (other
        people). Someone already overlapped does not block, so the player
        can always step away from them. P2-5: no step goes into a guard (an
        unseen wall in a doorway, and the way away from its door), nor, in
        one already, toward its door; that is checked first, so the step
        pushes no door either."""
        self.door_contacts = []
        self.bumped = []
        self.held_back = []
        self.hit_wall = False
        if dt <= 0 or direction.length_squared() == 0:
            return

        direction = direction.normalize()
        displacement = direction * (self.speed if speed is None else speed) * dt
        steps = max(1, math.ceil(max(abs(displacement.x), abs(displacement.y)) / 4))
        step = displacement / steps

        for _ in range(steps):
            previous = self.rect
            self.position.x += step.x
            if self._held(guards, previous, step.x, 0):
                self.position.x -= step.x
            elif game_map.blocks_player(self.rect, previous=previous):
                self._push(game_map, previous, pygame.Vector2(step.x, 0))
                self._into_wall(game_map, direction.x)
                self.position.x -= step.x
            elif self._bumps(obstacles, previous):
                self.position.x -= step.x

            previous = self.rect
            self.position.y += step.y
            if self._held(guards, previous, 0, step.y):
                self.position.y -= step.y
            elif game_map.blocks_player(self.rect, previous=previous):
                self._push(game_map, previous, pygame.Vector2(0, step.y))
                self._into_wall(game_map, direction.y)
                self.position.y -= step.y
            elif self._bumps(obstacles, previous):
                self.position.y -= step.y

    @property
    def middle(self) -> tuple[float, float]:
        """The middle of the body, unrounded."""
        width, height = self.rect.size
        return self.position.x + width / 2, self.position.y + height / 2

    def _held(
        self,
        guards: Sequence[tuple[pygame.Rect, tuple[int, int]]],
        previous: pygame.Rect,
        dx: float,
        dy: float,
    ) -> bool:
        """P2-5: whether this step (``dx``, ``dy``) from ``previous`` goes
        into a guard's wall, or on in it toward its door (out of it the
        player may always go)."""
        rect = self.rect
        hit = [
            index
            for index, (wall, away) in enumerate(guards)
            if rect.colliderect(wall) and (not previous.colliderect(wall) or dx * away[0] + dy * away[1] < 0)
        ]
        for index in hit:
            if index not in self.held_back:
                self.held_back.append(index)
        return bool(hit)

    def _into_wall(self, game_map: GameMap, across: float) -> None:
        """M1c-7b: stopped going ``across`` (the share of the way the player
        goes, on that axis) where they are now: into a wall, head on?"""
        if abs(across) > HEAD_ON and game_map.wall_hit(self.rect):
            self.hit_wall = True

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
