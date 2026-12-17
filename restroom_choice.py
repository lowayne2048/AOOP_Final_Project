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

M5-2b.1: restrooms no more than ``as_near_px`` farther than the nearest are as
near; one's own floor's among them, one stays; else, the floors up and down
as near, over ``down_above`` one goes down (from 2F, 3F's was a little
nearer for everyone, by the way up the stairs).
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
    # M5-2b.1: this much farther than the nearest is as near (px; 50 px a m).
    as_near_px: float = 250.0
    # M5-2b.1: a floor up and down as near, over this one goes down.
    down_above: float = 0.5


SETTINGS = ChoiceSettings()


@dataclass(frozen=True)
class Motives:
    """One pupil's motives on one trip, each from 0 to 1."""

    nearest: float
    down: float = 0.0  # M5-2b.1

    @classmethod
    def of(cls, *keys: object) -> Motives:
        """The motives drawn by the seed ``keys`` make (new motives are
        drawn after these, so these stay the same)."""
        random = Random("motives " + " ".join(str(key) for key in keys))
        nearest = random.random()
        return cls(nearest=nearest, down=random.random())


class RestroomPick(ABC):
    """Which floor's restroom of one's gender to set off for."""

    @abstractmethod
    def floor(self, own: int, distances: Mapping[int, float]) -> int:
        """The floor, given one's own and how far each restroom one may go
        to is (px, from one's seat; ``own`` among them)."""


class OwnFloor(RestroomPick):
    def floor(self, own: int, distances: Mapping[int, float]) -> int:
        return own


@dataclass(frozen=True)
class Nearest(RestroomPick):
    """The nearest; of those ``as_near`` (px) one's own, else the floor down
    if ``goes_down``, else up."""

    goes_down: bool = False
    as_near: float = 0.0

    def floor(self, own: int, distances: Mapping[int, float]) -> int:
        nearest = min(distances.values())
        near = [floor for floor, far in distances.items() if far - nearest <= self.as_near]
        if own in near:
            return own
        return min(near) if self.goes_down else max(near)


OWN_FLOOR = OwnFloor()


def pick_for(motives: Motives, settings: ChoiceSettings | None = None) -> RestroomPick:
    """How someone of ``motives`` picks the restroom to set off for."""
    settings = settings or SETTINGS
    if motives.nearest <= settings.nearest_above:
        return OWN_FLOOR
    return Nearest(goes_down=motives.down > settings.down_above, as_near=settings.as_near_px)


__all__ = [
    "OWN_FLOOR",
    "SETTINGS",
    "ChoiceSettings",
    "Motives",
    "Nearest",
    "OwnFloor",
    "RestroomPick",
    "pick_for",
]
