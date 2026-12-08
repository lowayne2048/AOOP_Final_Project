from enum import StrEnum


class Gender(StrEnum):
    """Gender of a character or restroom.

    A StrEnum, so it compares equal to the plain "male"/"female" strings the
    player and character session already use.
    """

    MALE = "male"
    FEMALE = "female"
