"""The player's classmates at their desks (M4-4, the big map).

``FloorWays.seated`` says who sits where on a floor: in the player's class
(``FloorWays.home``) some of the seats from the start, each by a pupil who
may get up, walk to a restroom as an NPC and sit down there again; in the
other classes only whoever came back while the player looks. Whoever sits
is an ``NPC`` too, but only for who they are (``NPC.looks_like``): nothing
walks or collides while they sit, the chair does.
"""

from __future__ import annotations

from collections.abc import Sequence
from random import Random

from classroom_ways import Seat
from gender import Gender
from map_data import floor_label
from npc import NPC
from traffic_settings import TrafficSettings

# How many of the 35 seats (the player's own not among them) are sat in when
# the bell rings (the user): the others are out already.
CLASSMATES = 28
# Out of the chair: round towards the aisle, then up (the view shows it:
# frontend3d.desks3d). The NPC stands beside its chair, and waits that long.
TURN_OUT_S, STAND_UP_S = 0.5, 0.8
GET_UP_S = TURN_OUT_S + STAND_UP_S


def classmates(seats: Sequence[Seat], floor: int, random: Random) -> dict[Seat, NPC]:
    """Who sits in which of ``seats``, half of them girls; ``random``: not
    the game's, whose numbers are drawn as before."""
    chosen = sorted(random.sample(seats, CLASSMATES), key=lambda seat: seat.index)
    genders = [Gender.FEMALE, Gender.MALE] * (CLASSMATES // 2)
    random.shuffle(genders)
    kinds = TrafficSettings().npc_types
    found: dict[Seat, NPC] = {}
    for seat, gender in zip(chosen, genders):
        kind = random.choices([kind for kind, _ in kinds[gender]], [share for _, share in kinds[gender]])[0]
        name = f"class-{seat.class_number}-{floor_label(floor)}-seat-{seat.index}"
        found[seat] = kind(name, name, walk_speed=random.uniform(120, 160))
    return found


__all__ = ["CLASSMATES", "GET_UP_S", "STAND_UP_S", "TURN_OUT_S", "classmates"]
