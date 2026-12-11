"""T1: boxes as Panda3D geometry (each face its own normal, one color)."""

from __future__ import annotations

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


def box_node(name: str, low: tuple[float, float, float], high: tuple[float, float, float], color: Color) -> GeomNode:
    """An axis-aligned box from corner ``low`` to corner ``high``."""
    corners = [
        (high[0] if i & 1 else low[0], high[1] if i & 2 else low[1], high[2] if i & 4 else low[2])
        for i in range(8)
    ]
    data = GeomVertexData(name, GeomVertexFormat.getV3n3c4(), Geom.UHStatic)
    data.setNumRows(24)
    vertex = GeomVertexWriter(data, "vertex")
    normal = GeomVertexWriter(data, "normal")
    tint = GeomVertexWriter(data, "color")
    triangles = GeomTriangles(Geom.UHStatic)
    for face, (direction, indexes) in enumerate(_FACES):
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
