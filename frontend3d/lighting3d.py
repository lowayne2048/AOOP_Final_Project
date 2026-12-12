"""T1-3: the light: ambient, a soft light from one side (walls shade apart),
and a key light straight down from the ceiling of the floor the player is
on, casting shadows (per-pixel lighting: Panda3D's shader generator).

The key light's shadows come only from what is on that floor: its view is
an orthographic box from just under the ceiling down to just under the
floor, round the player, so the floors above (their slabs) never shade it.
1 and 2 in the game turn the shadows and the per-pixel lighting off and
on, to compare.
"""

from __future__ import annotations

from frontend3d.world3d import PX_PER_M

AMBIENT = (0.42, 0.42, 0.44, 1)
FILL = (0.32, 0.32, 0.30, 1)
KEY = (0.55, 0.55, 0.52, 1)
SHADOW_SIZE = 2048
SHADOW_AREA_M = 30.0  # the key light's view across, round the player
UNDER_CEILING_M = 0.02
BELOW_FLOOR_M = 0.05


# M1c-2: the shadows' camera sees only what has this bit (everything, but
# what is hidden from it: classroom3d's lamps).
SHADOW_CAMERA_BIT = 20


class Lighting:
    def __init__(self, render, shadows: bool = True, per_pixel: bool = True) -> None:
        from panda3d.core import AmbientLight, BitMask32, DirectionalLight

        self.render = render
        ambient = render.attachNewNode(AmbientLight("ambient"))
        ambient.node().setColor(AMBIENT)
        fill = render.attachNewNode(DirectionalLight("fill"))
        fill.node().setColor(FILL)
        fill.setHpr(35, -50, 0)
        key = render.attachNewNode(DirectionalLight("ceiling"))
        key.node().setColor(KEY)
        key.setHpr(0, -90, 0)  # straight down
        key.node().setCameraMask(BitMask32.bit(SHADOW_CAMERA_BIT))
        self.key = key
        for light in (ambient, fill, key):
            render.setLight(light)
        self.shadows = self.per_pixel = None
        self.set_per_pixel(per_pixel)
        self.set_shadows(shadows)

    def set_per_pixel(self, on: bool) -> None:
        self.per_pixel = on
        if on:
            self.render.setShaderAuto()
        else:
            self.render.setShaderOff()

    def set_shadows(self, on: bool) -> None:
        self.shadows = on
        self.key.node().setShadowCaster(on, SHADOW_SIZE, SHADOW_SIZE)
        if on:
            lens = self.key.node().getLens()
            lens.setFilmSize(SHADOW_AREA_M, SHADOW_AREA_M)

    def follow(self, x_m: float, y_m: float, floor_px: float, ceiling_px: float) -> None:
        """Over the player at (``x_m``, ``y_m``) (world metres), on a floor
        ``floor_px`` up with its ceiling ``ceiling_px`` over it."""
        top = (floor_px + ceiling_px) / PX_PER_M - UNDER_CEILING_M
        self.key.setPos(x_m, y_m, top)
        lens = self.key.node().getLens()
        lens.setNearFar(0.0, ceiling_px / PX_PER_M - UNDER_CEILING_M + BELOW_FLOOR_M)
