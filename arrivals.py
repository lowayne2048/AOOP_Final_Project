"""Who comes to a restroom next, and when (RF-3b-4: from RestroomTraffic).

New NPCs set off at random intervals (``TrafficSettings.arrival_interval_s``,
shorter in the rush after the bell: ``arrival_factor``); each is of a type
drawn by the restroom's shares (normal, delinquent, loner), walks at a speed
drawn from its type's range and comes from a classroom drawn at random.

``Arrivals`` draws from the restroom's own random numbers (the same
``Random`` its traffic uses, in the same order as before: tests and replays
depend on it) and only says who and when; where they go is RestroomTraffic's.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from itertools import count
from random import Random

from body_shape import Body
from map_data import CLASSROOM_CENTERS
from npc import NPC
from traffic_settings import TrafficSettings


class Arrivals:
    """New NPCs for one restroom: their kind and when the next sets off."""

    def __init__(
        self,
        rng: Random,
        settings: TrafficSettings,
        *,
        restroom_id: str,
        npc_types: Sequence[tuple[type[NPC], float]],
        bodies: Mapping[str, Body],
        speed_scale: float,
    ) -> None:
        self._rng = rng
        self._settings = settings
        self._restroom_id = restroom_id
        self._npc_types = npc_types
        self._bodies = bodies
        self._speed_scale = speed_scale
        self._ids = count(1)
        # The first draw, at the bell (no time has passed yet).
        self._next_s = self._draw_interval(0.0)
        # 07T-2b: a test can stop new NPCs from setting off.
        self._stopped = False

    @property
    def next_s(self) -> float:
        """Seconds until the next NPC sets off."""
        return self._next_s

    def set_next_in(self, seconds: float) -> None:
        """The next NPC sets off in ``seconds`` (for tests)."""
        self._next_s = seconds

    @property
    def stopped(self) -> bool:
        return self._stopped

    def stop(self) -> None:
        """No more NPCs set off."""
        self._stopped = True

    def due(self, dt: float) -> bool:
        """``dt`` seconds on: whether the next NPC sets off now (then
        ``draw_next``, once it has)."""
        if self._stopped:
            return False
        self._next_s -= dt
        return self._next_s <= 0

    def draw_next(self, elapsed_s: float) -> None:
        """When the one after sets off, ``elapsed_s`` after the bell."""
        self._next_s = self._draw_interval(elapsed_s)

    def new_person(self) -> tuple[NPC, int]:
        """A new NPC, dressed, and the number of the class they come from."""
        npc_type = self._pick_npc_type()
        number = next(self._ids)
        low, high = npc_type.walk_speed_range(self._speed_scale)
        npc = npc_type(
            f"{self._restroom_id}-npc-{number}",
            f"{npc_type.__name__} {number}",
            walk_speed=self._rng.uniform(low, high),
        )
        # A new body lies across the way up and down the map: someone placed
        # at a toilet straight away faces V5's doors (the top wall).
        npc.set_body(self._bodies[npc.gender])
        class_number = self._rng.choice(CLASSROOM_CENTERS)[0]
        return npc, class_number

    def _pick_npc_type(self) -> type[NPC]:
        types = [npc_type for npc_type, _ in self._npc_types]
        weights = [weight for _, weight in self._npc_types]
        return self._rng.choices(types, weights)[0]

    def _draw_interval(self, elapsed_s: float) -> float:
        low, high = self._settings.arrival_interval_s
        factor = self._settings.arrival_factor(elapsed_s)
        return self._rng.uniform(low, high) * factor
