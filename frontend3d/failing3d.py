"""G3: the failure (GameState.FAILING, FAILING_S): the live view trembles
(harder and harder), slowly looks down and sinks a little; menu3d darkens
its edges over it and fades it out, then the results. Only the camera
(placed again each frame by View3D.sync): nothing of the game's."""

from __future__ import annotations

from math import pi, sin

from frontend3d.world3d import PX_PER_M

LOOK_DOWN_DEG = 38.0
LEAN_DEG = 6.0  # rolled over a little
SINK_PX = 22.0  # the knees going (px; the camera is in metres)
SHAKE_DEG = (0.25, 1.1)  # the trembling, at the start and at the end


def ease(share: float) -> float:
    share = max(0.0, min(1.0, share))
    return share * share * (3 - 2 * share)


def falter(camera, share: float, seconds: float) -> None:
    """The camera (at the player's eye) ``share`` of the way through the
    failure, ``seconds`` into it."""
    going = ease(share)
    shake = SHAKE_DEG[0] + (SHAKE_DEG[1] - SHAKE_DEG[0]) * share
    t = seconds
    camera.setH(camera.getH() + shake * (sin(31 * t) + 0.5 * sin(53 * t + 1.0)) * 0.6)
    pitch = camera.getP() - LOOK_DOWN_DEG * going + shake * (sin(41 * t + 2.0) + 0.5 * sin(67 * t)) * 0.6
    camera.setP(max(-85.0, pitch))
    camera.setR(camera.getR() + LEAN_DEG * going + shake * 0.5 * sin(23 * t + 0.5))
    camera.setZ(camera.getZ() - SINK_PX / PX_PER_M * going)


# B5 (the user): caught in the other gender's restroom, the player shakes
# their head: the view swings this far each way, this many times over.
HEAD_SHAKE_DEG = 25.0
HEAD_SHAKES = 2.5
HEAD_EASE = 0.15  # (share of the shaking spent swinging up to full, and down)


def shake_head(camera, share: float) -> None:
    """The camera (at the player's eye) ``share`` of the way through the
    shaking of the head: left and right, nothing else."""
    share = max(0.0, min(1.0, share))
    swing = min(1.0, share / HEAD_EASE, (1.0 - share) / HEAD_EASE)
    camera.setH(camera.getH() + HEAD_SHAKE_DEG * swing * sin(2 * pi * HEAD_SHAKES * share))


def darkness(share: float) -> tuple[float, float]:
    """How dark the edges are (0..1), and the whole view (the fade out)."""
    return 0.9 * ease(share / 0.8), ease((share - 0.55) / 0.45)
