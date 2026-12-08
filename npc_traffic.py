"""NPCs walking from their classrooms to a restroom stall and back (05B, 05C).

Each NPC makes one trip: out of a classroom, along the hallway to the
restroom of its gender, to a free stall (or into the shortest queue for one),
through the door, a stay inside, out again and back to the classroom. The
player can stand in the same queues, but never cuts in; NPCs sometimes do.

NPCs are not all-knowing (05D): they go by what they can see. A closed door
with nobody lined up could hide anyone, so they try it the way the player
does, by pushing it; only then do they know. What an NPC does inside, how long it stays
and whether it locks the door come from the NPC and its behavior; this module
decides *when* someone sets off, *which* stall they take and moves them along.

The hallway and both restrooms always run, whether or not they are on screen.
"""

from __future__ import annotations

from collections.abc import Callable, Iterator, Mapping
from dataclasses import dataclass, field
from enum import Enum, auto
from itertools import count
from random import Random
from types import MappingProxyType

import pygame

from gender import Gender
from map_data import (
    CLASSROOM_CENTERS,
    HALLWAY_NPC_Y,
    RESTROOM_NPC_AISLE_X,
    RESTROOM_NPC_ENTRY,
    RESTROOM_NPC_EXIT,
    Point,
    classroom_door_x,
    hallway_restroom_door_x,
)
from npc import (
    NPC,
    FemaleDelinquentStudent,
    FemaleLonerStudent,
    FemaleNormalStudent,
    MaleDelinquentStudent,
    MaleLonerStudent,
    MaleNormalStudent,
)
from stall import Availability, DoorState, LockState, ResultCode, Stall
from stall_manager import StallManager
from stall_queue import PLAYER, StallQueue

StallFilter = Callable[[Stall], bool]

HALLWAY = "hallway"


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
    # Seconds between one NPC leaving a classroom and the next.
    arrival_interval_s: tuple[float, float] = (5.0, 12.0)
    # Share of usable stalls already taken when an attempt starts. Low: the
    # bell has just rung and most students are still leaving their rooms.
    initial_occupancy: tuple[float, float] = (0.0, 0.3)
    # For NPCs already inside at the start: share of their stay still left.
    initial_remaining_share: tuple[float, float] = (0.1, 1.0)
    # Walking speed of each NPC, in pixels per second (player walks at 220).
    walk_speed: tuple[float, float] = (140.0, 200.0)
    # Which NPCs come, by the gender of the restroom, with their weights.
    npc_types: Mapping[Gender, tuple[tuple[type[NPC], float], ...]] = field(
        default_factory=_default_npc_types,
    )
    behavior_context: Mapping[str, object] = field(
        default_factory=_default_behavior_context,
    )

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
        for gender, types in self.npc_types.items():
            if not types or any(weight <= 0 for _, weight in types):
                raise ValueError(f"npc_types[{gender}] needs at least one positive weight")
            for npc_type, _ in types:
                if npc_type.GENDER is not gender:
                    raise ValueError(
                        f"{npc_type.__name__} cannot be listed under {gender} npc_types"
                    )


DEFAULT_TRAFFIC_SETTINGS = TrafficSettings()


class TripPhase(Enum):
    TO_RESTROOM = auto()       # walking the hallway to the restroom door
    QUEUED = auto()            # in line for a stall (walking to or at a spot)
    TO_STALL = auto()          # walking the aisle to the chosen stall's door
    OPENING_DOOR = auto()      # at the door, waiting for it to swing open
    ENTERING = auto()          # stepping into the stall
    USING = auto()             # inside, for the length of the stay
    OPENING_TO_LEAVE = auto()  # unlocked, waiting for the door to open
    STEPPING_OUT = auto()      # walking out through the doorway
    TO_EXIT = auto()           # walking the aisle to the restroom exit
    TO_CLASSROOM = auto()      # walking the hallway back to the classroom


# Phases in which the NPC passes out through its stall's doorway and keeps
# the door from closing on it.
_HOLDING_DOOR = frozenset({TripPhase.OPENING_TO_LEAVE, TripPhase.STEPPING_OUT})


class NPCTrip:
    """One NPC's way from its classroom to a stall and back."""

    def __init__(self, npc: NPC, class_number: int) -> None:
        self.npc = npc
        self.class_number = class_number
        self.phase = TripPhase.TO_RESTROOM
        self.stall: Stall | None = None
        self.queue: StallQueue | None = None
        # Set when the NPC left a line because it was its turn: the stall is
        # then its own, and the player (now first in line) must wait.
        self.has_turn = False
        # Stalls this NPC found taken by trying their doors.
        self.known_taken: set[Stall] = set()
        self.waypoints: list[Point] = []
        self.lock_pending = False

    @property
    def holds_door_open(self) -> bool:
        return self.stall is not None and self.phase in _HOLDING_DOOR

    def walk(self, dt: float) -> bool:
        """Follow the waypoints; True once the last one is reached."""
        budget = self.npc.walk_speed * dt
        while self.waypoints and budget > 0:
            budget = self.npc.walk_towards(self.waypoints[0], budget)
            if self.npc.position == pygame.Vector2(self.waypoints[0]):
                self.waypoints.pop(0)
        return not self.waypoints


class RestroomTraffic:
    """Runs the NPC trips to and from one restroom."""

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
        self._trips: list[NPCTrip] = []
        self._door_x = hallway_restroom_door_x(stall_manager.restroom_id)
        self._queues = {
            stall: StallQueue(stall) for stall in stall_manager.stalls.values()
        }
        self._player_position: Point | None = None
        self._player_notices: list[str] = []
        self._next_arrival_s = self._draw_arrival_interval()

    @property
    def stall_manager(self) -> StallManager:
        return self._stall_manager

    @property
    def restroom_id(self) -> str:
        return self._stall_manager.restroom_id

    @property
    def trips(self) -> tuple[NPCTrip, ...]:
        return tuple(self._trips)

    @property
    def npcs(self) -> frozenset[NPC]:
        """Every NPC on its way to, in, or back from this restroom."""
        return frozenset(trip.npc for trip in self._trips)

    @property
    def next_arrival_s(self) -> float:
        return self._next_arrival_s

    def queue_for(self, stall: Stall) -> StallQueue:
        return self._queues[stall]

    @property
    def queues(self) -> tuple[StallQueue, ...]:
        return tuple(self._queues.values())

    def player_place(self) -> tuple[Stall, int] | None:
        """The stall the player is lined up for and their place (0 = next)."""
        for queue in self._queues.values():
            index = queue.position_of(PLAYER)
            if index is not None:
                return queue.stall, index
        return None

    def update_player(self, position: Point | None) -> None:
        """Put the player in or take them out of a queue, by where they stand.

        ``position`` is the player's centre, or None when they are not in
        this restroom. Standing in the strip in front of a usable stall joins
        its line, always at the back (so a player who got there first is
        next). Stepping out of the strip (including into the stall) leaves it.
        """
        self._player_position = position
        lane_queue = None
        if position is not None:
            lane_queue = next(
                (q for q in self._queues.values() if q.lane_contains(position)),
                None,
            )
        for queue in self._queues.values():
            if queue is not lane_queue:
                queue.remove(PLAYER)
        if lane_queue is None or PLAYER in lane_queue:
            return
        stall = lane_queue.stall
        if stall.availability is Availability.AVAILABLE and not lane_queue.is_full:
            lane_queue.join(PLAYER)

    def player_reserves(self, stall: Stall, position: Point) -> bool:
        """Whether the player, standing at ``position``, holds this stall.

        They do when inside it, when they are next in its line, or when at
        its door with nobody lined up ahead. Standing at the door does not
        get them past NPCs already waiting: the player never cuts in.
        """
        if stall.is_inside(position):
            return True
        if any(trip.stall is stall and trip.has_turn for trip in self._trips):
            # Someone ahead of the player is on their way in.
            return False
        queue = self._queues[stall]
        if queue.head is PLAYER:
            return True
        return len(queue) == 0 and stall.is_near_interaction_point(position)

    def take_player_notices(self) -> list[str]:
        """What NPCs did to the player since last asked (for messages)."""
        notices, self._player_notices = self._player_notices, []
        return notices

    def trip_of(self, npc: NPC) -> NPCTrip | None:
        return next((trip for trip in self._trips if trip.npc is npc), None)

    def npcs_at(self, location: str) -> list[NPC]:
        return [trip.npc for trip in self._trips if trip.npc.location == location]

    def visible_npcs(self, location: str) -> list[NPC]:
        """NPCs to draw at ``location``: anyone not shut away inside a stall."""
        return [
            trip.npc
            for trip in self._trips
            if trip.npc.location == location
            and not (
                trip.phase is TripPhase.USING
                and trip.stall is not None
                and trip.stall.door.is_fully_closed
            )
        ]

    def restroom_rects(self) -> list[pygame.Rect]:
        """Bodies of the NPCs inside this restroom, for door collisions."""
        return [npc.rect for npc in self.npcs_at(self.restroom_id)]

    def doors_held_open(self) -> set[Stall]:
        """Stalls whose door an NPC is walking out through."""
        return {trip.stall for trip in self._trips if trip.holds_door_open}

    def populate_initial(self, is_reserved: StallFilter = lambda stall: False) -> None:
        """Fill part of the free stalls with NPCs already part-way through."""
        free = self._free_stalls(is_reserved)
        low, high = self._settings.initial_occupancy
        target = round(len(free) * self._rng.uniform(low, high))
        for stall in self._rng.sample(free, target):
            trip = self._new_trip()
            trip.npc.place(self.restroom_id, stall.npc_use_point)
            trip.stall = stall
            result = self._stall_manager.enter_stall(trip.npc, stall)
            if not result.success:
                raise RuntimeError(
                    f"NPC could not enter free stall {stall.stall_id}: {result.message}"
                )
            self._begin_use(trip)
            share_low, share_high = self._settings.initial_remaining_share
            trip.npc.begin_stall_use(
                trip.npc.remaining_use_s * self._rng.uniform(share_low, share_high)
            )
            self._try_lock(trip)

    def update(self, dt: float, is_reserved: StallFilter = lambda stall: False) -> None:
        """Move every trip along and send a new NPC off when it is time.

        ``is_reserved`` marks stalls no NPC may take right now (for example
        the one the player is standing at).
        """
        if dt <= 0:
            return

        for trip in list(self._trips):
            self._advance(trip, dt, is_reserved)

        self._next_arrival_s -= dt
        if self._next_arrival_s <= 0:
            self._set_off()
            self._next_arrival_s = self._draw_arrival_interval()

    # --- Trip steps ---------------------------------------------------------

    def _advance(self, trip: NPCTrip, dt: float, is_reserved: StallFilter) -> None:
        npc = trip.npc
        phase = trip.phase

        if phase is TripPhase.TO_RESTROOM:
            if trip.walk(dt):
                npc.place(self.restroom_id, RESTROOM_NPC_ENTRY)
                self._head_for_a_stall(trip, is_reserved)
        elif phase is TripPhase.QUEUED:
            self._wait_in_line(trip, dt, is_reserved)
        elif phase is TripPhase.TO_STALL:
            assert trip.stall is not None
            if not self._still_worth_trying(trip, is_reserved):
                self._head_for_a_stall(trip, is_reserved)
                return
            if trip.walk(dt):
                self._reach_door(trip, is_reserved)
        elif phase is TripPhase.OPENING_DOOR:
            if self._door_ready(trip):
                assert trip.stall is not None
                trip.waypoints = [trip.stall.npc_use_point]
                trip.phase = TripPhase.ENTERING
        elif phase is TripPhase.ENTERING:
            if trip.walk(dt):
                self._begin_use(trip)
        elif phase is TripPhase.USING:
            npc.update_behavior(dt)
            self._try_lock(trip)
            if npc.is_done_using:
                self._start_leaving(trip)
        elif phase is TripPhase.OPENING_TO_LEAVE:
            if self._door_ready(trip):
                assert trip.stall is not None
                trip.waypoints = [trip.stall.interaction_point]
                trip.phase = TripPhase.STEPPING_OUT
        elif phase is TripPhase.STEPPING_OUT:
            if trip.walk(dt):
                self._vacate(trip)
                self._head_for_exit(trip)
        elif phase is TripPhase.TO_EXIT:
            if trip.walk(dt):
                npc.place(HALLWAY, (self._door_x, HALLWAY_NPC_Y))
                trip.waypoints = [(classroom_door_x(trip.class_number), HALLWAY_NPC_Y)]
                trip.phase = TripPhase.TO_CLASSROOM
        elif phase is TripPhase.TO_CLASSROOM:
            if trip.walk(dt):
                npc.location = None
                self._trips.remove(trip)

    def _set_off(self) -> NPCTrip:
        """A new NPC leaves a classroom for this restroom."""
        trip = self._new_trip()
        trip.npc.place(HALLWAY, (classroom_door_x(trip.class_number), HALLWAY_NPC_Y))
        trip.waypoints = [(self._door_x, HALLWAY_NPC_Y)]
        return trip

    def _head_for_a_stall(self, trip: NPCTrip, is_reserved: StallFilter) -> None:
        """Pick a stall by what can be seen from the aisle.

        A stall seen to be empty (door open, nobody in it) comes first, then
        one that might be free (door shut, nobody waiting: worth a try).
        With neither, line up for one known to be taken; with every line
        full, go back.
        """
        trip.stall = None
        trip.has_turn = False
        looks = {
            stall: self._looks(trip, stall, is_reserved)
            for stall in self._stall_manager.stalls.values()
        }
        empty = [stall for stall, look in looks.items() if look == "empty"]
        unknown = [stall for stall, look in looks.items() if look == "unknown"]
        if empty or unknown:
            stall = self._rng.choice(empty or unknown)
            trip.stall = stall
            x, y = stall.interaction_point
            trip.waypoints = [
                (RESTROOM_NPC_AISLE_X, trip.npc.position.y),
                (RESTROOM_NPC_AISLE_X, y),
                (x, y),
            ]
            trip.phase = TripPhase.TO_STALL
            return

        queue = self._shortest_queue(
            [stall for stall, look in looks.items() if look == "taken"]
        )
        if queue is None:
            # Every line is full: give up and go back.
            self._head_for_exit(trip)
            return
        queue.join(trip.npc, cut_in=trip.npc.decides_to_cut_in(self._rng))
        trip.queue = queue
        _, y = queue.stall.interaction_point
        trip.waypoints = [
            (RESTROOM_NPC_AISLE_X, trip.npc.position.y),
            (RESTROOM_NPC_AISLE_X, y),
        ]
        trip.phase = TripPhase.QUEUED

    def _looks(self, trip: NPCTrip, stall: Stall, is_reserved: StallFilter) -> str:
        """How a stall looks to this NPC from the aisle.

        "unusable" (out of order, being cleaned), "taken" (someone is lined
        up, on the way in, seen inside, or the NPC found it so), "empty"
        (door open, nobody in it) or "unknown" (door shut: could be anyone).
        """
        if stall.availability is not Availability.AVAILABLE:
            return "unusable"
        claimed = any(
            other is not trip and other.stall is stall for other in self._trips
        )
        if (
            stall in trip.known_taken
            or claimed
            or len(self._queues[stall]) > 0
            or self._player_seen_holding(stall, is_reserved)
        ):
            return "taken"
        if stall.door.is_fully_closed:
            return "unknown"
        return "taken" if stall.occupant is not None else "empty"

    def _player_seen_holding(self, stall: Stall, is_reserved: StallFilter) -> bool:
        """Whether the player visibly holds the stall (not hidden inside it)."""
        return is_reserved(stall) and not self._player_hidden_in(stall)

    def _player_hidden_in(self, stall: Stall) -> bool:
        return (
            self._player_position is not None
            and stall.is_inside(self._player_position)
            and stall.door.is_fully_closed
        )

    def _still_worth_trying(self, trip: NPCTrip, is_reserved: StallFilter) -> bool:
        """Whether a stall an NPC is walking to still looks worth it.

        An NPC whose turn it is knows the stall is free and only stops if
        someone is in it after all. Others change their mind on what they
        see: a line forming, the player standing at it, it going out of use.
        """
        stall = trip.stall
        assert stall is not None
        if trip.has_turn:
            return self._still_free(stall, is_reserved)
        return (
            stall.availability is Availability.AVAILABLE
            and len(self._queues[stall]) == 0
            and not self._player_seen_holding(stall, is_reserved)
        )

    def _shortest_queue(self, stalls: list[Stall]) -> StallQueue | None:
        open_queues = [
            self._queues[stall]
            for stall in stalls
            if stall.availability is Availability.AVAILABLE
            and not self._queues[stall].is_full
        ]
        if not open_queues:
            return None
        shortest = min(len(queue) for queue in open_queues)
        return self._rng.choice([q for q in open_queues if len(q) == shortest])

    def _wait_in_line(self, trip: NPCTrip, dt: float, is_reserved: StallFilter) -> None:
        queue = trip.queue
        assert queue is not None
        stall = queue.stall
        index = queue.position_of(trip.npc)
        assert index is not None
        if (
            index == 0
            and stall not in set(self._claimed())
            and self._still_free(stall, is_reserved)
        ):
            # Its turn (even if it is still on its way to the line): leave
            # the line and go to the door.
            queue.remove(trip.npc)
            trip.queue = None
            trip.stall = stall
            trip.has_turn = True
            x, y = stall.interaction_point
            trip.waypoints = [
                (RESTROOM_NPC_AISLE_X, trip.npc.position.y),
                (RESTROOM_NPC_AISLE_X, y),
                (x, y),
            ]
            trip.phase = TripPhase.TO_STALL
            trip.walk(dt)
            return
        if trip.waypoints:
            # Still on the way to the line.
            trip.walk(dt)
            return
        trip.npc.walk_towards(queue.spot(index), trip.npc.walk_speed * dt)

    def _reach_door(self, trip: NPCTrip, is_reserved: StallFilter) -> None:
        stall = trip.stall
        assert stall is not None
        if not trip.has_turn and not self._try_door(trip, stall, is_reserved):
            trip.known_taken.add(stall)
            self._head_for_a_stall(trip, is_reserved)
            return
        # From here on the stall is this NPC's, even before it is inside.
        if not self._stall_manager.enter_stall(trip.npc, stall).success:
            self._head_for_a_stall(trip, is_reserved)
            return
        if stall.open_door().result_code is ResultCode.DOOR_LOCKED:
            self._stall_manager.leave_stall(trip.npc, stall)
            self._head_for_a_stall(trip, is_reserved)
            return
        trip.phase = TripPhase.OPENING_DOOR

    def _try_door(self, trip: NPCTrip, stall: Stall, is_reserved: StallFilter) -> bool:
        """Push the door of a stall that might be free; True if it is.

        A locked door does not give. An unlocked one swings open on whoever
        is inside (an NPC reacts; a hidden player is told), and the NPC backs
        off. Only an empty stall lets the NPC in.
        """
        if stall.lock_state is LockState.LOCKED:
            return False
        if stall.occupant is None and not is_reserved(stall):
            return True
        stall.push_door()
        if self._player_position is not None and stall.is_inside(self._player_position):
            self._player_notices.append("有人推開了門！")
        return False

    @staticmethod
    def _door_ready(trip: NPCTrip) -> bool:
        """Whether the stall door is fully open to walk through.

        A door that started closing again (its hold ran out) is reopened.
        """
        stall = trip.stall
        assert stall is not None
        if stall.door.is_fully_open:
            return True
        if stall.door_state in (DoorState.CLOSED, DoorState.CLOSING, DoorState.BLOCKED):
            stall.open_door()
        return False

    def _begin_use(self, trip: NPCTrip) -> None:
        npc = trip.npc
        context = self._settings.behavior_context
        behavior = npc.choose_behavior(context, self._rng)
        npc.change_behavior(behavior, context)
        npc.begin_stall_use(behavior.get_duration(npc, self._rng))
        trip.lock_pending = npc.decides_to_lock(self._rng)
        trip.phase = TripPhase.USING

    @staticmethod
    def _try_lock(trip: NPCTrip) -> None:
        """Lock once the door has shut behind the NPC, if it wants to."""
        stall = trip.stall
        if (
            trip.lock_pending
            and stall is not None
            and stall.door_state is DoorState.CLOSED
        ):
            stall.lock_door()
            trip.lock_pending = False

    @staticmethod
    def _start_leaving(trip: NPCTrip) -> None:
        stall = trip.stall
        assert stall is not None
        trip.lock_pending = False
        trip.npc.finish_stall_use()
        stall.unlock_door()
        stall.open_door()
        trip.phase = TripPhase.OPENING_TO_LEAVE

    def _vacate(self, trip: NPCTrip) -> None:
        stall = trip.stall
        assert stall is not None
        self._stall_manager.leave_stall(trip.npc, stall)
        trip.npc.end_behavior()
        trip.stall = None

    @staticmethod
    def _head_for_exit(trip: NPCTrip) -> None:
        trip.waypoints = [
            (RESTROOM_NPC_AISLE_X, trip.npc.position.y),
            RESTROOM_NPC_EXIT,
        ]
        trip.phase = TripPhase.TO_EXIT

    # --- Stall choice -------------------------------------------------------

    def _claimed(self) -> Iterator[Stall]:
        for trip in self._trips:
            if trip.stall is not None:
                yield trip.stall

    def _free_stalls(self, is_reserved: StallFilter) -> list[Stall]:
        claimed = set(self._claimed())
        return [
            stall
            for stall in self._stall_manager.stalls.values()
            if stall not in claimed
            and len(self._queues[stall]) == 0
            and self._still_free(stall, is_reserved)
            and stall.door_state is DoorState.CLOSED
        ]

    @staticmethod
    def _still_free(stall: Stall, is_reserved: StallFilter) -> bool:
        """Usable, empty, unlocked and not taken by the player.

        Choosing a stall also needs its door closed; an NPC already walking
        to one keeps going if the door is opened meanwhile.
        """
        return (
            stall.availability is Availability.AVAILABLE
            and stall.occupant is None
            and stall.lock_state is LockState.UNLOCKED
            and not is_reserved(stall)
        )

    # --- Helpers ------------------------------------------------------------

    def _new_trip(self) -> NPCTrip:
        npc_type = self._pick_npc_type()
        number = next(self._ids)
        low, high = self._settings.walk_speed
        npc = npc_type(
            f"{self.restroom_id}-npc-{number}",
            f"{npc_type.__name__} {number}",
            walk_speed=self._rng.uniform(low, high),
        )
        class_number = self._rng.choice(CLASSROOM_CENTERS)[0]
        trip = NPCTrip(npc, class_number)
        self._trips.append(trip)
        return trip

    def _pick_npc_type(self) -> type[NPC]:
        types = [npc_type for npc_type, _ in self._npc_types]
        weights = [weight for _, weight in self._npc_types]
        return self._rng.choices(types, weights)[0]

    def _draw_arrival_interval(self) -> float:
        low, high = self._settings.arrival_interval_s
        return self._rng.uniform(low, high)
