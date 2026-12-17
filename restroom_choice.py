"""Which restroom an NPC goes to (M5-2; the proposal's Strategy pattern).

Personality does not decide it (the user, 2026-12-17: more kinds of NPC are
to come). Each pupil has motives of their own, numbers drawn evenly from 0 to
1 by a seed of theirs (not the game's random numbers); a choice is made when
its motive is over its threshold in ``SETTINGS``. Raising a threshold sends
fewer that way. What an NPC may choose at all may later depend on its kind
(M5-2c: cutting in).

M5-2b, setting off: over ``nearest_above`` one goes to the nearest restroom of
their gender, perhaps a floor up or down (``Nearest``); else to the one of
their own floor (``OwnFloor``). The two are independent of what one does on
finding a restroom full (M5-2c).
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from collections.abc import Mapping
from dataclasses import dataclass
from random import Random


@dataclass(frozen=True)
class ChoiceSettings:
    # M5-2b: over this, one sets off for the nearest restroom of their gender.
    nearest_above: float = 0.5


SETTINGS = ChoiceSettings()


@dataclass(frozen=True)
class Motives:
    """One pupil's motives on one trip, each from 0 to 1."""

    nearest: float

    @classmethod
    def of(cls, *keys: object) -> Motives:
        """The motives drawn by the seed ``keys`` make (new motives are
        drawn after these, so these stay the same)."""
        random = Random("motives " + " ".join(str(key) for key in keys))
        return cls(nearest=random.random())


class RestroomPick(ABC):
    """Which floor's restroom of one's gender to set off for."""

    @abstractmethod
    def floor(self, own: int, distances: Mapping[int, float]) -> int:
        """The floor, given one's own and how far each restroom one may go
        to is (px, from one's seat; ``own`` among them)."""


class OwnFloor(RestroomPick):
    def floor(self, own: int, distances: Mapping[int, float]) -> int:
        return own


class Nearest(RestroomPick):
    def floor(self, own: int, distances: Mapping[int, float]) -> int:
        # (As near as one's own: one's own.)
        return min(distances, key=lambda floor: (distances[floor], floor != own))


OWN_FLOOR = OwnFloor()
NEAREST = Nearest()


def pick_for(motives: Motives, settings: ChoiceSettings | None = None) -> RestroomPick:
    """How someone of ``motives`` picks the restroom to set off for."""
    settings = settings or SETTINGS
    return NEAREST if motives.nearest > settings.nearest_above else OWN_FLOOR


__all__ = [
    "NEAREST",
    "OWN_FLOOR",
    "SETTINGS",
    "ChoiceSettings",
    "Motives",
    "Nearest",
    "OwnFloor",
    "RestroomPick",
    "pick_for",
]
