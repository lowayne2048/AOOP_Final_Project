"""T1-1: a map's 3D scene in Panda3D, built from its MapData alone.

Every rect with heights is a box: walls from the floor to the ceiling,
partitions and stall doors at FP_PARTITION_HEIGHTS, fixtures, scenery and
steps at FP_FIXTURE_HEIGHTS (another floor's, map_data.Lifted, raised by
its lift); the floor and the ceiling are slabs over all of it. Static boxes
are merged by color (one node each); each stall door is a node of its own
(DoorView), placed from StallDoor.corners. Colors are the first-person
prototype's (no real materials in T1-1).
"""

from __future__ import annotations

from dataclasses import dataclass, field

from panda3d.core import NodePath

import fp_renderer
from map_data import FP_CEILING_HEIGHT, FP_FIXTURE_HEIGHTS, FP_PARTITION_HEIGHTS, MapData, RectData
from frontend3d.geometry import box_node
from frontend3d.world3d import PX_PER_M, box_corners, panel_placement
from render_geometry import _exit_face

# Drawing tricks of the Pygame renderer with no thing behind them.
NOT_THINGS = frozenset({"stair_edge", "ceiling_edge"})
# Not darkened by the light (daylight, the way out).
UNLIT = frozenset({"window", "open_sky", "exit", "sky"})
SLAB = 2.0  # px: the floor's and the ceiling's thickness
EXIT_DEPTH = 1.0  # px: the way out, a thin lit panel on the edge
FLOOR_COLOR = (150, 156, 150)
CEILING_COLOR = (150, 156, 164)
# T1-3: floors in a group of their own, tiled (TILE_M square tiles, grout
# lines between), the texture laid by world position (no texture
# coordinates in the boxes).
TILE_M = 0.3
TILE_PX = 64
GROUT_PX = 3
GROUT = 0.72  # how dark the grout is (the tile 1.0, times the floor's color)


@dataclass(frozen=True)
class Box:
    """One box of the scene, as built (what the tests check)."""

    kind: str
    rect: RectData
    low: float  # px over the floor
    high: float


@dataclass
class Scene3D:
    root: NodePath
    boxes: list[Box] = field(default_factory=list)
    groups: dict[str, NodePath] = field(default_factory=dict)  # by color name
    doors: dict[str, "DoorView"] = field(default_factory=dict)


def fixture_heights(kind: str) -> tuple[float, float]:
    return FP_FIXTURE_HEIGHTS.get(kind, (0, 30))  # as fp_renderer._heights


def _color(kind: str) -> tuple[int, int, int]:
    if kind in fp_renderer.WALL_COLORS:
        return fp_renderer.WALL_COLORS[kind]
    return fp_renderer.FIXTURE_COLORS.get(kind, fp_renderer.FIXTURE_COLOR)


def collect_boxes(data: MapData) -> list[Box]:
    """Every static box of a map (no stall doors)."""
    ceiling = FP_CEILING_HEIGHT if data.ceiling_height is None else data.ceiling_height
    boxes = []
    left, top, width, height = data.walkable_bounds
    xs = [left, left + width, *(r[0] for r in data.walls), *(r[0] + r[2] for r in data.walls)]
    ys = [top, top + height, *(r[1] for r in data.walls), *(r[1] + r[3] for r in data.walls)]
    whole = (min(xs), min(ys), max(xs) - min(xs), max(ys) - min(ys))
    boxes.append(Box("floor", whole, -SLAB, 0.0))
    if not data.open_sky:
        boxes.append(Box("ceiling", whole, ceiling, ceiling + SLAB))
    boxes += [Box("wall", rect, 0.0, ceiling) for rect in data.walls]
    boxes += [Box("partition", rect, *FP_PARTITION_HEIGHTS) for rect in data.partitions]
    boxes += [Box("sky", rect, 0.0, ceiling) for rect in data.sky]
    for thing in (*data.fixtures, *data.scenery, *data.steps):
        if thing.kind not in NOT_THINGS:
            boxes.append(Box(thing.kind, thing.rect, *fixture_heights(thing.kind)))
    for lifted in data.lifted:
        if lifted.kind not in NOT_THINGS:
            low, high = fixture_heights(lifted.kind)
            boxes.append(Box(lifted.kind, lifted.rect, low + lifted.lift, high + lifted.lift))
    for door in data.doors:
        face = _exit_face(door.rect, data.walkable_bounds)
        if face is None:
            continue
        (ax, ay), (bx, by) = face.a, face.b
        if ay == by:  # along x, on the top or bottom edge
            rect = (min(ax, bx), ay - EXIT_DEPTH / 2, abs(bx - ax), EXIT_DEPTH)
        else:
            rect = (ax - EXIT_DEPTH / 2, min(ay, by), EXIT_DEPTH, abs(by - ay))
        boxes.append(Box("exit", rect, 0.0, ceiling))
    return boxes


def _rgba(color: tuple[int, int, int]) -> tuple[float, float, float, float]:
    return (color[0] / 255, color[1] / 255, color[2] / 255, 1.0)


def group_of(kind: str) -> str:
    """Which merged group a box goes in: unlit, the floors (tiled), lit."""
    if kind in UNLIT:
        return "unlit"
    return "floor" if kind == "floor" else "lit"


_tiles = None


def tile_texture():
    """T1-3: one tile and the grout along two of its edges (repeated)."""
    global _tiles
    if _tiles is None:
        from panda3d.core import PNMImage, SamplerState, Texture

        image = PNMImage(TILE_PX, TILE_PX, 3)
        image.fill(1.0, 1.0, 1.0)
        for a in range(TILE_PX):
            for b in range(GROUT_PX):
                image.setXel(a, b, GROUT, GROUT, GROUT)
                image.setXel(b, a, GROUT, GROUT, GROUT)
        _tiles = Texture("tiles")
        _tiles.load(image)
        _tiles.setWrapU(SamplerState.WM_repeat)
        _tiles.setWrapV(SamplerState.WM_repeat)
        _tiles.setMinfilter(SamplerState.FT_linear_mipmap_linear)
        _tiles.setAnisotropicDegree(4)
    return _tiles


def lay_tiles(group: NodePath) -> None:
    """The tiles over everything under ``group``, by world position (x, y)."""
    from panda3d.core import TexGenAttrib, TextureStage

    stage = TextureStage.getDefault()
    group.setTexture(stage, tile_texture())
    group.setTexGen(stage, TexGenAttrib.MWorldPosition)
    group.setTexScale(stage, 1 / TILE_M, 1 / TILE_M)


def box_color(box: Box) -> tuple[int, int, int]:
    return {"floor": FLOOR_COLOR, "ceiling": CEILING_COLOR}.get(box.kind) or _color(box.kind)


def scene_from_boxes(boxes: list[Box], merge: bool = True, color=box_color, name: str = "map") -> Scene3D:
    """Static boxes under a new root (attach it to render), merged by light
    setting unless ``merge`` is False (one node each); ``color(box)`` gives
    each its color."""
    root = NodePath(name)
    scene = Scene3D(root, list(boxes))
    for box in scene.boxes:
        group_name = group_of(box.kind)
        group = scene.groups.get(group_name)
        if group is None:
            group = scene.groups[group_name] = root.attachNewNode(group_name)
            if group_name == "unlit":
                group.setLightOff(1)
            if group_name == "floor":
                lay_tiles(group)
            group.attachNewNode("boxes")  # merged below, under the group's light setting
        low, high = box_corners(box.rect, box.low, box.high)
        group.find("boxes").attachNewNode(box_node(box.kind, low, high, _rgba(color(box))))
    if merge:
        for group in scene.groups.values():
            group.find("boxes").flattenStrong()
    return scene


def build_scene(data: MapData, stall_manager=None, merge: bool = True) -> Scene3D:
    """The map's scene under a new root (attach it to render)."""
    scene = scene_from_boxes(collect_boxes(data), merge)
    root = scene.root
    if stall_manager is not None:
        doors = root.attachNewNode("doors")
        for stall_id, stall in stall_manager.stalls.items():
            scene.doors[stall_id] = DoorView(doors, stall.door)
    return scene


class DoorView:
    """A stall door's panel, where StallDoor says it is (``sync`` each frame),
    on a floor ``base`` px over the ground floor's (T1-2b)."""

    def __init__(self, parent: NodePath, door, base: float = 0.0) -> None:
        self.door = door
        self.base = base
        low, high = (h / PX_PER_M for h in FP_PARTITION_HEIGHTS)
        self.node = parent.attachNewNode("door")
        _, _, length, thickness = panel_placement(door.corners)
        panel = box_node(
            "door_panel",
            (-length / 2, -thickness / 2, low),
            (length / 2, thickness / 2, high),
            _rgba(fp_renderer.WALL_COLORS["door"]),
        )
        self.node.attachNewNode(panel)
        self.sync()

    def sync(self) -> None:
        middle, heading, _, _ = panel_placement(self.door.corners)
        self.node.setPos(middle[0], middle[1], middle[2] + self.base / PX_PER_M)
        self.node.setH(heading)
