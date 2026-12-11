"""T1-2a: the game's state, as it is, in the 3D view (read only).

Each frame: the camera at the player's eyes (the scene's fp_camera), every
stall door where StallDoor has it, each NPC on screen a column on its body's
rect (people come in T1-3). The static scene is built once for each restroom
the player is in (scene3d.build_scene); on the big map (FloorScene) the
whole building, every floor's doors (T1-2b).
"""

from __future__ import annotations

from proto3d.camera3d import place_camera
from proto3d.geometry import box_node
from proto3d.building3d import build_building
from proto3d.scene3d import DoorView, build_scene
from proto3d.world3d import PX_PER_M, floor_height, to_world

NPC_HEIGHT = 85.0  # px: 1.7 m, a column for now (T1-3: people)


class View3D:
    def __init__(self, render, camera, manager) -> None:
        self.render = render
        self.camera = camera
        self.manager = manager
        self.scene = None  # scene3d.Scene3D of the restroom on screen
        self.built_for = None  # the game scene it was built for
        self.npcs: dict[str, object] = {}  # npc_id -> NodePath
        self.npc_root = render.attachNewNode("npcs")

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

    def sync(self) -> None:
        scene = self.game_scene()
        if scene is not self.built_for:
            self._rebuild(scene)
        if scene is None:
            return
        for door in self.scene.doors.values():
            door.sync()
        self._sync_npcs(scene)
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
        if scene is None:
            return
        if isinstance(scene, FloorScene):
            # T1-2b: the whole building once (a change of floor changes
            # nothing here), every floor's stall doors at its height.
            self.scene = build_building(scene.plans)
            doors = self.scene.root.attachNewNode("doors")
            for floor, game_map in sorted(scene.maps.items()):
                for stall_id, stall in game_map.stall_manager.stalls.items():
                    self.scene.doors[f"{floor}:{stall_id}"] = DoorView(doors, stall.door, floor_height(floor))
        else:
            self.scene = build_scene(scene.game_map.data, scene.game_map.stall_manager)
        self.scene.root.reparentTo(self.render)

    def shown_npcs(self, scene) -> list:
        """Who the restroom shows (as RestroomScene.render: those in plain
        sight, and whoever shares the player's stall)."""
        restroom_id = scene.stall_manager.restroom_id
        npcs = self.manager.visible_npcs(restroom_id)
        own = scene.current_stall()
        if own is not None and own.occupant is not None and own.occupant.location == restroom_id and own.occupant not in npcs:
            npcs.append(own.occupant)
        return npcs

    def _sync_npcs(self, scene) -> None:
        shown = {npc.npc_id: npc for npc in self.shown_npcs(scene)}
        for npc_id, node in self.npcs.items():
            if npc_id not in shown:
                node.hide()
        base = self.base_height(scene)
        for npc_id, npc in shown.items():
            node = self.npcs.get(npc_id)
            if node is None:
                from map_renderer import NPC_COLORS

                color = NPC_COLORS[npc.gender]  # as on the map
                rgba = (color[0] / 255, color[1] / 255, color[2] / 255, 1.0)
                node = self.npc_root.attachNewNode(box_node(f"npc-{npc_id}", (0, 0, 0), (1, 1, 1), rgba))
                self.npcs[npc_id] = node
            x, y, width, height = npc.rect
            node.setPos(*to_world(x, y + height, base))
            node.setScale(width / PX_PER_M, height / PX_PER_M, NPC_HEIGHT / PX_PER_M)
            node.show()
