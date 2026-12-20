"""T1-2a: the game's state, as it is, in the 3D view (read only).

Each frame: the camera at the player's eyes (the scene's fp_camera), every
stall door where StallDoor has it, each NPC on screen a person standing on
its body (looks3d, figure3d; people3d: facing as the game has it), and the circles on the
floor where the player may line up (as the top-down map's). The static
scene is built once a game: the whole building of the big map
(FloorScene), every floor's doors (T1-2b).

M4-3: of the NPCs only those the player can see are drawn and move their
limbs (sight3d), on the other floors too: through a staircase's opening
whoever is near the stairs.
"""

from __future__ import annotations

import gc
import itertools
import math
from time import perf_counter

import pygame
from panda3d.core import OmniBoundingVolume

from frontend3d.building3d import build_building, building_steps, stairwell_openings
from frontend3d.camera3d import place_camera
from frontend3d.campus3d import FOOT
from frontend3d.desks3d import Desks
from floor_stairs import stair_height
from frontend3d.figure3d import Figure
from frontend3d.geometry import disc_node, run_steps
from frontend3d.looks3d import look_of
from frontend3d.motion3d import Motion, strike
from frontend3d.people3d import Facing, person_heading, stall_seat, waiting_way
from frontend3d.restroom3d import StallDoorView, kind_of
from frontend3d.sight3d import Sight, in_view
from frontend3d.world3d import PX_PER_M, floor_height, to_world
from campus_sight import SIGHT_PX
from map_data import campus_id
from outings import Stage

SPOT_COLOR = (1.0, 1.0, 1.0, 0.55)  # glowing white (as the top-down view drew it)
SPOT_GLOW = (1.0, 1.0, 1.0, 0.2)
SPOT_GLOW_PX = 5
SPOT_LIFT_PX = 0.4  # over the floor's top
SHOW_ALL_FRAMES = 3
MAKING_S = 0.002  # a frame's time for making the NPCs on their way here
BUILD_FRAME_S = 0.012  # G2: a frame's time for building the building ahead (build_ahead)
WARM_PIECE_GEOMS = 10  # B7: a piece with more is put in a part a frame (_warm)
# M5-3c (the user): those out on the campus are drawn only this near.
CAMPUS_SIGHT_PX = SIGHT_PX  # (M5-4a: as far as the simulation takes anyone out there to be seen)


class View3D:
    def __init__(self, render, camera, manager) -> None:
        self.render = render
        self.camera = camera
        self.manager = manager
        self.scene = None  # scene3d.Scene3D of the restroom on screen
        self.built_for = None  # the game scene it was built for
        self._building: tuple = ()  # M5-3b: which building self.scene is
        self._all_shown = 0  # frames more that everything is drawn (_rebuild)
        self.npcs: dict[str, object] = {}  # npc_id -> NodePath (a person)
        self.facings: dict[str, Facing] = {}
        self.figures: dict[str, Figure] = {}  # what each looks like
        self.motions: dict[str, Motion] = {}  # how each moves (motion3d)
        self._whose: dict[str, object] = {}  # npc_id -> its NPC (a new game uses the ids again)
        # M5-4f: the other buildings' pupils (strangers: any of their gender
        # will do) share figures, those of the ones gone in made over to the next.
        self._strangers: set[str] = set()  # npc_ids
        self._spare: dict[str, list[Figure]] = {}  # gender -> figures
        self._to_freeze = False  # M5-4f: after the first frame of a game (gc.freeze)
        self._pending = None  # G2: the building being built ahead (prepare)
        self._pieces: list = []  # B7: (piece, its parts) of it yet to be put in (_warm)
        self._walls: dict[int, list[pygame.Rect]] = {}  # each floor's, of the scene on screen
        self._openings: list = []  # of the staircases, between the floors
        self._slabs: dict = {}  # M5-4a: how far each floor's floor reaches (above the ground floor)
        self.npc_root = render.attachNewNode("npcs")
        self.desks = Desks(render.attachNewNode("desks"))  # M4-4
        self.spots: list = []  # NodePaths, reused
        self.spot_root = render.attachNewNode("player spots")
        self.spot_root.setLightOff(1)
        self.spot_root.setTransparency(1)  # TransparencyAttrib.M_alpha
        self.spot_root.setDepthWrite(False)
        self.spot_root.setBin("transparent", 0)

    def game_scene(self):
        """The restroom on screen (None: not a restroom, no 3D of it yet)."""
        from floor_scene import PlayScene

        scene = self.manager.current_scene
        return scene if isinstance(scene, PlayScene) else None

    def base_height(self, scene) -> float:
        """How high the scene's floor is (px; a floor of the big map is at
        its own height: T1-2b)."""
        floor = getattr(scene, "floor", None)
        return floor_height(floor) if isinstance(floor, int) else 0.0

    def prepare(self) -> None:
        """G2: the building built ahead, from the cover on, a few pieces each
        frame (``build_ahead``; a thread of its own crashed Panda3D with a
        window); ``sync`` takes it when the game comes to it."""
        from floor_plan import MAP_FLOORS, floor_plan

        if self.scene is not None or self._pending is not None:
            return
        plans = {floor: floor_plan(floor) for floor in MAP_FLOORS}
        self._pending = {
            "building": tuple((floor, plan.location_id) for floor, plan in sorted(plans.items())),
            "steps": building_steps(plans),
            "scene": None,
        }

    def build_ahead(self, budget_s: float = BUILD_FRAME_S) -> None:
        """G2: pieces of the building being built ahead, for up to about
        ``budget_s`` (one at least), if there is one being built."""
        until = perf_counter() + budget_s
        pending = self._pending
        if pending is not None and pending["scene"] is None:
            try:
                while True:
                    next(pending["steps"])
                    if perf_counter() >= until:
                        return
            except StopIteration as done:
                pending["scene"] = done.value
        self._seat_ahead(until)

    def _seated(self):
        """B7: the pupils who sit when the game is taken up (Desks.sync)."""
        for ways in self.manager.school.floor_ways.values():
            yield from ways.seated.values()

    def _waits_for_seated(self, scene) -> bool:
        """B7: whether the game ``scene`` is yet to be taken up behind the
        loading photos (their figures being made ahead first)."""
        from scenes import GameState

        return scene is not None and scene is not self.built_for and self.manager.state is GameState.LOADING

    def _seat_ahead(self, until: float) -> None:
        """B7: until ``until``, the figures of those who sit when the game
        is taken up, a step at a time: made all at once there, they held
        that frame up 1.8 s."""
        if not self._waits_for_seated(self.game_scene()):
            return
        for npc in self._seated():
            figure = self.desks.figure(npc)
            while figure.node is None:
                if perf_counter() >= until:
                    return
                figure.step()

    def _warm(self) -> bool:
        """B7: behind the loading photos, the building put in the scene a
        piece a frame, each drawn whichever way the camera looks: drawn
        whole for the first time in the frame the game is taken up, it held
        that frame up 0.75 s (its shaders made, its corners sent to the
        graphics card). The one kept from the game before only put back.
        True once it is all in (or there is nothing to wait for)."""
        if not self._waits_for_seated(self.game_scene()):
            return True
        if self._pending is None:
            if self.scene is not None and not self.scene.root.hasParent():
                self.scene.root.reparentTo(self.render)
            return True
        root = self._pending["scene"].root
        if not root.hasParent():
            root.reparentTo(self.render)
            root.node().setBounds(OmniBoundingVolume())
            root.node().setFinal(True)
            self._pieces = []
            for child in root.getChildren():
                child.stash()
                # (the campus: its own pieces, one a frame too)
                many = child.findAllMatches("**/+GeomNode").getNumPaths() > WARM_PIECE_GEOMS
                self._pieces.append((child, list(child.getChildren()) if many else []))
            return False
        return self._warm_piece()

    def _warm_piece(self) -> bool:
        """B7: the next piece put back (in the order they were in)."""
        while self._pieces:
            piece, parts = self._pieces[0]
            if piece.isStashed():
                piece.unstash()
                for part in parts:
                    part.stash()
                return False
            if parts:
                parts.pop(0).unstash()
                return False
            self._pieces.pop(0)
        return True

    def seated_made(self) -> bool:
        """B7: whether the figures of those who sit are made (``_seat_ahead``)."""
        return not self._waits_for_seated(self.game_scene()) or all(
            self.desks.figure(npc).node is not None for npc in self._seated()
        )

    def ready(self) -> bool:
        """G2: whether the game's building is built (and taken up by now)."""
        return self.scene is not None and self.built_for is not None and self.built_for is self.game_scene()

    def sync(self, dt: float = 0.0) -> None:
        scene = self.game_scene()
        if scene is not self.built_for:
            if scene is not None and self._pending is not None and self._pending["scene"] is None:
                return  # G2: still being built (build_ahead); nothing to draw yet
            if not self._warm() or not self.seated_made():
                return  # B7: behind the photos, still being drawn a piece at a time, or those who sit made
            self._rebuild(scene)
        if scene is None:
            return
        if self._all_shown > 0:
            self._all_shown -= 1
            if self._all_shown == 0:
                self.scene.root.node().setFinal(False)
                self.scene.root.node().clearBounds()
        for door in self.scene.doors.values():
            door.sync()
        camera = scene.fp_camera()
        x, y = camera.position
        eye = self.base_height(scene) + camera.eye_height
        place_camera(self.camera, x, y, eye, camera.yaw_deg, camera.pitch_deg)
        self._sync_npcs(scene, dt)
        self._sync_spots(scene)
        if self._to_freeze:  # M5-4f: what there is by now is not looked through again
            self._to_freeze = False
            gc.collect()
            gc.freeze()

    def _rebuild(self, scene) -> None:
        from floor_scene import FloorScene

        # M5-3b: the same building again (the next break, another attempt;
        # B7: the next game, too): only its stall doors are new (building it
        # takes seconds).
        same = scene is not None and self.scene is not None and _building_of(scene) == self._building
        if scene is None and self.scene is not None:
            self.scene.root.detachNode()  # B7: kept, out of sight, for the next game
        elif self.scene is not None and not same:
            self.scene.root.removeNode()
            self.scene = None
        left, self.built_for = self.built_for, scene
        gc.unfreeze()  # (what is gone of the last game may go)
        self._to_freeze = True
        if same or left is None:  # (the same people sit down at once; Desks.sync drops the rest)
            self.desks.fresh = True  # (B7: from the start screen: those made ahead are this game's)
        else:
            self.desks.clear()
        self._walls, self._openings, self._slabs = {}, [], {}
        if scene is None:
            self._all_shown = 0
            return
        assert isinstance(scene, FloorScene)  # RF-2b: the only kind there is
        for floor, plan in scene.plans.items():
            self._walls[floor] = [pygame.Rect(wall) for wall in plan.map.walls]
        self._openings = stairwell_openings(scene.plan)
        ground = min(scene.plans)
        self._slabs = {floor: plan.map.walkable_bounds for floor, plan in scene.plans.items() if floor != ground}
        if same:
            self.scene.root.find("doors").removeNode()
            self.scene.doors.clear()
        else:
            self._all_shown = 0
            # T1-2b: the whole building once (a change of floor changes
            # nothing here), every floor's stall doors at its height; G2:
            # built ahead (prepare), if it was.
            pending, self._pending = self._pending, None
            while not self._warm_piece():  # (B7: all of it back, if it was being put in)
                pass
            if pending is not None and pending["building"] == _building_of(scene):
                self.scene = pending["scene"] or run_steps(pending["steps"])
            else:
                self.scene = build_building(scene.plans)
            self._building = _building_of(scene)
        doors = self.scene.root.attachNewNode("doors")
        for floor, game_map in sorted(scene.maps.items()):
            for stall_id, stall in game_map.stall_manager.stalls.items():
                self.scene.doors[f"{floor}:{stall_id}"] = StallDoorView(
                    doors, stall, floor_height(floor), kind_of(stall_id)
                )
        if same:
            if not self.scene.root.hasParent():  # B7: back from the start screen
                self.scene.root.reparentTo(self.render)
            return
        self.scene.root.reparentTo(self.render)
        # M1c-2: all of it drawn at once for a few frames, whichever way the
        # player looks: what a card does for a thing the first time it is
        # seen held the game up later, at a turn of the head.
        root = self.scene.root.node()
        root.setBounds(OmniBoundingVolume())
        root.setFinal(True)
        self._all_shown = SHOW_ALL_FRAMES

    def npcs_about(self, scene) -> dict:
        """Who might be seen, and on which floor: those in plain sight of
        someone there (SceneManager.visible_npcs) and whoever shares the
        player's stall, on every floor."""
        here = scene.floor
        # (A whole floor each, its restrooms too: SceneManager.space_of.)
        places = {floor: plan.location_id for floor, plan in scene.plans.items()}
        npcs = {npc: floor for floor, place in places.items() for npc in self.manager.school.visible_npcs(place)}
        own = scene.current_stall()
        if own is not None and own.occupant is not None and scene.is_here(own.occupant):
            npcs.setdefault(own.occupant, here)
        return npcs

    def shown_npcs(self, scene) -> dict:
        """M4-3: those of them the player can see, as the camera is now."""
        seen = self.sight(scene)
        x, y = scene.fp_camera().position[:2]
        campus = campus_id()
        return {
            npc: floor
            for npc, floor in self.npcs_about(scene).items()
            if (npc.location != campus or math.hypot(npc.position.x - x, npc.position.y - y) <= CAMPUS_SIGHT_PX)
            and seen(tuple(npc.position), floor, self.on_stairs(scene, npc, floor))
        }

    def on_stairs(self, scene, npc, floor: int) -> float:
        """M5-1: how far over its floor's floor ``npc`` stands (px); M5-3c:
        out on the campus, on its ground (campus3d.FOOT)."""
        if npc.location == campus_id():
            return FOOT * PX_PER_M
        plans = getattr(scene, "plans", None)
        return 0.0 if plans is None else stair_height(plans[floor], *npc.position)

    def sight(self, scene):
        """``seen(point, floor)``: whether the player sees anyone there."""
        camera = scene.fp_camera()
        sight = Sight(camera.position, self.base_height(scene) + camera.eye_height, self._walls, self._openings, self._slabs)
        found = self.camera.find("**/+Camera")
        # (No window, as in tests: whichever way it looks.)
        seen = in_view(self.camera, found.node().getLens(), self.render) if found else lambda x, y, base: True
        return lambda point, floor, up=0.0: seen(*point, floor_height(floor) + up) and sight.sees(point, floor)

    def walkers(self) -> dict:
        """Each NPC's walker (how it moves: NPCWalker.velocity, .faces);
        M5-3c: those going out too."""
        return self.manager.school.walkers()

    def seats(self) -> dict:
        """Whoever sits, or is to sit down: on what, facing which way."""
        found = {trip.npc: stall_seat(trip) for traffic in self.manager.school.traffic.values() for trip in traffic.trips}
        return {npc: seat for npc, seat in found.items() if seat is not None}

    def waiting(self) -> dict:
        """B1: whoever waits in line for a stall: how (people3d.Waiting)."""
        found = {
            trip.npc: waiting_way(trip, room_id)
            for room_id, traffic in self.manager.school.traffic.items()
            for trip in traffic.trips
        }
        return {npc: way for npc, way in found.items() if way is not None}

    def _sync_npcs(self, scene, dt: float) -> None:
        from scenes import GameState

        shown = self.shown_npcs(scene)
        walkers = self.walkers()
        seats = self.seats()
        waiting = self.waiting()
        still = getattr(self.manager, "state", GameState.PLAYING) is not GameState.PLAYING  # caught in their stride
        floor_ways = self.manager.school.floor_ways
        rising = self.manager.school.getting_up()
        if floor_ways:
            made = {npc: self.figures.get(npc_id) for npc_id, npc in self._whose.items()}
            out = {npc.looks_like for npc in (*walkers, *rising)} | set(self._pupils())
            self.desks.sync(floor_ways, 0.0 if still else dt, self.sight(scene), made.get, out)
        outings = self.manager.school.outings
        strangers = set(outings.others_out()) if outings is not None else set()
        self._forget_the_gone({npc.npc_id: npc for npc in (*walkers, *shown)})
        for npc, walker in walkers.items():
            if npc in shown:
                continue
            node = self.npcs.get(npc.npc_id)
            if node is not None and not node.isHidden():
                node.hide()
            if npc.location is not None:  # which way it stands when it comes into sight
                self._facing(npc).update(npc, walker, math.inf, seats[npc][1] if npc in seats else None, waiting.get(npc))
        for npc, floor in shown.items():
            npc_id = npc.npc_id
            node = self.npcs.get(npc_id)
            if node is None:
                node = self.npc_root.attachNewNode(f"npc-{npc_id}")
                node.hide()
                self._figure(npc, npc in strangers).finish().reparentTo(node)
                self.npcs[npc_id] = node
                self.motions[npc_id] = Motion(str(npc.gender), npc_id)
            walker = walkers.get(npc)
            seat, out = seats.get(npc, (None, None))
            facing = self._facing(npc)
            yaw = facing.update(npc, walker, dt, out, waiting.get(npc))
            x, y, width, height = npc.rect  # its exact middle (a body may be 25 px wide)
            figure, motion = self.figures[npc_id], self.motions[npc_id]
            place = ((x + width / 2) / PX_PER_M, (y + height / 2) / PX_PER_M)
            if npc in rising:
                facing.target = facing.shown = self.desks.place_rising(node, npc, motion, rising[npc][0], floor, rising[npc][1])
                motion.last = place
                node.show()
                continue
            if node.isHidden():
                velocity = getattr(walker, "velocity", None) or (0.0, 0.0)
                motion.take_up(place, (velocity[0] / PX_PER_M, velocity[1] / PX_PER_M), dt, seat)
                node.show()
            if not facing.turned:
                seat = None  # round first, then down
            strike(figure, motion.update(place, 0.0 if still else dt, figure.lift, getattr(walker, "faces", None) is not None, seat))
            node.setH(person_heading(yaw))
            up = self.on_stairs(scene, npc, floor)
            node.setPos(*to_world(x + width / 2, y + height / 2, floor_height(floor) + up))
            if motion.back:
                node.setPos(node, 0, -motion.back, 0)
        self._make_ahead(scene)

    def _facing(self, npc) -> Facing:
        facing = self.facings.get(npc.npc_id)
        if facing is None:
            facing = self.facings[npc.npc_id] = Facing()
            self._whose.setdefault(npc.npc_id, npc)
        return facing

    def _figure(self, npc, stranger: bool = False) -> Figure:
        """What this NPC looks like: being made, or finished; a ``stranger``
        one that another had (M5-4f), if there is one."""
        if npc.looks_like is not None:
            figure = self.figures[npc.npc_id] = self.desks.figure(npc.looks_like)
            self._whose[npc.npc_id] = npc
            return figure
        figure = self.figures.get(npc.npc_id)
        if figure is None:
            spare = self._spare.get(str(npc.gender)) if stranger else None
            if spare:
                figure = spare.pop()
            else:
                shoulders, depth = npc.body if npc.body is not None else npc.rect.size
                figure = Figure(look_of(npc), shoulders / PX_PER_M, depth / PX_PER_M, at_once=False)
            self.figures[npc.npc_id], self._whose[npc.npc_id] = figure, npc
            if stranger:
                self._strangers.add(npc.npc_id)
        return figure

    def _make_ahead(self, scene) -> None:
        """A little each frame, whoever is on the way to a restroom (this
        floor's first), so that nobody has to be made whole in the frame
        they walk in; M5-3e, and the other buildings' pupils out. M5-4f:
        those out of this building (the nearest first), then those yet to
        set off (the first first). (Not every pupil ahead: about 1 to 2.5 MB
        each, 630 of them.)"""
        until = perf_counter() + MAKING_S
        school = self.manager.school
        traffics = scene.traffics()
        traffics += [traffic for traffic in school.traffic.values() if traffic not in traffics]
        npcs = [(trip.npc, False) for traffic in traffics for trip in traffic.trips]
        outings = school.outings
        if outings is not None:
            x, y = scene.fp_camera().position[:2]

            def nearest(npc):
                return math.hypot(npc.position.x - x, npc.position.y - y)

            out = [npc for npc in outings.npcs() if npc.looks_like is not None]
            npcs += [(npc, False) for npc in sorted(out, key=nearest)]
            npcs += [(npc, True) for npc in sorted(outings.others_out(), key=nearest)]  # M5-3e
        figures = itertools.chain(
            (self._figure(npc, stranger) for npc, stranger in npcs), (self.desks.figure(pupil) for pupil in self._pupils())
        )
        for figure in figures:
            while figure.node is None:
                figure.step()
                if perf_counter() >= until:
                    return

    def _pupils(self):
        """M5-4f: those yet to set off this break, the first first."""
        outings = self.manager.school.outings
        if outings is not None:
            waiting = [outing for outing in outings.outings if outing.stage is Stage.WAITING]
            yield from (outing.pupil for outing in sorted(waiting, key=lambda outing: outing.set_off_s))

    def _forget_the_gone(self, present: dict) -> None:
        """Whoever is back in class (or of the game before) is not kept."""
        for npc_id in [npc_id for npc_id, npc in self._whose.items() if present.get(npc_id) is not npc]:
            node = self.npcs.pop(npc_id, None)
            figure = self.figures.get(npc_id)
            if node is not None:
                if figure is not None and figure.node is not None and figure.node.getParent() == node:
                    figure.node.detachNode()  # (at its desk by now, it may be)
                node.removeNode()
            self.facings.pop(npc_id, None)
            self.motions.pop(npc_id, None)
            figure = self.figures.pop(npc_id, None)
            if npc_id in self._strangers:  # M5-4f: for another of them
                self._strangers.discard(npc_id)
                if figure is not None:
                    if figure.node is not None:
                        figure.node.detachNode()
                    self._spare.setdefault(figure.look.gender, []).append(figure)
            del self._whose[npc_id]

    def player_spots(self, scene) -> list:
        """Where the circles glow (the restroom's traffic, as its render)."""
        return [spot for traffic in scene.traffics() for spot in traffic.player_spots()]

    def _sync_spots(self, scene) -> None:
        from stall_lines import PLAYER_SPOT_RADIUS

        spots = self.player_spots(scene)
        while len(self.spots) < len(spots):
            spot = self.spot_root.attachNewNode("spot")
            radius = PLAYER_SPOT_RADIUS / PX_PER_M
            spot.attachNewNode(disc_node("glow", radius + SPOT_GLOW_PX / PX_PER_M, SPOT_GLOW)).setZ(0.001)
            spot.attachNewNode(disc_node("circle", radius, SPOT_COLOR)).setZ(0.002)
            self.spots.append(spot)
        base = self.base_height(scene) + SPOT_LIFT_PX
        for index, node in enumerate(self.spots):
            if index < len(spots):
                node.setPos(*to_world(*spots[index], base))
                node.show()
            else:
                node.hide()


def _building_of(scene) -> tuple:
    """M5-3b: which building a scene is of (its floors' plans)."""
    return tuple((floor, plan.location_id) for floor, plan in sorted(scene.plans.items()))
