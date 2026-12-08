from dataclasses import dataclass
from enum import Enum


class FailureReason(Enum):
    URGENCY = "urgency"
    GIVE_UP = "give_up"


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
    final_urgency: float | None = None
