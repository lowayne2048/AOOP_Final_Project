"""T1-1: the pieces a 3D scene in Panda3D is built of (building3d builds
the big map's from them; RF-2b: a single map's scene, build_scene, is gone).

Every rect with heights is a box (Box); static boxes are merged by color
(scene_from_boxes, one node each); each stall door is a node of its own
(DoorView), placed from StallDoor.corners, its panel at FP_PARTITION_HEIGHTS.
The floors' tiles, the planters' bricks, the terrazzo. Colors: colors3d.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from panda3d.core import NodePath

from map_data import FP_FIXTURE_HEIGHTS, FP_FIXTURE_RISES, FP_PARTITION_HEIGHTS, RectData
from frontend3d.colors3d import CEILING_COLOR, FIXTURE_COLOR, FIXTURE_COLORS, FLOOR_COLOR, WALL_COLORS
from frontend3d.geometry import box_node, run_steps
from frontend3d.world3d import PX_PER_M, box_corners, panel_placement, to_world

# Not darkened by the light (daylight, the way out).
UNLIT = frozenset({"window", "exit", "sky"})
# T1-3: floors in a group of their own, tiled (TILE_M square tiles, grout
# lines between), the texture laid by world position (no texture
# coordinates in the boxes).
BOXES_PER_STEP = 200  # B7: a piece of scene_steps
TILE_M = 0.3
TILE_PX = 64
GROUT_PX = 3
GROUT = 0.84  # how dark the grout is (the tile 1.0, times the floor's color)
# M1c-1: a planter's bricks, laid the same way on its sides: two courses in
# the texture, the second half a brick on. Times the color of the mortar.
BRICK_M = (0.22, 0.073)  # with its mortar
BRICKS_PX = (64, 48)
MORTAR_PX = 3
BRICK = (0.76, 0.48, 0.40)


@dataclass(frozen=True)
class Box:
    """One box of the scene, as built (what the tests check)."""

    kind: str
    rect: RectData
    low: float  # px over the floor
    high: float
    # M2b-2: how much higher its far end (the smaller map y) is, (bottom,
    # top); ``low`` and ``high`` are its near end's.
    rises: tuple[float, float] = (0.0, 0.0)


@dataclass
class Scene3D:
    root: NodePath
    boxes: list[Box] = field(default_factory=list)
    groups: dict[str, NodePath] = field(default_factory=dict)  # by color name
    doors: dict[str, "DoorView"] = field(default_factory=dict)


def fixture_heights(kind: str) -> tuple[float, float]:
    return FP_FIXTURE_HEIGHTS.get(kind, (0, 30))


def fixture_rises(kind: str) -> tuple[float, float]:
    return FP_FIXTURE_RISES.get(kind, (0.0, 0.0))


def _color(kind: str) -> tuple[int, int, int]:
    if kind in WALL_COLORS:
        return WALL_COLORS[kind]
    return FIXTURE_COLORS.get(kind, FIXTURE_COLOR)


def _rgba(color: tuple[int, int, int]) -> tuple[float, float, float, float]:
    return (color[0] / 255, color[1] / 255, color[2] / 255, 1.0)


_terrazzo = None
TERRAZZO_PX, TERRAZZO_M = 256, 0.6  # a tile of it
CHIPS = 900  # of stone, in a tile


def terrazzo_texture():
    """M1c-5: pale grey ground smooth, chips of stone all over it, a fine
    joint along two of its edges."""
    global _terrazzo
    if _terrazzo is None:
        from random import Random

        from panda3d.core import PNMImage, SamplerState, Texture

        random = Random("terrazzo")
        size = TERRAZZO_PX
        image = PNMImage(size, size, 3)
        image.fill(0.97, 0.97, 0.97)
        for _ in range(CHIPS):
            x, y, shade = random.randrange(size), random.randrange(size), random.choice((0.80, 0.86, 0.91, 1.0))
            warm = random.choice((0.0, 0.0, 0.03))
            for dx in range(random.randint(1, 3)):
                for dy in range(random.randint(1, 3)):
                    image.setXel((x + dx) % size, (y + dy) % size, shade, shade - warm, shade - 2 * warm)
        for a in range(size):
            for b in range(2):
                image.setXel(a, b, 0.80, 0.80, 0.80)
                image.setXel(b, a, 0.80, 0.80, 0.80)
        _terrazzo = Texture("terrazzo")
        _terrazzo.load(image)
        _terrazzo.setWrapU(SamplerState.WM_repeat)
        _terrazzo.setWrapV(SamplerState.WM_repeat)
        _terrazzo.setMinfilter(SamplerState.FT_linear_mipmap_linear)
        _terrazzo.setAnisotropicDegree(8)
    return _terrazzo


def lay_terrazzo(group: NodePath) -> None:
    """M1c-5: by world position: flat and up the front of a step."""
    from panda3d.core import LMatrix4, TexGenAttrib, TextureStage, TransformState

    stage = TextureStage.getDefault()
    group.setTexture(stage, terrazzo_texture())
    group.setTexGen(stage, TexGenAttrib.MWorldPosition)
    each = 1 / TERRAZZO_M
    group.setTexTransform(stage, TransformState.makeMat(LMatrix4(each, 0, 0, 0, 0, each, 0, 0, 0, each, 0, 0, 0, 0, 0, 1)))


def group_of(kind: str) -> str:
    """Which merged group a box goes in: unlit, the floors (tiled), bricks, lit."""
    if kind in UNLIT:
        return "unlit"
    if kind == "planter":
        return "brick"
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


WALL_TILE_M = 0.25  # M1c-4: a restroom's walls


def lay_wall_tiles(group: NodePath) -> None:
    """M1c-4: the tiles over upright faces under ``group``: along the wall
    (x or y, whichever way it runs) and up."""
    from panda3d.core import LMatrix4, TexGenAttrib, TextureStage, TransformState

    stage = TextureStage.getDefault()
    group.setTexture(stage, tile_texture())
    group.setTexGen(stage, TexGenAttrib.MWorldPosition)
    each = 1 / WALL_TILE_M
    group.setTexTransform(stage, TransformState.makeMat(LMatrix4(each, 0, 0, 0, each, 0, 0, 0, 0, each, 0, 0, 0, 0, 0, 1)))


_bricks: dict = {}


def brick_texture(brick=BRICK):
    """Bricks of the color ``brick`` (times the mortar's), one texture each.
    M1c-6g: the campus wall's are orange-red."""
    if brick not in _bricks:
        from panda3d.core import PNMImage, SamplerState, Texture

        width, height = BRICKS_PX
        course = height // 2
        image = PNMImage(width, height, 3)
        image.fill(1.0, 1.0, 1.0)
        for py in range(height):
            for px in range(width):
                along = (px + (width // 2 if py >= course else 0)) % width
                if along >= MORTAR_PX and py % course >= MORTAR_PX:
                    image.setXel(px, py, *brick)
        texture = Texture("bricks")
        texture.load(image)
        texture.setWrapU(SamplerState.WM_repeat)
        texture.setWrapV(SamplerState.WM_repeat)
        texture.setMinfilter(SamplerState.FT_linear_mipmap_linear)
        texture.setAnisotropicDegree(4)
        _bricks[brick] = texture
    return _bricks[brick]


def lay_bricks(group: NodePath, brick=BRICK) -> None:
    """The bricks over everything under ``group``, by world position: along
    the wall (x or y, whichever way it runs) and up."""
    from panda3d.core import LMatrix4, TexGenAttrib, TextureStage, TransformState

    stage = TextureStage.getDefault()
    group.setTexture(stage, brick_texture(brick))
    group.setTexGen(stage, TexGenAttrib.MWorldPosition)
    along, up = 1 / BRICK_M[0], 1 / (2 * BRICK_M[1])
    # (u, v) of (x, y, z, 1): a row for each.
    matrix = LMatrix4(along, 0, 0, 0, along, 0, 0, 0, 0, up, 0, 0, 0, 0, 0, 1)
    group.setTexTransform(stage, TransformState.makeMat(matrix))


def box_color(box: Box) -> tuple[int, int, int]:
    return {"floor": FLOOR_COLOR, "ceiling": CEILING_COLOR}.get(box.kind) or _color(box.kind)


def scene_from_boxes(
    boxes: list[Box], merge: bool = True, color=box_color, name: str = "map", group_for=None, sides=None
) -> Scene3D:
    """Static boxes under a new root (attach it to render), merged by light
    setting unless ``merge`` is False (one node each); ``color(box)`` gives
    each its color. M1c-5: ``group_for(box)``: its group, if not its kind's;
    ``sides(box)``: the faces with a color of their own (geometry.box_node)."""
    return run_steps(scene_steps(boxes, merge, color, name, group_for, sides))


def scene_steps(boxes: list[Box], merge: bool = True, color=box_color, name: str = "map", group_for=None, sides=None):
    """B7: ``scene_from_boxes`` a piece at a time (a generator: it yields
    every BOXES_PER_STEP boxes and after each group is merged, its value is
    the scene)."""
    root = NodePath(name)
    scene = Scene3D(root, list(boxes))
    for count, box in enumerate(scene.boxes, 1):
        group_name = group_for(box) if group_for else group_of(box.kind)
        group = scene.groups.get(group_name)
        if group is None:
            group = scene.groups[group_name] = root.attachNewNode(group_name)
            if group_name == "unlit":
                group.setLightOff(1)
            if group_name == "floor":
                lay_tiles(group)
            if group_name == "brick":
                lay_bricks(group)
            if group_name == "terrazzo":
                lay_terrazzo(group)
            group.attachNewNode("boxes")  # merged below, under the group's light setting
        low, high = box_corners(box.rect, box.low, box.high)
        rises = (box.rises[0] / PX_PER_M, box.rises[1] / PX_PER_M)
        own = {way: _rgba(paint) for way, paint in sides(box).items()} if sides else None
        group.find("boxes").attachNewNode(box_node(box.kind, low, high, _rgba(color(box)), rises, own))
        if count % BOXES_PER_STEP == 0:
            yield
    if merge:
        for group in scene.groups.values():
            group.find("boxes").flattenStrong()
            yield
    return scene


def panel_side(door) -> tuple[int, int]:
    """M1c-4: on a door's panel (panel_placement's own x and y): which way
    along it (+1, -1) its free end is, and which way across it the inside
    of the stall."""
    from math import cos, radians, sin

    middle, heading, _, _ = panel_placement(door.corners_at(0.0))
    turned = radians(heading)
    along, across = (cos(turned), sin(turned)), (-sin(turned), cos(turned))
    hinge = to_world(*door.hinge, 0)
    free = 1 if (middle[0] - hinge[0]) * along[0] + (middle[1] - hinge[1]) * along[1] > 0 else -1
    # Open, its middle has swung into the stall.
    swung = panel_placement(door.corners_at(45.0))[0]
    inside = 1 if (swung[0] - middle[0]) * across[0] + (swung[1] - middle[1]) * across[1] > 0 else -1
    return free, inside


class DoorView:
    """A stall door's panel, where StallDoor says it is (``sync`` each frame),
    on a floor ``base`` px over the ground floor's (T1-2b)."""

    def __init__(self, parent: NodePath, door, base: float = 0.0) -> None:
        self.door = door
        self.base = base
        self.node = parent.attachNewNode("door")
        _, _, length, thickness = panel_placement(door.corners)
        self._panel(length, thickness)
        self.sync()

    def _panel(self, length: float, thickness: float) -> None:
        low, high = (h / PX_PER_M for h in FP_PARTITION_HEIGHTS)
        panel = box_node(
            "door_panel",
            (-length / 2, -thickness / 2, low),
            (length / 2, thickness / 2, high),
            _rgba(WALL_COLORS["door"]),
        )
        self.node.attachNewNode(panel)

    def sync(self) -> None:
        middle, heading, _, _ = panel_placement(self.door.corners)
        self.node.setPos(middle[0], middle[1], middle[2] + self.base / PX_PER_M)
        self.node.setH(heading)
