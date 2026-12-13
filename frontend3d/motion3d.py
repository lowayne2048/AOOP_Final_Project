"""How a pupil moves (figure3d.Figure's joints): walking, and the little
movements of someone standing. Only seen: it follows where the game puts
the NPC and changes nothing.

A step is as long as the legs' swing makes it, and the steps follow the
distance really covered, so the foot on the floor stays where it is however
fast the game walks the NPC; with nothing covered (standing, the game
paused) the legs come to rest.
"""

from __future__ import annotations

from dataclasses import dataclass
from math import asin, cos, degrees, pi, radians, sin
from random import Random

from frontend3d.figure3d import ANKLE_M

FULL_SPEED_M_S = 2.8  # the legs swing their widest from here on (V5's clock runs double)
SWING_DEG = {"male": (13.0, 27.0), "female": (12.0, 24.0)}  # a thigh, creeping and at full speed
KNEE_DEG = 52.0  # bent the most, the foot passing under
ARM_SHARE, ELBOW_DEG = 0.80, (10.0, 34.0)  # of the legs' swing; standing and at full speed
LEAN_DEG, TWIST_DEG = 3.5, 4.0
SIDESTEP_DEG = 6.0  # legs apart, crabbing sideways
SETTLE_PER_S = 7.0  # how fast a walk sets in and dies away
MOVING_M_S = 0.05
JUMP_M = 0.5  # in one frame: put somewhere else, not walked
# Between the joints, in the figure's own sizes (figure3d._legs): hip to
# knee, knee to ankle.
LEG = {"male": (0.40, 0.48 - ANKLE_M), "female": (0.38, 0.44 - ANKLE_M)}


@dataclass(frozen=True)
class Pose:
    """Degrees; forward is positive (knees: how far bent)."""

    thighs: tuple[float, float] = (0.0, 0.0)
    knees: tuple[float, float] = (0.0, 0.0)
    feet: tuple[float, float] = (0.0, 0.0)  # the toes up
    apart: float = 0.0
    arms: tuple[float, float] = (0.0, 0.0)
    elbows: tuple[float, float] = (0.0, 0.0)
    lean: float = 0.0
    tilt: float = 0.0
    twist: float = 0.0
    look: tuple[float, float] = (0.0, 0.0)  # the head: to the side, up


STRAIGHT = Pose()


class Motion:
    """One pupil's movement: its place in the stride and how much of a walk
    it is in."""

    def __init__(self, gender: str, name: str = "") -> None:
        random = Random(f"motion {name}")
        self.swing, self.leg = SWING_DEG[gender], LEG[gender]
        self.phase = random.uniform(0, 2 * pi)  # of the stride (two steps)
        self.clock = random.uniform(0, 60)  # of the little movements
        self.pace = random.uniform(0.85, 1.15)
        self.walking = 0.0  # 0 standing, 1 walking
        self.speed = 0.0  # m/s, as seen
        self.sideways = 0.0
        self.last: tuple[float, float] | None = None

    def swing_deg(self) -> float:
        low, high = self.swing
        return low + (high - low) * min(1.0, self.speed / FULL_SPEED_M_S)

    def step_length(self, size: float = 1.0) -> float:
        """m covered from one foot to the other (``size``: the figure's
        scale)."""
        return 2 * sum(self.leg) * size * sin(radians(self.swing_deg()))

    def take_up(self, place: tuple[float, float], velocity: tuple[float, float], dt: float) -> None:
        """M4-3: in sight from now on, standing at ``place`` or walking there
        at ``velocity`` (m/s): in the middle of its walk, not setting off."""
        speed = (velocity[0] ** 2 + velocity[1] ** 2) ** 0.5
        moving = speed > MOVING_M_S
        self.walking, self.speed = (1.0, speed) if moving else (0.0, 0.0)
        self.sideways = 0.0
        self.last = (place[0] - velocity[0] * dt, place[1] - velocity[1] * dt)

    def update(self, place: tuple[float, float], dt: float, size: float = 1.0, sideways: bool = False) -> Pose:
        """``place``: where it stands now (m)."""
        covered = 0.0
        if self.last is not None:
            covered = ((place[0] - self.last[0]) ** 2 + (place[1] - self.last[1]) ** 2) ** 0.5
            if covered > JUMP_M:
                covered = 0.0
        self.last = place
        if dt <= 0:
            return self.pose()
        self.clock += dt
        share = min(1.0, SETTLE_PER_S * dt)
        speed = covered / dt
        moving = speed > MOVING_M_S
        self.speed += (speed - self.speed) * (1.0 if moving and self.walking < 0.05 else min(1.0, 2 * share)) if moving else 0.0
        self.walking += ((1.0 if moving else 0.0) - self.walking) * share
        if self.walking < 0.001:
            self.walking = 0.0
        self.sideways += ((1.0 if sideways else 0.0) - self.sideways) * share
        self.phase = (self.phase + pi * covered / self.step_length(size)) % (2 * pi)
        return self.pose()

    def pose(self) -> Pose:
        ahead = self.walking * (1 - 0.8 * self.sideways)
        fast = min(1.0, self.speed / FULL_SPEED_M_S)
        swing = self.swing_deg() * ahead
        thighs, knees, feet, arms, elbows = [], [], [], [], []
        for turn in (self.phase % (2 * pi), (self.phase + pi) % (2 * pi)):  # left, right
            # Ahead at pi / 2, behind at 3 pi / 2. Between them the foot bears
            # the weight, going back as fast as the body goes on; then it
            # comes through, the knee bent.
            if pi / 2 <= turn <= 3 * pi / 2:
                thigh = degrees(asin(sin(radians(swing)) * (2 - 2 * turn / pi)))
                knee = 0.0
                foot = -thigh  # flat on the floor
            else:
                share = ((turn - 3 * pi / 2) % (2 * pi)) / pi
                eased = share * share * (3 - 2 * share)
                thigh = swing * (2 * eased - 1) + 5.0 * ahead * sin(pi * share)
                knee = KNEE_DEG * (0.55 + 0.45 * fast) * self.walking * max(0.0, sin(pi * share ** 0.85)) ** 1.5
                foot = -(thigh - knee) * (2 * abs(share - 0.5)) ** 2 + 9.0 * ahead * sin(pi * share) ** 2  # its toes clear of the floor
            thighs.append(thigh)
            knees.append(knee)
            feet.append(foot)
            arms.append(-swing * ARM_SHARE * sin(turn))
            elbows.append(ELBOW_DEG[0] * self.walking + (ELBOW_DEG[1] - ELBOW_DEG[0]) * fast * ahead * (0.65 - 0.35 * sin(turn)))
        # Standing: the weight from one foot to the other, a look about.
        still, t = 1 - self.walking, self.clock * self.pace
        shift = still * sin(0.55 * t)
        ease = (max(0.0, shift), max(0.0, -shift))  # the leg that rests
        glance = still * sin(0.37 * t) * max(0.0, sin(0.23 * t + 1.0))
        return Pose(
            (thighs[0] + 2.0 * ease[0], thighs[1] + 2.0 * ease[1]),
            (knees[0] + 4.0 * ease[0], knees[1] + 4.0 * ease[1]),
            (feet[0] + 2.0 * ease[0], feet[1] + 2.0 * ease[1]),
            SIDESTEP_DEG * self.walking * self.sideways * max(0.0, sin(2 * self.phase)),
            (arms[0] + still * 1.2 * sin(0.9 * t), arms[1] + still * 1.2 * sin(0.9 * t + 0.8)),
            (elbows[0] + still * 6.0, elbows[1] + still * 6.0),
            LEAN_DEG * fast * ahead,
            0.9 * shift,
            TWIST_DEG * ahead * sin(self.phase),
            (13.0 * glance, still * 2.0 * sin(0.31 * t)),
        )


def ankle_drop(leg: tuple[float, float], thigh: float, knee: float) -> float:
    """How far under the hip the ankle is, in the figure's sizes."""
    return leg[0] * cos(radians(thigh)) + leg[1] * cos(radians(thigh - knee))


def strike(figure, pose: Pose) -> None:
    """Puts the figure's joints as ``pose`` says, its lower foot on the
    floor."""
    joints = figure.joints
    for index, (name, side) in enumerate((("left", -1), ("right", 1))):
        joints[f"leg_{name}"].setHpr(0, pose.thighs[index], -side * pose.apart)
        joints[f"shin_{name}"].setP(-pose.knees[index])
        joints[f"foot_{name}"].setP(pose.feet[index])
        joints[f"arm_{name}"].setP(pose.arms[index])
        joints[f"forearm_{name}"].setP(pose.elbows[index])
    joints["trunk"].setHpr(pose.twist, -pose.lean, pose.tilt)
    joints["head"].setHpr(pose.look[0] - pose.twist, pose.look[1] + pose.lean, -pose.tilt)
    leg = LEG[figure.look.gender]
    reach = max(ankle_drop(leg, thigh, knee) for thigh, knee in zip(pose.thighs, pose.knees))
    figure.body_node.setZ((reach - sum(leg)) * figure.lift)
    # The skirt gives way to whichever leg is ahead, and behind.
    figure.sway(max(0.0, *pose.thighs) / 26.0, max(0.0, *(-thigh for thigh in pose.thighs), *(0.5 * knee - 8 for knee in pose.knees)) / 26.0)
