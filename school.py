"""The school's restrooms and the NPCs who use them (RF-4a: from SceneManager).

Every restroom of the big map has its stalls (``stall_managers``), its NPC
traffic (``traffic``) and its walls and doors for collisions; every floor
has its classrooms and who sits in them (``floor_ways``). A floor is one
map, so a hallway and the restrooms off it are parts of one place
(``space_of``): everyone there is in everyone's way (M4-1).

``School`` keeps all of it running, the restrooms off screen too, and
answers who is where. The player is SceneManager's: what of them the school
needs (where they are, whether they see a seat) comes with each call, or as
the ``sees`` callback given when it is made.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from functools import partial
from random import Random

import pygame

from class_roster import ClassRoster, Whereabouts, class_rosters
from classroom_ways import FloorGround, FloorWays
from campus_sight import CampusSight, Eye
from collision import Bodies
from floor_journey import DoorTurns, FloorJourney
from floor_plan import FloorPlan
from game_map import GameMap, update_stall_doors
from layout_prototypes import BODIES as LAYOUT_BODIES
from layout_prototypes import SPEED_SCALE as LAYOUT_SPEED_SCALE
from gender import Gender
from map_data import FLOORS, HOME_FLOOR, RESTROOM_KINDS, Point, campus_id, floor_of, hallway_id, restroom_id, restroom_kind
from outings import Outings
from traffic_settings import BREAK_LENGTH_S
from npc import NPC
from npc_walker import NPCWalker
from restroom_choice import RestroomMemory
from restroom_traffic import RestroomTraffic, StallFilter
from routing_walker import SearchBudget
from stall import Stall
from stall_events import StallEvents
from stall_manager import StallManager
from traffic_settings import traffic_settings


def _no_stall_reserved(stall: Stall) -> bool:
    return False


def _own_random(rng: Random) -> Random:
    """Other random numbers for this game, the game's left as they are."""
    peek = Random()
    peek.setstate(rng.getstate())
    return Random(f"own {peek.random()}")


# M5-4b: within this of a staircase (px) everyone is worked out in full, on
# every floor (who comes down or up to the player's floor comes apart).
NEAR_STAIRS_PX = 3 * 50


class School:
    """Every restroom of the big map, its NPCs and who is where."""

    def __init__(self, sees: Callable[[int, Point], bool], eye: Callable[[], Eye] | None = None) -> None:
        # M4-2: whether the player sees someone standing somewhere on a floor.
        self._sees = sees
        # M5-4a: where the player is and looks (None, as in tests: the
        # campus is worked out in full, as if all of it were seen).
        self._eye = eye
        self._near_stairs: list[pygame.Rect] = []
        self.stall_managers: dict[str, StallManager] = {}
        self.traffic: dict[str, RestroomTraffic] = {}
        # Collision maps of restrooms not on screen, to settle their doors.
        self._restroom_game_maps: dict[str, GameMap] = {}
        # M4-1: on the big map, the floor each hallway and restroom is on
        # (one map, where everyone is in everyone's way).
        self._spaces: dict[str, str] = {}
        # M4-4: each floor's classrooms and who sits there (the big map).
        self.floor_ways: dict[int, FloorWays] = {}
        # M4-2: what is in the way in each floor's hallway and classrooms.
        self._grounds: dict[str, FloorGround] = {}
        # B3-1: which stalls are out of use (None: none, as in tests).
        self.stall_events: StallEvents | None = None
        # M5-3c: the pupils out of the building this break (None: nobody
        # goes out, as before).
        self.outings: Outings | None = None
        # M5-3c: the A* searches every restroom of the school shares a frame.
        self.searches = SearchBudget()

    def clear(self) -> None:
        """Nobody anywhere (a new attempt, another character)."""
        self.outings = None
        self.stall_managers.clear()
        self.traffic.clear()
        self._restroom_game_maps.clear()
        self._spaces.clear()
        self._grounds.clear()

    def start(
        self,
        plans: Mapping[int, FloorPlan],
        maps: Mapping[int, GameMap],
        rng: Random,
        home_class: int | None,
        rosters: Mapping[int, Mapping[int, ClassRoster]] | None = None,
        *,
        break_length_s: float = BREAK_LENGTH_S,
        going_out: bool = True,
    ) -> None:
        """M4-1: the NPCs of every restroom of the big map, each floor one
        place (the home floor first). ``rng`` is the game's: each restroom
        draws its own seed from it, in that order. ``home_class``: the
        player's class, where their classmates sit. M5-2a: every class has
        its pupils (``FloorWays.rosters``), from random numbers of the
        game's own (theirs drawn as before). M5-3b: ``rosters``, those of
        the break before (``rosters()``): the same people, at their desks
        again. M5-3c: ``going_out``, some of every class go out of the
        building (outings), the break ``break_length_s`` long."""
        self.floor_ways = {}
        # M5-4b: the stairs and the hallway before them (as everywhere).
        reach = NEAR_STAIRS_PX
        self._near_stairs = [pygame.Rect(rect).inflate(2 * reach, 2 * reach) for rect in plans[min(FLOORS)].stairwells]
        own = _own_random(rng)
        turns_of: dict[int, DoorTurns] = {}
        for floor in (HOME_FLOOR, *(floor for floor in FLOORS if floor != HOME_FLOOR)):
            plan = plans[floor]
            stalls = maps[floor].stall_manager
            assert stalls is not None
            self.stall_managers[plan.location_id] = stalls
            self._restroom_game_maps[plan.location_id] = maps[floor]
            self._spaces[hallway_id(floor)] = plan.location_id
            ways = FloorWays(plan, partial(self._sees, floor))
            self.floor_ways[floor] = ways
            if rosters is None:
                ways.rosters = class_rosters(ways.classrooms, floor, Random(f"class {own.random()}"), LAYOUT_BODIES)
            else:
                ways.rosters = dict(rosters[floor])
                for roster in ways.rosters.values():
                    roster.reset()
            if floor == HOME_FLOOR and home_class is not None:
                ways.home = home_class
                roster = ways.rosters[home_class]
                ways.seated = {seat: roster.members[seat] for seat in roster.seats(Whereabouts.AT_DESK)}
            turns = turns_of[floor] = DoorTurns(ways.gates)
            self._grounds[hallway_id(floor)] = ways.ground
            rooms = {room.room_id: room for room in plan.npc_restrooms}
            for kind in RESTROOM_KINDS:
                room = rooms[restroom_id(kind, floor)]
                part = stalls.only(room.room_id, room.map.gender)
                layout = room.map.npc_layout
                assert layout is not None
                journey = FloorJourney(room, ways=ways, turns=turns)
                traffic = RestroomTraffic(
                    part,
                    Random(rng.randrange(2**32)),
                    traffic_settings(room.room_id),
                    layout=layout,
                    bodies=LAYOUT_BODIES,
                    speed_scale=LAYOUT_SPEED_SCALE,
                    outside=journey,
                )
                traffic.router.budget = self.searches  # M5-3c
                if self.stall_events is not None:  # B3-1: before anyone is in them
                    self.stall_events.set_up(room.room_id, part.stalls.values())
                    traffic.on_used = self.stall_events.used
                traffic.populate_initial()
                for trip in traffic.trips:  # M5-2a: someone of a class
                    journey.here_at_the_bell(trip)
                self.traffic[room.room_id] = traffic
                self._restroom_game_maps[room.room_id] = GameMap(room.map, part)
                self._spaces[room.room_id] = plan.location_id
        # M5-1: who may walk on to which floor's.
        grounds = {floor: ways.ground for floor, ways in self.floor_ways.items()}
        journeys = {room_id: traffic.outside for room_id, traffic in self.traffic.items()}
        memory = RestroomMemory()  # M5-2c-2: what each pupil saw, wherever
        for room_id, journey in journeys.items():
            assert isinstance(journey, FloorJourney)
            journey.other_grounds = grounds
            journey.memory = memory
            journey.other_floors = {
                floor: journeys[restroom_id(restroom_kind(room_id), floor)]
                for floor in FLOORS
                if floor != floor_of(room_id)
            }
        if going_out:
            self._go_out(plans, turns_of, Random(f"outings {own.random()}"), home_class, break_length_s)

    def _go_out(
        self,
        plans: Mapping[int, FloorPlan],
        turns: Mapping[int, DoorTurns],
        random: Random,
        home_class: int | None,
        break_length_s: float,
    ) -> None:
        """M5-3c: who goes out of the building this break."""

        def restroom_of(gender: Gender, floor: int) -> RestroomTraffic:
            return self.traffic[restroom_id("mens" if gender is Gender.MALE else "womens", floor)]

        routers = {floor: self.traffic[restroom_id("mens", floor)].router for floor in self.floor_ways}
        sight = None if self._eye is None else CampusSight(
            self._eye, {floor: plan.map.walls for floor, plan in plans.items()}
        )
        outings = self.outings = Outings(
            self.floor_ways, turns, routers, restroom_of, self._sees, random, LAYOUT_BODIES,
            break_length_s, plans[min(FLOORS)].stairwells, sight,
        )
        outings.plan(home_class)
        outings.plan_others()  # M5-3e
        self._spaces[campus_id()] = campus_id()
        for traffic in self.traffic.values():
            journey = traffic.outside
            assert isinstance(journey, FloorJourney)
            journey.going_out = outings.after_restroom

    def rosters(self) -> dict[int, dict[int, ClassRoster]]:
        """M5-3b: every floor's classes (for the next break)."""
        return {floor: ways.rosters for floor, ways in self.floor_ways.items()}

    def space_of(self, location: str | None) -> str | None:
        """M4-1: the place ``location`` is part of: its floor on the big
        map, otherwise itself."""
        return self._spaces.get(location, location)  # type: ignore[arg-type]

    def traffic_at(self, location: str | None) -> list[RestroomTraffic]:
        """M4-1: the traffic of every restroom at ``location``: the one it
        is, or both on a floor of the big map."""
        return [
            traffic
            for restroom, traffic in self.traffic.items()
            if location in (restroom, self.space_of(restroom))
        ]

    def update(
        self,
        dt: float,
        *,
        shown: StallManager | None,
        bodies: Callable[[], Bodies],
        player_at: Point | None,
        player_reserves: StallFilter,
    ) -> None:
        """Keep every restroom running, including the ones not on screen.

        ``shown``: the stalls on screen (their doors the scene updates, the
        player among the obstacles); ``bodies``: who is in the way, asked
        once the other doors have moved; ``player_at``: where the player
        stands; ``player_reserves``: the stalls they hold where they are."""
        if dt <= 0:
            return
        for restroom_id_, stall_manager in self.stall_managers.items():
            if stall_manager is not shown:
                # Here only NPCs can be in the way.
                game_map = self._restroom_game_map(restroom_id_)
                update_stall_doors(game_map, dt, self.npc_door_context(restroom_id_))
        self.searches.new_frame()
        everyone = bodies()
        for restroom_id_, traffic in self.traffic.items():
            player_here = shown is not None and shown.restroom_id == self.space_of(restroom_id_)
            traffic.update_player(player_at if player_here else None)
            reserved = player_reserves if player_here else _no_stall_reserved
            traffic.update(dt, reserved, everyone)
        if self.outings is not None:
            self.outings.update(dt, everyone)

    def npc_door_context(
        self,
        restroom_id: str,
    ) -> tuple[list[pygame.Rect], set[Stall]]:
        """NPC bodies in a restroom, and the stall doors NPCs hold open."""
        rects: list[pygame.Rect] = []
        held: set[Stall] = set()
        for traffic in self.traffic_at(restroom_id):
            rects += traffic.restroom_rects()
            held |= traffic.doors_held_open()
        return rects, held

    def take_cut_ahead(self) -> list[NPC]:
        """G4-8: who cut in ahead of the player in any line since last asked."""
        return [npc for traffic in self.traffic.values() for npc in traffic.take_cut_ahead()]

    def take_player_notices(self, restroom_id: str) -> list[str]:
        """Things NPCs did to the player in a restroom since last asked."""
        return [
            notice
            for traffic in self.traffic_at(restroom_id)
            for notice in traffic.take_player_notices()
        ]

    def all_npcs(self) -> list[NPC]:
        npcs = [npc for traffic in self.traffic.values() for npc in traffic.npcs]
        return npcs if self.outings is None else npcs + self.outings.npcs()

    def npcs_at(self, location: str) -> list[NPC]:
        """Everyone at ``location``'s place; M5-3c: on the ground floor, those
        out on the campus too (the player walks out among them)."""
        place = self.space_of(location)
        places = {place}
        if place is not None and place == self.space_of(hallway_id(min(FLOORS))):
            places.add(campus_id())
        return [npc for npc in self.all_npcs() if self.space_of(npc.location) in places]

    def walkers(self) -> dict[NPC, object]:
        """M5-3c: how everyone walking is walking (the view's)."""
        found: dict[NPC, object] = {trip.npc: trip.walker for traffic in self.traffic.values() for trip in traffic.trips}
        if self.outings is not None:
            found.update(self.outings.walkers())
        return found

    def getting_up(self) -> dict[NPC, object]:
        """Who is getting up from their desk, from which, for how long."""
        found = {npc: at for traffic in self.traffic.values() for npc, at in traffic.outside.getting_up().items()}
        if self.outings is not None:
            found.update(self.outings.getting_up())
        return found

    def npc_rects(self, location: str) -> list[pygame.Rect]:
        """Bodies of every NPC at ``location`` (the player cannot walk
        through them)."""
        return [npc.rect for npc in self.npcs_at(location)]

    def bodies(
        self,
        player_location: str | None,
        player_rect: Callable[[], pygame.Rect] | None,
        player_still_s: float,
    ) -> Bodies:
        """Who is where this frame, the player too (``player_rect``: theirs
        as it is when asked; None: no player)."""
        walkers: dict[NPC, NPCWalker | None] = {
            trip.npc: trip.walker
            for traffic in self.traffic.values()
            for trip in traffic.trips
        }
        if self.outings is not None:  # M5-3c (out on the campus: a place of its own)
            walkers.update(self.outings.walkers())  # type: ignore[arg-type]
        maps: dict[str, GameMap | FloorGround] = {}
        for restroom_id_ in self.traffic:
            maps[restroom_id_] = self._restroom_game_map(restroom_id_)
        for part in self._spaces:
            if part in self._grounds:  # M4-1: the hallways of the big map
                maps[part] = self._grounds[part]
        return Bodies(
            walkers.keys(),
            player_location,
            player_rect,
            walkers.get,
            maps,
            player_still_s=player_still_s,
            spaces=self._spaces,
            mates_of=None if self.outings is None else self.outings.mates_of(),
            indexed=True,  # (made anew every frame)
            near_stairs=self._near_stairs,
        )

    def _restroom_game_map(self, restroom_id: str) -> GameMap:
        """The restroom's walls, fixtures and stall doors (one per restroom,
        shared with the off-screen door updates)."""
        return self._restroom_game_maps[restroom_id]

    def visible_npcs(self, location: str) -> list[NPC]:
        places = [location, *(part for part, whole in self._spaces.items() if whole == location)]
        found = [
            npc
            for traffic in self.traffic.values()
            for place in places
            for npc in traffic.visible_npcs(place)
        ]
        if self.outings is not None:  # M5-3c: the campus is seen with the ground floor
            if location == self.space_of(hallway_id(min(FLOORS))):
                places.append(campus_id())
            found += [npc for npc in self.outings.npcs() if npc.location in places]
        return found
