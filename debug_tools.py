"""The developer tools' clock (07T-2a): run the game slower, faster or a
frame at a time. frontend3d.debug3d has the keys and what is shown (RF-2a:
the top-down tools are gone).

In debug mode every update is one fixed 1/60 s frame, as in the tests;
going faster runs several of them per drawn frame. When the computer
cannot keep up, time runs slower rather than skipping.
"""

from __future__ import annotations

FRAME_S = 1 / 60
SPEEDS = (1, 2, 4, 8)
# Running behind, at most this many frames of catching up per drawn frame
# (for each step of speed); the rest of the lag is dropped.
MAX_CATCH_UP = 2


class DebugClock:
    """How many fixed frames to run for each drawn frame."""

    def __init__(self, speed: int = 1) -> None:
        if speed not in SPEEDS:
            raise ValueError(f"speed must be one of {SPEEDS}")
        self.speed = speed
        self.paused = False
        self._step = False
        self._owed_s = 0.0

    def toggle_pause(self) -> None:
        self.paused = not self.paused
        self._owed_s = 0.0

    def step(self) -> None:
        """While paused: run one frame next time."""
        if self.paused:
            self._step = True

    def slower(self) -> None:
        self.speed = SPEEDS[max(0, SPEEDS.index(self.speed) - 1)]

    def faster(self) -> None:
        self.speed = SPEEDS[min(len(SPEEDS) - 1, SPEEDS.index(self.speed) + 1)]

    def frames(self, real_dt: float) -> int:
        """Frames to run now, ``real_dt`` seconds after the last call."""
        if self.paused:
            frames = 1 if self._step else 0
            self._step = False
            return frames
        self._owed_s += max(0.0, real_dt) * self.speed
        frames = int(self._owed_s / FRAME_S + 1e-9)
        limit = self.speed * MAX_CATCH_UP
        if frames > limit:
            frames = limit
            self._owed_s = 0.0
        else:
            self._owed_s -= frames * FRAME_S
        return frames
