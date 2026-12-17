"""Where a restroom's NPCs come from and go to outside it (RF-3c).

Inside a restroom everything is RestroomTraffic's: the way in, the stalls,
the lines, the way out. Outside it is a strategy (``Outside``) the traffic
has, asked at the few points where the two meet:

- ``EntranceOnly``: a restroom on its own (tests). NPCs come in at its
  entry and are gone once out of it.
- ``FloorJourney`` (floor_journey.py): the big map. NPCs walk from a seat
  in their classroom along the hallway, maybe on to another floor, and
  back to their seat.

An ``Outside`` never holds the whole traffic: it talks to it through
``TrafficHost``, the little it needs.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import TYPE_CHECKING, Protocol

import pygame

from map_data import Point
from npc import NPC
from npc_trip import NPCTrip
from routing_walker import RoutingWalker

if TYPE_CHECKING:
    from collision import Bodies
    from npc_walker import NPCWalker
    from restroom_choice import WhenFull
    from restroom_layout import TailJoinLayout
    from restroom_routes import RestroomRoutes
    from routing_walker import Router
    from stall_lines import StallLines
    from classroom_ways import Seat


def body_at(point: Point) -> pygame.Rect:
    """An NPC's body standing at ``point``."""
    rect = pygame.Rect(0, 0, NPC.SIZE, NPC.SIZE)
    rect.center = (round(point[0]), round(point[1]))
    return rect


class TrafficHost(Protocol):
    """What of a restroom's traffic its Outside uses."""

    @property
    def restroom_id(self) -> str: ...

    @property
    def hallway(self) -> str: ...

    @property
    def ways(self) -> TailJoinLayout: ...

    @property
    def elapsed_s(self) -> float: ...

    @property
    def bodies(self) -> Bodies | None: ...

    @property
    def lines(self) -> StallLines: ...

    @property
    def routes(self) -> RestroomRoutes: ...

    @property
    def router(self) -> Router: ...

    def new_trip(self) -> NPCTrip: ...

    def place_if_free(self, trip: NPCTrip, location: str, point: Point) -> bool: ...

    def adopt(self, trip: NPCTrip) -> None: ...

    def release(self, trip: NPCTrip) -> None: ...


class Outside(ABC):
    """Where NPCs come from and go to outside one restroom."""

    _host: TrafficHost

    def attach(self, host: TrafficHost) -> None:
        """The traffic this is the outside of (it calls this once)."""
        self._host = host

    @abstractmethod
    def walker_for(self, npc: NPC) -> NPCWalker:
        """The walker a new NPC walks with."""

    def took_on(self, trip: NPCTrip) -> None:
        """A new trip has just been made (its NPC still nowhere)."""

    @abstractmethod
    def set_off(self, trip: NPCTrip) -> bool:
        """Start ``trip`` off towards the restroom; False: not yet (it stays
        nowhere and tries again next frame)."""

    @abstractmethod
    def send_in(self) -> NPCTrip | None:
        """A new NPC just outside the restroom, about to walk in (tests);
        None while that cannot be."""

    def place(self, trip: NPCTrip, location: str, point: Point) -> bool:
        """Through a door into ``location`` at ``point``, unless someone
        stands there."""
        return self._host.place_if_free(trip, location, point)

    def on_the_way(self, trip: NPCTrip, dt: float) -> bool:
        """On the way to the restroom: whether ``trip`` walks on this
        frame (False: it waits)."""
        return True

    def when_full(self, trip: NPCTrip) -> WhenFull | None:
        """About to pick a stall: what ``trip`` does if it finds the
        restroom full (M5-2c-1, restroom_choice); None: it goes on as
        ever (not full, or it was decided already)."""
        return None

    @abstractmethod
    def out(self, trip: NPCTrip) -> None:
        """``trip`` has walked out of the restroom's exit."""

    @abstractmethod
    def step_home(self, trip: NPCTrip, dt: float) -> None:
        """One frame of ``trip``'s way back from the restroom."""

    def skips(self, trip: NPCTrip) -> bool:
        """Whether ``trip`` has moved this frame already (elsewhere)."""
        return False

    def after_update(self) -> None:
        """Every trip has moved this frame."""

    def getting_up(self) -> dict[NPC, tuple[Seat, float]]:
        """Who is getting up from a seat, from which, for how long already."""
        return {}


class EntranceOnly(Outside):
    """A restroom on its own (RF-3a): NPCs come in at its entry as soon as
    nobody stands there, and are gone once out of its exit."""

    def walker_for(self, npc: NPC) -> NPCWalker:
        return RoutingWalker(npc, self._host.router)

    def set_off(self, trip: NPCTrip) -> bool:
        host = self._host
        if not self.place(trip, host.restroom_id, host.ways.entry):
            return False
        # In round the wall first: the stalls are seen at its end.
        trip.waypoints = host.routes.way_in()
        return True

    def send_in(self) -> NPCTrip | None:
        host = self._host
        bodies = host.bodies
        if bodies is not None and not bodies.is_free(host.restroom_id, body_at(host.ways.entry)):
            return None
        trip = host.new_trip()
        self.set_off(trip)
        return trip

    def out(self, trip: NPCTrip) -> None:
        self._gone(trip)

    def step_home(self, trip: NPCTrip, dt: float) -> None:
        # (Nobody goes back anywhere from a restroom on its own.)
        self._gone(trip)

    def _gone(self, trip: NPCTrip) -> None:
        trip.npc.location = None
        self._host.release(trip)
