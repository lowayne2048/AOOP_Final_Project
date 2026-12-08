"""NPCs coming in to use stalls and leaving again (Task 05A).

NPCs do not walk yet: an arriving NPC appears inside a free stall, and a
leaving NPC opens the door and is gone. What an NPC does inside, how long it
stays and whether it locks the door come from the NPC and its behavior; this
module only decides *when* someone comes and *which* free stall they take.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from itertools import count
from random import Random
from types import MappingProxyType

from gender import Gender
from npc import (
    NPC,
    FemaleDelinquentStudent,
    FemaleLonerStudent,
    FemaleNormalStudent,
    MaleDelinquentStudent,
    MaleLonerStudent,
    MaleNormalStudent,
)
from stall import Availability, DoorState, LockState, Stall
from stall_manager import StallManager

StallFilter = Callable[[Stall], bool]


def _default_behavior_context() -> Mapping[str, object]:
    return MappingProxyType({"smoking_allowed": True, "eating_allowed": True})


def _default_npc_types() -> Mapping[Gender, tuple[tuple[type[NPC], float], ...]]:
    return MappingProxyType(
        {
            Gender.MALE: (
                (MaleNormalStudent, 0.7),
                (MaleDelinquentStudent, 0.2),
                (MaleLonerStudent, 0.1),
            ),
            Gender.FEMALE: (
                (FemaleNormalStudent, 0.7),
                (FemaleDelinquentStudent, 0.2),
                (FemaleLonerStudent, 0.1),
            ),
        }
    )


@dataclass(frozen=True)
class TrafficSettings:
    # Seconds between one NPC arriving and the next one trying to.
    arrival_interval_s: tuple[float, float] = (8.0, 20.0)
    # Share of usable stalls already taken when an attempt starts.
    initial_occupancy: tuple[float, float] = (0.5, 0.7)
    # For NPCs already inside at the start: share of their stay still left.
    initial_remaining_share: tuple[float, float] = (0.1, 1.0)
    # Which NPCs arrive, by the gender of the restroom, with their weights.
    npc_types: Mapping[Gender, tuple[tuple[type[NPC], float], ...]] = field(
        default_factory=_default_npc_types,
    )
    behavior_context: Mapping[str, object] = field(
        default_factory=_default_behavior_context,
    )

    def __post_init__(self) -> None:
        for name in ("arrival_interval_s", "initial_occupancy", "initial_remaining_share"):
            low, high = getattr(self, name)
            if not 0 <= low <= high:
                raise ValueError(f"{name} must be an ordered, non-negative range")
        if self.initial_occupancy[1] > 1 or self.initial_remaining_share[1] > 1:
            raise ValueError("shares must not exceed 1")
        for gender, types in self.npc_types.items():
            if not types or any(weight <= 0 for _, weight in types):
                raise ValueError(f"npc_types[{gender}] needs at least one positive weight")
            for npc_type, _ in types:
                if npc_type.GENDER is not gender:
                    raise ValueError(
                        f"{npc_type.__name__} cannot be listed under {gender} npc_types"
                    )


DEFAULT_TRAFFIC_SETTINGS = TrafficSettings()


class RestroomTraffic:
    """Runs NPC arrivals and departures for one restroom."""

    def __init__(
        self,
        stall_manager: StallManager,
        rng: Random,
        settings: TrafficSettings = DEFAULT_TRAFFIC_SETTINGS,
    ) -> None:
        gender = stall_manager.gender
        if gender is None or gender not in settings.npc_types:
            raise ValueError(
                f"Restroom {stall_manager.restroom_id!r} needs a gender with npc_types"
            )
        self._stall_manager = stall_manager
        self._npc_types = settings.npc_types[gender]
        self._rng = rng
        self._settings = settings
        self._ids = count(1)
        self._npcs: set[NPC] = set()
        self._next_arrival_s = self._draw_arrival_interval()

    @property
    def stall_manager(self) -> StallManager:
        return self._stall_manager

    @property
    def npcs(self) -> frozenset[NPC]:
        """NPCs this traffic placed and that are still inside a stall."""
        return frozenset(self._npcs)

    @property
    def next_arrival_s(self) -> float:
        return self._next_arrival_s

    def populate_initial(self, is_reserved: StallFilter = lambda stall: False) -> None:
        """Fill part of the free stalls with NPCs already part-way through."""
        free = self._free_stalls(is_reserved)
        low, high = self._settings.initial_occupancy
        target = round(len(free) * self._rng.uniform(low, high))
        for stall in self._rng.sample(free, target):
            npc = self._admit(stall)
            share_low, share_high = self._settings.initial_remaining_share
            npc.begin_stall_use(
                npc.remaining_use_s * self._rng.uniform(share_low, share_high)
            )

    def update(self, dt: float, is_reserved: StallFilter = lambda stall: False) -> None:
        """Advance NPCs inside, let finished ones leave, maybe admit one.

        ``is_reserved`` marks stalls no NPC may take right now (for example
        the one the player is standing at).
        """
        if dt <= 0:
            return

        for npc in sorted(self._npcs, key=lambda npc: npc.npc_id):
            npc.update_behavior(dt)
            if npc.is_done_using:
                self._release(npc)

        self._next_arrival_s -= dt
        if self._next_arrival_s <= 0:
            free = self._free_stalls(is_reserved)
            if free:
                self._admit(self._rng.choice(free))
            # Whether or not someone got in, wait a whole interval again, so a
            # stall that frees up is not taken the very same moment.
            self._next_arrival_s = self._draw_arrival_interval()

    def _free_stalls(self, is_reserved: StallFilter) -> list[Stall]:
        return [
            stall
            for stall in self._stall_manager.stalls.values()
            if stall.availability is Availability.AVAILABLE
            and stall.occupant is None
            and stall.lock_state is LockState.UNLOCKED
            and stall.door_state is DoorState.CLOSED
            and not is_reserved(stall)
        ]

    def _admit(self, stall: Stall) -> NPC:
        npc_type = self._pick_npc_type()
        number = next(self._ids)
        npc = npc_type(
            f"{self._stall_manager.restroom_id}-npc-{number}",
            f"{npc_type.__name__} {number}",
        )
        context = self._settings.behavior_context
        behavior = npc.choose_behavior(context, self._rng)
        npc.change_behavior(behavior, context)
        result = self._stall_manager.enter_stall(npc, stall)
        if not result.success:
            raise RuntimeError(
                f"NPC could not enter free stall {stall.stall_id}: {result.message}"
            )
        npc.begin_stall_use(behavior.get_duration(npc, self._rng))
        if npc.decides_to_lock(self._rng):
            stall.lock_door()
        self._npcs.add(npc)
        return npc

    def _release(self, npc: NPC) -> None:
        stall = npc.current_stall
        self._npcs.discard(npc)
        npc.finish_stall_use()
        if stall is None:
            return
        stall.unlock_door()
        self._stall_manager.leave_stall(npc, stall)
        npc.end_behavior()
        # Walk out: the door swings open, then closes by itself.
        stall.pull_door()

    def _pick_npc_type(self) -> type[NPC]:
        types = [npc_type for npc_type, _ in self._npc_types]
        weights = [weight for _, weight in self._npc_types]
        return self._rng.choices(types, weights)[0]

    def _draw_arrival_interval(self) -> float:
        low, high = self._settings.arrival_interval_s
        return self._rng.uniform(low, high)
