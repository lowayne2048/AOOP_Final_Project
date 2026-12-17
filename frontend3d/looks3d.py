"""How each pupil looks: what ``figure3d`` draws. Only seen: the bodies
that collide stay the game's, and nothing here draws from the game's random
numbers. A pupil's look comes from a seed of its own (its id and the pace
the game drew for it), so it is the same each time that pupil is seen, the
same again in a game with the same ``--seed``, and another in another game.
"""

from __future__ import annotations

from dataclasses import dataclass
from random import Random


@dataclass(frozen=True)
class Look:
    gender: str  # "male", "female"
    height: float  # m
    style: str  # of the hair (figure3d)
    hair: str = "black"  # colors3d.HAIRS
    skin: str = "light"  # colors3d.SKINS
    build: str = "average"  # "slim", "average", "sturdy"
    grade: int = 2
    tone: str = "plain"  # or with ``second``: "roots" (its crown), "ends", "streaks"
    second: str = "black"
    fringe: str = "straight"  # a girl's: FRINGES
    long_fringe: bool = False  # down to the eyes
    tuft: bool = False  # a lock standing up on the crown
    eye_color: int = 0
    eyes: float = 1.0  # how open
    brows: float = 0.0  # -1 worried, 1 stern
    smile: float = 0.6
    glasses: bool = False
    mask: bool = False
    watch: bool = False
    earrings: bool = False
    clip: int | None = None  # hair clips: which of colors3d.CLIPS
    band: int | None = None  # a hair band
    bow: int | None = None  # bows where the hair is tied
    socks: str = "white"  # a girl's: SOCKS
    untidy: bool = False  # a boy: the shirt out, its collar open; a girl: short socks


# How often each is seen (shares; of a hundred where they add up to it).
HEIGHTS = {"female": (1.58, 0.045, 1.50, 1.70), "male": (1.71, 0.050, 1.60, 1.82)}  # mean, spread, least, most
BUILDS = {"slim": 25, "average": 55, "sturdy": 20}
SKINS = {"fair": 25, "light": 40, "medium": 22, "tan": 10, "deep": 3}
HAIRS = {
    "female": {
        "black": 24, "brown_black": 13, "brown": 13, "chestnut": 8, "light_brown": 5, "ash": 4,
        "pink": 6, "mint": 5, "teal": 5, "lime": 4, "orange": 5, "blond": 5, "navy": 2, "wine": 1,
    },
    "male": {
        "black": 35, "brown_black": 19, "brown": 14, "chestnut": 7, "light_brown": 3, "ash": 2,
        "wine": 6, "navy": 6, "orange": 3, "blond": 3, "teal": 1, "mint": 1,
    },
}
DYED = {"blond": 34, "orange": 14, "wine": 14, "pink": 10, "lime": 8, "mint": 8, "navy": 6, "ash": 6}
TONES = {"plain": 84, "roots": 6, "ends": 5, "streaks": 5}
DYED_TONES = {"plain": 45, "roots": 27, "ends": 13, "streaks": 15}
NATURAL = ("black", "brown_black", "brown", "chestnut", "light_brown", "ash")
STYLES = {
    "female": {
        "bob": 11, "long_straight": 11, "medium": 10, "ponytail": 9, "low_ponytail": 8, "half_up": 7,
        "hime": 6, "long_wavy": 6, "side_ponytail": 6, "twin_tails": 5, "braids": 5, "pixie": 5,
        "short_girl": 4, "bun": 4, "drills": 3,
    },
    "male": {
        "short_boy": 20, "spiky": 14, "parted_boy": 11, "sweep": 11, "fluffy": 11, "middle_part": 9,
        "buzz": 8, "wavy": 6, "one_eye": 6, "curly_crop": 4,
    },
}
FRINGES = {"straight": 28, "parted": 17, "swept": 20, "middle": 15, "point": 14, "one_eye": 6}
EYE_COLORS = {0: 36, 1: 20, 2: 12, 3: 12, 4: 8, 5: 7, 6: 5}
SOCKS = {"white": 55, "dark": 25, "tights": 20}
TIED = ("ponytail", "low_ponytail", "half_up", "side_ponytail", "twin_tails", "drills")  # a bow fits them


@dataclass(frozen=True)
class Manner:
    """What a personality changes (chances of one; ranges)."""

    dyed: float = 0.0
    untidy: float = 0.06
    glasses: float = 0.22
    long_fringe: float = 0.05
    earrings: float = 0.05
    eyes: tuple[float, float] = (0.88, 1.08)
    brows: tuple[float, float] = (-0.4, 0.4)
    smile: tuple[float, float] = (0.3, 1.3)


MANNERS = {
    "normal": Manner(),
    "delinquent": Manner(
        dyed=0.80, untidy=0.85, glasses=0.04, earrings=0.45, eyes=(0.66, 0.90), brows=(0.6, 1.3), smile=(-0.4, 0.5)
    ),
    "loner": Manner(glasses=0.45, long_fringe=0.65, eyes=(0.70, 0.95), brows=(-0.9, -0.1), smile=(-0.5, 0.3)),
}
MASK, WATCH, CLIP, BAND, BOW, TUFT = 0.07, 0.15, 0.18, 0.08, 0.35, 0.14


def _pick(random: Random, shares: dict):
    return random.choices(list(shares), list(shares.values()))[0]


def random_look(random: Random, gender: str, manner: str = "normal", grade: int = 2) -> Look:
    """One pupil's look by the shares above. Everything is drawn every
    time, used or not, so a change of one share leaves the others' draws."""
    from frontend3d.colors3d import CLIPS

    ways, girl = MANNERS[manner], gender == "female"
    mean, spread, least, most = HEIGHTS[gender]
    height = min(most, max(least, random.gauss(mean, spread)))
    style, build, skin = _pick(random, STYLES[gender]), _pick(random, BUILDS), _pick(random, SKINS)
    own, dyed, is_dyed = _pick(random, HAIRS[gender]), _pick(random, DYED), random.random() < ways.dyed
    tone, dyed_tone, streak = _pick(random, TONES), _pick(random, DYED_TONES), _pick(random, DYED)
    root = random.choice(("black", "brown_black"))
    fringe, eye_color, socks = _pick(random, FRINGES), _pick(random, EYE_COLORS), _pick(random, SOCKS)
    eyes, brows, smile = (random.uniform(*span) for span in (ways.eyes, ways.brows, ways.smile))
    glasses, long_fringe, untidy, earrings = (
        random.random() < share for share in (ways.glasses, ways.long_fringe, ways.untidy, ways.earrings)
    )
    mask, watch, clipped, banded, bowed, tuft = (random.random() < share for share in (MASK, WATCH, CLIP, BAND, BOW, TUFT))
    clip, band, bow = (random.randrange(len(CLIPS)) for _ in range(3))
    hair, tone = (dyed, dyed_tone) if is_dyed else (own, tone)
    # Its own color at the roots shows only under a lighter one; ends and
    # streaks are always of another color.
    second = root if tone == "roots" else streak
    if (tone == "roots" and hair in NATURAL[:4]) or (tone == "ends" and second == hair) or (tone == "streaks" and second == hair):
        tone = "plain"
    return Look(
        gender, round(height, 3), style, hair, skin, build, grade, tone, second, fringe, long_fringe, tuft and style != "buzz", eye_color,
        round(eyes, 3), round(brows, 3), round(smile, 3), glasses, mask, watch, earrings,
        clip if clipped and girl and not banded else None, band if banded and girl else None,
        bow if bowed and style in TIED else None, socks, untidy,
    )


def manner_of(npc) -> str:
    from npc import DelinquentPersonality, LonerPersonality

    if isinstance(npc, DelinquentPersonality):
        return "delinquent"
    return "loner" if isinstance(npc, LonerPersonality) else "normal"


def grade_of(npc_id: str) -> int:
    """The floor whose restroom its id names (1F: the first year), or
    (M5-2a) the grade of a pupil's id; anyone else is of the player's
    floor."""
    from class_roster import grade_of_code
    from map_data import HOME_FLOOR, floor_of

    grade = grade_of_code(npc_id)
    if grade is not None:
        return grade
    try:
        return floor_of(npc_id.rpartition("-npc-")[0])
    except ValueError:
        return HOME_FLOOR


def look_of(npc) -> Look:
    """This NPC's look, always the same (M4-4: a classmate's, its own)."""
    npc = getattr(npc, "looks_like", None) or npc
    return random_look(Random(f"{npc.npc_id}:{npc.walk_speed!r}"), str(npc.gender), manner_of(npc), grade_of(npc.npc_id))
