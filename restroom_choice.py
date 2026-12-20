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

M5-2c-1, finding every line of a restroom ``full_line`` long or longer
(``when_full``), in this order:

1. Cutting in, a chance event, comes first: as likely as when joining any
   line (the NPC's ``CUT_IN_CHANCE``), drawn from the pupil's own numbers.
2. Not urgent (``urgency`` not over ``urgent_above``): back to class.
3. Of the other floors' restrooms (two floors off too: 1F's and 3F's are on
   the same side), the fastest to reach and wait at, or (``faster_floor`` not
   over ``faster_floor_above``) the next fastest.
4. Waiting here (how many are in the shortest line, each ``mean_use_s``)
   against walking there and waiting there (nobody seen there yet: nobody in
   line but someone in the stall, half ``mean_use_s``): there is sooner and
   ``risk`` is over ``risk_above``, one goes; else waits in line.

B2 (the user): the two thresholds go by how many are in the shortest line
(``urgent_above``, ``risk_above``: one for ``full_line`` people, the next for
one more, the last for any more): with 2, one leans a little to waiting;
with 3, a little to leaving.

M5-2c-2, a pupil's own memory (``RestroomMemory``; the user chose to let one
move on any number of times, what one saw counting for ``memory_s``): at
every restroom one comes to, the shortest line one sees there is remembered.
Remembered, a restroom is reckoned at that many each ``mean_use_s`` (the
count not lessened with time: one knows it was full, not how it went on).
Each restroom one comes to full is judged again, one's own floor's among the
others; after ``max_moves`` moves one stays where one is.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from collections import Counter
from collections.abc import Mapping
from dataclasses import dataclass
from random import Random

from behavior import NormalUseBehavior


@dataclass(frozen=True)
class ChoiceSettings:
    # M5-2b: over this, one sets off for the nearest restroom of their gender.
    nearest_above: float = 0.5
    # M5-2b.1: this much farther than the nearest is as near (px; 50 px a m).
    as_near_px: float = 250.0
    # M5-2b.1: a floor up and down as near, over this one goes down.
    down_above: float = 0.5
    # M5-2c-1: every line this long or longer, a restroom is full.
    full_line: int = 2
    # M5-2c-1: not over this, one is not in a hurry (back to class); B2: by
    # the shortest line, from ``full_line`` on (one number: any line).
    urgent_above: float | tuple[float, ...] = (0.25, 0.35)
    # M5-2c-1: over this, the fastest other floor's restroom, else the next.
    faster_floor_above: float = 0.3
    # M5-2c-1: over this, one takes the risk of going there; B2: by the
    # shortest line, as ``urgent_above``.
    risk_above: float | tuple[float, ...] = (0.7, 0.4)
    # M5-2c-1: how long one is in a stall, as people reckon (s); it may
    # change with the length of the break.
    mean_use_s: float = sum(NormalUseBehavior.DURATION_RANGE_S) / 2
    # M5-2c-2: for how long what one saw at a restroom counts (s).
    memory_s: float = 90.0
    # M5-2c-2: one moves on to another floor's restroom this often at most.
    max_moves: int = 3

    def at_line(self, threshold: float | tuple[float, ...], line: int | None) -> float:
        """B2: ``threshold`` for a shortest line of ``line`` (None: of
        ``full_line``)."""
        if isinstance(threshold, (int, float)):
            return float(threshold)
        index = 0 if line is None else max(0, line - self.full_line)
        return threshold[min(index, len(threshold) - 1)]


SETTINGS = ChoiceSettings()


@dataclass(frozen=True)
class Motives:
    """One pupil's motives on one trip, each from 0 to 1."""

    nearest: float
    down: float = 0.0  # M5-2b.1
    # M5-2c-1: the chance event of cutting in (under the NPC's chance: it
    # does), how urgent, and the two motives of going to another floor.
    cut_in: float = 1.0
    urgency: float = 1.0
    faster_floor: float = 1.0
    risk: float = 1.0

    @classmethod
    def of(cls, *keys: object) -> Motives:
        """The motives drawn by the seed ``keys`` make (new motives are
        drawn after these, so these stay the same)."""
        random = Random("motives " + " ".join(str(key) for key in keys))
        names = ("nearest", "down", "cut_in", "urgency", "faster_floor", "risk")
        return cls(**{name: random.random() for name in names})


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


# --- M5-2c-1: finding a restroom full ------------------------------------------------


class WhenFull(ABC):
    """What one does on finding every line of a restroom long."""

    LABEL = ""

    @property
    def label(self) -> str:
        return self.LABEL


class CutIn(WhenFull):
    LABEL = "插隊"


class GoBackToClass(WhenFull):
    LABEL = "回教室"


class WaitInLine(WhenFull):
    LABEL = "排隊"


@dataclass(frozen=True)
class TryAnotherFloor(WhenFull):
    floor: int

    @property
    def label(self) -> str:
        return f"改去 {self.floor}F"


CUT_IN = CutIn()
GO_BACK = GoBackToClass()
WAIT = WaitInLine()


def wait_there_s(seen: int | None, settings: ChoiceSettings | None = None) -> float:
    """How long one reckons to wait at a restroom where ``seen`` were in
    the shortest line (None: not seen; nobody in line, someone inside)."""
    settings = settings or SETTINGS
    return settings.mean_use_s / 2 if seen is None else seen * settings.mean_use_s


class RestroomMemory:
    """M5-2c-2: what each pupil saw at the restrooms they came to (the
    shortest line, and when: s after the bell), and how often they moved on
    to another floor's, this break."""

    def __init__(self) -> None:
        self._seen: dict[str, dict[str, tuple[int, float]]] = {}
        self._moves: Counter[str] = Counter()

    def see(self, who: str, restroom: str, line: int, now_s: float) -> None:
        self._seen.setdefault(who, {})[restroom] = (line, now_s)

    def recall(self, who: str, restroom: str, now_s: float, settings: ChoiceSettings | None = None) -> int | None:
        """How many ``who`` saw in the shortest line of ``restroom``, if
        that was no longer than ``memory_s`` ago."""
        settings = settings or SETTINGS
        seen = self._seen.get(who, {}).get(restroom)
        if seen is None or not 0 <= now_s - seen[1] <= settings.memory_s:
            return None
        return seen[0]

    def moved(self, who: str) -> None:
        self._moves[who] += 1

    def moves(self, who: str) -> int:
        return self._moves[who]


def when_full(
    motives: Motives,
    cut_in_chance: float,
    wait_here_s: float,
    elsewhere_s: Mapping[int, float],
    settings: ChoiceSettings | None = None,
    line: int | None = None,
) -> WhenFull:
    """What someone of ``motives`` does at a full restroom: waiting there
    ``wait_here_s``, or ``elsewhere_s`` getting to and waiting at each other
    floor's (floor: s; none: no other to go to); B2: ``line`` in the
    shortest line (None: ``full_line``)."""
    settings = settings or SETTINGS
    if motives.cut_in < cut_in_chance:
        return CUT_IN
    if motives.urgency <= settings.at_line(settings.urgent_above, line):
        return GO_BACK
    if not elsewhere_s:
        return WAIT
    ranked = sorted(elsewhere_s, key=lambda floor: (elsewhere_s[floor], floor))
    floor = ranked[0] if motives.faster_floor > settings.faster_floor_above or len(ranked) == 1 else ranked[1]
    if elsewhere_s[floor] < wait_here_s and motives.risk > settings.at_line(settings.risk_above, line):
        return TryAnotherFloor(floor)
    return WAIT


__all__ = [
    "CUT_IN",
    "GO_BACK",
    "WAIT",
    "CutIn",
    "GoBackToClass",
    "TryAnotherFloor",
    "WaitInLine",
    "WhenFull",
    "wait_there_s",
    "when_full",
    "RestroomMemory",
    "OWN_FLOOR",
    "SETTINGS",
    "ChoiceSettings",
    "Motives",
    "Nearest",
    "OwnFloor",
    "RestroomPick",
    "pick_for",
]
