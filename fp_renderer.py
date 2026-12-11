"""First-person view of a restroom (R1b).

Draws what ``fp_camera.project`` sees at a low internal resolution and
scales it up. Walls and the way out are opaque faces from floor to ceiling,
one flat coloured line per screen column, darker with distance and on faces
running across the map (so corners read). Everything else stands between
two heights and is drawn over the wall behind it, far pieces first, so the
player sees over a toilet or sink, and over and under a stall partition or
door (R1d-1.1). NPCs are not drawn yet (R2a).
"""

from __future__ import annotations

from math import hypot, radians, tan
from time import perf_counter

import pygame

from fp_camera import FirstPersonCamera, face_columns, project
from game_map import GameMap
from map_data import (
    FP_CEILING_HEIGHT,
    FP_FIXTURE_HEIGHTS,
    FP_FLOOR_HEIGHT,
    FP_PARTITION_HEIGHTS,
)
from render_geometry import Segment, door_segments

Color = tuple[int, int, int]

VIEW_SIZE = (320, 180)
WALL_COLORS: dict[str, Color] = {
    "wall": (196, 204, 212),
    "partition": (182, 190, 200),
    "door": (176, 128, 86),
    "exit": (244, 232, 170),
    "sky": (170, 206, 236),  # M1b: outside, past the parapet
}
# Faces from floor to ceiling, which hide whatever is behind them.
FULL_HEIGHT_KINDS = frozenset({"wall", "exit", "sky"})
# M1b: daylight, never darkened by distance or angle.
LIT_KINDS = frozenset({"sky"})
FIXTURE_COLORS: dict[str, Color] = {
    "stall": (238, 240, 244),
    "toilet_tank": (232, 236, 240),
    "sink": (214, 222, 230),
    "urinal": (230, 234, 238),
    "urinal_accessible": (226, 232, 238),
    "rail": (150, 156, 164),
    "faucet": (168, 174, 182),
    "window": (236, 244, 248),
    # Looks like any stall door (R1d-1.1).
    "closet_door": (176, 128, 86),
    "urinal_screen": (200, 206, 212),
    # R1d-1.2: a screen between the sink and the accessible urinal, the
    # metal feet under the partitions, a mirror (no reflection) over the
    # sink, V5's low wall inside the entrance.
    "sink_screen": (200, 206, 212),
    "partition_foot": (140, 146, 154),
    "mirror": (170, 190, 204),
    "screen_wall": (196, 204, 212),
    # M1b: a classroom, the parapet, the stairs.
    "desk": (196, 160, 112),
    "chair": (120, 132, 150),
    "teacher_desk": (170, 130, 90),
    "blackboard": (52, 84, 66),
    "cabinet": (184, 176, 160),
    "parapet": (206, 210, 214),
    # M2a: a staircase's steps.
    # Every other step a little darker, so the steps are told apart.
    **{f"stair_up_{step}": (206, 208, 210) if step % 2 else (184, 186, 190) for step in range(1, 12)},
    **{f"stair_down_{step}": (196, 198, 202) if step % 2 else (174, 176, 180) for step in range(1, 12)},
    "landing_up": (190, 194, 198),
    "landing_down": (176, 180, 184),
    "pit_wall": (196, 204, 212),
    "shaft_wall": (196, 204, 212),
    # M1b.1: a classroom window: the wall under and over it, the frame.
    "window_sill": (196, 204, 212),
    "window_lintel": (196, 204, 212),
    "window_mullion": (168, 174, 182),
    "window_transom": (168, 174, 182),
    "door_header": (150, 156, 164),
    "door_mullion": (168, 174, 182),
}
FIXTURE_COLOR = (225, 228, 232)
# R1d-1: daylight through a window is not darkened by distance or angle.
LIT_FIXTURES = frozenset({"window"})
# M2a: drawn as the floor behind them is (the background), so what lies
# below the floor (the way down a staircase) is hidden as by the floor.
FLOOR_EDGES = frozenset({"stair_edge"})
# M2a: faces on a wall's own face, in front of where the wall is (below the
# floor, a landing's top seen by its far face, a step's side against the
# wall): drawn as long as they are no further than the wall (FLUSH_DEPTH px
# over, for rounding); a face nearer than the wall would leave a gap.
FLUSH_FACES = frozenset(
    {
        "pit_wall",
        "shaft_wall",
        "landing_up",
        "landing_down",
        *(f"stair_{way}_{step}" for way in ("up", "down") for step in range(1, 12)),
    }
)
FLUSH_DEPTH = 0.5
# M2a: seen from above, steps up are solid down to the landing halfway down
# (a box's top shows by its far face, which would leave a gap down to what
# is below the floor; the floor's edge hides what goes below the floor).
SOLID_FROM_ABOVE = frozenset(
    {*(f"stair_up_{step}" for step in range(1, 12)), "landing_up"}
)
CEILING_TOP, CEILING_HORIZON = (92, 98, 106), (150, 156, 164)
FLOOR_HORIZON, FLOOR_BOTTOM = (118, 124, 120), (172, 178, 172)
# Faces fade towards this darkness with distance (px): fully lit up close,
# FAR_SHADE at FAR_DEPTH and beyond.
FAR_DEPTH = 900.0
FAR_SHADE = 0.4
# Faces running along x (seen from above or below) are this much darker.
CROSS_SHADE = 0.82
# Where a face ends, this many screen columns are drawn darker (an outline).
EDGE_COLUMNS = 1.0
EDGE_SHADE = 0.55
# M1a: ceiling and floor backgrounds kept, one per horizon row (each is a
# whole view; looking up and down passes through many rows).
MAX_BACKGROUNDS = 32
# M1b (the big map): faces other than walls are looked up by place, in
# square cells this wide, and only those within CULL_DISTANCE (24 m) and
# in the view are projected; longer faces always are. A restroom is
# smaller than that, so nothing in view is ever left out there.
CULL_CELL = 256
CULL_DISTANCE = 1200.0


class FirstPersonRenderer:
    def __init__(self) -> None:
        self.view = pygame.Surface(VIEW_SIZE)
        # Ceiling and floor, one per horizon row.
        self._backgrounds: dict[int, pygame.Surface] = {}
        # How long the last draw took (ms), shown by the debug overlay.
        self.last_draw_ms = 0.0
        # M2a: one per floor, kept (the player goes up and down).
        self._indexes: dict[int, tuple[GameMap, _FaceIndex]] = {}

    def draw(self, target: pygame.Surface, game_map: GameMap, camera: FirstPersonCamera) -> None:
        """The view from ``camera`` (its ``columns`` must match VIEW_SIZE),
        scaled over the whole of ``target``."""
        started = perf_counter()
        width, height = VIEW_SIZE
        if camera.columns != width:
            raise ValueError("the camera must have one column per view pixel")
        horizon = camera.horizon_row(height)
        focal = camera.focal
        kept = self._indexes.get(id(game_map))
        if kept is None or kept[0] is not game_map:
            if len(self._indexes) >= 8:
                self._indexes.clear()
            kept = (game_map, _FaceIndex(game_map.static_render_segments))
            self._indexes[id(game_map)] = kept
        index = kept[1]
        solid = index.solid
        raised = index.near(camera) + [
            segment
            for segment in door_segments(game_map.stall_manager)
            if segment.kind not in FULL_HEIGHT_KINDS
        ]
        projection = project(camera, solid)

        view = self.view
        horizon_row = round(horizon)
        if horizon_row not in self._backgrounds:
            if len(self._backgrounds) >= MAX_BACKGROUNDS:
                self._backgrounds.clear()  # looking up and down (M1a)
            self._backgrounds[horizon_row] = _background(VIEW_SIZE, horizon_row)
        view.blit(self._backgrounds[horizon_row], (0, 0))
        ceiling = game_map.data.ceiling_height
        # M2a: from wherever the eyes are (up or down a staircase); the walls
        # still go from the floor to the ceiling (a staircase's go on past
        # them: pit_wall, shaft_wall).
        eye = camera.eye_height
        above_eye = (FP_CEILING_HEIGHT if ceiling is None else ceiling) - eye
        below_eye = -eye
        for column in range(width):
            index = projection.segment[column]
            if index < 0:
                continue
            depth = projection.depth[column]
            segment = solid[index]
            top = horizon - above_eye * focal / depth
            bottom = horizon - below_eye * focal / depth
            if segment.kind in LIT_KINDS:
                color = WALL_COLORS[segment.kind]
            else:
                color = _shade(
                    WALL_COLORS[segment.kind], segment, depth,
                    _at_edge(segment, projection.along[column], depth, focal),
                )
            _fill_column(view, column, top, bottom, height, color)

        # Fixtures, partitions and doors in front of the wall in each
        # column, far ones first.
        # M1b.1: as _heights, _color, _at_edge, _shade and _fill_column do,
        # with each face's own numbers worked out once (a classroom seen
        # through its windows is thousands of pieces).
        solid_depth = projection.depth
        pieces = []
        faces = []
        for number, segment in enumerate(raised):
            low, high = _heights(segment)
            if eye > high and segment.fixture in SOLID_FROM_ABOVE:
                low = -FP_FLOOR_HEIGHT / 2
            faces.append(
                (
                    (high - eye) * focal,
                    (low - eye) * focal,
                    _color(segment),
                    segment.fixture in LIT_FIXTURES,
                    segment.a[1] == segment.b[1],
                    segment.length,
                    segment.fixture in FLOOR_EDGES,
                )
            )
            slack = FLUSH_DEPTH if segment.fixture in FLUSH_FACES else 0.0
            for column, depth, along in face_columns(camera, segment):
                if depth < solid_depth[column] + slack:
                    pieces.append((depth, column, along, number))
        pieces.sort(key=lambda piece: piece[0], reverse=True)
        fill = view.fill
        background = self._backgrounds[horizon_row]
        for depth, column, along, number in pieces:
            high, low, base, lit, cross, length, floor_edge = faces[number]
            top_row = max(0, int(horizon - high / depth))
            bottom_row = min(height, int(horizon - low / depth) + 1)
            if bottom_row <= top_row:
                continue
            if floor_edge:
                area = (column, top_row, 1, bottom_row - top_row)
                view.blit(background, (column, top_row), area)
                continue
            columns_per_px = focal / depth
            edge = (
                along * columns_per_px < EDGE_COLUMNS
                or (length - along) * columns_per_px < EDGE_COLUMNS
            )
            if lit:
                factor = EDGE_SHADE if edge else 1.0
            else:
                factor = 1.0 - (1.0 - FAR_SHADE) * min(1.0, depth / FAR_DEPTH)
                if cross:
                    factor *= CROSS_SHADE
                if edge:
                    factor *= EDGE_SHADE
            fill(
                (int(base[0] * factor), int(base[1] * factor), int(base[2] * factor)),
                (column, top_row, 1, bottom_row - top_row),
            )

        pygame.transform.scale(view, target.get_size(), target)
        self.last_draw_ms = (perf_counter() - started) * 1000


class _FaceIndex:
    """M1b: a map's static faces: the full-height ones (always projected),
    and the others by the cell their middle is in (CULL_CELL), long ones
    apart (always projected)."""

    def __init__(self, segments: tuple[Segment, ...]) -> None:
        self.solid = [segment for segment in segments if segment.kind in FULL_HEIGHT_KINDS]
        self.long: list[tuple[int, Segment]] = []
        self.cells: dict[tuple[int, int], list[tuple[int, Segment]]] = {}
        for order, segment in enumerate(segments):
            if segment.kind in FULL_HEIGHT_KINDS:
                continue
            if segment.length > CULL_CELL:
                self.long.append((order, segment))
                continue
            middle_x = (segment.a[0] + segment.b[0]) / 2
            middle_y = (segment.a[1] + segment.b[1]) / 2
            cell = (int(middle_x // CULL_CELL), int(middle_y // CULL_CELL))
            self.cells.setdefault(cell, []).append((order, segment))

    def near(self, camera: FirstPersonCamera) -> list[Segment]:
        """The faces that may be seen from ``camera``, in the map's order
        (so pieces as far off are drawn as before the index). A cell is left out only if all of it,
        grown by half a cell (a face reaches that far from its middle's
        cell), is beyond CULL_DISTANCE, behind the camera or outside one
        side of the view."""
        found = list(self.long)
        x, y = camera.position
        spread = tan(radians(camera.fov_deg) / 2) * 1.05
        margin = CULL_CELL / 2
        for (cell_x, cell_y), faces in self.cells.items():
            left = cell_x * CULL_CELL - margin
            top = cell_y * CULL_CELL - margin
            right = left + CULL_CELL + 2 * margin
            bottom = top + CULL_CELL + 2 * margin
            nearest_x = min(max(x, left), right)
            nearest_y = min(max(y, top), bottom)
            if hypot(nearest_x - x, nearest_y - y) > CULL_DISTANCE:
                continue
            corners = [
                camera.to_camera(corner)
                for corner in ((left, top), (right, top), (right, bottom), (left, bottom))
            ]
            if all(depth < 1.0 for _, depth in corners):
                continue
            if all(lateral + depth * spread < 0 for lateral, depth in corners):
                continue
            if all(depth * spread - lateral < 0 for lateral, depth in corners):
                continue
            found.extend(faces)
        found.sort(key=lambda entry: entry[0])
        return [segment for _, segment in found]


def _heights(segment: Segment) -> tuple[int, int]:
    if segment.kind == "fixture":
        return FP_FIXTURE_HEIGHTS.get(segment.fixture or "", (0, 30))
    return FP_PARTITION_HEIGHTS


def _color(segment: Segment) -> Color:
    if segment.kind == "fixture":
        return FIXTURE_COLORS.get(segment.fixture or "", FIXTURE_COLOR)
    return WALL_COLORS[segment.kind]


def _fill_column(
    view: pygame.Surface, column: int, top: float, bottom: float, height: int, color: Color
) -> None:
    top_row = max(0, int(top))
    bottom_row = min(height, int(bottom) + 1)
    if bottom_row > top_row:
        view.fill(color, (column, top_row, 1, bottom_row - top_row))


def _at_edge(segment: Segment, along: float, depth: float, focal: float) -> bool:
    # How many screen columns away from either end of the face this is.
    columns_per_px = focal / depth
    return (
        along * columns_per_px < EDGE_COLUMNS
        or (segment.length - along) * columns_per_px < EDGE_COLUMNS
    )


def _shade(base: Color, segment: Segment, depth: float, edge: bool) -> Color:
    factor = 1.0 - (1.0 - FAR_SHADE) * min(1.0, depth / FAR_DEPTH)
    if segment.a[1] == segment.b[1]:
        factor *= CROSS_SHADE
    if edge:
        factor *= EDGE_SHADE
    return (int(base[0] * factor), int(base[1] * factor), int(base[2] * factor))


def _background(size: tuple[int, int], horizon: int) -> pygame.Surface:
    """Ceiling above the horizon row, floor below, each a gradient."""
    width, height = size
    surface = pygame.Surface(size)
    for row in range(height):
        if row < horizon:
            color = _mix(CEILING_TOP, CEILING_HORIZON, row / max(1, horizon - 1))
        else:
            color = _mix(FLOOR_HORIZON, FLOOR_BOTTOM, (row - horizon) / max(1, height - horizon - 1))
        surface.fill(color, (0, row, width, 1))
    return surface


def _mix(a: Color, b: Color, t: float) -> Color:
    return (
        round(a[0] + (b[0] - a[0]) * t),
        round(a[1] + (b[1] - a[1]) * t),
        round(a[2] + (b[2] - a[2]) * t),
    )
