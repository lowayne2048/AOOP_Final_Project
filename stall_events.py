"""B3-1: stalls out of use, the random events of the restrooms (the user,
2026-12-20). A stall is clogged (``Trouble.CLOGGED``: one may go in, but
not use it; nobody can tell from outside) or out of order
(``Trouble.OUT_OF_ORDER``: its door stays shut; a notice on it says so, and
nobody lines up for it). Taiwan's pupils clean their own restrooms: no
cleaning.

- The first break: in the player's restroom (their floor, their gender),
  ``first_break`` of its stalls are out of use, each clogged or out of
  order (as likely): no getting there first and done.
- In a break, whoever has used a stall clogs it at ``clog_chance``; one who
  used the stall the player stands in line for (it went ahead of them),
  at ``clog_chance_ahead``. Clogged, it stays so that break.
- At the start of every other break each stall out of use goes on by
  chance (``after_clogged``, in the player's restroom
  ``after_clogged_players``; ``after_out_of_order``): out of order only
  ever after clogged. Out of use ``most_breaks`` breaks running, it is
  mended.

What the player does nothing to know (who stands ahead of them, which is
their restroom) is known here, not by the NPCs (docs/DESIGN_DECISIONS.md:
the tricks' own class, ``TrickDirector`` in NOTES): an NPC only says it has
used a stall (``used``). The random numbers are its own (seeded by the
game's, the stall and the break), the game's left as they were.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from enum import Enum, auto
from random import Random

from stall import Availability, Stall


class Trouble(Enum):
    CLOGGED = auto()
    OUT_OF_ORDER = auto()


@dataclass(frozen=True)
class TroubleSettings:
    # The player's restroom's stalls out of use the first break, by gender.
    first_break: tuple[tuple[str, int], ...] = (("male", 2), ("female", 3))
    # Whoever has used a stall clogs it at this; going ahead of the player
    # in their line, at the other.
    clog_chance: float = 0.03
    clog_chance_ahead: float = 0.12  # (G4-10: was 0.30; G4-11: 0.05 too easy)
    # Clogged the break before: stays clogged, out of order, mended.
    after_clogged: tuple[float, float, float] = (0.3, 0.4, 0.3)
    after_clogged_players: tuple[float, float, float] = (0.2, 0.6, 0.2)
    # Out of order the break before: stays so, mended.
    after_out_of_order: tuple[float, float] = (0.5, 0.5)
    # Out of use this many breaks running, it is mended the next.
    most_breaks: int = 2

    def first_break_of(self, gender: str) -> int:
        return dict(self.first_break).get(gender, 0)


SETTINGS = TroubleSettings()


@dataclass(frozen=True)
class OutOfUse:
    """A stall out of use: how, in which restroom, for how many breaks
    running (this one too)."""

    trouble: Trouble
    restroom_id: str
    breaks: int = 1


class StallEvents:
    """Which stalls are out of use, break after break of one attempt."""

    def __init__(self, seed: object, gender: str, players_restroom: str, settings: TroubleSettings | None = None) -> None:
        self._seed = seed
        self._gender = gender
        self._players_restroom = players_restroom
        self.settings = settings or SETTINGS
        self.break_number = 0
        self.out_of_use: dict[str, OutOfUse] = {}
        self._uses = 0

    def _random(self, *keys: object) -> Random:
        return Random(" ".join(str(key) for key in ("stall events", self._seed, self.break_number, *keys)))

    def next_break(self, break_number: int) -> None:
        """The break ``break_number`` begins (the first: as above)."""
        self.break_number = break_number
        self._uses = 0
        if break_number <= 1:
            self.out_of_use = {}
            return
        settings = self.settings
        going_on: dict[str, OutOfUse] = {}
        for stall_id, was in sorted(self.out_of_use.items()):
            if was.breaks >= settings.most_breaks:
                continue  # mended
            draw = self._random("goes on", stall_id).random()
            if was.trouble is Trouble.CLOGGED:
                stays, broken, _ = (
                    settings.after_clogged_players if was.restroom_id == self._players_restroom else settings.after_clogged
                )
                trouble = Trouble.CLOGGED if draw < stays else Trouble.OUT_OF_ORDER if draw < stays + broken else None
            else:
                trouble = Trouble.OUT_OF_ORDER if draw < settings.after_out_of_order[0] else None
            if trouble is not None:
                going_on[stall_id] = OutOfUse(trouble, was.restroom_id, was.breaks + 1)
        self.out_of_use = going_on

    def set_up(self, restroom_id: str, stalls: Iterable[Stall]) -> None:
        """A restroom's stalls, new this break, as they are (before anyone
        is in them)."""
        stalls = sorted(stalls, key=lambda stall: stall.stall_id)
        if self.break_number == 1 and restroom_id == self._players_restroom:
            random = self._random("first", restroom_id)
            count = min(len(stalls), self.settings.first_break_of(self._gender))
            for stall in random.sample(stalls, count):
                trouble = Trouble.CLOGGED if random.random() < 0.5 else Trouble.OUT_OF_ORDER
                self.out_of_use[stall.stall_id] = OutOfUse(trouble, restroom_id)
        for stall in stalls:
            found = self.out_of_use.get(stall.stall_id)
            if found is None:
                continue
            if found.trouble is Trouble.CLOGGED:
                stall.clog()
            else:
                stall.set_availability(Availability.OUT_OF_ORDER)

    def used(self, stall: Stall, ahead_of_player: bool) -> None:
        """Someone has used ``stall`` (``ahead_of_player``: went in ahead
        of the player, in the line they stand in): it may clog."""
        self._uses += 1
        if stall.clogged or stall.stall_id in self.out_of_use:
            return
        chance = self.settings.clog_chance_ahead if ahead_of_player else self.settings.clog_chance
        if self._random("use", stall.stall_id, self._uses).random() < chance:
            stall.clog()
            self.out_of_use[stall.stall_id] = OutOfUse(Trouble.CLOGGED, stall.restroom_id)


__all__ = ["SETTINGS", "OutOfUse", "StallEvents", "Trouble", "TroubleSettings"]
