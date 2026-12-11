"""First-person camera and projection (R1a).

Angles follow the map: x grows to the right, y downwards, so a yaw of -90°
looks up the map ("north") and its right-hand side is +x. Camera space has
``depth`` straight ahead and ``lateral`` to the right.

``project`` draws nothing: it projects every segment onto the screen columns
and keeps, per column, the nearest face (a depth buffer). Depth is measured
straight ahead, not along the ray, so a flat wall faced square-on has the
same depth in every column (no fisheye). The renderer and billboards (R1b,
R2a) read the result.
"""

from __future__ import annotations

from collections.abc import Iterator, Sequence
from dataclasses import dataclass, field
from math import ceil, cos, floor, inf, radians, sin, tan

from render_geometry import Point, Segment

# R1c.1: chosen by the user after trying keys 8 and 9 (a settings menu may
# later let players choose).
DEFAULT_FOV_DEG = 80.0
DEFAULT_HORIZON = 0.42
# R1c, debug keys 8 and 9: the view's width and where the horizon sits
# (fraction of the height from the top; higher looks a little down), tried
# out by hand before one pair becomes the default.
FP_FOV_CHOICES = (70.0, 80.0, 90.0)
FP_HORIZON_CHOICES = (0.5, 0.42, 0.35)
# M1a: how far the view looks up or down (degrees either way). The view is
# sheared (the horizon moves, walls stay upright), which bends it more the
# further it looks; past this it shows.
FP_PITCH_LIMIT_DEG = 35.0
DEFAULT_COLUMNS = 320
# Faces closer than this (px, straight ahead) are cut off. Collision keeps
# the player's centre 12 px from walls, so nothing visible is ever closer.
NEAR_DEPTH = 1.0


@dataclass
class FirstPersonCamera:
    position: Point
    yaw_deg: float = -90.0
    fov_deg: float = DEFAULT_FOV_DEG
    columns: int = DEFAULT_COLUMNS
    # Where eye level sits on the screen, as a fraction of its height from
    # the top (R1c). Above the middle looks a little down at the floor.
    horizon: float = DEFAULT_HORIZON
    # M1a: looking up (positive) or down (negative), degrees.
    pitch_deg: float = 0.0
    # M2a: how high the eyes are over the floor (px; map_data.FP_EYE_HEIGHT
    # standing on it, more or less on a staircase).
    eye_height: float = 80.0

    def horizon_row(self, height: int) -> float:
        """Where eye level is on a view ``height`` rows high: ``horizon``
        of the way down looking straight ahead, lower looking up and higher
        looking down (M1a; it may leave the view). Rows are as wide as
        columns, so the vertical scale is ``focal`` too."""
        return height * self.horizon + self.focal * tan(radians(self.pitch_deg))

    @property
    def forward(self) -> Point:
        angle = radians(self.yaw_deg)
        return (cos(angle), sin(angle))

    @property
    def right(self) -> Point:
        forward_x, forward_y = self.forward
        return (-forward_y, forward_x)

    @property
    def focal(self) -> float:
        """Columns per unit of lateral / depth: the screen-space scale."""
        return (self.columns / 2) / tan(radians(self.fov_deg) / 2)

    def to_camera(self, point: Point) -> tuple[float, float]:
        """``(lateral, depth)`` of a map point: right of and ahead of the
        camera, in px."""
        offset_x = point[0] - self.position[0]
        offset_y = point[1] - self.position[1]
        forward_x, forward_y = self.forward
        right_x, right_y = -forward_y, forward_x  # as ``right``, once
        return (
            offset_x * right_x + offset_y * right_y,
            offset_x * forward_x + offset_y * forward_y,
        )

    def screen_x(self, point: Point) -> float | None:
        """Where a map point lands across the screen (0 = left edge,
        ``columns`` = right edge; it may fall outside), or None if it is
        not in front of the near plane."""
        lateral, depth = self.to_camera(point)
        if depth < NEAR_DEPTH:
            return None
        return self.columns / 2 + lateral / depth * self.focal

    def column_direction(self, column: int) -> Point:
        """The map direction through the centre of a screen column, scaled
        so its straight-ahead part is 1: a ray along it travels ``depth``
        ahead for every 1 of its own length factor."""
        ratio = (column + 0.5 - self.columns / 2) / self.focal
        forward_x, forward_y = self.forward
        right_x, right_y = self.right
        return (forward_x + right_x * ratio, forward_y + right_y * ratio)


@dataclass
class Projection:
    """Per screen column: ``depth`` of the nearest face (``inf`` if none),
    ``segment`` its index in the projected list (-1 if none) and ``along``
    how far from that segment's ``a`` end the column meets it (px)."""

    depth: list[float]
    segment: list[int]
    along: list[float] = field(default_factory=list)

    @property
    def columns(self) -> int:
        return len(self.depth)


def project(camera: FirstPersonCamera, segments: Sequence[Segment]) -> Projection:
    """The nearest face in every screen column (see the module docstring)."""
    depth = [inf] * camera.columns
    nearest = [-1] * camera.columns
    along = [0.0] * camera.columns
    for index, segment in enumerate(segments):
        for column, column_depth, column_along in face_columns(camera, segment):
            if column_depth < depth[column]:
                depth[column] = column_depth
                nearest[column] = index
                along[column] = column_along
    return Projection(depth, nearest, along)


def face_columns(
    camera: FirstPersonCamera, segment: Segment
) -> Iterator[tuple[int, float, float]]:
    """Every screen column a face covers, as ``(column, depth, along)``:
    its depth there and how far from the face's ``a`` end it is (px)."""
    clipped = _clip_to_near(camera, segment)
    if clipped is None:
        return
    half = camera.columns / 2
    focal = camera.focal
    (lateral_a, depth_a, along_a), (lateral_b, depth_b, along_b) = clipped
    x_a = half + lateral_a / depth_a * focal
    x_b = half + lateral_b / depth_b * focal
    if x_a > x_b:
        x_a, x_b = x_b, x_a
        depth_a, depth_b = depth_b, depth_a
        along_a, along_b = along_b, along_a
    first = max(0, ceil(x_a - 0.5))
    last = min(camera.columns - 1, floor(x_b - 0.5))
    span = x_b - x_a
    inverse_a, inverse_b = 1 / depth_a, 1 / depth_b
    along_over_a, along_over_b = along_a / depth_a, along_b / depth_b
    for column in range(first, last + 1):
        # Inverse depth (and anything divided by depth) is linear across
        # the screen, which keeps the result exact for a flat face.
        t = (column + 0.5 - x_a) / span if span else 0.0
        column_depth = 1 / (inverse_a + (inverse_b - inverse_a) * t)
        yield column, column_depth, (
            along_over_a + (along_over_b - along_over_a) * t
        ) * column_depth


def _clip_to_near(
    camera: FirstPersonCamera, segment: Segment
) -> tuple[tuple[float, float, float], tuple[float, float, float]] | None:
    """The segment's two ends as ``(lateral, depth, along)``, with any part
    behind the near plane cut off; None if all of it is behind."""
    lateral_a, depth_a = camera.to_camera(segment.a)
    lateral_b, depth_b = camera.to_camera(segment.b)
    along_a, along_b = 0.0, segment.length
    if depth_a < NEAR_DEPTH and depth_b < NEAR_DEPTH:
        return None
    if depth_a < NEAR_DEPTH:
        t = (NEAR_DEPTH - depth_a) / (depth_b - depth_a)
        lateral_a += (lateral_b - lateral_a) * t
        along_a += (along_b - along_a) * t
        depth_a = NEAR_DEPTH
    elif depth_b < NEAR_DEPTH:
        t = (NEAR_DEPTH - depth_b) / (depth_a - depth_b)
        lateral_b += (lateral_a - lateral_b) * t
        along_b += (along_a - along_b) * t
        depth_b = NEAR_DEPTH
    return (lateral_a, depth_a, along_a), (lateral_b, depth_b, along_b)
