"""Scene-change transitions.

A transition runs for a fixed time while the game keeps going underneath.
Halfway through it calls ``on_switch`` once; that is when the scene really
changes. Subclasses decide how it looks by overriding ``draw``.
"""

from collections.abc import Callable

import pygame


class Transition:
    DURATION_S = 0.5

    def __init__(
        self,
        on_switch: Callable[[], None],
        duration_s: float | None = None,
    ) -> None:
        self.on_switch = on_switch
        self.duration_s = self.DURATION_S if duration_s is None else duration_s
        if self.duration_s <= 0:
            raise ValueError("A transition needs a positive duration")
        self.elapsed_s = 0.0
        self.switched = False

    @property
    def progress(self) -> float:
        """0 at the start, 1 at the end."""
        return min(1.0, self.elapsed_s / self.duration_s)

    @property
    def done(self) -> bool:
        return self.elapsed_s >= self.duration_s

    def update(self, dt: float) -> None:
        self.elapsed_s += max(0.0, dt)
        if not self.switched and self.progress >= 0.5:
            self.switched = True
            self.on_switch()

    def draw(self, surface: pygame.Surface) -> None:
        raise NotImplementedError


class FadeTransition(Transition):
    """Fades to a colour for the first half and back out for the second."""

    def __init__(
        self,
        on_switch: Callable[[], None],
        duration_s: float | None = None,
        color: tuple[int, int, int] = (0, 0, 0),
    ) -> None:
        super().__init__(on_switch, duration_s)
        self.color = color

    @property
    def alpha(self) -> int:
        return round(255 * (1 - abs(2 * self.progress - 1)))

    def draw(self, surface: pygame.Surface) -> None:
        overlay = pygame.Surface(surface.get_size(), pygame.SRCALPHA)
        overlay.fill((*self.color, self.alpha))
        surface.blit(overlay, (0, 0))


class StairTransition(FadeTransition):
    """Taking the stairs to another floor (07A-1, a stand-in for a
    walkable stairwell): a longer fade with the floors shown, during which
    the player is climbing and urgency rises faster (Activity.STAIRS)."""

    DURATION_S = 2.0

    def __init__(
        self,
        on_switch: Callable[[], None],
        from_label: str,
        to_label: str,
        duration_s: float | None = None,
    ) -> None:
        super().__init__(on_switch, duration_s)
        self.from_label = from_label
        self.to_label = to_label
        self._font: pygame.font.Font | None = None

    @property
    def text(self) -> str:
        return f"{self.from_label} -> {self.to_label}"

    def draw(self, surface: pygame.Surface) -> None:
        super().draw(surface)
        if self._font is None:
            self._font = pygame.font.Font(None, 48)
        label = self._font.render(self.text, True, (235, 235, 235))
        label.set_alpha(self.alpha)
        surface.blit(label, label.get_rect(center=surface.get_rect().center))
