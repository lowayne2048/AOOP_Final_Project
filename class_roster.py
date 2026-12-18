"""Who is in each class (M5-2a, the big map).

Every class has one pupil to a seat (35: the player's seat, the same one in
every classroom, has no chair), the same people all through a game; each is
in one place at a time (``Whereabouts``), so no class ever has more than 36
people, the player's counting them. Whoever walks to a restroom is one of
them: the walking NPC's ``looks_like`` is the pupil (classroom_ways'
FloorWays has the rosters of its floor, floor_journey picks who goes).

Each pupil goes once a break: back at their desk, they stay. Those out of
the room at the bell are nowhere on the map; the ones in a restroom then
are taken from them, and come back to their seats like everyone else.

A pupil's id says where they sit (``pupil_code``): ``2-1-66`` sits in class
2-1, in the sixth row from the blackboard, sixth seat from the windows.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping, Sequence
from enum import Enum
from random import Random

from body_shape import Body
from classmates import CLASSMATES
from classroom_ways import ClassroomWays, Seat
from floor_plan import COLUMNS
from gender import Gender
from npc import NPC
from traffic_settings import FLOOR_TRAFFIC_SETTINGS


class Whereabouts(Enum):
    AT_DESK = "at desk"  # in the classroom since the bell: may go
    AWAY = "away"  # an NPC walks as them
    BACK = "back"  # in the classroom again, not going this break
    OUT = "out"  # out of the room at the bell, nowhere on the map


def pupil_code(floor: int, seat: Seat) -> str:
    """Grade (the floor), class, row from the blackboard and seat from the
    windows: ``2-1-66``."""
    row, column = divmod(seat.index, COLUMNS)
    return f"{floor}-{seat.class_number}-{row + 1}{column + 1}"


def grade_of_code(code: str) -> int | None:
    """The grade a pupil's id names; None for any other id."""
    head, dash, _ = code.partition("-")
    return int(head) if dash and head.isdigit() else None


class ClassRoster:
    """The pupils of one class and where each of them is."""

    def __init__(self, floor: int, number: int, members: Mapping[Seat, NPC], at_desk: Iterable[Seat]) -> None:
        self.floor, self.number = floor, number
        self.members = dict(members)
        self._sitting = frozenset(at_desk)
        self.reset()

    def reset(self) -> None:
        """M5-3b: a new break, the same people where they were at the first
        bell."""
        self._where = {
            seat: Whereabouts.AT_DESK if seat in self._sitting else Whereabouts.OUT for seat in self.members
        }
        # How many have walked out of the room, and back in, this break.
        self.left = 0
        self.returned = 0

    def where(self, seat: Seat) -> Whereabouts:
        return self._where[seat]

    def seats(self, where: Whereabouts, kind: type[NPC] | None = None) -> list[Seat]:
        """The seats of those ``where`` (of ``kind``, if given), front to back."""
        return [
            seat
            for seat in sorted(self.members, key=lambda seat: seat.index)
            if self._where[seat] is where and (kind is None or type(self.members[seat]) is kind)
        ]

    def count(self, where: Whereabouts) -> int:
        return sum(place is where for place in self._where.values())

    @property
    def in_the_room(self) -> int:
        return self.count(Whereabouts.AT_DESK) + self.count(Whereabouts.BACK)

    def go(self, seat: Seat) -> NPC:
        """The pupil of ``seat`` sets off (from their desk, or from wherever
        they were at the bell); returns them."""
        place = self._where[seat]
        if place not in (Whereabouts.AT_DESK, Whereabouts.OUT):
            raise ValueError(f"{self.members[seat].npc_id} is {place.value}: cannot go")
        if place is Whereabouts.AT_DESK:
            self.left += 1
        self._where[seat] = Whereabouts.AWAY
        return self.members[seat]

    def back(self, seat: Seat) -> None:
        """The pupil of ``seat`` is at their desk again."""
        if self._where[seat] is not Whereabouts.AWAY:
            raise ValueError(f"{self.members[seat].npc_id} is {self._where[seat].value}: cannot come back")
        self._where[seat] = Whereabouts.BACK
        self.returned += 1


def class_roster(
    room: ClassroomWays, floor: int, random: Random, bodies: Mapping[str, Body] | None = None
) -> ClassRoster:
    """A class of ``room``'s seats: CLASSMATES of them at their desks at the
    bell (M5-3c: all), half of those girls (the odd one either), the rest
    out of the room; each of a kind
    drawn by their floor's shares, with ``bodies``' body for their gender
    (the one they walk with). ``random``: not the game's, whose numbers are
    drawn as before."""
    seats = sorted(room.seats, key=lambda seat: seat.index)
    sitting = random.sample(seats, CLASSMATES)
    genders = [Gender.FEMALE, Gender.MALE] * (CLASSMATES // 2)
    random.shuffle(genders)
    gender_of = dict(zip(sorted(sitting, key=lambda seat: seat.index), genders))
    kinds = FLOOR_TRAFFIC_SETTINGS[floor].npc_types
    members: dict[Seat, NPC] = {}
    for seat in seats:
        gender = gender_of.get(seat) or random.choice((Gender.FEMALE, Gender.MALE))
        kind = random.choices([kind for kind, _ in kinds[gender]], [share for _, share in kinds[gender]])[0]
        code = pupil_code(floor, seat)
        members[seat] = pupil = kind(code, code, walk_speed=random.uniform(120, 160))
        if bodies is not None:
            pupil.set_body(bodies[pupil.gender])
    return ClassRoster(floor, room.number, members, sitting)


def class_rosters(
    rooms: Mapping[int, ClassroomWays], floor: int, random: Random, bodies: Mapping[str, Body] | None = None
) -> dict[int, ClassRoster]:
    """Every class of a floor, ``random`` drawn from in class order."""
    return {number: class_roster(rooms[number], floor, random, bodies) for number in sorted(rooms)}


def everyone(rosters: Sequence[ClassRoster]) -> list[NPC]:
    return [npc for roster in rosters for npc in roster.members.values()]


__all__ = ["ClassRoster", "Whereabouts", "class_roster", "class_rosters", "everyone", "grade_of_code", "pupil_code"]
