"""How the NPC traffic of a restroom is tuned (07B-1: from npc_traffic.py).

``TrafficSettings`` says how often NPCs set off, how full the restroom is at
the bell, how fast they walk and who they are; ``traffic_settings`` gives the
settings of one restroom: its floor's (07A-2), with the rush of the break for
the men's.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field, replace
from types import MappingProxyType

from gender import Gender
from map_data import floor_of, restroom_kind
from npc import (
    NPC,
    FemaleDelinquentStudent,
    FemaleLonerStudent,
    FemaleNormalStudent,
    MaleDelinquentStudent,
    MaleLonerStudent,
    MaleNormalStudent,
)

NPCTypes = Mapping[Gender, tuple[tuple[type[NPC], float], ...]]


def _default_behavior_context() -> Mapping[str, object]:
    return MappingProxyType({"long_use_allowed": True})


def _npc_types_by_share(normal: float, delinquent: float, loner: float) -> NPCTypes:
    return MappingProxyType(
        {
            Gender.MALE: (
                (MaleNormalStudent, normal),
                (MaleDelinquentStudent, delinquent),
                (MaleLonerStudent, loner),
            ),
            Gender.FEMALE: (
                (FemaleNormalStudent, normal),
                (FemaleDelinquentStudent, delinquent),
                (FemaleLonerStudent, loner),
            ),
        }
    )


def _default_npc_types() -> NPCTypes:
    return _npc_types_by_share(0.8, 0.12, 0.08)  # (G4-10: was 0.7, 0.2, 0.1)


@dataclass(frozen=True)
class TrafficSettings:
    # Seconds between one NPC leaving a classroom and the next.
    arrival_interval_s: tuple[float, float] = (7.0, 15.0)  # (G4-10: was 5-12; G4-11: 10-20 too easy)
    # Share of usable stalls already taken when an attempt starts. Low: the
    # bell has just rung and most students are still leaving their rooms.
    initial_occupancy: tuple[float, float] = (0.0, 0.2)  # (G4-10: was 0-0.3)
    # For NPCs already inside at the start: share of their stay still left.
    initial_remaining_share: tuple[float, float] = (0.1, 1.0)
    # Walking speed of each NPC, in pixels per second (player walks at 220).
    walk_speed: tuple[float, float] = (140.0, 200.0)
    # Which NPCs come, by the gender of the restroom, with their weights.
    npc_types: NPCTypes = field(default_factory=_default_npc_types)
    behavior_context: Mapping[str, object] = field(
        default_factory=_default_behavior_context,
    )
    # 07A-2: how the time between departures changes over the break, as
    # (seconds since the bell, factor) points; the factor scales each drawn
    # interval (below 1: more people). Linear between points, the last
    # factor from the last point on; two points at the same time make a
    # jump. Empty: the same all the time.
    arrival_curve: tuple[tuple[float, float], ...] = ()

    def arrival_factor(self, elapsed_s: float) -> float:
        curve = self.arrival_curve
        if not curve:
            return 1.0
        if elapsed_s < curve[0][0]:
            return curve[0][1]
        for (t0, f0), (t1, f1) in zip(curve, curve[1:]):
            if t0 <= elapsed_s < t1:
                return f0 + (f1 - f0) * (elapsed_s - t0) / (t1 - t0)
        return curve[-1][1]

    def __post_init__(self) -> None:
        for name in (
            "arrival_interval_s",
            "initial_occupancy",
            "initial_remaining_share",
            "walk_speed",
        ):
            low, high = getattr(self, name)
            if not 0 <= low <= high:
                raise ValueError(f"{name} must be an ordered, non-negative range")
        if self.initial_occupancy[1] > 1 or self.initial_remaining_share[1] > 1:
            raise ValueError("shares must not exceed 1")
        if self.walk_speed[0] <= 0:
            raise ValueError("walk_speed must be positive")
        times = [t for t, _ in self.arrival_curve]
        if times != sorted(times) or any(f <= 0 for _, f in self.arrival_curve):
            raise ValueError("arrival_curve needs ordered times and positive factors")
        for gender, types in self.npc_types.items():
            if not types or any(weight <= 0 for _, weight in types):
                raise ValueError(f"npc_types[{gender}] needs at least one positive weight")
            for npc_type, _ in types:
                if npc_type.GENDER is not gender:
                    raise ValueError(
                        f"{npc_type.__name__} cannot be listed under {gender} npc_types"
                    )


DEFAULT_TRAFFIC_SETTINGS = TrafficSettings()

# 07A-2: one break between classes, from the bell that starts an attempt.
BREAK_LENGTH_S = 180.0  # (G4-10 tried 240; G4-11, the user: 180 again)
# The men's restrooms are busiest just after the bell and again just
# before the next class; once class has started, hardly anyone comes.
MENS_ARRIVAL_CURVE = (
    (0.0, 0.4),
    (BREAK_LENGTH_S * 0.1, 0.4),
    (BREAK_LENGTH_S * 0.2, 1.0),
    (BREAK_LENGTH_S * 0.8, 1.0),
    (BREAK_LENGTH_S, 0.5),
    (BREAK_LENGTH_S, 3.0),
)

# 07A-2: each floor's students differ (a first draft, to be tuned). 1F is
# the first year, beside the discipline office: many students, quick and
# well behaved. 2F is as before. 3F is the third year: fewer students, but
# more of them stay long in a stall, lock less and cut in. (B3-3: smoking
# and eating are one, long use, everywhere: nobody sees which.)
FLOOR_TRAFFIC_SETTINGS = {
    1: TrafficSettings(
        arrival_interval_s=(4.0, 9.0),  # (G4-10: was 3-7; G4-11: 6-12 too easy)
        initial_occupancy=(0.1, 0.3),  # (G4-10: was 0.2-0.5)
        npc_types=_npc_types_by_share(0.85, 0.05, 0.10),
    ),
    2: DEFAULT_TRAFFIC_SETTINGS,
    3: TrafficSettings(
        arrival_interval_s=(10.0, 20.0),  # (G4-10: was 8-16; G4-11: 14-26 too easy)
        initial_occupancy=(0.05, 0.25),  # (G4-10: was 0.1-0.4)
        npc_types=_npc_types_by_share(0.65, 0.2, 0.15),  # (G4-10: was 0.45, 0.35, 0.2)
    ),
}


def traffic_settings(room_id: str) -> TrafficSettings:
    """The settings for a restroom: its floor's, with the rush of the
    break for the men's."""
    settings = FLOOR_TRAFFIC_SETTINGS[floor_of(room_id)]
    if restroom_kind(room_id) == "mens":
        settings = replace(settings, arrival_curve=MENS_ARRIVAL_CURVE)
    return settings
