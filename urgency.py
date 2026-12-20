from __future__ import annotations

import math
from dataclasses import dataclass
from enum import Enum


class Activity(Enum):
    IDLE = "idle"
    WALKING = "walking"
    RUNNING = "running"
    STAIRS = "stairs"


@dataclass(frozen=True)
class UrgencySettings:
    # G4-4 (the user): from nothing; the game sets base_rate from how long a
    # break is (scenes.urgency_settings)
    initial_base_urgency: float = 0.0
    base_rate: float = 0.15
    walking_rate: float = 0.25
    running_rate: float = 0.9
    idle_recovery_rate: float = 1.5
    temporary_urgency_limit: float = 60.0
    walking_speed: float = 220.0
    running_speed: float = 360.0
    walking_base_multiplier: float = 1.1
    running_base_multiplier: float = 1.2
    stairs_base_multiplier: float = 1.3
    stairs_temporary_multiplier: float = 1.8
    # 07C-3: temporary urgency added by walking (or running) into someone.
    bump_walking_penalty: float = 3.0
    bump_running_penalty: float = 6.0
    # M1c-7b (the user): temporary urgency added by walking (or running)
    # into a wall; less than into someone.
    wall_walking_penalty: float = 1.5
    wall_running_penalty: float = 4.0
    # G4-4 (the user): lasting urgency a class adds
    class_lasting: float = 10.0
    # G4-5b (the user): what the class adds over that, the bell catching
    # the player in the other gender's restroom not done
    caught_short_lasting: float = 15.0


class UrgencySystem:
    def __init__(self, settings: UrgencySettings | None = None) -> None:
        self.settings = settings or UrgencySettings()
        self.base_urgency = self.settings.initial_base_urgency
        self.temporary_urgency = 0.0
        self.failed = False

    @property
    def total_urgency(self) -> float:
        return min(100.0, max(0.0, self.base_urgency + self.temporary_urgency))

    def update_values(
        self,
        dt: float,
        activity: Activity,
        actual_speed: float,
    ) -> None:
        if self.failed or not math.isfinite(dt) or dt <= 0:
            return

        speed = actual_speed if math.isfinite(actual_speed) else 0.0
        speed = max(0.0, speed)
        base_multiplier = self._base_multiplier(speed, activity)
        self.base_urgency = min(
            100.0,
            self.base_urgency
            + self.settings.base_rate * base_multiplier * dt,
        )

        if speed == 0:
            temporary_change = -self.settings.idle_recovery_rate * dt
        else:
            temporary_rate = self._movement_rate(speed)
            if activity is Activity.STAIRS:
                temporary_rate *= self.settings.stairs_temporary_multiplier
            temporary_change = temporary_rate * dt

        self.temporary_urgency = min(
            self.settings.temporary_urgency_limit,
            max(0.0, self.temporary_urgency + temporary_change),
        )

    def add_temporary(self, amount: float) -> None:
        """A jolt of temporary urgency (07C-3), within its usual limit."""
        if self.failed or not math.isfinite(amount) or amount <= 0:
            return
        self.temporary_urgency = min(
            self.settings.temporary_urgency_limit,
            self.temporary_urgency + amount,
        )

    def add_lasting(self, amount: float) -> None:
        """G4-4: lasting urgency added (a class), to 100 at most."""
        if self.failed or not math.isfinite(amount) or amount <= 0:
            return
        self.base_urgency = min(100.0, self.base_urgency + amount)

    def relieve(self, amount: float) -> None:
        """G4-4: lasting urgency taken away (a reward), to 0 at least."""
        if self.failed or not math.isfinite(amount) or amount <= 0:
            return
        self.base_urgency = max(0.0, self.base_urgency - amount)

    def check_failure(self) -> bool:
        if self.total_urgency >= 100.0:
            self.failed = True
        return self.failed

    def _base_multiplier(self, speed: float, activity: Activity) -> float:
        if speed == 0:
            return 1.0
        if activity is Activity.STAIRS:
            return self.settings.stairs_base_multiplier

        walk_speed = self.settings.walking_speed
        run_speed = self.settings.running_speed
        if speed <= walk_speed:
            return 1.0 + (
                self.settings.walking_base_multiplier - 1.0
            ) * speed / walk_speed
        if speed >= run_speed:
            return self.settings.running_base_multiplier

        progress = (speed - walk_speed) / (run_speed - walk_speed)
        return self.settings.walking_base_multiplier + (
            self.settings.running_base_multiplier
            - self.settings.walking_base_multiplier
        ) * progress

    def _movement_rate(self, speed: float) -> float:
        walk_speed = self.settings.walking_speed
        run_speed = self.settings.running_speed
        if speed <= walk_speed:
            return self.settings.walking_rate * speed / walk_speed
        if speed >= run_speed:
            return self.settings.running_rate

        progress = (speed - walk_speed) / (run_speed - walk_speed)
        return self.settings.walking_rate + (
            self.settings.running_rate - self.settings.walking_rate
        ) * progress
