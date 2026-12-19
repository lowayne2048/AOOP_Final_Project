"""G1: the leaderboard: how every game ended, kept in a JSON file.

The successes first, the earliest first (the break, then the second of
it); then the failures, the one that lasted longest first (the user,
2026-12-19). With no file (tests), it is kept in memory only.
"""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass
from datetime import date
from pathlib import Path

SAVES = Path(__file__).resolve().parent / "saves" / "leaderboard.json"


@dataclass(frozen=True)
class Record:
    succeeded: bool
    reason: str | None  # game_session.FailureReason's value; None when it succeeded
    break_number: int
    second: float  # of that break
    gender: str
    day: str  # ISO date

    def rank_key(self) -> tuple:
        if self.succeeded:
            return (0, self.break_number, self.second)
        return (1, -self.break_number, -self.second)


def new_record(succeeded: bool, reason: str | None, break_number: int, second: float, gender: str) -> Record:
    return Record(succeeded, reason, break_number, round(second, 1), gender, date.today().isoformat())


class Leaderboard:
    def __init__(self, path: Path | None = None) -> None:
        self.path = path
        self.records: list[Record] = []
        if path is not None and path.exists():
            try:
                self.records = [Record(**entry) for entry in json.loads(path.read_text(encoding="utf-8"))]
            except (ValueError, TypeError):
                self.records = []  # a broken file starts the board again

    def add(self, record: Record) -> int:
        """Keeps it (and writes the file); returns its place, from 1."""
        self.records.append(record)
        if self.path is not None:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            self.path.write_text(
                json.dumps([asdict(r) for r in self.records], ensure_ascii=False, indent=1), encoding="utf-8"
            )
        return next(place for place, kept in enumerate(self.ranked(), 1) if kept is record)

    def ranked(self) -> list[Record]:
        """Ties: the earlier kept first (sorted is stable)."""
        return sorted(self.records, key=Record.rank_key)

    def top(self, count: int = 10) -> list[Record]:
        return self.ranked()[:count]
