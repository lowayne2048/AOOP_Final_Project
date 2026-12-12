"""T1-2a: Panda3D's buttons and pointer as the game reads them (pygame).

The game reads held keys as ``pressed_keys[pygame.K_w]`` (Player.update,
the Shift for running, SceneManager.turn_view) and gets key presses and
left-button drags as pygame events (SceneManager.handle_event). This keeps
both: Panda3D's button names in, a held-key lookup and synthetic pygame
events out. Nothing of the game is changed (docs/T1_PANDA3D_PLAN.md: an
engine-free input interface is weighed in T2).
"""

from __future__ import annotations

import math

import pygame

# Panda3D button names (ButtonThrower) with no single-character pygame name.
NAMED = {
    "shift": pygame.K_LSHIFT,
    "lshift": pygame.K_LSHIFT,
    "rshift": pygame.K_RSHIFT,
    "control": pygame.K_LCTRL,
    "lcontrol": pygame.K_LCTRL,
    "rcontrol": pygame.K_RCTRL,
    "arrow_left": pygame.K_LEFT,
    "arrow_right": pygame.K_RIGHT,
    "arrow_up": pygame.K_UP,
    "arrow_down": pygame.K_DOWN,
    "escape": pygame.K_ESCAPE,
    "enter": pygame.K_RETURN,
    "space": pygame.K_SPACE,
    "tab": pygame.K_TAB,
    "backspace": pygame.K_BACKSPACE,
}
for _number in range(1, 13):
    NAMED[f"f{_number}"] = getattr(pygame, f"K_F{_number}")
MOUSE_LEFT = "mouse1"
LOOK_PIECE_PX = 100  # under scenes.FP_DRAG_MAX_REL_PX
# A2a.1: moving the mouse turns less than dragging as far (0.25 deg a px):
# 0.07 deg a px, the middle of what the user found best by hand.
LOOK_SHARE = 0.28


def pygame_key(name: str) -> int | None:
    """The pygame key constant of a Panda3D button name (None: not a key)."""
    if name in NAMED:
        return NAMED[name]
    if len(name) == 1 and name.isprintable():
        return ord(name.lower())  # pygame's K_a .. K_z, K_0 .. K_9 and the like
    return None


class HeldKeys:
    """Held keys looked up by pygame key constant, as
    ``pygame.key.get_pressed()`` (unknown keys are not held)."""

    def __init__(self, held: set[int]) -> None:
        self._held = frozenset(held)

    def __getitem__(self, key: int) -> bool:
        return key in self._held

    def __repr__(self) -> str:
        return f"HeldKeys({sorted(self._held)})"


class InputAdapter:
    """Fed Panda3D's button downs and ups and the pointer each frame; hands
    the game held keys and the frame's pygame events."""

    def __init__(self) -> None:
        self.look_speed = 1.0  # --mouse-speed
        self._held: set[str] = set()
        self._events: list[pygame.event.Event] = []
        self._pointer: tuple[float, float] | None = None

    def press(self, name: str) -> None:
        if name in self._held:
            return  # a key's repeat
        self._held.add(name)
        key = pygame_key(name)
        if key is not None:
            self._events.append(pygame.event.Event(pygame.KEYDOWN, key=key, mod=0, unicode="", scancode=0))

    def release(self, name: str) -> None:
        self._held.discard(name)
        key = pygame_key(name)
        if key is not None:
            self._events.append(pygame.event.Event(pygame.KEYUP, key=key, mod=0, unicode="", scancode=0))

    def pointer(self, position: tuple[float, float] | None) -> None:
        """Where the pointer is this frame (window px, y down; None: out of
        the window). A move with the left button held is a drag: one
        MOUSEMOTION for the frame's whole move, as pygame's events add up."""
        if position is not None and self._pointer is not None and position != self._pointer:
            rel = (round(position[0] - self._pointer[0]), round(position[1] - self._pointer[1]))
            if rel != (0, 0):
                buttons = (1 if MOUSE_LEFT in self._held else 0, 0, 0)
                pos = (round(position[0]), round(position[1]))
                self._events.append(pygame.event.Event(pygame.MOUSEMOTION, pos=pos, rel=rel, buttons=buttons))
        self._pointer = position

    def look(self, dx: float, dy: float) -> None:
        """A0: the mouse moved this far with the pointer hidden: the game
        turns as for a drag, in pieces it does not take for a glitch."""
        share = LOOK_SHARE * self.look_speed
        pieces = math.ceil(max(abs(dx), abs(dy)) * share / LOOK_PIECE_PX)
        for _ in range(pieces):
            # Parts of a px too: rounded, a slow turn would go in jerks.
            rel = (dx * share / pieces, dy * share / pieces)
            self._events.append(pygame.event.Event(pygame.MOUSEMOTION, pos=(0, 0), rel=rel, buttons=(1, 0, 0)))

    def click(self, position: tuple[int, int]) -> None:
        """A2a: the left button on a menu, on the game's 1280x720 screen."""
        self._events.append(pygame.event.Event(pygame.MOUSEBUTTONDOWN, button=1, pos=position))

    def held(self) -> HeldKeys:
        keys = {pygame_key(name) for name in self._held}
        keys.discard(None)
        return HeldKeys(keys)

    def take_events(self) -> list[pygame.event.Event]:
        events, self._events = self._events, []
        return events
