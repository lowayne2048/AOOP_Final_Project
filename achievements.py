"""G4-8 (the user): achievements, each a reward (rewards.Reward): reached
once in a game, it takes ACHIEVEMENT_RELIEF off the urgency (the true one;
the felt one too, as every reward: G4-7). Only its name is told when it is
reached (the HUD, the report card: G4-8b), never how much it took off.

Each is an ``Achievement`` (Strategy), looking at the game each frame
through a ``rewards.Moment``:

- ``Reach``: somewhere (the roof; out on the campus: the track, the tuck
  shop's door, the pond, the gate; ``Place`` says where the player is out
  there, from campus_plan);
- ``AllRestrooms``: into one's own restroom on every floor;
- ``Survive``: on past break SURVIVE_BREAK;
- ``CalmBreak``: a whole break not walking into anyone or anything, having
  gone CALM_MOVED_M at the least (not by standing in the classroom);
- ``StillThroughCramp``: a cramp from its start to its end without moving;
- ``Knocks``: KNOCK_DOORS different stall doors knocked on.

G4-8 (the user, more):

- ``Unseen``: in the other gender's restroom, out of the stalls, unseen
  for UNSEEN_S on end;
- ``Tackles``: TACKLE_PEOPLE different people walked into (who said
  something) within TACKLE_S;
- ``CloggedTwice``: two tries in a row on two stalls, both clogged;
- ``BackFromTheBrink``: out of the anus (the felt urgency over 100)
  BRINK_S at the least, and back in;
- ``HeldHigh``: the felt urgency (what the gut shows) at HIGH_AT or over
  HIGH_S on end;
- ``LongWait``: in one stall's line LONG_WAIT_S on end;
- ``MetAgain``: someone met again (within MEET_M) in a later break: whose
  unlocked door the player pushed open; who cut in ahead of the player;
- at the end of a game won (``Achievements.won``; nothing taken off, it is
  over): within the last LAST_S of a break, and in the first break.

Only reads the game: no random draws. Each game anew (the user: no
collection over games yet).
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass
from math import hypot

import campus_plan as cp
from floor_plan import ROOF
from layout_prototypes import PX_PER_M
from map_data import FLOORS, floor_of, restroom_kind
from rewards import Moment, Reward

ACHIEVEMENT_RELIEF = 5.0  # (the user: each the same)
SURVIVE_BREAK = 3
CALM_MOVED_M = 60.0
KNOCK_DOORS = 5
NEAR_M = 4.0  # (the tuck shop's door, the gate)
UNSEEN_S = 10.0
TACKLE_PEOPLE, TACKLE_S = 3, 10.0
BRINK_S = 2.0
HIGH_AT, HIGH_S = 90.0, 20.0
LONG_WAIT_S = 120.0
MEET_M = 3.0
LAST_S = 10.0
LAST_ONE = "壓線"
FIRST_BREAK = "一次就中"


def pupil_of(npc) -> str:
    """Who an NPC is all through the game: the pupil it walks as (M5-2a),
    else its own id."""
    pupil = getattr(npc, "looks_like", None)
    return pupil.npc_id if pupil is not None else npc.npc_id


class Place:
    """Where on the campus (campus m, ``Moment.spot``) the places are."""

    @staticmethod
    def on_track(spot) -> bool:
        """On the running track or the pitch inside it, or the 100 m
        straight."""
        track = cp.TRACK
        x, y = spot
        middle_x, middle_y = track.middle
        along = max(0.0, abs(x - middle_x) - track.straight / 2)
        x0, y0, x1, y1 = track.sprint_rect
        return hypot(along, y - middle_y) <= track.outer_radius or (x0 <= x <= x1 and y0 <= y <= y1)

    @staticmethod
    def by_the_shop(spot) -> bool:
        shop = next(outing for outing in cp.OUTINGS if outing.shop)
        x0, y0, x1, y1 = shop.area
        return hypot(spot[0] - (x0 + x1) / 2, spot[1] - (y0 + y1) / 2) <= NEAR_M

    @staticmethod
    def by_the_pond(spot) -> bool:
        """On the path round the pond (or nearer the water)."""
        (x, y), (rx, ry) = cp.POND_MIDDLE, cp.POND_RADII
        out = cp.POND_PATH_OUT + cp.POND_PATH_WIDTH / 2 + 1.0
        return ((spot[0] - x) / (rx + out)) ** 2 + ((spot[1] - y) / (ry + out)) ** 2 <= 1.0

    @staticmethod
    def at_the_gate(spot) -> bool:
        gate = next(gate for gate in cp.GATES if gate.name == "校門")
        return gate.x0 - NEAR_M <= spot[0] <= gate.x1 + NEAR_M and abs(spot[1] - gate.y) <= NEAR_M + 2.0


@dataclass(frozen=True)
class Earned:
    """One reached: which, and when (break, second of it)."""

    name: str
    break_number: int
    second: float


class Achievement(ABC):
    name = ""

    @abstractmethod
    def reached(self, now: Moment, dt: float) -> bool:
        """Looking at this frame, ``dt`` long (called each frame till it is
        reached)."""


class Reach(Achievement):
    def __init__(self, name: str, where) -> None:
        self.name, self.where = name, where

    def reached(self, now: Moment, dt: float) -> bool:
        return self.where(now)


def _out(place):
    """Out on the campus and at ``place`` (a Place test)."""
    return lambda now: now.spot is not None and place(now.spot)


class AllRestrooms(Achievement):
    name = "廁所巡禮"

    def __init__(self) -> None:
        self.floors: set[int] = set()

    def reached(self, now: Moment, dt: float) -> bool:
        if now.restroom is not None and restroom_kind(now.restroom) == now.own_kind:
            self.floors.add(floor_of(now.restroom))
        return self.floors >= set(FLOORS)


class Survive(Achievement):
    name = "憋功三成"

    def reached(self, now: Moment, dt: float) -> bool:
        return now.break_number > SURVIVE_BREAK


class CalmBreak(Achievement):
    """Judged as the next break starts (a break cut short by the end of the
    game is not)."""

    name = "閃避大師"

    def __init__(self) -> None:
        self.break_number: int | None = None
        self.bumped = False
        self.moved_px = 0.0

    def reached(self, now: Moment, dt: float) -> bool:
        done = False
        if now.break_number != self.break_number:
            done = self.break_number is not None and not self.bumped and self.moved_px >= CALM_MOVED_M * PX_PER_M
            self.break_number, self.bumped, self.moved_px = now.break_number, False, 0.0
        self.bumped = self.bumped or now.bumped
        self.moved_px += now.moved_px
        return done


class StillThroughCramp(Achievement):
    name = "定力"

    def __init__(self) -> None:
        self.was = False
        self.still = False

    def reached(self, now: Moment, dt: float) -> bool:
        done = False
        if now.cramping and not self.was:
            self.still = True  # (from its start)
        if now.cramping and now.moving:
            self.still = False
        if self.was and not now.cramping:
            done = self.still
        self.was = now.cramping
        return done


class Knocks(Achievement):
    name = "敲門磚"

    def __init__(self) -> None:
        self.doors: set = set()

    def reached(self, now: Moment, dt: float) -> bool:
        self.doors.update(now.knocked)
        return len(self.doors) >= KNOCK_DOORS


class For(Achievement):
    """Something ``holds`` on end ``seconds`` long (out of it, again from
    nothing)."""

    def __init__(self, name: str, holds, seconds: float) -> None:
        self.name, self.holds, self.seconds = name, holds, seconds
        self.held_s = 0.0

    def reached(self, now: Moment, dt: float) -> bool:
        self.held_s = self.held_s + max(0.0, dt) if self.holds(now) else 0.0
        return self.held_s >= self.seconds - 1e-9


class Tackles(Achievement):
    name = "橄欖球員"

    def __init__(self) -> None:
        self.time_s = 0.0
        self.when: dict[str, float] = {}  # who, last walked into

    def reached(self, now: Moment, dt: float) -> bool:
        self.time_s += max(0.0, dt)
        for who in now.bumped_people:
            self.when[who] = self.time_s
        self.when = {who: at for who, at in self.when.items() if self.time_s - at <= TACKLE_S + 1e-9}
        return len(self.when) >= TACKLE_PEOPLE


class CloggedTwice(Achievement):
    name = "狗屎運"

    def __init__(self) -> None:
        self.last: object | None = None  # the stall last found clogged, the try before

    def reached(self, now: Moment, dt: float) -> bool:
        for stall, clogged in now.tried:
            if not clogged:
                self.last = None
            elif self.last is not None and self.last != stall:
                return True
            else:
                self.last = stall
        return False


class BackFromTheBrink(Achievement):
    name = "懸崖勒馬"

    def __init__(self) -> None:
        self.most_s = 0.0

    def reached(self, now: Moment, dt: float) -> bool:
        if now.over_s > 0:
            self.most_s = max(self.most_s, now.over_s)
            return False
        done, self.most_s = self.most_s >= BRINK_S - 1e-9, 0.0
        return done


class MetAgain(Achievement):
    """Someone ``whom(now)`` names (the pupils they are), met again within
    MEET_M in a later break."""

    def __init__(self, name: str, whom) -> None:
        self.name, self.whom = name, whom
        self.met: dict[str, int] = {}  # who, in which break first

    def reached(self, now: Moment, dt: float) -> bool:
        for who in self.whom(now):
            self.met.setdefault(who, now.break_number)
        return any(self.met.get(who, now.break_number) < now.break_number for who in now.near)


def every_achievement() -> list[Achievement]:
    """The user's list (2026-12-21)."""
    return [
        Reach("頂樓的風", lambda now: now.floor == ROOF),
        AllRestrooms(),
        Reach("放風", lambda now: now.spot is not None),
        Reach("跑道上的便意", _out(Place.on_track)),
        Reach("先買包衛生紙", _out(Place.by_the_shop)),
        Reach("水聲好近", _out(Place.by_the_pond)),
        Reach("差點翹課", _out(Place.at_the_gate)),
        Survive(),
        CalmBreak(),
        StillThroughCramp(),
        Knocks(),
        For("You can't see me", lambda now: now.sneaking, UNSEEN_S),
        Tackles(),
        CloggedTwice(),
        BackFromTheBrink(),
        For("控分狂魔", lambda now: now.felt >= HIGH_AT, HIGH_S),
        For("天荒地老", lambda now: now.line is not None, LONG_WAIT_S),
        MetAgain("頗有故人之姿", lambda now: now.barged),
        MetAgain("血海深仇", lambda now: now.cut_ahead),
    ]


class Achievements(Reward):
    """Every achievement, for one game; ``earned`` in the order reached."""

    name = "achievement"

    def __init__(self) -> None:
        self.waiting: list[Achievement] = every_achievement()
        self.earned: list[Earned] = []

    def tick(self, dt: float, now: Moment) -> float:
        total = 0.0
        for achievement in list(self.waiting):
            if achievement.reached(now, dt):
                self.waiting.remove(achievement)
                self.earned.append(Earned(achievement.name, now.break_number, round(now.second, 1)))
                total += ACHIEVEMENT_RELIEF
        return total

    def won(self, break_number: int, break_left_s: float, second: float) -> None:
        """The game won: those reached by it (nothing taken off: it is over)."""
        names = [earned.name for earned in self.earned]
        for name, reached in ((LAST_ONE, break_left_s <= LAST_S), (FIRST_BREAK, break_number == 1)):
            if reached and name not in names:
                self.earned.append(Earned(name, break_number, round(second, 1)))

    @property
    def wants_near(self) -> bool:
        """Whether anyone met is to be looked for (a MetAgain has someone)."""
        return any(isinstance(a, MetAgain) and a.met for a in self.waiting)

    @property
    def names(self) -> list[str]:
        return [earned.name for earned in self.earned]
