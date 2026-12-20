"""M1c-6b: the campus round the home building (campus_plan), drawn only
(M1c-7b: the player walks it, campus_ground; what blocks is campus_plan's).
M1c-6b: the ground (paved but for the lawns), the parking's lines, the wall
with its gates (M1c-6g: brick, the gates shut), the town past it
(surroundings3d.town); M1c-6c: the buildings (campus_buildings3d); M1c-6d:
the track and the courts (sports3d); M1c-6e: the trees, the gardens, the
pond (campus_green3d).

Like the town, nothing here is lit: each face's shade is in its color (a
face away from the sun darker; farther off, nearer the horizon's color),
so none of it costs the lights or the shadows. What lies flat on the ground
is drawn in layers, each a little in front of the one under it
(setDepthOffset), never by a few centimetres: from 300 m off they would
flicker.

Campus metres (campus_plan) become world metres with ``world``: the same
axes (x east, y north), the home building's outer (north) wall on y 0 and
its west end on x 0, as the map's top left corner (world3d.to_world).
"""

from __future__ import annotations

from math import hypot

from panda3d.core import NodePath

import campus_plan as cp
from frontend3d import colors3d
from frontend3d.geometry import Mesh, Rgb, run_steps
from frontend3d.scene3d import lay_bricks
from frontend3d.shapes3d import NO_SHADOW
from frontend3d.surroundings3d import town_steps

FOOT = -0.08  # m: the ground, as the town's (the walkway's top is 0)
GRID = 5.0  # m: the ground in squares this size, so its haze is even
# Shades of a face by which way it faces (the sun in the south-west).
SUNNY, SHADED = 0.97, 0.86
HAZE = 0.30  # the share of the horizon's color 300 m off
HAZE_REACH = 300.0
FINISH_PER_STEP = 4096  # B7: corners finished a piece at a time (finish_steps)
# Layers on the ground, from the bottom.
PAVING, LAWN, MARKS = 0, 1, 2

WALL_THICK = 0.25
COPING = 0.06  # the top of the wall
PILLAR, PILLAR_EVERY = 0.45, 4.0
RAIL = 0.06
GATE_PILLAR = cp.GATE_PILLAR  # a gate's pillars: square, this wide
GATE_PILLAR_HIGH = 2.8
GATE_LOW, GATE_HIGH = 0.12, 1.7  # a shut gate's bars: on wheels, this high
# The bars' texture: (width, height, the bar's width) px, a bar every
# BAR_EVERY m.
BAR_PX = (16, 4, 4)
BAR_EVERY = 0.13

PARKING_BAY = (2.5, 5.0)
PARKING_LINE = 0.12


def world(x: float, y: float, z: float = 0.0) -> tuple[float, float, float]:
    """A campus point (m) in the world's metres."""
    west, _, _, north = cp.home_rect()
    return (x - west, y - north, z)


def home_ground() -> cp.Rect:
    """What the building's own ground covers (building3d's ``ground``):
    the home building with its walkway and planter."""
    x0, _, x1, y1 = cp.home_rect()
    return (x0, cp.home_front()[1], x1, y1)


def ground_layers() -> dict[int, Mesh]:
    """What lies flat on the ground, by layer (PAVING at the bottom)."""
    layers = {layer: Mesh(f"campus_ground_{layer}") for layer in (PAVING, LAWN, MARKS)}
    _ground(layers)
    _parking(layers[MARKS])
    return layers


def wall_meshes() -> dict[str, Mesh]:
    """The wall's meshes: ``bricks`` (scene3d's texture laid on them, the
    color their mortar's), ``caps`` (the coping and the pillars' caps),
    ``iron`` (the shut gates' frames), ``bars`` (faces the bars' texture is
    laid on: the gates')."""
    parts = {name: Mesh(f"campus_wall_{name}") for name in ("bricks", "caps", "iron", "bars")}
    _wall(parts)
    return parts


def build_campus() -> NodePath:
    from frontend3d.geometry import run_steps

    return run_steps(campus_steps())


def campus_steps():
    """G2: build_campus a piece at a time (a generator: it yields between
    pieces, its value is the root), so that the game builds it a frame at
    a time."""
    root = NodePath("campus")
    for layer, mesh in ground_layers().items():
        yield from finish_steps(mesh, shade=False)
        root.attachNewNode((yield from mesh.node_steps())).setDepthOffset(layer)
    yield
    for name, mesh in wall_meshes().items():
        yield from finish_steps(mesh)
        node = root.attachNewNode((yield from mesh.node_steps()))
        if name == "bricks":
            lay_bricks(node, colors3d.CAMPUS_BRICK)
        elif name == "bars":
            lay_bars(node)
    yield
    from frontend3d.campus_buildings3d import build_buildings  # (it builds on this module)

    build_buildings().reparentTo(root)  # M1c-6c
    yield
    from frontend3d.sports3d import build_sports

    build_sports().reparentTo(root)  # M1c-6d
    yield
    from frontend3d.campus_green3d import green_steps

    (yield from green_steps()).reparentTo(root)  # M1c-6e
    yield
    x0, y0, x1, y1 = cp.CAMPUS
    (left, back, _), (right, front, _) = world(x0, y0), world(x1, y1)
    (yield from town_steps((left, back, right, front))).reparentTo(root)
    root.setLightOff(1)
    root.setShaderOff(1)
    # Nor does it cast a shadow: the ceilings' light (lighting3d) is indoors,
    # and its shadows' camera would draw the whole of every big piece here
    # that reaches into its box, every frame.
    root.hide(NO_SHADOW)
    return root


# --- the ground ---------------------------------------------------------------


def _cuts(low: float, high: float, extra=()) -> list[float]:
    out = {low, high, *(c for c in extra if low < c < high)}
    at = (low // GRID + 1) * GRID
    while at < high:
        out.add(at)
        at += GRID
    return sorted(out)


def flat_area(mesh: Mesh, rect: cp.Rect, color: Rgb, hole: cp.Rect | None = None, z: float = FOOT) -> None:
    """``rect`` lying on the ground in squares of GRID, none in ``hole``."""
    x0, y0, x1, y1 = rect
    xs = _cuts(x0, x1, hole[0::2] if hole else ())
    ys = _cuts(y0, y1, hole[1::2] if hole else ())
    for ax, bx in zip(xs, xs[1:]):
        for ay, by in zip(ys, ys[1:]):
            if hole and hole[0] <= ax and bx <= hole[2] and hole[1] <= ay and by <= hole[3]:
                continue
            corners = [world(ax, ay, z), world(bx, ay, z), world(bx, by, z), world(ax, by, z)]
            mesh.flat(corners, color, (0, 0, 1))


def _ground(layers: dict[int, Mesh]) -> None:
    flat_area(layers[PAVING], cp.CAMPUS, colors3d.CAMPUS_PAVING, hole=home_ground())
    for name, rect in cp.LAWNS:
        flat_area(layers[LAWN], rect, colors3d.CAMPUS_WOODS if name == "生態區" else colors3d.CAMPUS_LAWN)
    flat_area(layers[LAWN], cp.PARKING, colors3d.CAMPUS_ASPHALT)


def _parking(mesh: Mesh) -> None:
    """Two rows of bays, along its north and south sides, nosing in."""
    x0, y0, x1, y1 = cp.PARKING
    wide, deep = PARKING_BAY
    count = int((x1 - x0 - 2) // wide)
    start = (x0 + x1) / 2 - count * wide / 2
    for edge, way in ((y0 + 0.5, 1), (y1 - 0.5, -1)):
        for index in range(count + 1):
            x = start + index * wide
            _line(mesh, (x, edge), (x, edge + way * deep))
        _line(mesh, (start, edge + way * deep), (start + count * wide, edge + way * deep))


def _line(mesh: Mesh, a, b, width: float = PARKING_LINE, color: Rgb = colors3d.CAMPUS_LINE) -> None:
    (ax, ay), (bx, by) = a, b
    length = hypot(bx - ax, by - ay)
    nx, ny = -(by - ay) / length * width / 2, (bx - ax) / length * width / 2
    corners = [(ax + nx, ay + ny), (ax - nx, ay - ny), (bx - nx, by - ny), (bx + nx, by + ny)]
    if _turn(corners) < 0:
        corners.reverse()
    mesh.flat([world(x, y, FOOT) for x, y in corners], color, (0, 0, 1))


def _turn(corners) -> float:
    (ax, ay), (bx, by), (cx, cy) = corners[:3]
    return (bx - ax) * (cy - ay) - (by - ay) * (cx - ax)


# --- the wall and its gates ---------------------------------------------------


def campus_box(mesh: Mesh, low, high, color: Rgb) -> None:
    """A box in campus metres (x, y, height over the ground)."""
    (x0, y0, z0), (x1, y1, z1) = low, high
    mesh.box(world(x0, y0, FOOT + z0), world(x1, y1, FOOT + z1), color)


def wall_runs() -> list[tuple[cp.Spot, cp.Spot]]:
    """The wall's straight pieces (campus metres), broken at the gates."""
    x0, y0, x1, y1 = cp.CAMPUS
    runs = []
    for y in (y0, y1):
        gates = sorted((g.x0, g.x1) for g in cp.GATES if g.y == y)
        at = x0
        for a, b in gates:
            runs.append(((at, y), (a - GATE_PILLAR, y)))
            at = b + GATE_PILLAR
        runs.append(((at, y), (x1, y)))
    runs += [((x0, y0), (x0, y1)), ((x1, y0), (x1, y1))]
    return runs


def _wall(parts: dict[str, Mesh]) -> None:
    """M1c-6g (the user, as 校門參考.jpg): an orange-red brick wall (the
    user: all brick, no railing on it: bars flicker from afar) between
    brick pillars, a coping on top; at each gate two big brick pillars and
    the gate shut (the user: nobody goes out)."""
    bricks, caps, iron, bars = (parts[name] for name in ("bricks", "caps", "iron", "bars"))
    mortar, cap = colors3d.CAMPUS_WALL, colors3d.CAMPUS_WALL_CAP
    half = WALL_THICK / 2
    high = cp.WALL_HEIGHT
    for (ax, ay), (bx, by) in wall_runs():
        if ax == bx:
            campus_box(bricks, (ax - half, ay, 0), (ax + half, by, high - COPING), mortar)
            campus_box(caps, (ax - half - 0.03, ay, high - COPING), (ax + half + 0.03, by, high), cap)
            spots = [(ax, y) for y in _every(ay, by)]
        else:
            campus_box(bricks, (ax, ay - half, 0), (bx, ay + half, high - COPING), mortar)
            campus_box(caps, (ax, ay - half - 0.03, high - COPING), (bx, ay + half + 0.03, high), cap)
            spots = [(x, ay) for x in _every(ax, bx)]
        p = PILLAR / 2
        for x, y in spots:
            campus_box(bricks, (x - p, y - p, 0), (x + p, y + p, high + 0.1), mortar)
            campus_box(caps, (x - p - 0.03, y - p - 0.03, high + 0.1), (x + p + 0.03, y + p + 0.03, high + 0.16), cap)
    p = GATE_PILLAR
    for gate in cp.GATES:
        for x in (gate.x0 - p, gate.x1):
            campus_box(bricks, (x, gate.y - p / 2, 0), (x + p, gate.y + p / 2, GATE_PILLAR_HIGH), mortar)
            campus_box(caps, (x - 0.08, gate.y - p / 2 - 0.08, GATE_PILLAR_HIGH), (x + p + 0.08, gate.y + p / 2 + 0.08, GATE_PILLAR_HIGH + 0.2), cap)
        _shut(iron, bars, gate)


def _shut(iron: Mesh, bars: Mesh, gate: cp.Gate) -> None:
    """A gate shut: a sliding gate from pillar to pillar (its rails on
    little wheels, its bars), the box that drives it at its west end."""
    y, low, high = gate.y, GATE_LOW, GATE_HIGH
    for z in (low, high - RAIL):
        campus_box(iron, (gate.x0, y - RAIL, z), (gate.x1, y + RAIL, z + RAIL), colors3d.CAMPUS_IRON)
    for x in _every(gate.x0, gate.x1)[1:-1]:
        campus_box(iron, (x - 0.05, y - 0.05, 0), (x + 0.05, y + 0.05, low), colors3d.CAMPUS_IRON)
    _bars(bars, (gate.x0, y), (gate.x1, y), low, high)
    campus_box(iron, (gate.x0, y - 0.3, 0), (gate.x0 + 0.5, y + 0.3, high + 0.1), colors3d.CAMPUS_IRON)


def _bars(mesh: Mesh, a: cp.Spot, b: cp.Spot, low: float, high: float) -> None:
    """Where iron bars stand (a shut gate), a face each way: the bars are
    its texture (``lay_bars``), see-through between them."""
    (ax, ay), (bx, by) = a, b
    corners = [world(ax, ay, FOOT + low), world(bx, by, FOOT + low), world(bx, by, FOOT + high), world(ax, ay, FOOT + high)]
    mesh.flat(corners, colors3d.CAMPUS_IRON)
    mesh.flat(corners[::-1], colors3d.CAMPUS_IRON)


def lay_bars(node: NodePath) -> None:
    """Upright bars every ``BAR_EVERY`` along the faces under ``node``, by
    world position (along x or y, whichever way the wall runs), see-through
    between them; mipmapped, so far off a faint band, not a flicker."""
    from panda3d.core import LMatrix4, TexGenAttrib, TextureStage, TransformState, TransparencyAttrib

    stage = TextureStage.getDefault()
    node.setTexture(stage, bar_texture())
    node.setTexGen(stage, TexGenAttrib.MWorldPosition)
    along = 1 / BAR_EVERY
    node.setTexTransform(stage, TransformState.makeMat(LMatrix4(along, 0, 0, 0, along, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 1)))
    node.setTransparency(TransparencyAttrib.MAlpha)
    node.setDepthWrite(False)
    node.setBin("transparent", 0)


_bar_texture = None


def bar_texture():
    global _bar_texture
    if _bar_texture is None:
        from panda3d.core import PNMImage, SamplerState, Texture

        image = PNMImage(BAR_PX[0], BAR_PX[1], 4)
        image.fill(1.0, 1.0, 1.0)
        image.alphaFill(0.0)
        for px in range(BAR_PX[2]):
            for py in range(BAR_PX[1]):
                image.setAlpha(px, py, 1.0)
        _bar_texture = Texture("bars")
        _bar_texture.load(image)
        _bar_texture.setWrapU(SamplerState.WM_repeat)
        _bar_texture.setWrapV(SamplerState.WM_repeat)
        _bar_texture.setMinfilter(SamplerState.FT_linear_mipmap_linear)
        _bar_texture.setAnisotropicDegree(4)
    return _bar_texture


def _every(a: float, b: float) -> list[float]:
    count = max(1, round(abs(b - a) / PILLAR_EVERY))
    return [a + (b - a) * i / count for i in range(count + 1)]


# --- light and haze -----------------------------------------------------------


def finish(mesh: Mesh, shade: bool = True) -> None:
    """Each corner's color as seen: darker on a face away from the sun
    (``shade``), nearer the horizon's the farther from the home building."""
    run_steps(finish_steps(mesh, shade))


def finish_steps(mesh: Mesh, shade: bool = True):
    """B7: ``finish`` a piece at a time (a generator)."""
    hx, hy = cp.HOME_MIDDLE_X, (cp.home_rect()[1] + cp.home_rect()[3]) / 2
    middle = world(hx, hy)
    for index, (at, normal, color) in enumerate(mesh.rows):
        bright = 1.0
        if shade and normal[2] < 0.5:
            bright = SUNNY if normal[1] < -0.5 or normal[0] < -0.5 else SHADED
        mesh.rows[index] = (at, normal, hazy(color, hypot(at[0] - middle[0], at[1] - middle[1]), bright))
        if index % FINISH_PER_STEP == FINISH_PER_STEP - 1:
            yield


def hazy(color: Rgb, far: float, bright: float = 1.0) -> Rgb:
    share = HAZE * min(1.0, far / HAZE_REACH) ** 1.2
    return tuple(round(c * bright + (h - c * bright) * share) for c, h in zip(color, colors3d.HORIZON))
