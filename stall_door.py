from __future__ import annotations

from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from enum import Enum, auto
from math import atan2, cos, degrees, hypot, isfinite, radians, sin, sqrt

from map_data import Point, RectData


@dataclass(frozen=True)
class StallDoorSettings:
    opening_speed_deg_s: float = 240.0
    open_hold_s: float = 0.2
    angular_acceleration_deg_s2: float = 180.0
    max_close_speed_deg_s: float = 110.0
    max_open_angle_deg: float = 90.0
    physics_step_s: float = 1 / 120

    def __post_init__(self) -> None:
        if not all(
            isfinite(value)
            for value in (
                self.opening_speed_deg_s,
                self.open_hold_s,
                self.angular_acceleration_deg_s2,
                self.max_close_speed_deg_s,
                self.max_open_angle_deg,
                self.physics_step_s,
            )
        ):
            raise ValueError("door settings must be finite")
        if self.opening_speed_deg_s <= 0:
            raise ValueError("opening_speed_deg_s must be positive")
        if self.open_hold_s < 0:
            raise ValueError("open_hold_s must not be negative")
        if self.angular_acceleration_deg_s2 <= 0:
            raise ValueError("angular_acceleration_deg_s2 must be positive")
        if self.max_close_speed_deg_s <= 0:
            raise ValueError("max_close_speed_deg_s must be positive")
        if not 0 < self.max_open_angle_deg <= 90:
            raise ValueError("max_open_angle_deg must be in (0, 90]")
        if self.physics_step_s <= 0:
            raise ValueError("physics_step_s must be positive")


DEFAULT_STALL_DOOR_SETTINGS = StallDoorSettings()


class DoorMotionState(Enum):
    CLOSED = auto()
    OPENING = auto()
    OPEN = auto()
    CLOSING = auto()
    BLOCKED = auto()


class StallDoor:
    def __init__(
        self,
        door_rect: RectData,
        *,
        hinge_position: tuple[float, float] | None = None,
        hinge_side: str = "start",
        inward_direction: Point = (1, 0),
        settings: StallDoorSettings = DEFAULT_STALL_DOOR_SETTINGS,
        initial_angle_deg: float = 0.0,
    ) -> None:
        x, y, width, height = door_rect
        if width <= 0 or height <= 0:
            raise ValueError("door_rect dimensions must be positive")
        if hinge_side not in ("start", "end"):
            raise ValueError("hinge_side must be 'start' or 'end'")
        if inward_direction == (0, 0):
            raise ValueError("inward_direction must not be zero")
        if not 0 <= initial_angle_deg <= settings.max_open_angle_deg:
            raise ValueError("initial_angle_deg is outside the configured range")

        self._door_rect = door_rect
        self._length = float(max(width, height))
        self._thickness = float(min(width, height))
        self._settings = settings

        if height >= width:
            center_x = x + width / 2
            start = (center_x, float(y))
            end = (center_x, float(y + height))
            default_hinge = start if hinge_side == "start" else end
            far_end = end if hinge_side == "start" else start
        else:
            center_y = y + height / 2
            start = (float(x), center_y)
            end = (float(x + width), center_y)
            default_hinge = start if hinge_side == "start" else end
            far_end = end if hinge_side == "start" else start

        self._hinge = tuple(map(float, hinge_position)) if hinge_position else default_hinge
        if not all(isfinite(coordinate) for coordinate in self._hinge):
            raise ValueError("hinge_position must be finite")
        start_distance = hypot(start[0] - self._hinge[0], start[1] - self._hinge[1])
        end_distance = hypot(end[0] - self._hinge[0], end[1] - self._hinge[1])
        if start_distance < end_distance:
            self._hinge_side = "start"
            far_end = end
        elif end_distance < start_distance:
            self._hinge_side = "end"
            far_end = start
        else:
            self._hinge_side = hinge_side
            far_end = end if hinge_side == "start" else start
        closed_vector = (far_end[0] - self._hinge[0], far_end[1] - self._hinge[1])
        closed_length = hypot(*closed_vector)
        if closed_length == 0:
            raise ValueError("hinge_position must be at one end of the door")
        self._length = closed_length
        self._closed_axis_vector = closed_vector

        inward_length = hypot(*inward_direction)
        if not isfinite(inward_length):
            raise ValueError("inward_direction must be finite")
        inward = (inward_direction[0] / inward_length, inward_direction[1] / inward_length)
        cross = closed_vector[0] * inward[1] - closed_vector[1] * inward[0]
        dot = closed_vector[0] * inward[0] + closed_vector[1] * inward[1]
        inward_angle = degrees(atan2(cross, dot))
        if abs(inward_angle) < 1e-9 or abs(inward_angle) > 90.0 + 1e-9:
            raise ValueError("inward_direction must point perpendicular to the door")
        self._rotation_sign = 1.0 if inward_angle > 0 else -1.0

        self._angle_deg = float(initial_angle_deg)
        self._angular_velocity_deg_s = 0.0
        self._open_hold_remaining_s = settings.open_hold_s
        self._motion_state = (
            DoorMotionState.CLOSED
            if initial_angle_deg == 0
            else DoorMotionState.OPEN
        )

    @property
    def hinge(self) -> tuple[float, float]:
        return self._hinge

    @property
    def hinge_side(self) -> str:
        return self._hinge_side

    @property
    def length(self) -> float:
        return self._length

    @property
    def thickness(self) -> float:
        return self._thickness

    @property
    def angle_deg(self) -> float:
        return self._angle_deg

    @property
    def angular_velocity_deg_s(self) -> float:
        return self._angular_velocity_deg_s

    @property
    def angular_acceleration_deg_s2(self) -> float:
        return self._settings.angular_acceleration_deg_s2

    @property
    def max_close_speed_deg_s(self) -> float:
        return self._settings.max_close_speed_deg_s

    @property
    def max_open_angle_deg(self) -> float:
        return self._settings.max_open_angle_deg

    @property
    def motion_state(self) -> DoorMotionState:
        return self._motion_state

    @property
    def settings(self) -> StallDoorSettings:
        return self._settings

    @property
    def is_fully_closed(self) -> bool:
        return self._angle_deg == 0.0

    @property
    def is_fully_open(self) -> bool:
        return self._angle_deg == self._settings.max_open_angle_deg

    @property
    def corners(self) -> tuple[tuple[float, float], ...]:
        """The door panel's four corners at its current angle."""
        return self.corners_at(self._angle_deg)

    def corners_at(self, angle_deg: float) -> tuple[tuple[float, float], ...]:
        """The door panel's four corners if it stood at ``angle_deg``."""
        signed_angle = radians(self._rotation_sign * angle_deg)
        cos_angle = cos(signed_angle)
        sin_angle = sin(signed_angle)
        axis_x, axis_y = self._closed_axis
        rotated_axis = (
            axis_x * cos_angle - axis_y * sin_angle,
            axis_x * sin_angle + axis_y * cos_angle,
        )
        normal = (
            -rotated_axis[1] / self._length,
            rotated_axis[0] / self._length,
        )
        half_thickness = self._thickness / 2
        far_end = (
            self._hinge[0] + rotated_axis[0],
            self._hinge[1] + rotated_axis[1],
        )
        near_a = (
            self._hinge[0] + normal[0] * half_thickness,
            self._hinge[1] + normal[1] * half_thickness,
        )
        near_b = (
            self._hinge[0] - normal[0] * half_thickness,
            self._hinge[1] - normal[1] * half_thickness,
        )
        far_a = (
            far_end[0] + normal[0] * half_thickness,
            far_end[1] + normal[1] * half_thickness,
        )
        far_b = (
            far_end[0] - normal[0] * half_thickness,
            far_end[1] - normal[1] * half_thickness,
        )
        return near_a, far_a, far_b, near_b

    def opening_direction(self) -> tuple[float, float]:
        """Which way the panel moves as the door opens further (07D-1): a
        unit vector square to the panel at its current angle. Shut, it points
        into the stall; ajar, it turns with the panel, so a slanting door is
        also pushed open by walking into its face along the aisle."""
        signed_angle = radians(self._rotation_sign * (self._angle_deg + 90.0))
        cos_angle = cos(signed_angle)
        sin_angle = sin(signed_angle)
        axis_x, axis_y = self._closed_axis
        return (
            (axis_x * cos_angle - axis_y * sin_angle) / self._length,
            (axis_x * sin_angle + axis_y * cos_angle) / self._length,
        )

    @property
    def _closed_axis(self) -> tuple[float, float]:
        return self._closed_axis_vector

    def intersects_rect(
        self,
        rect: Sequence[float],
        *,
        angle_deg: float | None = None,
    ) -> bool:
        """Whether the door panel overlaps an axis-aligned ``(x, y, w, h)``.

        Uses the real rotated panel shape (separating axis test), not its
        bounding box. Edges that only touch do not count as overlapping.
        """
        corners = self.corners_at(
            self._angle_deg if angle_deg is None else angle_deg
        )
        return polygon_overlaps_rect(corners, rect)

    def _hits_any(
        self,
        angle_deg: float,
        obstacles: Sequence[Sequence[float]],
    ) -> bool:
        return any(
            self.intersects_rect(obstacle, angle_deg=angle_deg)
            for obstacle in obstacles
        )

    def request_open(self) -> bool:
        if self._motion_state in (DoorMotionState.OPENING, DoorMotionState.OPEN):
            return False
        self._angular_velocity_deg_s = 0.0
        self._motion_state = DoorMotionState.OPENING
        return True

    def snap_open(self) -> None:
        """Place the door fully open at once, e.g. when cleaning starts."""
        self._angle_deg = self._settings.max_open_angle_deg
        self._angular_velocity_deg_s = 0.0
        self._open_hold_remaining_s = self._settings.open_hold_s
        self._motion_state = DoorMotionState.OPEN

    def request_close(self) -> bool:
        if self.is_fully_closed:
            if self._motion_state is DoorMotionState.CLOSED:
                return False
            self._motion_state = DoorMotionState.CLOSED
            self._angular_velocity_deg_s = 0.0
            return True
        self._angular_velocity_deg_s = 0.0
        self._motion_state = DoorMotionState.CLOSING
        return True

    def update(
        self,
        dt: float,
        *,
        blocked: bool = False,
        hold_open: bool = False,
        obstacles: Iterable[Sequence[float]] = (),
    ) -> None:
        """Advance the door.

        ``obstacles`` are axis-aligned ``(x, y, w, h)`` rectangles (people).
        A closing door stops just before its panel would overlap one, and
        resumes once the way is clear. Opening is never stopped by them.
        ``blocked`` forces the door to hold still as if obstructed.
        ``hold_open`` keeps a door that has finished opening at its full
        angle; it never opens a closed door and never stops an opening door
        part-way.
        """
        obstacles = tuple(obstacles)
        if not isfinite(dt):
            raise ValueError("dt must be finite")
        if dt <= 0 or self._motion_state is DoorMotionState.CLOSED:
            return

        remaining = dt
        while remaining > 1e-12:
            if self._motion_state is DoorMotionState.CLOSED:
                break
            step = min(remaining, self._settings.physics_step_s)

            if self._motion_state is DoorMotionState.BLOCKED:
                if blocked:
                    return
                if hold_open and self.is_fully_open:
                    self._open_hold_remaining_s = self._settings.open_hold_s
                    self._motion_state = DoorMotionState.OPEN
                    return
                self._motion_state = DoorMotionState.CLOSING
            elif self._motion_state is DoorMotionState.OPEN:
                if blocked:
                    self._motion_state = DoorMotionState.BLOCKED
                    self._angular_velocity_deg_s = 0.0
                    return
                if hold_open:
                    self._open_hold_remaining_s = self._settings.open_hold_s
                    return
                hold_step = min(remaining, self._open_hold_remaining_s)
                self._open_hold_remaining_s -= hold_step
                remaining -= hold_step
                if self._open_hold_remaining_s > 1e-12:
                    return
                self._motion_state = DoorMotionState.CLOSING
                if remaining <= 1e-12:
                    return
                continue

            if self._motion_state is DoorMotionState.OPENING:
                self._angular_velocity_deg_s = self._settings.opening_speed_deg_s
                next_angle = (
                    self._angle_deg + self._settings.opening_speed_deg_s * step
                )
                if next_angle >= self._settings.max_open_angle_deg - 1e-9:
                    self._angle_deg = self._settings.max_open_angle_deg
                else:
                    self._angle_deg = next_angle
                remaining -= step
                if self.is_fully_open:
                    self._angular_velocity_deg_s = 0.0
                    self._open_hold_remaining_s = self._settings.open_hold_s
                    if blocked:
                        self._motion_state = DoorMotionState.BLOCKED
                        return
                    self._motion_state = DoorMotionState.OPEN
                continue

            if self._motion_state is DoorMotionState.CLOSING:
                if blocked or not self._advance_closing(step, obstacles):
                    self._motion_state = DoorMotionState.BLOCKED
                    self._angular_velocity_deg_s = 0.0
                    return
                remaining -= step

    def _advance_closing(
        self,
        dt: float,
        obstacles: Sequence[Sequence[float]] = (),
    ) -> bool:
        """Move one closing step; return False if an obstacle is in the way."""
        if self._angle_deg == 0.0:
            self._angular_velocity_deg_s = 0.0
            self._motion_state = DoorMotionState.CLOSED
            return True

        acceleration = self._settings.angular_acceleration_deg_s2
        safe_speed = sqrt(max(0.0, 2 * acceleration * self._angle_deg))
        target_velocity = -min(self._settings.max_close_speed_deg_s, safe_speed)
        max_velocity_change = acceleration * dt
        velocity_delta = target_velocity - self._angular_velocity_deg_s
        next_velocity = self._angular_velocity_deg_s + max(
            -max_velocity_change,
            min(max_velocity_change, velocity_delta),
        )
        next_angle = self._angle_deg + next_velocity * dt
        if next_angle <= 1e-8:
            next_angle = 0.0

        if obstacles and self._hits_any(next_angle, obstacles):
            return False

        self._angular_velocity_deg_s = next_velocity
        self._angle_deg = next_angle
        if self._angle_deg == 0.0:
            self._angular_velocity_deg_s = 0.0
            self._motion_state = DoorMotionState.CLOSED
        return True


def polygon_overlaps_rect(
    corners: Sequence[tuple[float, float]],
    rect: Sequence[float],
    *,
    epsilon: float = 1e-6,
) -> bool:
    """Separating axis test between a convex quad and an axis-aligned rect.

    ``rect`` is ``(x, y, width, height)``. Shapes that merely touch along an
    edge are treated as not overlapping, so a door resting against a player
    does not trap them.
    """
    x, y, width, height = (float(value) for value in rect[:4])
    rect_corners = (
        (x, y),
        (x + width, y),
        (x + width, y + height),
        (x, y + height),
    )
    axes = [(1.0, 0.0), (0.0, 1.0)]
    for index in range(2):
        ax = corners[index + 1][0] - corners[index][0]
        ay = corners[index + 1][1] - corners[index][1]
        if ax or ay:
            axes.append((-ay, ax))

    for axis_x, axis_y in axes:
        length = hypot(axis_x, axis_y)
        axis_x, axis_y = axis_x / length, axis_y / length
        door_projection = [px * axis_x + py * axis_y for px, py in corners]
        rect_projection = [px * axis_x + py * axis_y for px, py in rect_corners]
        if (
            max(door_projection) <= min(rect_projection) + epsilon
            or max(rect_projection) <= min(door_projection) + epsilon
        ):
            return False
    return True
