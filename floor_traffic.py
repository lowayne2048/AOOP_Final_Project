"""NPC traffic of one restroom on a floor of the big map (M4).

Inside the restroom everything is TailJoinTraffic's (V5). The floor is one
map, so nobody is put from one place into another: an NPC walks through the
entrance, and only its ``location`` changes there, from the hallway's to
the restroom's (which rules it goes by; Bodies' ``spaces`` says that both
are parts of the same floor, where everyone is in everyone's way).

M4-1: NPCs come from just outside the entrance and go away there. Walking
from and back to their classrooms is M4-2.
"""

from __future__ import annotations

from collections.abc import Mapping
from random import Random

from body_shape import Body
from floor_plan import FloorRestroom
from map_data import Point
from npc_trip import NPCTrip, TripPhase
from restroom_traffic import StallFilter
from stall_manager import StallManager
from tail_join_traffic import TailJoinTraffic
from traffic_settings import TrafficSettings


class FloorTraffic(TailJoinTraffic):
    """TailJoinTraffic for ``restroom``, its NPCs walking in and out of it."""

    def __init__(
        self,
        restroom: FloorRestroom,
        stall_manager: StallManager,
        rng: Random,
        settings: TrafficSettings,
        *,
        bodies: Mapping[str, Body],
        speed_scale: float,
    ) -> None:
        self._restroom = restroom
        ways = restroom.map.npc_layout
        assert ways is not None
        super().__init__(
            stall_manager, rng, settings, layout=ways, bodies=bodies, speed_scale=speed_scale
        )

    def _place_if_free(self, trip: NPCTrip, location: str, point: Point) -> bool:
        """On through the entrance: it walked there, so nothing moves. Only
        someone who was nowhere yet is put at ``point``."""
        if trip.npc.location is None:
            return super()._place_if_free(trip, location, point)
        trip.npc.location = location
        return True

    # --- The hallway ------------------------------------------------------------

    def _set_off(self) -> NPCTrip:
        trip = self._new_trip()
        self._step_out_of_classroom(trip)
        return trip

    def _step_out_of_classroom(self, trip: NPCTrip) -> bool:
        """Into the hallway before the entrance once nobody stands there."""
        if not self._place_if_free(trip, self.hallway, self._restroom.outside_in):
            return False
        trip.waypoints = [self._ways.entry]
        return True

    def send_in(self) -> NPCTrip | None:
        trip = self._set_off()
        if trip.npc.location is None:
            self._trips.remove(trip)
            return None
        return trip

    def _step_to_exit(self, trip: NPCTrip, dt: float, is_reserved: StallFilter) -> None:
        if trip.walk(dt, self._bodies):
            trip.npc.location = self.hallway
            trip.waypoints = [self._restroom.outside_out]
            trip.enter(TripPhase.TO_CLASSROOM)

    def _step_to_classroom(self, trip: NPCTrip, dt: float, is_reserved: StallFilter) -> None:
        if trip.walk(dt, self._bodies):
            trip.npc.location = None
            self._trips.remove(trip)
