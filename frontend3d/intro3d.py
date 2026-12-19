"""G2: the loading screen and the class between two breaks: the photos of
the campus (tools/intro_shots.py took them in the game), each slowly
panned and zoomed, with a line of the story under it.

The last photo is the track from above, the camera where the fly-in
(game3d.fly_in) starts, so the photo gives way to the live view unseen.
"""

from __future__ import annotations

from pathlib import Path

from frontend3d.screen2d import Layer
from map_data import SCREEN_SIZE

PHOTOS = Path(__file__).resolve().parent.parent / "assets" / "intro"

# The photo, the line under it, and how it moves: zoom from, zoom to,
# and the middle's drift across the photo (px of the 1280x720 screen).
SLIDES = (
    ("gate", "早上七點半，你和平常一樣走進校門。", 1.00, 1.08, (0, -10)),
    ("courtyard", "早餐店的冰奶茶，今天好像特別大杯。", 1.08, 1.00, (-30, 0)),
    ("pond", "第一節課還沒上完，肚子就開始不對勁。", 1.00, 1.07, (25, 5)),
    ("hallway", "下課鐘一響，大家都往同一個方向走……", 1.06, 1.00, (40, 0)),
    ("restroom", "……廁所。", 1.00, 1.10, (0, 0)),
    ("track", "撐住。這節下課，一定要搶到隔間。", 1.10, 1.00, (0, 0)),
)
# Where tools/intro_shots.py stood the camera for each photo, and where it
# looked: campus metres (x east, y north) and metres up, or ("map", x px,
# y px, floor) and metres over it. "track" is where the fly-in starts.
SHOTS = {
    "gate": ((170.0, -9.0, 1.7), (170.0, 48.0, 13.0)),
    "courtyard": ((136.0, 90.0, 1.7), (170.0, 48.0, 17.0)),
    "track": ((262.0, 236.0, 22.0), (215.0, 178.0, 0.0)),
    "pond": ((274.0, 82.0, 2.6), (296.0, 58.0, 0.0)),
    "hallway": (("map", 2350.0, 553.0, 2, 1.6), ("map", 1300.0, 553.0, 2, 1.2)),
    "restroom": (("map", 540.0, 345.0, 2, 1.65), ("map", 380.0, 105.0, 2, 0.9)),
}
FADE_S = 0.5  # one photo into the next; the last into the live view
# The fly-in: through the classroom's window (this far out and in, px),
# the share of the time to the window, through it, and on to the desk.
WINDOW_OUT_PX = 160
WINDOW_IN_PX = 90
LEGS = (0.55, 0.15, 0.30)


def world_point(spot):
    """A shot's point in the 3D world (metres)."""
    from campus_plan import to_map
    from frontend3d.world3d import PX_PER_M, floor_height, to_world

    if spot[0] == "map":
        _, x, y, floor, up = spot
        return to_world(x, y, floor_height(floor) + up * PX_PER_M)
    x, y, up = spot
    return to_world(*to_map(x, y), up * PX_PER_M)


def _ease(share: float) -> float:
    share = max(0.0, min(1.0, share))
    return share * share * (3 - 2 * share)


def _catmull(p0, p1, p2, p3, t: float):
    return tuple(
        0.5 * (2 * b + (c - a) * t + (2 * a - 5 * b + 4 * c - d) * t * t + (3 * b - a - 3 * c + d) * t ** 3)
        for a, b, c, d in zip(p0, p1, p2, p3)
    )


def fly_path(points, share: float):
    """Through ``points`` (start, outside the window, inside it, the eye),
    ``share`` of the way in time (LEGS)."""
    ends = [points[0], *points, points[-1]]
    so_far = 0.0
    for leg, length in enumerate(LEGS):
        if share <= so_far + length or leg == len(LEGS) - 1:
            t = max(0.0, min(1.0, (share - so_far) / length))
            return _catmull(ends[leg], ends[leg + 1], ends[leg + 2], ends[leg + 3], t)
        so_far += length
    return points[-1]


def fly_in(camera, share: float, window: tuple[float, float], scratch) -> None:
    """G2: the camera ``share`` of the way from the track photo's place to
    where it is now (the player's eye), through the classroom window at
    ``window`` (map px of the window's middle, outside; the eye's height).
    ``scratch``: a spare NodePath to work out where things look."""
    from panda3d.core import Point3

    from frontend3d.world3d import PX_PER_M

    end, end_quat = tuple(camera.getPos()), camera.getQuat()
    start = world_point(SHOTS["track"][0])
    x, y = window
    outside = (x / PX_PER_M, -(y - WINDOW_OUT_PX) / PX_PER_M, end[2])
    inside = (x / PX_PER_M, -(y + WINDOW_IN_PX) / PX_PER_M, end[2])
    points = (start, outside, inside, end)
    eased = _ease(share)
    here = fly_path(points, eased)

    def looking(at, toward):
        scratch.setPos(*at)
        scratch.lookAt(Point3(*toward))
        return scratch.getQuat()

    photo = looking(start, world_point(SHOTS["track"][1]))
    ahead = looking(here, fly_path(points, min(1.0, eased + 0.06))) if eased < 0.999 else end_quat
    quat = _blend(photo, ahead, _ease(share / 0.2))
    quat = _blend(quat, end_quat, _ease((share - 0.65) / 0.35))
    camera.setPos(*here)
    camera.setQuat(quat)


def _blend(a, b, share: float):
    """From quaternion ``a`` to ``b`` (the short way)."""
    if a.dot(b) < 0:
        b = -b
    mixed = a * (1 - share) + b * share
    mixed.normalize()
    return mixed
CAPTION_Y = 655
BAND = (8, 12, 18, 150)
WHITE = (255, 255, 255)
PALE = (210, 218, 228)


def slide_at(index: int, t: float, length: float) -> tuple[float, tuple[float, float]]:
    """How far zoomed and where the middle is, ``t`` of ``length`` seconds in
    (held at the end)."""
    _, _, start, end, (dx, dy) = SLIDES[index]
    share = max(0.0, min(1.0, t / length))
    share = share * share * (3 - 2 * share)  # (eased)
    middle = (SCREEN_SIZE[0] / 2 + dx * (share - 0.5), SCREEN_SIZE[1] / 2 + dy * (share - 0.5))
    return start + (end - start) * share, middle


class IntroView(Layer):
    """Draws the photos over the 3D view (over the HUD, under the menus)."""

    def __init__(self, render2d, font=None) -> None:
        from panda3d.core import Filename, SamplerState, TexturePool, loadPrcFileData

        super().__init__(render2d, "intro", 45, font)
        loadPrcFileData("", "textures-power-2 none")  # (kept 1280x720, not shrunk)
        self.textures = []
        for name, *_ in SLIDES:
            texture = TexturePool.loadTexture(Filename.fromOsSpecific(str(PHOTOS / f"{name}.jpg")))
            texture.setMinfilter(SamplerState.FT_linear)
            self.textures.append(texture)
        self._shown: tuple | None = None

    def show(self, manager, size: tuple[int, int]) -> None:
        from scenes import CLASS_TIME_S, FLY_IN_S, SLIDE_S, GameState

        state = manager.state
        layers: list = []  # (photo, zoom, middle, alpha)
        texts: list = []
        if state is GameState.LOADING:
            last = len(SLIDES) - 1
            index = min(int(manager.intro_s / SLIDE_S), last)
            t = manager.intro_s - index * SLIDE_S
            if index > 0 and t < FADE_S:
                layers.append((index - 1, *slide_at(index - 1, SLIDE_S + t, SLIDE_S), 1.0))
            layers.append((index, *slide_at(index, t, SLIDE_S), min(1.0, t / FADE_S) if index > 0 else 1.0))
            texts.append((SLIDES[index][1], CAPTION_Y, 30, WHITE))
            hint = "按任意鍵略過" if manager.world_ready else "載入中……"
            texts.append((hint, 30, 20, PALE, "right"))
        elif state is GameState.FLY_IN:
            gone = FLY_IN_S - manager.ending_left_s
            if gone < FADE_S:
                last = len(SLIDES) - 1
                layers.append((last, *slide_at(last, 1e9, SLIDE_S), 1.0 - gone / FADE_S))
        elif state is GameState.IN_CLASS:
            index = (manager.break_number - 1) % len(SLIDES)
            t = CLASS_TIME_S - manager.class_left_s
            layers.append((index, *slide_at(index, t, CLASS_TIME_S), min(1.0, t / FADE_S)))
            texts.append((f"第 {manager.break_number + 1} 節上課中……", CAPTION_Y, 30, WHITE))
        key = (tuple((i, round(z, 3), (round(m[0], 1), round(m[1], 1)), round(a, 2)) for i, z, m, a in layers),
               tuple(texts), size)
        if key == self._shown:
            return
        self._shown = key
        self.root.getChildren().detach()
        if not layers or min(size) <= 0:
            return
        self.fit(size)
        width, height = SCREEN_SIZE
        for index, zoom, (x, y), alpha in layers:
            card = self.card((x - width * zoom / 2, y - height * zoom / 2, width * zoom, height * zoom), (255, 255, 255))
            card.setTexture(self.textures[index])
            card.setColor(1, 1, 1, alpha)
        for text, y, size_px, color, *align in texts:
            if align:
                self.text(text, width - 30, height - y, size_px, color, "right")
            else:
                self.text(text, width / 2, y, size_px, color, behind=BAND)
