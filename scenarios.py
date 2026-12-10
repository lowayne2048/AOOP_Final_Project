"""Fixed situations to watch the NPCs in (07T-2b).

A ``Scenario`` puts the player somewhere on the home floor (in a restroom
or the hallway) and NPCs in set places: in stalls, in lines, on their way
out or in. Background traffic is usually off, so only those NPCs are there,
and the seed is fixed, so each run is the same.

``python main.py --scenario NAME`` plays one with the developer tools on
(the player can still move); ``run_scenario`` runs one without a window,
the player standing still, and measures what happened, for
``tests/test_scenarios.py``. Scenarios with a ``known_issue`` (an item in
NOTES.md) are expected not to meet their expectations yet.
"""

from __future__ import annotations

import itertools
from collections import defaultdict
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Union

import pygame

from map_data import (
    HALLWAY_NPC_EASTBOUND_Y,
    HALLWAY_NPC_WESTBOUND_Y,
    HOME_FLOOR,
    MAPS,
    Point,
    classroom_door_x,
    hallway_id,
    hallway_restroom_door_x,
    restroom_id,
)
from npc import NPC
from npc_trip import NPCTrip, TripPhase
from restroom_layout import QueueLine

if TYPE_CHECKING:
    from restroom_traffic import RestroomTraffic
    from scenes import SceneManager

# Fixed frames, as in the developer tools and the tests.
FRAME_S = 1 / 60


# --- What a scenario places ----------------------------------------------------


@dataclass(frozen=True)
class InStall:
    """Someone using stall number ``stall`` (from 1), out after ``stay_s``."""

    stall: int
    stay_s: float


@dataclass(frozen=True)
class InLine:
    """``count`` people lined up for stall number ``stall``."""

    stall: int
    count: int


@dataclass(frozen=True)
class Leaving:
    """Someone at ``start`` in the restroom, walking out (and back to class)."""

    start: Point
    at_s: float = 0.0


@dataclass(frozen=True)
class Arriving:
    """Someone walking in at the restroom door after ``at_s`` seconds, then
    choosing a stall or a line as usual."""

    at_s: float = 0.0


@dataclass(frozen=True)
class Returning:
    """Someone just at the restroom exit after ``at_s`` seconds, walking
    back to class ``class_number`` (for hallway scenarios)."""

    class_number: int
    at_s: float = 0.0


Placed = Union[InStall, InLine, Leaving, Arriving, Returning]
# The ones that walk somewhere and must get there.
Walker = Union[Leaving, Arriving, Returning]


@dataclass(frozen=True)
class Expect:
    """What a run must show: at most this many frames with anyone
    overlapping, this many passes through others, nobody held up for longer
    than ``max_blocked_s`` at a time; and every walker where it was going
    by the end."""

    max_overlap_frames: int = 0
    max_pass_throughs: int = 0
    max_blocked_s: float = 5.0
    walkers_arrive: bool = True


@dataclass(frozen=True)
class Scenario:
    name: str
    description: str
    gender: str  # "male" or "female": the player and the restroom used
    player: Point  # the player's centre
    in_restroom: bool = True  # in that restroom, or else in the hallway
    seed: int = 1
    background: bool = False  # the usual NPC traffic on every floor
    npcs: tuple[Placed, ...] = ()
    duration_s: float = 30.0
    expect: Expect = field(default_factory=Expect)
    # An item in NOTES.md this scenario shows, not solved yet.
    known_issue: str | None = None

    @property
    def restroom_id(self) -> str:
        return restroom_id("mens" if self.gender == "male" else "womens", HOME_FLOOR)

    @property
    def location(self) -> str:
        """Where the player is."""
        return self.restroom_id if self.in_restroom else hallway_id(HOME_FLOOR)


# --- Places ----------------------------------------------------------------------


# R1d-2: the scenarios are set in the real restrooms, whose ways for NPCs
# are alike: two lanes running up the room, the lines running left.
_WAYS = MAPS[restroom_id("mens", HOME_FLOOR)].npc_layout
assert _WAYS is not None
_UP_X = _WAYS.up_lane.start[0]
_DOWN_X = _WAYS.down_lane.start[0]


def _line(kind: str, stall: int) -> QueueLine:
    line = MAPS[restroom_id(kind, HOME_FLOOR)].stalls[stall - 1].queue
    assert line is not None
    return line


def _line_y(kind: str, stall: int) -> float:
    """The level of a stall's door and line on the home floor."""
    stall_map = MAPS[restroom_id(kind, HOME_FLOOR)]
    return stall_map.stalls[stall - 1].interaction_point[1]


def _door_front(kind: str, stall: int) -> Point:
    return MAPS[restroom_id(kind, HOME_FLOOR)].stalls[stall - 1].interaction_point


# Between the two aisles, as low in front of a stall as still counts as its
# line.
_BETWEEN_AISLES_X = (_UP_X + _DOWN_X) / 2


def _between_aisles_below(kind: str, stall: int) -> Point:
    return (_BETWEEN_AISLES_X, _line_y(kind, stall) + _line(kind, stall).half_width)


# In the down aisle by the exit (where P3-11 was seen).
_BY_THE_EXIT = (_DOWN_X, _WAYS.exit[1] - 2 * NPC.SIZE + 4)

# The class the classroom-door scenario's NPC returns to, and the door it
# would go in by.
_RETURNING_CLASS = 2
_RETURNING_DOOR_X = classroom_door_x(_RETURNING_CLASS, hallway_restroom_door_x("mens"))
# The lane it comes along, by which way it walks.
_RETURNING_LANE_Y = (
    HALLWAY_NPC_EASTBOUND_Y
    if _RETURNING_DOOR_X > hallway_restroom_door_x("mens")
    else HALLWAY_NPC_WESTBOUND_Y
)

SCENARIOS: tuple[Scenario, ...] = (
    Scenario(
        name="line-entry-blocked",
        description="Men's: the player stands in the up aisle where the way below "
        "the last line leaves it; someone coming to join that line goes along "
        "above it instead (07B-3a).",
        gender="male",
        player=(_UP_X, _line_y("mens", 3) + _line("mens", 3).approach_offset),
        npcs=(
            InStall(1, 25), InStall(2, 25), InStall(3, 25),
            # Longer lines at the other two, so the newcomer picks stall 3.
            InLine(1, 1), InLine(2, 1),
            Arriving(0),
        ),
    ),
    Scenario(
        name="cross-long-line",
        description="Men's: three in line for stall 2, the player between the "
        "aisles in front of it; one comes down from above to leave, one goes "
        "up past it.",
        gender="male",
        player=(_BETWEEN_AISLES_X, _line_y("mens", 2)),
        npcs=(
            InStall(2, 40), InLine(2, 3),
            Leaving((
                _line("mens", 1).place(1)[0],
                _line_y("mens", 1) + 2 * _line("mens", 1).approach_offset,
            )),
            Arriving(1),
        ),
    ),
    Scenario(
        name="stall-door-front",
        description="Men's: the player stands at the door of stall 2, free, with "
        "two in line for it (as if just out of it): the head of the line waits "
        "for them (07B-3a.1); someone coming down goes round the line.",
        gender="male",
        player=_door_front("mens", 2),
        npcs=(
            InLine(2, 2),
            Leaving((_DOWN_X, _line_y("mens", 1) + NPC.SIZE), at_s=5),
        ),
    ),
    Scenario(
        name="between-aisles",
        description="Men's: the player between the aisles just below the last line "
        "(07B-3a.1): people going up and coming down go round behind it "
        "(07B-3a.2: one back from round it goes straight out, without holding "
        "up one just in; was P3-16).",
        gender="male",
        player=_between_aisles_below("mens", 3),
        npcs=(
            InStall(3, 60), InLine(3, 1),
            Arriving(0), Arriving(3),
            Leaving((_DOWN_X, _line_y("mens", 2) + 2 * NPC.SIZE)),
        ),
    ),
    Scenario(
        name="narrow-aisle-head-on",
        description="Men's: the player in the up aisle between two lines; someone "
        "going up takes the down aisle and meets someone coming down (P3-3).",
        gender="male",
        player=(_UP_X, (_line_y("mens", 2) + _line_y("mens", 3)) / 2),
        npcs=(
            InStall(2, 60), InStall(3, 60),
            Arriving(0),
            # Timed to come down past the player just as the other goes up.
            Leaving(
                (_DOWN_X, _line_y("mens", 2) - 3 * _line("mens", 2).approach_offset / 2),
                at_s=0.6,
            ),
        ),
        known_issue="P3-3",
    ),
    Scenario(
        name="exit-blocked",
        description="Men's: the player stands in the down aisle by the exit, right "
        "where someone beside them in the up aisle turns into it to go out: "
        "they leave by another part of the wide exit (07B-3a.2; was P3-11).",
        gender="male",
        player=_BY_THE_EXIT,
        npcs=(
            Leaving((_UP_X, _BY_THE_EXIT[1] + NPC.SIZE / 3)),
            Arriving(2),
        ),
    ),
    Scenario(
        name="womens-below-last-row",
        description="Women's: the player between the aisles below the last line, "
        "between it and the exit; someone just round that line (below its "
        "head) heads for the exit on the diagonal and sees them in time "
        "(07B-3a.2; was P3-14).",
        gender="female",
        player=_between_aisles_below("womens", 4),
        npcs=(
            InStall(4, 60), InLine(4, 1),
            Leaving((_line("womens", 4).head[0], _line_y("womens", 4) + _line("womens", 4).approach_offset)),
        ),
    ),
    Scenario(
        name="classroom-door",
        description="Hallway: the player stands on the lane right below a door of "
        "class 2, where someone walking back to that class would turn in; "
        "they go in by its other door (07C-1.2).",
        gender="male",
        in_restroom=False,
        player=(_RETURNING_DOOR_X, _RETURNING_LANE_Y),
        npcs=(Returning(_RETURNING_CLASS),),
        duration_s=40.0,
    ),
)

SCENARIOS_BY_NAME = {scenario.name: scenario for scenario in SCENARIOS}


# --- Playing one -------------------------------------------------------------------


class ScenarioRun:
    """Sets a scenario up at the start of an attempt and places the NPCs
    due later as time goes on; knows which NPCs it placed, for checks."""

    def __init__(self, scenario: Scenario, manager: SceneManager) -> None:
        self.scenario = scenario
        self._manager = manager
        self._pending: list[Placed] = []
        # Each walker placed, with its trip.
        self.walkers: list[tuple[Walker, NPCTrip]] = []

    @property
    def traffic(self) -> RestroomTraffic:
        return self._manager.traffic[self.scenario.restroom_id]

    def set_up(self) -> None:
        """Put the player in place and everything due at the start."""
        manager = self._manager
        scenario = self.scenario
        if not scenario.background:
            for traffic in manager.traffic.values():
                traffic.stop_arrivals()
        if scenario.in_restroom:
            manager.enter_restroom_directly(scenario.restroom_id)
        player = manager.player
        assert player is not None
        player.position.update(
            scenario.player[0] - player.rect.width / 2,
            scenario.player[1] - player.rect.height / 2,
        )
        self._pending = list(scenario.npcs)
        self.update(0.0)

    def update(self, elapsed_s: float) -> None:
        """Place what is due by ``elapsed_s``."""
        waiting = []
        for placed in self._pending:
            if getattr(placed, "at_s", 0.0) > elapsed_s or not self._place(placed):
                waiting.append(placed)
        self._pending = waiting

    def _place(self, placed: Placed) -> bool:
        traffic = self.traffic
        stalls = traffic.stall_manager.stalls
        if isinstance(placed, InStall):
            traffic.place_in_stall(stalls[self._stall_id(placed.stall)], placed.stay_s)
        elif isinstance(placed, InLine):
            traffic.place_in_line(stalls[self._stall_id(placed.stall)], placed.count)
        elif isinstance(placed, Leaving):
            self.walkers.append((placed, traffic.send_out_from(placed.start)))
        elif isinstance(placed, Returning):
            trip = traffic.send_out_from(_WAYS.exit, placed.class_number)
            self.walkers.append((placed, trip))
        else:
            trip = traffic.send_in()
            if trip is None:
                return False
            self.walkers.append((placed, trip))
        return True

    def _stall_id(self, number: int) -> str:
        return f"{self.scenario.restroom_id}-{number}"

    def unfinished(self) -> list[str]:
        """Walkers not where they were going (yet), and walkers still due."""
        traffic = self.traffic
        trips = set(traffic.trips)
        late = [f"{type(placed).__name__} not placed yet" for placed in self._pending
                if not isinstance(placed, (InStall, InLine))]
        return late + [
            f"{type(placed).__name__} {trip.npc.npc_id} still {trip.phase.name} "
            f"at {tuple(round(v) for v in trip.npc.position)}"
            for placed, trip in self.walkers
            if not _arrived(placed, trip, trip in trips, traffic.restroom_id)
        ]


def _arrived(placed: Walker, trip: NPCTrip, still_out: bool, restroom: str) -> bool:
    if not still_out:
        return True  # back in class
    if isinstance(placed, Returning):
        return False
    if isinstance(placed, Leaving):
        return trip.npc.location != restroom
    # Arriving: at a stall, or in its place in a line (or turned back, every
    # line being full).
    if trip.phase is TripPhase.QUEUED:
        return (
            not trip.waypoints
            and trip.queue is not None
            and trip.npc.position.distance_to(
                trip.queue.spot(trip.queue.position_of(trip.npc) or 0)
            ) < 1
        )
    return trip.phase not in (TripPhase.TO_RESTROOM, TripPhase.TO_STALL)


# --- Checking one -------------------------------------------------------------------


@dataclass
class ScenarioResult:
    overlap_frames: int = 0
    pass_throughs: int = 0
    max_blocked_s: float = 0.0
    unfinished: list[str] = field(default_factory=list)

    def problems(self, expect: Expect) -> list[str]:
        """What falls short of ``expect`` (nothing when it is met)."""
        problems = []
        if self.overlap_frames > expect.max_overlap_frames:
            problems.append(f"{self.overlap_frames} frames with someone overlapping")
        if self.pass_throughs > expect.max_pass_throughs:
            problems.append(f"{self.pass_throughs} passes through others")
        if self.max_blocked_s > expect.max_blocked_s:
            problems.append(f"someone held up for {self.max_blocked_s:.1f} s")
        if expect.walkers_arrive and self.unfinished:
            problems.extend(self.unfinished)
        return problems


def run_scenario(scenario: Scenario, *, seed: int | None = None) -> ScenarioResult:
    """Play ``scenario`` without a window, the player standing still."""
    from map_renderer import MapRenderer
    from scenes import SceneManager

    pygame.font.init()
    manager = SceneManager(
        MapRenderer(),
        rng_seed=scenario.seed if seed is None else seed,
        scenario=scenario,
    )
    manager.urgency_frozen = True
    manager.start_game(scenario.gender)
    run = manager.scenario_run
    assert run is not None and manager.player is not None
    no_keys: defaultdict[int, bool] = defaultdict(bool)
    result = ScenarioResult()
    for _ in range(round(scenario.duration_s / FRAME_S)):
        manager.update(FRAME_S, no_keys)
        if _anyone_overlapping(manager):
            result.overlap_frames += 1
        for traffic in manager.traffic.values():
            for trip in traffic.trips:
                result.max_blocked_s = max(result.max_blocked_s, trip.walker.blocked_s)
    result.pass_throughs = sum(t.pass_throughs for t in manager.traffic.values())
    result.unfinished = run.unfinished()
    return result


def _anyone_overlapping(manager: SceneManager) -> bool:
    npcs = [npc for npc in manager.all_npcs() if npc.location is not None]
    player = manager.player
    where = manager.player_location()
    if player is not None and any(
        npc.location == where and npc.rect.colliderect(player.rect) for npc in npcs
    ):
        return True
    return any(
        a.location == b.location and a.rect.colliderect(b.rect)
        for a, b in itertools.combinations(npcs, 2)
    )
