"""G4-9 (the user): the mechanics are too many to try out by hand, so the
developer tools (``--debug`` or ``--speed``) put the game, at a letter's
press, where one of them can be tried: a cramp now, a false alarm, the
true urgency high, the break all but over (G4-9a).

Each is a ``Scenario`` (Strategy): its ``key`` (a letter the game itself
does not use), its ``name`` and ``apply(manager)``, which says what it did
(None: not now, no game being played). They write to the game as the
developer tools do (frozen urgency, the clock): nothing of it is drawn
from the game's random numbers, and none of it ever happens without them.
"""

from __future__ import annotations

from abc import ABC, abstractmethod


class Scenario(ABC):
    key = ""
    name = ""

    def apply(self, manager) -> str | None:
        """Put the game there; what it did (None: no game being played)."""
        from scenes import GameState

        if manager.state not in (GameState.PLAYING, GameState.PAUSED) or manager.felt is None or manager.urgency is None:
            return None
        return self._apply(manager)

    @abstractmethod
    def _apply(self, manager) -> str:
        ...


class Cramp(Scenario):
    """A cramp at once (its omen first: the rumble, the trembling)."""

    key, name = "c", "絞痛（先預兆）"

    def _apply(self, manager) -> str:
        manager.felt.cramps.come_now()
        return self.name


class FalseAlarm(Scenario):
    key, name = "f", "假警報（有預兆）"

    def _apply(self, manager) -> str:
        manager.felt.false_alarm.start(told=True)
        return self.name


class Bump(Scenario):
    key, name = "b", "撞到暴衝"

    def _apply(self, manager) -> str:
        manager.felt.bumped()
        return self.name


class TrueUrgency(Scenario):
    """The true urgency (lasting, nothing for a while) to each of LEVELS in
    turn."""

    key, name = "u", "真便意"
    LEVELS = (50.0, 80.0, 95.0)

    def __init__(self) -> None:
        self.next = 0

    def _apply(self, manager) -> str:
        level = self.LEVELS[self.next]
        self.next = (self.next + 1) % len(self.LEVELS)
        urgency = manager.urgency
        urgency.base_urgency, urgency.temporary_urgency = level, 0.0
        return f"{self.name} {level:.0f}%"


class OutOfTheAnus(Scenario):
    """A cramp at its highest and the slime out of the anus: moving, it
    stays out (3 s: a failure); still, it goes back in."""

    key, name = "o", "史萊姆掉出肛門"
    CRAMP_S = 20.0

    def _apply(self, manager) -> str:
        felt = manager.felt
        cramps = felt.cramps
        if cramps.now is None:
            cramps.start()
        cramps.now.level = felt.settings.cramp_level[1]
        cramps.now.length_s = cramps.now.since_s + self.CRAMP_S
        felt.value = felt.target = 103.0
        return self.name


class BellSoon(Scenario):
    key, name = "n", "下課剩 15 秒"
    LEFT_S = 15.0

    def _apply(self, manager) -> str:
        manager.break_s = max(manager.break_s, manager.break_length_s - self.LEFT_S)
        return self.name


def every_scenario() -> list[Scenario]:
    return [
        Cramp(), FalseAlarm(), Bump(), TrueUrgency(), OutOfTheAnus(), BellSoon(),
    ]


class Scenarios:
    """The letters and what each does (one each)."""

    def __init__(self) -> None:
        self.all = {scenario.key: scenario for scenario in every_scenario()}

    def press(self, key: str, manager) -> str | None:
        """``key`` (a Panda3D button name) pressed: what it did ("" when it
        is not one of these; None when no game is being played)."""
        scenario = self.all.get(key)
        if scenario is None:
            return ""
        return scenario.apply(manager)

    def help_lines(self, each: int = 4) -> list[str]:
        """The letters and their names, ``each`` to a line."""
        items = [f"{key.upper()} {scenario.name}" for key, scenario in self.all.items()]
        return ["　".join(items[i:i + each]) for i in range(0, len(items), each)]
