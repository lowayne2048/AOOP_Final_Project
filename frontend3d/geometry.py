"""T1: boxes as Panda3D geometry (each face its own normal, one color)."""

from __future__ import annotations

from math import hypot

from panda3d.core import Geom, GeomNode, GeomTriangles, GeomVertexData, GeomVertexFormat, GeomVertexWriter

Color = tuple[float, float, float, float]

# Each face: its normal and its four corners (indexes into the corner
# table, counter-clockwise seen from outside).
_FACES = (
    ((0, 0, -1), (0, 2, 3, 1)),
    ((0, 0, 1), (4, 5, 7, 6)),
    ((0, -1, 0), (0, 1, 5, 4)),
    ((0, 1, 0), (2, 6, 7, 3)),
    ((-1, 0, 0), (0, 4, 6, 2)),
    ((1, 0, 0), (1, 3, 7, 5)),
)


def box_node(
    name: str, low: tuple[float, float, float], high: tuple[float, float, float], color: Color, rises: tuple[float, float] = (0.0, 0.0)
) -> GeomNode:
    """An axis-aligned box from corner ``low`` to corner ``high``; M2b-2:
    its bottom and its top are as much higher at the end at the larger y as
    ``rises`` says (the sides stay upright)."""
    corners = [
        (
            high[0] if i & 1 else low[0],
            high[1] if i & 2 else low[1],
            (high[2] if i & 4 else low[2]) + (rises[i >> 2] if i & 2 else 0.0),
        )
        for i in range(8)
    ]
    run = high[1] - low[1]
    data = GeomVertexData(name, GeomVertexFormat.getV3n3c4(), Geom.UHStatic)
    data.setNumRows(24)
    vertex = GeomVertexWriter(data, "vertex")
    normal = GeomVertexWriter(data, "normal")
    tint = GeomVertexWriter(data, "color")
    triangles = GeomTriangles(Geom.UHStatic)
    for face, (direction, indexes) in enumerate(_FACES):
        if direction[2]:  # square to the slope
            rise = rises[direction[2] > 0]
            length = hypot(run, rise)
            direction = (0, -direction[2] * rise / length, direction[2] * run / length)
        for index in indexes:
            vertex.addData3(*corners[index])
            normal.addData3(*direction)
            tint.addData4(*color)
        first = face * 4
        triangles.addVertices(first, first + 1, first + 2)
        triangles.addVertices(first, first + 2, first + 3)
    geom = Geom(data)
    geom.addPrimitive(triangles)
    node = GeomNode(name)
    node.addGeom(geom)
    return node


def disc_node(name: str, radius: float, color: Color, segments: int = 32) -> GeomNode:
    """T1-3: a flat disc of ``radius`` round the origin, facing up (+Z)."""
    from math import cos, pi, sin

    data = GeomVertexData(name, GeomVertexFormat.getV3n3c4(), Geom.UHStatic)
    data.setNumRows(segments + 1)
    vertex = GeomVertexWriter(data, "vertex")
    normal = GeomVertexWriter(data, "normal")
    tint = GeomVertexWriter(data, "color")
    for index in range(segments + 1):
        if index == 0:
            vertex.addData3(0, 0, 0)
        else:
            angle = 2 * pi * (index - 1) / segments
            vertex.addData3(radius * cos(angle), radius * sin(angle), 0)
        normal.addData3(0, 0, 1)
        tint.addData4(*color)
    triangles = GeomTriangles(Geom.UHStatic)
    for index in range(1, segments + 1):
        triangles.addVertices(0, index, index % segments + 1)  # counter-clockwise from above
    geom = Geom(data)
    geom.addPrimitive(triangles)
    node = GeomNode(name)
    node.addGeom(geom)
    return node
