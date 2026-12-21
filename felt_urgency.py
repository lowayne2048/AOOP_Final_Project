"""G4-6 (the user): the urgency the player is shown (the colon's slime) is
not the true one (UrgencySystem): it is felt, and the feeling lies. It
cramps now and then and the slime rushes on (``Cramps``), it shoots up at a
bump, a class may leave it worse or better, and it does not go on at an
even pace (``Curve``, ``Drift``, ``Stall``): the player is not to work it
out, as with a belly that hurts and then does not, or a download bar.

G4-7 (the user): a cramp is always told before it comes (``Cramps.omen``,
the belly rumbling and the gut trembling: a chance to stop); a false
alarm now and then (``FalseAlarm``: to the brink of the anus and back,
never over 100; half of them told before too); a reward (rewards.py)
eases it at once, a cramp or a surge too (``Relief``).

Each way it lies is a ``Distortion`` (Strategy: a list of them, each one
on its own); ``Bounds`` keeps it fair whatever they come to:
- from the true urgency's ``floor_from`` (80) on, never below it;
- never over ``still_most`` (97) but in a cramp or a bump's surge, and
  then only for someone moving: still again it is back under 100 at once;
- over 100 ``over_fail_s`` (3 s) on end is a failure (the player's own
  doing: the same failure as the true one's).

It draws from a Random of its own (the game's are left as they are), and
only ever goes on with the time it is told (``tick``).
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass
from math import pi, sin
from random import Random

from urgency import Activity

EPSILON = 1e-9


@dataclass(frozen=True)
class FeltSettings:
    """The numbers (the user, 2026-12-21: these first, tuned later)."""

    # Cramps: the first of the game this soon (s); then on average
    # ``cramp_every_s`` apart (end to start; at a true 100 ``sooner`` of
    # it), never within ``cramp_cooldown_s`` of the last one's end.
    first_cramp_s: tuple[float, float] = (3.0, 8.0)
    cramp_every_s: float = 60.0  # (G4-10: was 50; G4-11: 70 too easy)
    sooner: float = 0.5
    cramp_cooldown_s: float = 10.0
    cramp_s: tuple[float, float] = (6.0, 16.0)  # (G4-10: was 8-25; G4-11: 5-12 too easy)
    # G4-10 (the user): no cramp from the class on into the next break: its
    # first this long into it (the first break's: first_cramp_s)
    break_first_cramp_s: tuple[float, float] = (25.0, 60.0)
    # G4-11 (the user): at a break's start one may come or not: this often
    # its first comes as at the first break's (first_cramp_s)
    break_start_cramp: float = 0.4
    cramp_level: tuple[float, float] = (85.0, 97.0)  # (%: from the descending colon to the rectum)
    cramp_sway: float = 6.0  # in and out about its level, % each way
    cramp_sway_s: tuple[float, float] = (1.8, 3.2)  # (once in and out)
    # Moving in a cramp, it goes this much higher (and may go over 100).
    walking_extra: float = 4.0
    running_extra: float = 8.0
    # A bump: up to this, held this long; the longer held, the quicker it
    # goes back (back over ``bump_back_s`` - held); already up there, a
    # bump adds ``bump_on_top``.
    bump_level: tuple[float, float] = (85.0, 95.0)
    bump_hold_s: tuple[float, float] = (2.0, 8.0)
    bump_back_s: float = 8.0  # (G4-10: was 14)
    bump_on_top: float = 5.0
    # A class: worse or better (each this much, going over
    # ``class_fade_s`` of the next break), or to the brink of the anus
    # (held, then back over ``brink_back_s``); this likely each.
    # G4-10 (the user): a break starts anywhere, below the true one too
    class_odds: tuple[float, float, float] = (0.5, 0.35, 0.15)  # (better, worse, the brink)
    class_change: tuple[float, float] = (5.0, 20.0)  # (worse)
    class_better: tuple[float, float] = (20.0, 60.0)
    class_fade_s: float = 40.0
    lowest: float = -40.0  # (below 0: the slime back up to the ascending colon)
    brink_level: tuple[float, float] = (95.0, 99.0)
    brink_hold_s: tuple[float, float] = (3.0, 6.0)
    brink_back_s: float = 15.0
    # The pace: the curve of the true urgency it follows; a slow wobble;
    # now and then stuck a while (a download bar), then catching up.
    curve_power: float = 0.75
    drift: float = 4.0
    drift_s: tuple[float, float] = (6.0, 14.0)
    stall_every_s: float = 30.0
    stall_s: tuple[float, float] = (2.0, 5.0)
    # Bounds and how fast it may move (%/s).
    floor_from: float = 80.0
    still_most: float = 97.0
    most: float = 105.0
    rise_per_s: float = 40.0  # (shooting up: a bump's held 2 s at the least)
    fall_per_s: float = 10.0  # (G4-10: was 6; G4-11: 15 too easy)
    over_fail_s: float = 3.0
    # Catching up: the true one from ``catch_up_from`` on and this one
    # ``catch_up_gap`` short of it, no bump for ``catch_up_after_s``: a
    # cramp within ``catch_up_in_s`` (the cool-down still kept).
    catch_up_from: float = 70.0
    catch_up_gap: float = 10.0
    catch_up_after_s: float = 10.0
    catch_up_in_s: float = 5.0
    # The colon's waves (colon3d.Peristalsis): calm, a gentle one now and
    # then; in a cramp, one on another's heels.
    calm_wave_s: tuple[float, float] = (10.0, 20.0)
    calm_wave: float = 0.4
    cramp_wave_s: tuple[float, float] = (0.6, 1.2)
    cramp_wave: float = 1.0
    # G4-7: the omen, this long before each cramp (the user: the belly
    # rumbles, the gut trembles).
    omen_s: tuple[float, float] = (2.0, 4.0)
    # G4-7: a false alarm, on average this far apart (never in a cramp, its
    # cool-down or omen, or a bump's surge): up to ``false_alarm_level``
    # (the anus open), held, then back at ``false_alarm_fall_per_s``;
    # ``false_alarm_omen`` of them told before as a cramp is.
    false_alarm_every_s: float = 90.0
    false_alarm_omen: float = 0.5
    false_alarm_level: float = 97.0
    false_alarm_hold_s: tuple[float, float] = (0.5, 1.5)
    false_alarm_fall_per_s: float = 20.0
    false_alarm_up_most_s: float = 4.0  # (held from then even if not up yet)
    # G4-7: a reward takes as much off at once (at up to
    # ``relief_fall_per_s``), going over ``relief_fade_s``.
    relief_fade_s: float = 20.0
    relief_fall_per_s: float = 15.0


SETTINGS = FeltSettings()
# G4-11 (the user): how long each says so
ALARM_S, HELD_BACK_S = 3.0, 2.0


@dataclass(frozen=True)
class Reading:
    """What the feeling goes by this moment: the true urgency (%) and what
    the player is doing."""

    real: float
    activity: Activity = Activity.IDLE

    @property
    def moving(self) -> bool:
        return self.activity is not Activity.IDLE


@dataclass(frozen=True)
class Wave:
    """G4-6b: one wave for the colon to squeeze (numbered: the view starts
    each it has not seen)."""

    number: int
    strength: float


@dataclass
class Cramp:
    level: float
    length_s: float
    sway_s: float
    since_s: float = 0.0

    @property
    def over(self) -> bool:
        return self.since_s >= self.length_s


class Cramps:
    """When the belly cramps, how hard, for how long."""

    def __init__(self, rng: Random, settings: FeltSettings, omen_rng: Random | None = None) -> None:
        self.rng, self.settings = rng, settings
        self.now: Cramp | None = None
        self.next_in_s = rng.uniform(*settings.first_cramp_s)  # (the first: the user, the very start)
        self.cooling_s = 0.0
        self.count = 0
        # G4-7: how long the next one's omen is, and has been on so far
        self.omen_rng = Random(0) if omen_rng is None else omen_rng
        self.lead_s = self.omen_rng.uniform(*settings.omen_s)
        self.omen_s = 0.0

    def tick(self, dt: float, real: float) -> None:
        settings = self.settings
        if self.now is not None:
            self.now.since_s += dt
            if self.now.over:
                self.now = None
                self.cooling_s = settings.cramp_cooldown_s
                self.next_in_s = settings.cramp_cooldown_s + self._gap(real)
            return
        self.cooling_s = max(0.0, self.cooling_s - dt)
        self.next_in_s -= dt
        if self.omen:
            self.omen_s += dt
        # (G4-7: never before its omen has been on all its length)
        if self.next_in_s <= 0 and self.cooling_s <= 0 and self.omen_s >= self.lead_s - EPSILON:
            self.start()

    def start(self) -> None:
        settings, rng = self.settings, self.rng
        self.now = Cramp(rng.uniform(*settings.cramp_level), rng.uniform(*settings.cramp_s), rng.uniform(*settings.cramp_sway_s))
        self.count += 1
        self.omen_s, self.lead_s = 0.0, self.omen_rng.uniform(*settings.omen_s)

    @property
    def until_s(self) -> float:
        """How long until the next one is due (its omen apart)."""
        return max(self.next_in_s, self.cooling_s)

    @property
    def omen(self) -> bool:
        """G4-7: one is coming (``lead_s`` before it, all of that long)."""
        return self.now is None and (self.omen_s > 0 or self.until_s <= self.lead_s + EPSILON)

    def come_now(self) -> None:
        """G4-9 (the developer tools): the next one due at once, the
        cool-down or not (its omen first, all its length)."""
        if self.now is None:
            self.cooling_s = self.next_in_s = 0.0

    def soon(self, within_s: float) -> None:
        """One within ``within_s`` (not before the cool-down is out)."""
        if self.now is None:
            self.next_in_s = min(self.next_in_s, within_s)

    def _gap(self, real: float) -> float:
        settings = self.settings
        mean = settings.cramp_every_s * (1 - settings.sooner * min(1.0, max(0.0, real) / 100))
        return self.rng.expovariate(1 / max(EPSILON, mean - settings.cramp_cooldown_s))


class Distortion(ABC):
    """One way the feeling lies. Each moment ``tick``; then either an
    ``offset`` (% added to the curve) or a ``surge`` (% it shoots to;
    None: none now)."""

    def tick(self, dt: float, reading: Reading, base: float) -> None:
        pass

    def offset(self) -> float:
        return 0.0

    def surge(self, reading: Reading) -> float | None:
        return None

    @property
    @abstractmethod
    def label(self) -> str:
        """What it is (the developer tools)."""


class Drift(Distortion):
    """A slow wobble, back and forth."""

    label = "飄"

    def __init__(self, rng: Random, settings: FeltSettings) -> None:
        self.rng, self.settings = rng, settings
        self.time_s, self.period_s = 0.0, rng.uniform(*settings.drift_s)

    def tick(self, dt: float, reading: Reading, base: float) -> None:
        self.time_s += dt
        if self.time_s >= self.period_s:
            self.time_s -= self.period_s
            self.period_s = self.rng.uniform(*self.settings.drift_s)

    def offset(self) -> float:
        return self.settings.drift * sin(2 * pi * self.time_s / self.period_s)


class Stall(Distortion):
    """Now and then stuck where it was a while (a download bar), then it
    catches up (as fast as it may rise)."""

    label = "卡住"

    def __init__(self, rng: Random, settings: FeltSettings) -> None:
        self.rng, self.settings = rng, settings
        self.next_in_s = rng.expovariate(1 / settings.stall_every_s)
        self.left_s = 0.0
        self.held: float | None = None
        self._offset = 0.0

    def tick(self, dt: float, reading: Reading, base: float) -> None:
        if self.left_s > 0:
            self.left_s -= dt
            if self.left_s <= 0:
                self.held = None
        else:
            self.next_in_s -= dt
            if self.next_in_s <= 0:
                self.left_s = self.rng.uniform(*self.settings.stall_s)
                self.next_in_s = self.rng.expovariate(1 / self.settings.stall_every_s)
                self.held = base
        self._offset = 0.0 if self.held is None else min(0.0, self.held - base)

    def offset(self) -> float:
        return self._offset

    @property
    def active(self) -> bool:
        return self.held is not None


class CrampSurge(Distortion):
    """In a cramp it rushes on, in and out about the cramp's level; higher
    for someone moving."""

    label = "絞痛"

    def __init__(self, cramps: Cramps, settings: FeltSettings) -> None:
        self.cramps, self.settings = cramps, settings

    def surge(self, reading: Reading) -> float | None:
        cramp = self.cramps.now
        if cramp is None:
            return None
        settings = self.settings
        level = cramp.level + settings.cramp_sway * sin(2 * pi * cramp.since_s / cramp.sway_s)
        if reading.activity in (Activity.RUNNING, Activity.STAIRS):
            level += settings.running_extra
        elif reading.activity is Activity.WALKING:
            level += settings.walking_extra
        return level


class Held(Distortion):
    """Up to a level, held a while, then back to where it would be over
    ``back_s`` (a bump; the brink after a class)."""

    def __init__(self, label: str) -> None:
        self._label = label
        self.level = 0.0
        self.hold_s = self.back_s = self.since_s = 0.0
        self.going = False
        self._base = 0.0

    @property
    def label(self) -> str:
        return self._label

    def set(self, level: float, hold_s: float, back_s: float) -> None:
        self.level, self.hold_s, self.back_s, self.since_s, self.going = level, hold_s, max(EPSILON, back_s), 0.0, True

    def tick(self, dt: float, reading: Reading, base: float) -> None:
        self._base = base
        if self.going:
            self.since_s += dt
            if self.since_s >= self.hold_s + self.back_s:
                self.going = False

    def surge(self, reading: Reading) -> float | None:
        if not self.going:
            return None
        back = max(0.0, self.since_s - self.hold_s) / self.back_s
        return self.level + (self._base - self.level) * min(1.0, back)


class FalseAlarm(Distortion):
    """G4-7 (the user): now and then up to the brink of the anus and back
    (never over 100: ``Bounds``, nothing rushing), as if a cramp; some told
    before (``phase`` "omen"), then "up" (held there), then "back" (quicker
    than it goes down otherwise; ``FeltUrgency`` ends it)."""

    label = "假警報"

    def __init__(self, rng: Random, settings: FeltSettings, cramps: Cramps, bump: Held) -> None:
        self.rng, self.settings, self.cramps, self.bump = rng, settings, cramps, bump
        self.next_in_s = rng.expovariate(1 / settings.false_alarm_every_s)
        self.phase: str | None = None
        self.left_s = 0.0
        self.up_s = 0.0
        self.reached = False
        self.count = 0

    def free(self) -> bool:
        """Nothing else on: no cramp (its cool-down, its omen), no bump."""
        cramps = self.cramps
        return cramps.now is None and cramps.cooling_s <= 0 and not cramps.omen and not self.bump.going

    def tick(self, dt: float, reading: Reading, base: float) -> None:
        settings, rng = self.settings, self.rng
        if self.phase is None:
            self.next_in_s -= dt
            if self.next_in_s <= 0:
                self.next_in_s = rng.expovariate(1 / settings.false_alarm_every_s)
                if self.free():
                    self.start(rng.random() < settings.false_alarm_omen)
        elif self.phase == "omen":
            if self.cramps.now is not None or self.cramps.omen:
                self.phase = None  # (a cramp's coming: it is that one's omen)
                return
            self.left_s -= dt
            if self.left_s <= 0:
                self._up()
        elif self.phase == "up":
            self.up_s += dt
            if self.reached or self.up_s >= settings.false_alarm_up_most_s:
                self.left_s -= dt
                if self.left_s <= 0:
                    self.phase = "back"

    def start(self, told: bool) -> None:
        """One now, ``told`` before (its omen) or not (G4-9: the developer
        tools call it too, whatever else is on)."""
        self.count += 1
        if told:
            self.phase, self.left_s = "omen", self.rng.uniform(*self.settings.omen_s)
        else:
            self._up()

    def _up(self) -> None:
        self.phase, self.left_s = "up", self.rng.uniform(*self.settings.false_alarm_hold_s)
        self.up_s, self.reached = 0.0, False

    def seen(self, value: float) -> None:
        """Where it is now (held from when it is up there)."""
        if self.phase == "up" and value >= self.settings.false_alarm_level - 0.5:
            self.reached = True

    def surge(self, reading: Reading) -> float | None:
        return self.settings.false_alarm_level if self.phase == "up" else None


class Relief(Distortion):
    """G4-7: a reward's ease: as much off at once, whatever else is on,
    going over ``relief_fade_s`` (the true one's eased for good, and with it
    the curve)."""

    label = "獎勵"

    def __init__(self, settings: FeltSettings) -> None:
        self.settings = settings
        self.amount = 0.0
        self.since_s = 0.0

    def add(self, amount: float) -> None:
        self.amount, self.since_s = self.now() + max(0.0, amount), 0.0

    def tick(self, dt: float, reading: Reading, base: float) -> None:
        self.since_s += dt

    def now(self) -> float:
        return self.amount * max(0.0, 1 - self.since_s / self.settings.relief_fade_s)


class ClassShift(Distortion):
    """After a class, worse or better (going over the next break), or to
    the brink of the anus (``brink``)."""

    label = "上課"

    def __init__(self, settings: FeltSettings) -> None:
        self.settings = settings
        self.change = 0.0
        self.since_s = 0.0
        self.brink = Held("上課後到肛門口")

    def tick(self, dt: float, reading: Reading, base: float) -> None:
        self.since_s += dt
        self.brink.tick(dt, reading, base)

    def offset(self) -> float:
        return self.change * max(0.0, 1 - self.since_s / self.settings.class_fade_s)

    def surge(self, reading: Reading) -> float | None:
        return self.brink.surge(reading)

    def to_class(self, rng: Random, brink: bool = False) -> str:
        """Which way it went (better, worse, brink); ``brink``: to the
        brink whatever else (G4-5b: caught short in the other's restroom)."""
        settings = self.settings
        better, worse, _ = settings.class_odds
        draw = rng.random()
        self.change, self.since_s = 0.0, 0.0
        if draw < better:
            self.change, way = -rng.uniform(*settings.class_better), "better"
        elif draw < better + worse:
            self.change, way = rng.uniform(*settings.class_change), "worse"
        else:
            way = "brink"
        if way == "brink" or brink:
            self.brink.set(rng.uniform(*settings.brink_level), rng.uniform(*settings.brink_hold_s), settings.brink_back_s)
        return way


class Curve:
    """The true urgency as felt with nothing else on: on fast at first,
    slower as it gets near (never below the true one)."""

    def __init__(self, settings: FeltSettings) -> None:
        self.power = settings.curve_power

    def __call__(self, real: float) -> float:
        real = min(100.0, max(0.0, real))
        return 100.0 * (real / 100.0) ** self.power


class Bounds:
    """What keeps it fair, whatever the distortions come to."""

    def __init__(self, settings: FeltSettings) -> None:
        self.settings = settings

    def target(self, wanted: float, reading: Reading, rushing: bool = False) -> float:
        """``rushing``: in a cramp or a bump's surge (only then, moving,
        may it go over 100)."""
        settings = self.settings
        most = settings.most if reading.moving and rushing else settings.still_most
        return max(settings.lowest, min(most, wanted))

    def floor(self, value: float, reading: Reading) -> float:
        """From ``floor_from`` on, never below the true urgency."""
        if reading.real >= self.settings.floor_from:
            return max(value, min(100.0, reading.real))
        return value


class FeltUrgency:
    """The urgency as felt (``value``, %, 0 to ``most``; over 100 the slime
    is out of the anus), its cramps and the waves it sends the colon."""

    def __init__(self, rng: Random, settings: FeltSettings = SETTINGS) -> None:
        self.rng, self.settings = rng, settings
        self.value = 0.0
        self.over_s = 0.0
        self.failed = False
        cramps_rng, drift_rng, stall_rng = Random(rng.random()), Random(rng.random()), Random(rng.random())
        self.curve = Curve(settings)
        self.bounds = Bounds(settings)
        self.drift = Drift(drift_rng, settings)
        self.stall = Stall(stall_rng, settings)
        self.bump = Held("撞到")
        self.class_shift = ClassShift(settings)
        self.waves: list[Wave] = []
        self._next_wave_s = rng.uniform(*settings.calm_wave_s)
        # G4-7 (their own random numbers: G4-6's cramps as they were)
        self.cramps = Cramps(cramps_rng, settings, Random(rng.random()))
        self.cramp_surge = CrampSurge(self.cramps, settings)
        self.false_alarm = FalseAlarm(Random(rng.random()), settings, self.cramps, self.bump)
        self.relief = Relief(settings)
        self.distortions: list[Distortion] = [
            self.drift, self.stall, self.cramp_surge, self.bump, self.class_shift, self.false_alarm, self.relief,
        ]
        self._numbered = 0
        self._since_bump_s = 0.0
        self._short_s = 0.0  # (how long it has been well short of a high true one)
        self.target = 0.0
        # G4-11 (the user): how long more "快忍不住了！" shows (from when it
        # shoots up: a cramp, a bump, the brink, a false alarm) and "憋回去了！"
        # (the slime back in)
        self.alarm_s = 0.0
        self.held_back_s = 0.0

    def tick(self, dt: float, reading: Reading) -> None:
        if self.failed or dt <= 0:
            return
        settings = self.settings
        self.alarm_s = max(0.0, self.alarm_s - dt)
        self.held_back_s = max(0.0, self.held_back_s - dt)
        was_over = self.value > 100.0 + EPSILON
        was_brink = self.class_shift.brink.going
        was_rushing = self.cramps.now is not None or self.false_alarm.phase == "up"
        self.cramps.tick(dt, reading.real)
        base = self.curve(reading.real)
        for distortion in self.distortions:
            distortion.tick(dt, reading, base)
        surges = [level for d in self.distortions if (level := d.surge(reading)) is not None]
        wanted = base + sum(d.offset() for d in self.distortions if d is not self.drift)
        if surges:
            wanted = max(wanted, max(surges))
        wanted += self.drift.offset()
        wanted -= self.relief.now()  # (G4-7: whatever else is on)
        rushing = self.cramping or self.bump.going
        target = self.target = self.bounds.target(wanted, reading, rushing)
        step = target - self.value
        self.value += max(-self._fall_per_s() * dt, min(settings.rise_per_s * dt, step))
        self.value = self.bounds.floor(self.value, reading)
        self.false_alarm.seen(self.value)
        if self.false_alarm.phase == "back" and self.value <= target + EPSILON:
            self.false_alarm.phase = None
        self.over_s = self.over_s + dt if self.value > 100.0 + EPSILON else 0.0
        if self.over_s >= settings.over_fail_s - EPSILON:
            self.failed = True
        elif was_over and self.value <= 100.0 + EPSILON:
            self.held_back_s = HELD_BACK_S
        self._catch_up(dt, reading)
        rushing_now = self.cramps.now is not None or self.false_alarm.phase == "up"
        if (rushing_now and not was_rushing) or (self.class_shift.brink.going and not was_brink):
            self.alarm_s = ALARM_S
        self._wave(dt, started=rushing_now and not was_rushing)

    def _fall_per_s(self) -> float:
        """How fast it may go down: quicker going back from a false alarm,
        or eased by a reward (G4-7)."""
        settings = self.settings
        fall = settings.fall_per_s
        if self.false_alarm.phase == "back":
            fall = max(fall, settings.false_alarm_fall_per_s)
        if self.relief.now() > EPSILON:
            fall = max(fall, settings.relief_fall_per_s)
        return fall

    def relieve(self, amount: float) -> None:
        """G4-7: a reward (rewards.py) took ``amount`` off the true one: as
        much off this at once, going over ``relief_fade_s``."""
        self.relief.add(amount)

    def bumped(self) -> None:
        """Walked into someone or something: up it shoots."""
        settings, rng = self.settings, self.rng
        self._since_bump_s = 0.0
        self.alarm_s = ALARM_S  # G4-11
        hold = rng.uniform(*settings.bump_hold_s)
        level = rng.uniform(*settings.bump_level)
        if self.value >= settings.bump_level[0]:
            level = self.value + settings.bump_on_top
        self.bump.set(level, hold, settings.bump_back_s - hold)
        self._order(settings.cramp_wave)

    def to_class(self, caught_short: bool = False) -> str:
        """A class: worse, better or to the brink (``caught_short``: the
        brink anyway, G4-5b) at the next break."""
        self.bump.going = False
        # G4-10 (the user): the cramp over; the next not at the break's start
        cramps = self.cramps
        cramps.now, cramps.cooling_s, cramps.omen_s = None, 0.0, 0.0
        settings = self.settings
        early = cramps.rng.random() < settings.break_start_cramp
        cramps.next_in_s = cramps.rng.uniform(*(settings.first_cramp_s if early else settings.break_first_cramp_s))
        return self.class_shift.to_class(self.rng, brink=caught_short)

    def relieve_to(self, value: float, left: float) -> None:
        """Getting it out (G4-5a): down to ``value``, ``left`` of what was
        in still in (as the true one); nothing shooting up any more."""
        self.value = self.target = max(0.0, value)
        self.over_s = 0.0
        self.bump.going = False
        self.class_shift.brink.going = False
        self.false_alarm.phase = None
        self.relief.amount = 0.0
        self.class_shift.change = min(self.class_shift.change, self.class_shift.change * left)

    @property
    def cramping(self) -> bool:
        return self.cramps.now is not None

    @property
    def omen(self) -> bool:
        """G4-7: the belly rumbling, the gut trembling (a cramp coming, or
        a false alarm told as one)."""
        return self.cramps.omen or self.false_alarm.phase == "omen"

    def doing(self) -> list[str]:
        """What is on now (the developer tools)."""
        on = []
        if self.omen:
            on.append("預兆")
        if self.cramping:
            on.append(self.cramp_surge.label)
        if self.false_alarm.phase in ("up", "back"):
            on.append(self.false_alarm.label)
        if self.bump.going:
            on.append(self.bump.label)
        if self.class_shift.brink.going:
            on.append(self.class_shift.brink.label)
        elif abs(self.class_shift.offset()) > 0.5:
            on.append(f"{self.class_shift.label} {self.class_shift.offset():+.0f}")
        if self.stall.active:
            on.append(self.stall.label)
        if self.relief.now() > 0.5:
            on.append(f"{self.relief.label} -{self.relief.now():.0f}")
        return on

    def _catch_up(self, dt: float, reading: Reading) -> None:
        settings = self.settings
        self._since_bump_s += dt
        short = reading.real >= settings.catch_up_from and self.value < reading.real - settings.catch_up_gap
        self._short_s = self._short_s + dt if short else 0.0
        if self._short_s >= settings.catch_up_after_s and self._since_bump_s >= settings.catch_up_after_s:
            self.cramps.soon(settings.catch_up_in_s)
            self._short_s = 0.0

    def _wave(self, dt: float, started: bool) -> None:
        settings = self.settings
        self._next_wave_s -= dt
        if started:
            self._next_wave_s = 0.0
        if self._next_wave_s > 0:
            return
        if self.cramping or self.false_alarm.phase == "up":
            self._order(settings.cramp_wave)
            self._next_wave_s = self.rng.uniform(*settings.cramp_wave_s)
        else:
            self._order(settings.calm_wave)
            self._next_wave_s = self.rng.uniform(*settings.calm_wave_s)

    def _order(self, strength: float) -> None:
        self._numbered += 1
        self.waves.append(Wave(self._numbered, strength))
        del self.waves[:-16]  # (the view looks each moment: the last few are plenty)
