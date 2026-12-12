"""T1-2a: the game's state, as it is, in the 3D view (read only).

Each frame: the camera at the player's eyes (the scene's fp_camera), every
stall door where StallDoor has it, each NPC on screen a person standing on
its body (T1-3, people3d: facing as the game has it), and the circles on the
floor where the player may line up (as the top-down map's). The static
scene is built once for each restroom the player is in
(scene3d.build_scene); on the big map (FloorScene) the whole building,
every floor's doors (T1-2b).
"""

from __future__ import annotations

from panda3d.core import OmniBoundingVolume

from frontend3d.building3d import build_building
from frontend3d.camera3d import place_camera
from frontend3d.geometry import disc_node
from frontend3d.people3d import Facing, build_person, person_heading
from frontend3d.restroom3d import StallDoorView, build_restroom_scene, kind_of
from frontend3d.scene3d import build_scene
from frontend3d.world3d import PX_PER_M, floor_height, to_world

SPOT_COLOR = (1.0, 1.0, 1.0, 0.55)  # map_renderer.draw_player_spot: glowing white
SPOT_GLOW = (1.0, 1.0, 1.0, 0.2)
SPOT_GLOW_PX = 5
SPOT_LIFT_PX = 0.4  # over the floor's top
SHOW_ALL_FRAMES = 3


class View3D:
    def __init__(self, render, camera, manager) -> None:
        self.render = render
        self.camera = camera
        self.manager = manager
        self.scene = None  # scene3d.Scene3D of the restroom on screen
        self.built_for = None  # the game scene it was built for
        self._all_shown = 0  # frames more that everything is drawn (_rebuild)
        self.npcs: dict[str, object] = {}  # npc_id -> NodePath (a person)
        self.facings: dict[str, Facing] = {}
        self.npc_root = render.attachNewNode("npcs")
        self.spots: list = []  # NodePaths, reused
        self.spot_root = render.attachNewNode("player spots")
        self.spot_root.setLightOff(1)
        self.spot_root.setTransparency(1)  # TransparencyAttrib.M_alpha
        self.spot_root.setDepthWrite(False)
        self.spot_root.setBin("transparent", 0)

    def game_scene(self):
        """The restroom on screen (None: not a restroom, no 3D of it yet)."""
        from scenes import RestroomScene

        scene = self.manager.current_scene
        return scene if isinstance(scene, RestroomScene) else None

    def base_height(self, scene) -> float:
        """How high the scene's floor is (px; a floor of the big map is at
        its own height: T1-2b)."""
        floor = getattr(scene, "floor", None)
        return floor_height(floor) if isinstance(floor, int) else 0.0

    def sync(self, dt: float = 0.0) -> None:
        scene = self.game_scene()
        if scene is not self.built_for:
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
        self._sync_npcs(scene, dt)
        self._sync_spots(scene)
        camera = scene.fp_camera()
        x, y = camera.position
        eye = self.base_height(scene) + camera.eye_height
        place_camera(self.camera, x, y, eye, camera.yaw_deg, camera.pitch_deg)

    def _rebuild(self, scene) -> None:
        from scenes import FloorScene

        if self.scene is not None:
            self.scene.root.removeNode()
            self.scene = None
        self.built_for = scene
        self._all_shown = 0
        if scene is None:
            return
        if isinstance(scene, FloorScene):
            # T1-2b: the whole building once (a change of floor changes
            # nothing here), every floor's stall doors at its height.
            self.scene = build_building(scene.plans)
            doors = self.scene.root.attachNewNode("doors")
            for floor, game_map in sorted(scene.maps.items()):
                for stall_id, stall in game_map.stall_manager.stalls.items():
                    self.scene.doors[f"{floor}:{stall_id}"] = StallDoorView(
                        doors, stall, floor_height(floor), kind_of(stall_id)
                    )
        elif self._is_v5(scene):  # M1c-4
            self.scene = build_restroom_scene(
                scene.game_map.data, scene.game_map.stall_manager, self.manager.layout.room
            )
        else:
            self.scene = build_scene(scene.game_map.data, scene.game_map.stall_manager)
        self.scene.root.reparentTo(self.render)
        # M1c-2: all of it drawn at once for a few frames, whichever way the
        # player looks: what a card does for a thing the first time it is
        # seen held the game up later, at a turn of the head.
        root = self.scene.root.node()
        root.setBounds(OmniBoundingVolume())
        root.setFinal(True)
        self._all_shown = SHOW_ALL_FRAMES

    def _is_v5(self, scene) -> bool:
        """The layout that is kept (V1 to V4 stay boxes)."""
        layout = self.manager.layout
        return layout is not None and layout.name == "V5" and scene.game_map.data is layout.map

    def shown_npcs(self, scene) -> list:
        """Who the restroom shows (as RestroomScene.render: those in plain
        sight, and whoever shares the player's stall)."""
        restroom_id = scene.stall_manager.restroom_id
        npcs = self.manager.visible_npcs(restroom_id)
        own = scene.current_stall()
        if own is not None and own.occupant is not None and own.occupant.location == restroom_id and own.occupant not in npcs:
            npcs.append(own.occupant)
        return npcs

    def walkers(self) -> dict:
        """Each NPC's walker (how it moves: NPCWalker.velocity, .faces)."""
        return {trip.npc: trip.walker for traffic in self.manager.traffic.values() for trip in traffic.trips}

    def _sync_npcs(self, scene, dt: float) -> None:
        shown = {npc.npc_id: npc for npc in self.shown_npcs(scene)}
        for npc_id, node in self.npcs.items():
            if npc_id not in shown:
                node.hide()
        base = self.base_height(scene)
        walkers = self.walkers() if shown else {}
        for npc_id, npc in shown.items():
            node = self.npcs.get(npc_id)
            if node is None:
                shoulders, depth = npc.body if npc.body is not None else npc.rect.size
                node = self.npc_root.attachNewNode(f"npc-{npc_id}")
                build_person(npc.gender, shoulders / PX_PER_M, depth / PX_PER_M).reparentTo(node)
                self.npcs[npc_id] = node
                self.facings[npc_id] = Facing()
            yaw = self.facings[npc_id].update(npc, walkers.get(npc), dt)
            x, y, width, height = npc.rect  # its exact middle (a body may be 25 px wide)
            node.setPos(*to_world(x + width / 2, y + height / 2, base))
            node.setH(person_heading(yaw))
            node.show()

    def player_spots(self, scene) -> list:
        """Where the circles glow (the restroom's traffic, as its render)."""
        traffic = self.manager.traffic.get(scene.stall_manager.restroom_id)
        return list(traffic.player_spots()) if traffic is not None else []

    def _sync_spots(self, scene) -> None:
        from tail_join_traffic import PLAYER_SPOT_RADIUS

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
