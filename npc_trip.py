"""One NPC's trip from its classroom to a stall and back, as a state machine
(07B-1: from npc_traffic.py; the diagram is docs/diagrams/npc_trip_states.md).

``NPCTrip`` holds where the trip stands: its phase, the stall it is after or
the line it is in, what it has found out. Moving the NPC is left to its
``NPCWalker``. Phases change only through ``enter``, which refuses a step
the trip cannot take (``TRANSITIONS``).
"""

from __future__ import annotations

from enum import Enum, auto

from collision import Bodies
from map_data import Point
from npc import NPC
from npc_walker import NPCWalker
from stall import Stall
from stall_queue import StallQueue


class TripPhase(Enum):
    TO_RESTROOM = auto()       # walking the hallway to the restroom door (V5: and in, to where the stalls are seen)
    QUEUED = auto()            # in line for a stall (walking to or at a spot)
    TO_STALL = auto()          # walking the aisle to the chosen stall's door
    OPENING_DOOR = auto()      # at the door, waiting for it to swing open
    ENTERING = auto()          # stepping into the stall
    USING = auto()             # inside, for the length of the stay
    OPENING_TO_LEAVE = auto()  # unlocked, waiting for the door to open
    STEPPING_OUT = auto()      # walking out through the doorway
    TO_EXIT = auto()           # walking the aisle to the restroom exit
    TO_CLASSROOM = auto()      # walking the hallway back to the classroom


# The steps a trip can take from each phase. Back into the classroom the
# trip ends (no phase follows TO_CLASSROOM).
TRANSITIONS: dict[TripPhase, frozenset[TripPhase]] = {
    TripPhase.TO_RESTROOM: frozenset({
        TripPhase.TO_STALL,      # a stall looks free or worth a try
        TripPhase.QUEUED,        # all taken: line up for one
        TripPhase.TO_EXIT,       # every line full: go back
        TripPhase.USING,         # already inside when the attempt starts
    }),
    TripPhase.QUEUED: frozenset({
        TripPhase.TO_STALL,      # its turn; or (R1d-3c-2e.3) turned away
        TripPhase.QUEUED,        # from its line, the player standing in
        TripPhase.TO_EXIT,       # the place first: choose again
    }),
    TripPhase.TO_STALL: frozenset({
        TripPhase.OPENING_DOOR,  # the door gave
        TripPhase.TO_STALL,      # changed its mind, or found it taken:
        TripPhase.QUEUED,        # choose again
        TripPhase.TO_EXIT,
    }),
    TripPhase.OPENING_DOOR: frozenset({
        TripPhase.ENTERING,
        TripPhase.TO_EXIT,       # G4-5b: the restroom cleared out
    }),
    TripPhase.ENTERING: frozenset({
        TripPhase.USING,
        TripPhase.OPENING_TO_LEAVE,  # B3-1: found the toilet clogged
    }),
    TripPhase.USING: frozenset({TripPhase.OPENING_TO_LEAVE}),
    TripPhase.OPENING_TO_LEAVE: frozenset({TripPhase.STEPPING_OUT}),
    TripPhase.STEPPING_OUT: frozenset({
        TripPhase.TO_EXIT,
        TripPhase.TO_STALL,          # B3-1: out of a clogged one,
        TripPhase.QUEUED,            # choose again
    }),
    # M5-1: out of one restroom and on to another floor's.
    TripPhase.TO_EXIT: frozenset({TripPhase.TO_CLASSROOM, TripPhase.TO_RESTROOM}),
    TripPhase.TO_CLASSROOM: frozenset(),
}

# Phases in which the NPC passes out through its stall's doorway and keeps
# the door from closing on it.
_HOLDING_DOOR = frozenset({TripPhase.OPENING_TO_LEAVE, TripPhase.STEPPING_OUT})


class InvalidTransition(RuntimeError):
    """A trip was told to take a step it cannot take from where it is."""


class NPCTrip:
    """One NPC's way from its classroom to a stall and back."""

    def __init__(
        self, npc: NPC, class_number: int, walker: NPCWalker | None = None
    ) -> None:
        self.npc = npc
        self.class_number = class_number
        # R1d-3c: V5 walks its NPCs with a walker of its own.
        self.walker = NPCWalker(npc) if walker is None else walker
        self._phase = TripPhase.TO_RESTROOM
        self.stall: Stall | None = None
        self.queue: StallQueue | None = None
        # Set when the NPC left a line because it was its turn: the stall is
        # then its own, and the player (now first in line) must wait.
        self.has_turn = False
        # Stalls this NPC found taken by trying their doors.
        self.known_taken: set[Stall] = set()
        # B3-1: stalls this NPC found clogged (it went in), and whether it
        # is on its way out of one (to choose again).
        self.known_clogged: set[Stall] = set()
        self.out_of_clogged = False
        self.lock_pending = False
        # B8: a door it pushed (it did not give, or someone was in): how
        # long it still stands there, and which stall's (RestroomTraffic).
        self.door_pause_s = 0.0
        self.paused_at: Stall | None = None
        # B8: how long its own door has been shut since it was pushed open.
        self.shut_s = 0.0
        # 07B-3a.1: how long the head of a line has waited for the player
        # to clear the way to the stall door.
        self.waiting_for_player_s = 0.0

    @property
    def phase(self) -> TripPhase:
        return self._phase

    def enter(self, phase: TripPhase) -> None:
        """Take the next step of the trip."""
        if phase not in TRANSITIONS[self._phase]:
            raise InvalidTransition(
                f"{self.npc.npc_id}: {self._phase.name} -> {phase.name}"
            )
        self._phase = phase

    @property
    def holds_door_open(self) -> bool:
        return self.stall is not None and self._phase in _HOLDING_DOOR

    # --- The route (walked by the walker) --------------------------------

    @property
    def waypoints(self) -> list[Point]:
        """The route still ahead."""
        return self.walker.waypoints

    @waypoints.setter
    def waypoints(self, points: list[Point]) -> None:
        self.walker.waypoints = points

    def walk(
        self,
        dt: float,
        bodies: Bodies | None = None,
        *,
        may_detour: bool = True,
    ) -> bool:
        """Walk the route; True once at its end (see ``NPCWalker.walk``)."""
        return self.walker.walk(dt, bodies, may_detour=may_detour)

    def walk_to(
        self,
        point: Point,
        dt: float,
        bodies: Bodies | None = None,
        *,
        may_pass_through: bool = True,
        may_detour: bool = True,
    ) -> bool:
        """Walk towards one point; True once there (see
        ``NPCWalker.walk_to``)."""
        return self.walker.walk_to(
            point,
            dt,
            bodies,
            may_pass_through=may_pass_through,
            may_detour=may_detour,
        )
