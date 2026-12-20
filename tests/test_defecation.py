"""G4-5a (the user): sitting on the toilet, the player pushes it out (E or
the left button), as many pushes as the urgency; not by one E any more."""

from __future__ import annotations

import pygame
import pytest

from defecation import PUSH_GAP_S, PUSHES_PER_PERCENT, SIT_DROP_PX, Defecation
from scenes import CLASS_TIME_S, GameState
from tests.big_map import keys
from tests.test_toilet_use import _start_in_restroom, _walk_to_toilet
from urgency import UrgencySystem


def _urgency(lasting: float, a_while: float) -> UrgencySystem:
    urgency = UrgencySystem()
    urgency.base_urgency, urgency.temporary_urgency = lasting, a_while
    return urgency


def test_as_many_pushes_as_the_urgency_and_half_out_half_left() -> None:
    urgency = _urgency(30.0, 20.0)
    sitting = Defecation(object(), urgency)
    assert sitting.needed == 50 * PUSHES_PER_PERCENT
    assert Defecation(object(), _urgency(10.0, 0.0)).needed == 10 * PUSHES_PER_PERCENT
    for k in range(25):
        assert sitting.push(k * PUSH_GAP_S, urgency)
    assert urgency.base_urgency == pytest.approx(15.0) and urgency.temporary_urgency == pytest.approx(10.0)
    assert sitting.left == pytest.approx(0.5) and not sitting.done
    for k in range(25, 50):
        sitting.push(k * PUSH_GAP_S, urgency)
    assert sitting.done and urgency.total_urgency == 0
    assert not sitting.push(60.0, urgency)  # (all out)


def test_no_more_than_ten_pushes_a_second_count() -> None:
    urgency = _urgency(50.0, 0.0)
    sitting = Defecation(object(), urgency)
    counted = sum(sitting.push(k * 0.02, urgency) for k in range(50))  # (50 in one second)
    assert counted == round(1.0 / PUSH_GAP_S) and sitting.pushes == counted


def _sitting(urgency: float = 30.0):
    manager, scene = _start_in_restroom("mens", "male")
    stall = _walk_to_toilet(manager, scene, "mens-1")
    manager.urgency.base_urgency, manager.urgency.temporary_urgency = urgency, 0.0
    manager.handle_event(pygame.event.Event(pygame.KEYDOWN, {"key": pygame.K_e}))
    assert manager.defecation is not None and manager.defecation.stall is stall
    return manager, scene


def _push(manager, click: bool = False) -> None:
    manager.update(PUSH_GAP_S, keys())
    if click:
        manager.handle_event(pygame.event.Event(pygame.MOUSEBUTTONDOWN, {"button": 1, "pos": (1, 1)}), (640, 360))
    else:
        manager.handle_event(pygame.event.Event(pygame.KEYDOWN, {"key": pygame.K_e}))


def test_sitting_it_grows_no_more_and_the_player_stays_put() -> None:
    manager, scene = _sitting()
    position = manager.player.position.copy()
    eyes = scene.fp_camera().eye_height
    for _ in range(60):
        manager.update(1 / 60, keys())
    assert manager.urgency.total_urgency == 30.0 and manager.player.position == position
    manager.stand_up()
    assert scene.fp_camera().eye_height - eyes == pytest.approx(SIT_DROP_PX) and SIT_DROP_PX > 20  # (lower, sitting)


def test_e_and_the_left_button_push_and_all_out_it_is_a_success() -> None:
    manager, scene = _sitting(10.0)
    for k in range(9):
        _push(manager, click=k % 2 == 1)
    assert manager.state is GameState.PLAYING and manager.defecation.pushes == 9
    assert manager.urgency.total_urgency == pytest.approx(1.0)
    _push(manager)
    assert manager.state is GameState.SUCCESS and manager.defecation is None
    assert manager.attempt.succeeded and manager.attempt.final_urgency == 0


def test_a_way_key_stands_up_and_what_is_out_stays_out() -> None:
    manager, scene = _sitting(20.0)
    for _ in range(10):
        _push(manager)
    assert manager.urgency.total_urgency == pytest.approx(10.0)
    position = manager.player.position.copy()
    manager.update(0.2, keys(pygame.K_s))
    assert manager.defecation is None and manager.player.position != position
    assert manager.urgency.total_urgency == pytest.approx(10.0, abs=0.1)
    assert manager.state is GameState.PLAYING
    manager.handle_event(pygame.event.Event(pygame.MOUSEBUTTONDOWN, {"button": 1, "pos": (1, 1)}), (640, 360))
    assert manager.defecation is None  # (standing, the button is no push)


def test_not_out_by_the_bell_back_at_the_desk_as_it_is() -> None:
    manager, scene = _sitting(40.0)
    for _ in range(20):
        _push(manager)
    manager.break_s = manager.break_length_s
    manager.update(1 / 60, keys())
    assert manager.state is GameState.IN_CLASS
    for _ in range(round(CLASS_TIME_S * 60) + 2):
        manager.update(1 / 60, keys())
    assert manager.state is GameState.PLAYING and manager.break_number == 2 and manager.defecation is None
    assert manager.urgency.base_urgency == pytest.approx(20.0 + 10.0, abs=0.2)  # (half out, and the class)
    assert manager.current_scene.current_stall() is None
