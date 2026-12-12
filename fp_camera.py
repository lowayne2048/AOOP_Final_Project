"""Where the player looks from, in first person (R1a; drawn by frontend3d).

Angles follow the map: x grows to the right, y downwards, so a yaw of -90°
looks up the map ("north") and its right-hand side is +x.
"""

from __future__ import annotations

from dataclasses import dataclass

# R1c.1: how wide the view is and where eye level sits on it (a fraction of
# its height from the top; above the middle looks a little down), chosen by
# the user (a settings menu may later let players choose).
DEFAULT_FOV_DEG = 80.0
DEFAULT_HORIZON = 0.42
# M1a: how far the view looks up or down (degrees either way).
FP_PITCH_LIMIT_DEG = 35.0


@dataclass
class FirstPersonCamera:
    position: tuple[float, float]
    yaw_deg: float = -90.0
    # M1a: looking up (positive) or down (negative), degrees.
    pitch_deg: float = 0.0
    # M2a: how high the eyes are over the floor (px; map_data.FP_EYE_HEIGHT
    # standing on it, more or less on a staircase).
    eye_height: float = 80.0
