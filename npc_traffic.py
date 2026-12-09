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

Every floor's hallway and restrooms always run, whether or not they are on
screen.
"""

from __future__ import annotations

import math
from collections.abc import Callable, Iterator, Mapping
from dataclasses import dataclass, field, replace
from enum import Enum, auto
from itertools import count
from random import Random
from types import MappingProxyType

import pygame

from collision import Bodies
from gender import Gender
from map_data import (
    CLASSROOM_CENTERS,
    HALLWAY_NPC_DOOR_Y,
    HALLWAY_NPC_EASTBOUND_Y,
    HALLWAY_NPC_RESTROOM_LOWER_Y,
    HALLWAY_NPC_RESTROOM_UPPER_Y,
    HALLWAY_NPC_WESTBOUND_Y,
    RESTROOM_NPC_DOWN_X,
    RESTROOM_NPC_ENTRY,
    RESTROOM_NPC_EXIT,
    RESTROOM_NPC_LANE_HALF_WIDTH,
    RESTROOM_NPC_UP_X,
    STALL_QUEUE_APPROACH_OFFSET,
    Point,
    classroom_door_x,
    classroom_doors_x,
    floor_of,
    hallway_id,
    hallway_restroom_door_x,
    is_hallway,
    restroom_kind,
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

# The hallway of the player's floor (07A-1: every floor has its own).
HALLWAY = "hallway"

# Blocked by other NPCs for this long, an NPC may pass through NPCs (never
# the player) until it is clear of them: the way out of a jam.
PASS_THROUGH_AFTER_S = 1.5
# 07C-1.1: stopped by the player this recently, an NPC still counts as held
# up by them.
PLAYER_HOLD_MEMORY_S = 0.5
# Blocked by the player for this long, an NPC asks them to step aside.
EXCUSE_AFTER_S = 1.0
# Task 06C-3: how far ahead an NPC looks for someone in its way (three
# bodies), how far it moves aside to pass them, and when a way round that
# got blocked is given up for another.
LOOK_AHEAD = 72
DETOUR_OFFSETS = (26, 52)
REPLAN_AFTER_S = 0.4
# Someone moving across an NPC's way at least this fast is let through.
CROSSING_SPEED = 30
# Two NPCs stuck face to face with no way round: after this long one of
# them steps back out of the other's way and waits there this long.
GIVE_WAY_AFTER_S = 0.3
GIVE_WAY_HOLD_S = 0.8

def _standing_on_the_way_to(bodies: Bodies, blocker: object, end: Point) -> bool:
    """Whether ``blocker`` is an NPC standing still on its way to ``end``:
    waiting at that door, or already lined up behind someone who is."""
    if blocker is PLAYER:
        return False
    trip = bodies.trip_of(blocker)
    if trip is None:
        return False
    if trip.waypoints:
        return trip.blocked_s > 0 and trip.waypoints[-1] == end
    return blocker.position == pygame.Vector2(end)


def held_up_by_player(blocker: object, bodies: Bodies) -> bool:
    """Whether ``blocker`` is stuck behind the player, directly or behind
    others who are (07A-2.1). Passing through it would only end up stuck
    on the player too, inside it; better to wait behind it.

    07C-1.1: someone the player stopped a moment ago still counts, so one
    trying to get round the player (and bumping into the one behind it in
    between) does not flicker in and out of it."""
    seen: set[int] = set()
    while blocker is not None and id(blocker) not in seen:
        if blocker is PLAYER:
            return True
        seen.add(id(blocker))
        trip = bodies.trip_of(blocker)
        if getattr(trip, "since_player_s", math.inf) <= PLAYER_HOLD_MEMORY_S:
            return True
        blocker = getattr(trip, "blocked_by", None)
    return False


def _hallway_lane(from_x: float, to_x: float) -> int:
    """The hallway lane for walking from ``from_x`` to ``to_x``."""
    return HALLWAY_NPC_WESTBOUND_Y if to_x < from_x else HALLWAY_NPC_EASTBOUND_Y


def _restroom_door_spot(lane_y: int, *, coming_out: bool) -> int:
    """Where at a restroom door someone arriving on ``lane_y`` goes in (and
    the others come out): the spot on that lane's side of the door."""
    going_in = (
        HALLWAY_NPC_RESTROOM_UPPER_Y
        if lane_y == HALLWAY_NPC_WESTBOUND_Y
        else HALLWAY_NPC_RESTROOM_LOWER_Y
    )
    if not coming_out:
        return going_in
    return (
        HALLWAY_NPC_RESTROOM_LOWER_Y
        if going_in == HALLWAY_NPC_RESTROOM_UPPER_Y
        else HALLWAY_NPC_RESTROOM_UPPER_Y
    )


def _drop_passed(targets: list[Point], position: pygame.Vector2) -> None:
    """Drop route points that lie behind ``position``: already past the
    point, along the stretch that follows it (after going round someone)."""
    while len(targets) > 1:
        point = pygame.Vector2(targets[0])
        following = pygame.Vector2(targets[1]) - point
        if following.length_squared() == 0 or (point - position).dot(following) >= -1:
            return
        targets.pop(0)


def _without_repeats(points: list[Point]) -> list[Point]:
    route: list[Point] = []
    for point in points:
        if not route or route[-1] != point:
            route.append(point)
    return route


def _body_at(point: Point) -> pygame.Rect:
    rect = pygame.Rect(0, 0, NPC.SIZE, NPC.SIZE)
    rect.center = (round(point[0]), round(point[1]))
    return rect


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
BREAK_LENGTH_S = 180.0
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


def _npc_types_by_share(
    normal: float, delinquent: float, loner: float
) -> Mapping[Gender, tuple[tuple[type[NPC], float], ...]]:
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


# 07A-2: each floor's students differ (a first draft, to be tuned). 1F is
# the first year, beside the discipline office: many students, quick and
# well behaved, nobody dares smoke. 2F is as before. 3F is the third year:
# fewer students, but more of them smoke or eat in a stall, lock less and
# cut in.
FLOOR_TRAFFIC_SETTINGS = {
    1: TrafficSettings(
        arrival_interval_s=(3.0, 7.0),
        initial_occupancy=(0.2, 0.5),
        npc_types=_npc_types_by_share(0.85, 0.05, 0.10),
        behavior_context=MappingProxyType(
            {"smoking_allowed": False, "eating_allowed": True}
        ),
    ),
    2: DEFAULT_TRAFFIC_SETTINGS,
    3: TrafficSettings(
        arrival_interval_s=(8.0, 16.0),
        initial_occupancy=(0.1, 0.4),
        npc_types=_npc_types_by_share(0.45, 0.35, 0.20),
    ),
}


def traffic_settings(room_id: str) -> TrafficSettings:
    """The settings for a restroom: its floor's, with the rush of the
    break for the men's."""
    settings = FLOOR_TRAFFIC_SETTINGS[floor_of(room_id)]
    if restroom_kind(room_id) == "mens":
        settings = replace(settings, arrival_curve=MENS_ARRIVAL_CURVE)
    return settings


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
        # Task 06C-1: how long the NPC has been stuck, and on whom.
        self.blocked_s = 0.0
        self.blocked_by: object | None = None
        # 07A-2.1: how long it has been stuck in a jam of NPCs alone; time
        # spent behind someone the player holds up does not count.
        self.jammed_s = 0.0
        # 07C-1.1: seconds since the player last stopped it.
        self.since_player_s = math.inf
        # Passing through other NPCs to get out of a jam.
        self.passing_through = False
        self.pass_throughs = 0
        # Already asked the player to step aside this time.
        self.excused = False
        # Task 06C-3: a way round someone ahead, walked before the route.
        self.detour: list[Point] = []
        # Coming back from a way round: skip route points already passed.
        self.rejoining = False
        # Standing aside to let someone past (seconds left).
        self.giving_way_s = 0.0
        # How fast and where it moved last frame (for others to see).
        self.velocity = pygame.Vector2()

    @property
    def holds_door_open(self) -> bool:
        return self.stall is not None and self.phase in _HOLDING_DOOR

    def walk(
        self,
        dt: float,
        bodies: Bodies | None = None,
        *,
        may_detour: bool = True,
    ) -> bool:
        """Follow the waypoints; True once the last one is reached.

        With ``bodies`` the NPC does not walk into anyone: seeing someone
        in its way a few steps ahead, it goes around them if there is room
        (``may_detour``), and otherwise waits.
        """
        self._follow(self.waypoints, dt, bodies, may_detour=may_detour)
        return not self.waypoints

    def walk_to(
        self,
        point: Point,
        dt: float,
        bodies: Bodies | None = None,
        *,
        may_pass_through: bool = True,
        may_detour: bool = True,
    ) -> bool:
        """Walk towards one point; True once there.

        ``may_pass_through`` False: never get out of a jam by passing
        through NPCs, just wait (moving up in a line).
        """
        targets = [point]
        self._follow(
            targets,
            dt,
            bodies,
            may_pass_through=may_pass_through,
            may_detour=may_detour,
        )
        return not targets

    def _follow(
        self,
        targets: list[Point],
        dt: float,
        bodies: Bodies | None,
        *,
        may_pass_through: bool = True,
        may_detour: bool = True,
    ) -> None:
        npc = self.npc
        if self.giving_way_s > 0 and not self.detour:
            # Stepped aside: let them pass first.
            self.giving_way_s = max(0.0, self.giving_way_s - dt)
            return
        if self.rejoining:
            _drop_passed(targets, npc.position)
            self.rejoining = False
        if bodies is not None and may_detour:
            self._plan_detour(targets, bodies)
        elif not may_detour:
            self.detour.clear()
        self.since_player_s += dt
        start = npc.position.copy()
        previous = npc.rect
        saved = list(targets)
        saved_detour = list(self.detour)
        budget = npc.walk_speed * dt
        while budget > 0 and (self.detour or targets):
            points = self.detour if self.detour else targets
            budget = npc.walk_towards(points[0], budget)
            if npc.position == pygame.Vector2(points[0]):
                points.pop(0)
                if points is self.detour and not self.detour:
                    # Round them: back onto the route, past what is behind.
                    _drop_passed(targets, npc.position)
        if bodies is None or npc.position == start:
            return

        blocker = bodies.blocker(
            npc, npc.rect, previous, ignore_npcs=self.passing_through
        )
        off_route = bool(saved_detour) and bodies.blocked_by_map(npc.location, npc.rect)
        if blocker is None and not off_route:
            self._moved(bodies)
            return
        npc.position.update(start)
        targets[:] = saved
        self.detour[:] = saved_detour
        if off_route:
            self.detour.clear()
            self.rejoining = True
        if blocker is None:
            return
        # Behind someone waiting at the same door in the hallway: line up
        # instead of going through them.
        lining_up = is_hallway(npc.location) and _standing_on_the_way_to(
            bodies, blocker, saved[-1] if saved else tuple(npc.position)
        )
        if blocker is not self.blocked_by:
            self.blocked_s = 0.0
            self.jammed_s = 0.0
            self.excused = False
        self.blocked_s += dt
        self.blocked_by = blocker
        if blocker is PLAYER:
            self.since_player_s = 0.0
        if blocker is PLAYER or held_up_by_player(blocker, bodies):
            self.jammed_s = 0.0
        else:
            self.jammed_s += dt
        if self.detour and self.blocked_s >= REPLAN_AFTER_S:
            # The way round (or aside) filled up: think again.
            self.detour.clear()
            self.rejoining = True
            self.giving_way_s = 0.0
        if (
            may_detour
            and not self.detour
            and self.blocked_s >= GIVE_WAY_AFTER_S
            and self._gives_way_to(blocker, bodies)
        ):
            self._step_aside(blocker, saved[0] if saved else None, bodies)
        if (
            blocker is not PLAYER
            and may_pass_through
            and not lining_up
            and self.jammed_s >= PASS_THROUGH_AFTER_S
            and not self.passing_through
        ):
            self.passing_through = True
            self.pass_throughs += 1

    def _moved(self, bodies: Bodies) -> None:
        self.blocked_s = 0.0
        self.jammed_s = 0.0
        self.blocked_by = None
        self.excused = False
        if self.passing_through and not bodies.overlaps_npc(self.npc):
            self.passing_through = False

    def _gives_way_to(self, blocker: object, bodies: Bodies) -> bool:
        """Face to face with another NPC that is stuck on this one, the one
        with the smaller id steps aside (so exactly one of them does)."""
        if blocker is PLAYER:
            return False
        other = bodies.trip_of(blocker)
        return (
            other is not None
            and getattr(other, "blocked_by", None) is self.npc
            and self.npc.npc_id < blocker.npc_id
        )

    def _step_aside(
        self, blocker: object, target: Point | None, bodies: Bodies
    ) -> None:
        """Back off to a free spot off the other's way, then wait there."""
        if target is None:
            return
        npc = self.npc
        position = pygame.Vector2(npc.position)
        to_target = pygame.Vector2(target) - position
        if to_target.length_squared() == 0:
            return
        heading = to_target.normalize()
        right = pygame.Vector2(-heading.y, heading.x)
        other = pygame.Vector2(blocker.position)
        for back in (0, NPC.SIZE, 2 * NPC.SIZE, 3 * NPC.SIZE):
            for offset in DETOUR_OFFSETS:
                for side in (1, -1):
                    behind = position - heading * back
                    spot = behind + right * side * offset
                    # Clear of the line the other one walks along.
                    if abs((spot - other).dot(right)) < NPC.SIZE:
                        continue
                    # Straight back first, then aside.
                    path = [position, behind, spot] if back else [position, spot]
                    if bodies.path_clear(npc, path):
                        self.detour = [tuple(point) for point in path[1:]]
                        self.rejoining = True
                        self.giving_way_s = GIVE_WAY_HOLD_S
                        return

    def _plan_detour(self, targets: list[Point], bodies: Bodies) -> None:
        """Seeing someone in the way a few steps ahead, pick a way round.

        Someone coming the other way: both keep to their own right, so they
        never pick the same side. Someone standing or slower: whichever side
        has room, nearest first. Someone crossing, or waiting at the same
        door: no way round, wait for them.
        """
        npc = self.npc
        position = pygame.Vector2(npc.position)
        # Route points already reached (it stopped right on one) are done.
        while len(targets) > 1 and position.distance_to(targets[0]) < 1:
            targets.pop(0)
        if self.detour or not targets:
            return
        to_target = pygame.Vector2(targets[0]) - position
        distance = to_target.length()
        if distance < 1:
            return
        heading = to_target / distance
        right = pygame.Vector2(-heading.y, heading.x)
        found = bodies.ahead(npc, heading, min(LOOK_AHEAD, distance + NPC.SIZE))
        if found is None:
            return
        blocker, along, lateral = found
        if _standing_on_the_way_to(bodies, blocker, targets[-1]):
            return
        target_point = heading * distance
        # Standing where this NPC is going: nothing to go round. (A corner
        # on the way only counts if they stand right on it.)
        near = NPC.SIZE if len(targets) == 1 else NPC.SIZE / 2
        if (heading * along + right * lateral).distance_to(target_point) < near:
            return
        velocity = bodies.velocity_of(blocker)
        along_speed = velocity.dot(heading)
        if abs(velocity.dot(right)) > CROSSING_SPEED and along_speed > -CROSSING_SPEED:
            return
        if along_speed >= npc.walk_speed * 0.8:
            return
        if along_speed < -CROSSING_SPEED:
            # Coming the other way: keep right.
            order = [(1, offset) for offset in DETOUR_OFFSETS]
            order += [(-1, offset) for offset in DETOUR_OFFSETS]
        else:
            first = -1 if lateral > 2 else 1
            order = [
                (side, offset)
                for offset in DETOUR_OFFSETS
                for side in (first, -first)
            ]
        for side, offset in order:
            shift = right * (lateral + side * offset)
            beside = position + heading * max(0.0, along - NPC.SIZE) + shift
            past = position + heading * (along + NPC.SIZE + 4) + shift
            if bodies.path_clear(npc, [position, beside, past], ignore=blocker):
                self.detour = [tuple(beside), tuple(past)]
                return

class RestroomTraffic:
    """Runs the NPC trips to and from one restroom.

    Its NPCs come from the classrooms on the restroom's floor and walk that
    floor's hallway (07A-1: nobody changes floors yet).
    """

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
        self._hallway = hallway_id(floor_of(stall_manager.restroom_id))
        self._queues = {
            stall: StallQueue(stall) for stall in stall_manager.stalls.values()
        }
        self._player_position: Point | None = None
        self._player_notices: list[str] = []
        # Seconds since the bell (the traffic starts with the attempt).
        self._elapsed_s = 0.0
        self._next_arrival_s = self._draw_arrival_interval()
        # Who else is around (Task 06C-1); None while nobody collides.
        self._bodies: Bodies | None = None
        # Times an NPC had to pass through other NPCs (a jam), for checks.
        self.pass_throughs = 0

    @property
    def stall_manager(self) -> StallManager:
        return self._stall_manager

    @property
    def restroom_id(self) -> str:
        return self._stall_manager.restroom_id

    @property
    def hallway(self) -> str:
        """The hallway this restroom's NPCs walk."""
        return self._hallway

    @property
    def trips(self) -> tuple[NPCTrip, ...]:
        return tuple(self._trips)

    @property
    def npcs(self) -> frozenset[NPC]:
        """Every NPC on its way to, in, or back from this restroom."""
        return frozenset(trip.npc for trip in self._trips)

    @property
    def elapsed_s(self) -> float:
        """Seconds since the bell."""
        return self._elapsed_s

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

    def update(
        self,
        dt: float,
        is_reserved: StallFilter = lambda stall: False,
        bodies: Bodies | None = None,
    ) -> None:
        """Move every trip along and send a new NPC off when it is time.

        ``is_reserved`` marks stalls no NPC may take right now (for example
        the one the player is standing at). ``bodies`` tells who is in the
        way; without it NPCs walk through everyone.
        """
        if dt <= 0:
            return

        self._bodies = bodies
        for trip in list(self._trips):
            before = trip.pass_throughs
            position = pygame.Vector2(trip.npc.position)
            location = trip.npc.location
            self._advance(trip, dt, is_reserved)
            trip.velocity = (
                (trip.npc.position - position) / dt
                if trip.npc.location == location
                else pygame.Vector2()
            )
            self.pass_throughs += trip.pass_throughs - before
            self._ask_player_to_step_aside(trip)

        self._elapsed_s += dt
        self._next_arrival_s -= dt
        if self._next_arrival_s <= 0:
            self._set_off()
            self._next_arrival_s = self._draw_arrival_interval()

    def _ask_player_to_step_aside(self, trip: NPCTrip) -> None:
        """An NPC kept waiting by the player in this restroom says so, once."""
        if (
            trip.blocked_by is PLAYER
            and trip.blocked_s >= EXCUSE_AFTER_S
            and not trip.excused
            and trip.npc.location == self.restroom_id
        ):
            trip.excused = True
            self._player_notices.append(trip.npc.EXCUSE_LINE)

    def _place_if_free(self, trip: NPCTrip, location: str, point: Point) -> bool:
        """Step through a door to ``point``, unless someone stands there."""
        if self._bodies is not None and not self._bodies.is_free(
            location, _body_at(point)
        ):
            return False
        trip.npc.place(location, point)
        return True

    # --- Trip steps ---------------------------------------------------------

    def _advance(self, trip: NPCTrip, dt: float, is_reserved: StallFilter) -> None:
        npc = trip.npc
        phase = trip.phase

        bodies = self._bodies
        if phase is TripPhase.TO_STALL and self._must_wait_to_cross(trip):
            return
        if phase is TripPhase.TO_RESTROOM:
            if npc.location is None:
                self._step_out_of_classroom(trip)
            elif trip.walk(dt, bodies) and self._place_if_free(
                trip, self.restroom_id, RESTROOM_NPC_ENTRY
            ):
                self._head_for_a_stall(trip, is_reserved)
        elif phase is TripPhase.QUEUED:
            self._wait_in_line(trip, dt, is_reserved)
        elif phase is TripPhase.TO_STALL:
            assert trip.stall is not None
            if not self._still_worth_trying(trip, is_reserved):
                self._head_for_a_stall(trip, is_reserved)
                return
            if trip.walk(dt, bodies):
                self._reach_door(trip, is_reserved)
        elif phase is TripPhase.OPENING_DOOR:
            if self._door_ready(trip):
                assert trip.stall is not None
                trip.waypoints = [trip.stall.npc_use_point]
                trip.phase = TripPhase.ENTERING
        elif phase is TripPhase.ENTERING:
            # Through the doorway: no room to go round anyone.
            if trip.walk(dt, bodies, may_detour=False):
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
            if trip.walk(dt, bodies, may_detour=False):
                self._vacate(trip)
                self._head_for_exit(trip)
        elif phase is TripPhase.TO_EXIT:
            # Back in by the door met first on the way.
            class_x = classroom_door_x(trip.class_number, self._door_x)
            lane_y = _hallway_lane(self._door_x, class_x)
            out_y = _restroom_door_spot(_hallway_lane(class_x, self._door_x), coming_out=True)
            if trip.walk(dt, bodies) and self._place_if_free(
                trip, self._hallway, (self._door_x, out_y)
            ):
                trip.waypoints = _without_repeats([
                    (self._door_x, lane_y),
                    (class_x, lane_y),
                    (class_x, HALLWAY_NPC_DOOR_Y),
                ])
                trip.phase = TripPhase.TO_CLASSROOM
        elif phase is TripPhase.TO_CLASSROOM:
            if trip.walk(dt, bodies) or self._at_classroom_door(trip):
                npc.location = None
                self._trips.remove(trip)

    @staticmethod
    def _at_classroom_door(trip: NPCTrip) -> bool:
        """Held up right at its classroom door: close enough to go in (the
        doors are wide), instead of standing in front of whoever is there."""
        return (
            trip.blocked_s > 0
            and len(trip.waypoints) == 1
            and trip.npc.position.distance_to(trip.waypoints[0]) <= NPC.SIZE
        )

    def _set_off(self) -> NPCTrip:
        """A new NPC leaves a classroom for this restroom.

        It steps into the hallway as soon as nobody stands in the doorway;
        until then it is still in the classroom (no location).
        """
        trip = self._new_trip()
        trip.waypoints = self._route_from_classroom(
            classroom_door_x(trip.class_number, self._door_x)
        )
        self._step_out_of_classroom(trip)
        return trip

    def _route_from_classroom(self, class_x: int) -> list[Point]:
        lane_y = _hallway_lane(class_x, self._door_x)
        return _without_repeats([
            (class_x, lane_y),
            (self._door_x, lane_y),
            (self._door_x, _restroom_door_spot(lane_y, coming_out=False)),
        ])

    def _step_out_of_classroom(self, trip: NPCTrip) -> bool:
        """Out by the door nearer the restroom, or by the other one when
        someone stands in that doorway (07C-1); with both taken, stay in
        the classroom for now."""
        doors = sorted(
            classroom_doors_x(trip.class_number),
            key=lambda x: abs(x - self._door_x),
        )
        for class_x in doors:
            if self._place_if_free(trip, self._hallway, (class_x, HALLWAY_NPC_DOOR_Y)):
                trip.waypoints = self._route_from_classroom(class_x)
                return True
        return False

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
            trip.waypoints = self._route_to_door(trip, stall)
            trip.phase = TripPhase.TO_STALL
            return

        queue = self._shortest_queue(
            [stall for stall, look in looks.items() if look == "taken"]
        )
        if queue is None:
            # Every line is full: give up and go back.
            self._head_for_exit(trip)
            return
        index = queue.join(trip.npc, cut_in=trip.npc.decides_to_cut_in(self._rng))
        trip.queue = queue
        # Up the lane to just below the line, then along under it: the spot
        # itself is walked to from there, wherever it is by then.
        spot_x, y = queue.spot(index)
        below = y + STALL_QUEUE_APPROACH_OFFSET
        trip.waypoints = [*self._lane_route(trip, below), (spot_x, below)]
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
            trip.waypoints = self._route_to_door(trip, stall)
            trip.phase = TripPhase.TO_STALL
            if not self._must_wait_to_cross(trip):
                trip.walk(dt, self._bodies)
            return
        if trip.waypoints:
            # Still on the way to the line.
            trip.walk(dt, self._bodies)
            return
        # In line: move up as places come free, never round or through.
        trip.walk_to(
            queue.spot(index),
            dt,
            self._bodies,
            may_pass_through=False,
            may_detour=False,
        )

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
        trip.waypoints = RestroomTraffic._lane_route(trip, RESTROOM_NPC_EXIT[1])
        trip.phase = TripPhase.TO_EXIT

    # --- The lanes ------------------------------------------------------------

    @staticmethod
    def _lane_route(trip: NPCTrip, y: float) -> list[Point]:
        """Into the lane for the way to go (up the left one, down the right
        one) and along it to level ``y``."""
        x, here_y = trip.npc.position
        lane_x = RESTROOM_NPC_UP_X if y < here_y - 1 else RESTROOM_NPC_DOWN_X
        route = [(lane_x, y)]
        if abs(x - lane_x) > 0.5:
            route.insert(0, (lane_x, here_y))
        return _without_repeats(route)

    @staticmethod
    def _route_to_door(trip: NPCTrip, stall: Stall) -> list[Point]:
        """Along a lane to level with the stall door, then across to it."""
        _, y = stall.interaction_point
        return _without_repeats(
            [*RestroomTraffic._lane_route(trip, y), stall.interaction_point]
        )

    def _must_wait_to_cross(self, trip: NPCTrip) -> bool:
        """Someone about to step across to a stall door (it stands in the
        down lane) waits while anyone coming down that lane will pass it."""
        npc = trip.npc
        if (
            npc.location != self.restroom_id
            or len(trip.waypoints) != 1
            or abs(npc.position.x - RESTROOM_NPC_DOWN_X) <= RESTROOM_NPC_LANE_HALF_WIDTH
        ):
            return False
        door_x, door_y = trip.waypoints[0]
        if door_x != RESTROOM_NPC_DOWN_X or abs(door_y - npc.position.y) > 1:
            return False
        for other in self._trips:
            if other is trip or other.npc.location != self.restroom_id:
                continue
            other_x, other_y = other.npc.position
            if abs(other_x - RESTROOM_NPC_DOWN_X) > RESTROOM_NPC_LANE_HALF_WIDTH:
                continue
            coming_down = other.phase is TripPhase.STEPPING_OUT or any(
                y > other_y + 1 for _, y in other.waypoints
            )
            if coming_down and door_y - 3 * NPC.SIZE <= other_y < door_y + NPC.SIZE:
                return True
        return False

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
        if self._bodies is not None:
            self._bodies.include(npc)
        return trip

    def _pick_npc_type(self) -> type[NPC]:
        types = [npc_type for npc_type, _ in self._npc_types]
        weights = [weight for _, weight in self._npc_types]
        return self._rng.choices(types, weights)[0]

    def _draw_arrival_interval(self) -> float:
        low, high = self._settings.arrival_interval_s
        factor = self._settings.arrival_factor(self._elapsed_s)
        return self._rng.uniform(low, high) * factor
