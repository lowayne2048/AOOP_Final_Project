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

# The photo, the line under it, and how it moves (G2.1): from one framing to
# another, each (zoom, x, y): how much bigger than just filling the screen,
# and the point of the photo (its share across, down) in the middle of the
# screen; that point is kept far enough in that the photo always fills it
# (``framing``), so a photo that zooms out starts zoomed in, and a wide one
# (WIDE) pans a little way across it, slowly (G2.1: as smooth as a zoom).
SLIDES = (
    ("gate", "早上七點半，你和平常一樣走進校門。", ((1.0, 0.5, 0.5), (1.12, 0.5, 0.42))),
    ("courtyard", "早餐店的冰奶茶，今天好像特別大杯。", ((1.12, 0.42, 0.45), (1.0, 0.5, 0.5))),
    ("pond", "第一節課還沒上完，肚子就開始不對勁。", ((1.0, 0.5, 0.5), (1.1, 0.6, 0.6))),
    ("hallway", "下課鐘一響，大家都往同一個方向走……", ((1.0, 0.5, 0.5), (1.14, 0.5, 0.5))),
    ("restroom", "……廁所。", ((1.0, 0.44, 0.5), (1.0, 0.56, 0.5))),
    ("track", "撐住。這節下課，一定要搶到隔間。", ((1.1, 0.5, 0.5), (1.0, 0.5, 0.5))),
)
# G2.1: the class between two breaks: two of these, the next two each time
# (``class_photos``), so one class never shows the last one's. G5-3 (the
# user): the class as long as its music, CLASS_SHOWN of them.
CLASS_SLIDES = (
    ("class_hallway", ((1.0, 0.43, 0.5), (1.0, 0.57, 0.5))),  # from the hallway, panned right
    ("class_aisle", ((1.0, 0.5, 0.5), (1.16, 0.5, 0.45))),  # low in the aisle, in to the front
    ("class_front", ((1.0, 0.5, 0.5), (1.14, 0.5, 0.55))),  # from the teacher's desk, in to them
    ("class_corner_low", ((1.0, 0.5, 0.5), (1.12, 0.5, 0.5))),  # the back corner, low, under the desks
    ("class_ceiling", ((1.15, 0.5, 0.5), (1.0, 0.5, 0.5))),  # from the ceiling, a little forward
    ("class_corner", ((1.0, 0.5, 0.5), (1.14, 0.5, 0.5))),  # the back corner on the track's side, high
)
CLASS_SHOWN = 4
WIDE = 1600  # the wide photos' width (720 high), as if the camera stood back
# Where tools/intro_shots.py stood the camera for each photo, and where it
# looked: campus metres (x east, y north) and metres up, or ("map", x px,
# y px, floor) and metres over it; wide or not. "track" is where the
# fly-in starts; the classroom is the boys' (3, on 2F: blackboard east).
SHOTS = {
    "gate": ((170.0, -9.0, 1.7), (170.0, 48.0, 13.0), False),
    "courtyard": ((136.0, 90.0, 1.7), (170.0, 48.0, 17.0), False),
    "track": ((262.0, 236.0, 22.0), (215.0, 178.0, 0.0), False),
    "pond": ((274.0, 82.0, 2.6), (296.0, 58.0, 0.0), False),
    "hallway": (("map", 2350.0, 553.0, 2, 1.6), ("map", 1300.0, 553.0, 2, 1.2), False),
    "restroom": (("map", 540.0, 345.0, 2, 1.65), ("map", 380.0, 105.0, 2, 0.9), True),
    "class_hallway": (("map", 2440.0, 560.0, 2, 1.7), ("map", 2440.0, 200.0, 2, 1.35), True),
    "class_aisle": (("map", 2150.0, 239.0, 2, 0.75), ("map", 2628.0, 239.0, 2, 1.3), False),
    "class_front": (("map", 2605.0, 239.0, 2, 1.8), ("map", 2250.0, 239.0, 2, 0.6), False),
    "class_ceiling": (("map", 2290.0, 239.0, 2, 2.6), ("map", 2365.0, 239.0, 2, 0.0), False),
    "class_corner": (("map", 2140.0, 24.0, 2, 2.4), ("map", 2560.0, 420.0, 2, 0.5), False),
    "class_corner_low": (("map", 2150.0, 32.0, 2, 0.45), ("map", 2520.0, 330.0, 2, 0.6), False),
}
SHOT_FOV = {"class_ceiling": 100.0}  # (degrees across the 1280; the others the game's)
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


RAMP = 0.3  # of a slide's time spent speeding up, and slowing down at the end


def glide(share: float) -> float:
    """G2.1: how far along a slide's move is ``share`` of its time in: at
    one speed but for the RAMP at either end (a pan stays slow, its top
    speed only 1 / (1 - RAMP) times the mean, not smoothstep's 1.5)."""
    share = max(0.0, min(1.0, share))
    top = 1 / (1 - RAMP)
    if share < RAMP:
        return top * share * share / (2 * RAMP)
    if share > 1 - RAMP:
        return 1 - top * (1 - share) ** 2 / (2 * RAMP)
    return top * (share - RAMP / 2)


def slide_at(motion, t: float, length: float) -> tuple[float, float, float]:
    """The framing (zoom, x, y) of ``motion`` (SLIDES), ``t`` of ``length``
    seconds in (``glide``; held at the end)."""
    (z0, x0, y0), (z1, x1, y1) = motion
    share = glide(t / length)
    return z0 + (z1 - z0) * share, x0 + (x1 - x0) * share, y0 + (y1 - y0) * share


def framing(zoom: float, x: float, y: float, aspect: float) -> tuple[float, float, float, float]:
    """G2.1: where a photo ``aspect`` wide (to its height) is drawn on the
    screen (left, top, width, height, px of SCREEN_SIZE) for a framing: as
    big as filling the screen ``zoom`` times, the point (x, y) of it in the
    middle of the screen, as near as it can be without the photo leaving an
    edge of the screen bare."""
    width, height = SCREEN_SIZE
    high = max(1.0, width / (height * aspect)) * zoom * height
    wide = high * aspect
    x = min(max(x, width / 2 / wide), 1 - width / 2 / wide)
    y = min(max(y, height / 2 / high), 1 - height / 2 / high)
    return width / 2 - x * wide, height / 2 - y * high, wide, high


class IntroView(Layer):
    """Draws the photos over the 3D view (over the HUD, under the menus)."""

    def __init__(self, render2d, font=None) -> None:
        from panda3d.core import Filename, SamplerState, TexturePool, loadPrcFileData

        super().__init__(render2d, "intro", 45, font)
        loadPrcFileData("", "textures-power-2 none")  # (kept as they are, not shrunk)
        self.textures = {}
        for name, *_ in (*SLIDES, *CLASS_SLIDES):
            texture = TexturePool.loadTexture(Filename.fromOsSpecific(str(PHOTOS / f"{name}.jpg")))
            texture.setMinfilter(SamplerState.FT_linear)
            self.textures[name] = texture
        self._shown: tuple | None = None

    @staticmethod
    def class_photos(break_number: int) -> tuple:
        """The CLASS_SHOWN photos (CLASS_SLIDES) of the class after
        ``break_number``: the next ones in turn."""
        first = CLASS_SHOWN * break_number % len(CLASS_SLIDES)
        return tuple(CLASS_SLIDES[(first + i) % len(CLASS_SLIDES)] for i in range(CLASS_SHOWN))

    def show(self, manager, size: tuple[int, int]) -> None:
        from scenes import CLASS_TIME_S, FLY_IN_S, SLIDE_S, GameState

        state = manager.state
        layers: list = []  # (photo, (zoom, x, y), alpha)
        texts: list = []
        if state is GameState.LOADING:
            last = len(SLIDES) - 1
            index = min(int(manager.intro_s / SLIDE_S), last)
            t = manager.intro_s - index * SLIDE_S
            if index > 0 and t < FADE_S:
                name, _, motion = SLIDES[index - 1]
                layers.append((name, slide_at(motion, SLIDE_S + t, SLIDE_S), 1.0))
            name, line, motion = SLIDES[index]
            layers.append((name, slide_at(motion, t, SLIDE_S), min(1.0, t / FADE_S) if index > 0 else 1.0))
            texts.append((line, CAPTION_Y, 30, WHITE))
            hint = "按任意鍵略過" if manager.world_ready else "載入中……"
            texts.append((hint, 30, 20, PALE, "right"))
        elif state is GameState.FLY_IN:
            gone = FLY_IN_S - manager.ending_left_s
            if gone < FADE_S:
                name, _, motion = SLIDES[-1]
                layers.append((name, slide_at(motion, 1e9, SLIDE_S), 1.0 - gone / FADE_S))
        elif state is GameState.IN_CLASS:
            photos = self.class_photos(manager.break_number)
            t = CLASS_TIME_S - manager.class_left_s
            each = CLASS_TIME_S / len(photos)
            index = min(int(t / each), len(photos) - 1)
            at = t - index * each
            if index > 0 and at < FADE_S:  # the one before, under it as it fades in
                name, motion = photos[index - 1]
                layers.append((name, slide_at(motion, each + at, each + FADE_S), 1.0))
            name, motion = photos[index]
            layers.append((name, slide_at(motion, at, each + FADE_S), min(1.0, t / FADE_S) if index == 0 else min(1.0, at / FADE_S)))
            texts.append((f"第 {manager.break_number + 1} 節上課中……", CAPTION_Y, 30, WHITE))
            texts.append(("按任意鍵略過", 30, 20, PALE, "right"))  # G5-3
        key = (tuple((name, tuple(round(v, 4) for v in at), round(a, 2)) for name, at, a in layers), tuple(texts), size)
        if key == self._shown:
            return
        self._shown = key
        self.root.getChildren().detach()
        if not layers or min(size) <= 0:
            return
        self.fit(size)
        width, height = SCREEN_SIZE
        for name, at, alpha in layers:
            texture = self.textures[name]
            card = self.card(framing(*at, texture.getXSize() / max(1, texture.getYSize())), (255, 255, 255))
            card.setTexture(texture)
            card.setColor(1, 1, 1, alpha)
        for text, y, size_px, color, *align in texts:
            if align:
                self.text(text, width - 30, height - y, size_px, color, "right")
            else:
                self.text(text, width / 2, y, size_px, color, behind=BAND)
