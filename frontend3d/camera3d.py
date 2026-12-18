"""T1-1: Panda3D's camera, looking as FirstPersonCamera (fp_camera) says:
80 degrees across, eye level 42 % of the way down the view."""

from __future__ import annotations

from fp_camera import DEFAULT_FOV_DEG, DEFAULT_HORIZON
from frontend3d.world3d import heading, pitch, to_world

NEAR_M = 0.05
FAR_M = 500.0  # M1c-6b: across the campus and the town past its wall


def setup_lens(lens, aspect: float, fov_deg: float = DEFAULT_FOV_DEG, horizon: float = DEFAULT_HORIZON) -> None:
    lens.setAspectRatio(aspect)
    lens.setFov(fov_deg)  # across; up and down follows from the aspect
    lens.setNearFar(NEAR_M, FAR_M)
    # Eye level ``horizon`` of the way down: the view's middle moved up.
    lens.setFilmOffset(0, (horizon - 0.5) * lens.getFilmSize()[1])


def place_camera(camera, x: float, y: float, eye: float, yaw_deg: float, pitch_deg: float = 0.0) -> None:
    """At map point (x, y), ``eye`` px over the ground floor's floor."""
    camera.setPos(*to_world(x, y, eye))
    camera.setHpr(heading(yaw_deg), pitch(pitch_deg), 0)
