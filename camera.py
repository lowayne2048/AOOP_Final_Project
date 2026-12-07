from __future__ import annotations

import math


class Camera:
    def __init__(
        self,
        world_width: float,
        viewport_width: float,
        smoothing: float = 6.0,
    ) -> None:
        self.world_width = world_width
        self.viewport_width = viewport_width
        self.smoothing = smoothing
        self.x = 0.0

    @property
    def max_x(self) -> float:
        return max(0.0, self.world_width - self.viewport_width)

    def follow(self, target_x: float, dt: float) -> None:
        desired_x = target_x - self.viewport_width / 2
        blend = 1 - math.exp(-self.smoothing * max(0.0, dt))
        self.x += (desired_x - self.x) * blend
        self.x = min(self.max_x, max(0.0, self.x))

    def center_on(self, target_x: float) -> None:
        self.x = min(self.max_x, max(0.0, target_x - self.viewport_width / 2))
