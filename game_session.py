from dataclasses import dataclass
from enum import Enum


class FailureReason(Enum):
    URGENCY = "urgency"
    GIVE_UP = "give_up"
    CAUGHT = "caught"  # B5: seen in the other gender's restroom
    LATE = "late"  # G4-5b: still in the other gender's restroom at the bell


@dataclass
class CharacterSession:
    gender: str
    class_number: int
    failures: int = 0
    successes: int = 0
    attempts_started: int = 0


@dataclass
class Attempt:
    number: int
    active: bool = True
    failure_reason: FailureReason | None = None
    succeeded: bool = False
    elapsed_s: float = 0.0
    breaks: int = 1  # M5-3b: how many breaks it has lasted into
    break_s: float = 0.0  # G1: how far into the last break it ended
    final_urgency: float | None = None
