"""G4-4 (the user): what eases the player's urgency (lasting urgency taken
away), each a ``Reward`` looking at the game each frame (``Moment``):

- ``Sneaking``: in the other gender's restroom, out of the stalls and seen
  by nobody, for SNEAK_FIRST_S on end: SNEAK_RELIEF; then one second more
  for the next (3, 4, 5... s), on in the same visit or the next one; out
  of there or seen, what was held so far is lost.
- ``Patience``: in the same stall's line PATIENCE_S on end: PATIENCE_RELIEF,
  once a line (out of it, or into another, and it starts again).

Nothing is said (the player is not to know). G4-8's achievements are to be
more of these. Only reads the game: no random draws.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass

SNEAK_FIRST_S, SNEAK_RELIEF = 3.0, 8.0
PATIENCE_S, PATIENCE_RELIEF = 60.0, 5.0
EPSILON = 1e-9


@dataclass(frozen=True)
class Moment:
    """What the rewards go by, this frame."""

    sneaking: bool = False  # in the other gender's restroom, out of the stalls, unseen
    line: object | None = None  # the stall whose line the player is in (None: none)


class Reward(ABC):
    name = ""

    @abstractmethod
    def tick(self, dt: float, now: Moment) -> float:
        """How much lasting urgency it takes away this frame (0: none)."""


class Sneaking(Reward):
    name = "sneaking"

    def __init__(self) -> None:
        self.times = 0  # (given so far, this game)
        self.held_s = 0.0

    @property
    def needed_s(self) -> float:
        return SNEAK_FIRST_S + self.times

    def tick(self, dt: float, now: Moment) -> float:
        if not now.sneaking:
            self.held_s = 0.0
            return 0.0
        self.held_s += max(0.0, dt)
        if self.held_s < self.needed_s - EPSILON:
            return 0.0
        self.times += 1
        self.held_s = 0.0
        return SNEAK_RELIEF


class Patience(Reward):
    name = "patience"

    def __init__(self) -> None:
        self.line: object | None = None
        self.held_s = 0.0
        self.given = False

    def tick(self, dt: float, now: Moment) -> float:
        if now.line is not self.line:  # (into a line, out of it, or into another)
            self.line, self.held_s, self.given = now.line, 0.0, False
        if now.line is None:
            return 0.0
        self.held_s += max(0.0, dt)
        if self.given or self.held_s < PATIENCE_S - EPSILON:
            return 0.0
        self.given = True
        return PATIENCE_RELIEF


class Rewards:
    """Every reward, for one game; ``given``: (which, how much) so far."""

    def __init__(self) -> None:
        self.all: list[Reward] = [Sneaking(), Patience()]
        self.given: list[tuple[str, float]] = []

    def tick(self, dt: float, now: Moment, urgency) -> float:
        """This frame's: taken off ``urgency``'s lasting urgency."""
        total = 0.0
        for reward in self.all:
            amount = reward.tick(dt, now)
            if amount > 0:
                urgency.relieve(amount)
                self.given.append((reward.name, amount))
                total += amount
        return total
