"""G1: the leaderboard."""

from leaderboard import Leaderboard, Record, new_record


def _record(succeeded: bool, break_number: int, second: float) -> Record:
    return new_record(succeeded, None if succeeded else "urgency", break_number, second, "male")


def test_successes_first_the_earliest_first_then_failures_the_longest_lasting_first() -> None:
    board = Leaderboard()
    games = [
        _record(False, 2, 10.0),
        _record(True, 3, 5.0),
        _record(True, 1, 170.0),
        _record(False, 6, 2.0),
        _record(True, 1, 40.5),
        _record(False, 2, 90.0),
    ]
    for game in games:
        board.add(game)

    assert [(r.succeeded, r.break_number, r.second) for r in board.ranked()] == [
        (True, 1, 40.5), (True, 1, 170.0), (True, 3, 5.0),
        (False, 6, 2.0), (False, 2, 90.0), (False, 2, 10.0),
    ]
    assert len(board.top(4)) == 4


def test_the_place_given_is_the_new_ones_even_when_tied_with_an_older() -> None:
    board = Leaderboard()
    assert board.add(_record(True, 2, 30.0)) == 1
    assert board.add(_record(True, 2, 30.0)) == 2
    assert board.add(_record(True, 1, 99.0)) == 1


def test_it_is_kept_in_its_file_and_read_again(tmp_path) -> None:
    path = tmp_path / "saves" / "leaderboard.json"
    board = Leaderboard(path)
    board.add(_record(True, 4, 12.34))
    board.add(_record(False, 7, 100.0))

    again = Leaderboard(path)
    assert again.ranked() == board.ranked()
    assert again.ranked()[0].second == 12.3  # kept to a tenth


def test_a_broken_file_starts_the_board_again(tmp_path) -> None:
    path = tmp_path / "leaderboard.json"
    path.write_text("not json", encoding="utf-8")
    assert Leaderboard(path).records == []
