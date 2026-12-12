"""A0: turning the view by moving the mouse (frontend3d/mouse_look.py)."""

from __future__ import annotations

from types import SimpleNamespace

import pytest

from frontend3d.input3d import InputAdapter
from frontend3d.mouse_look import PATIENCE, MouseLook


class Window:
    """1280x720, in front; the pointer goes where it is put if ``warps``."""

    def __init__(self, warps: bool = True) -> None:
        self.at, self.warps, self.front, self.hidden = [100, 90], warps, True, False

    def getXSize(self): return 1280
    def getYSize(self): return 720
    def getProperties(self): return SimpleNamespace(getForeground=lambda: self.front)
    def getPointer(self, _): return SimpleNamespace(getX=lambda x=self.at[0]: x, getY=lambda y=self.at[1]: y)
    def requestProperties(self, props): self.hidden = props.getCursorHidden()

    def movePointer(self, _, x, y):
        if self.warps:
            self.at = [x, y]
        return True

    def mouse(self, dx, dy):
        self.at = [self.at[0] + dx, self.at[1] + dy]


def test_each_frame_gives_how_far_the_mouse_moved_however_far_it_goes() -> None:
    window = Window()
    look = MouseLook(window)
    assert look.move(True) == (0, 0) and window.hidden  # going to the middle turns nothing
    assert look.move(True) == (0, 0)
    for _ in range(50):  # much further than the window is wide
        window.mouse(60, -7)
        assert look.move(True) == (60, -7)
    assert look.move(True) == (0, 0)


def test_the_pointer_is_free_when_paused_or_in_another_window() -> None:
    window = Window()
    look = MouseLook(window)
    look.move(True)
    assert look.move(False) is None and not window.hidden
    window.mouse(300, 200)
    assert look.move(True) == (0, 0) and window.hidden  # back: nothing turns
    assert look.move(True) == (0, 0)
    window.front = False
    assert look.move(True) is None and not window.hidden


def test_tab_frees_the_pointer_while_playing_and_a_click_takes_it_back() -> None:
    window = Window()
    look = MouseLook(window)
    look.move(True), look.move(True)
    look.toggle()
    assert look.move(True) is None and not window.hidden
    window.mouse(400, -300)  # to the window's buttons
    assert look.move(True) is None
    look.take()
    assert look.move(True) == (0, 0) and window.hidden  # nothing turns
    assert look.move(True) == (0, 0)
    look.toggle(), look.move(True)
    look.toggle()  # Tab again does as well
    assert look.move(True) == (0, 0) and window.hidden


def test_the_input_method_is_taken_off_the_window_on_windows_only(monkeypatch) -> None:
    import ctypes

    from frontend3d import env

    calls = []

    def associate(window, context):
        calls.append((window, context))

    window = SimpleNamespace(getWindowHandle=lambda: SimpleNamespace(getIntHandle=lambda: 4242))
    windll = SimpleNamespace(imm32=SimpleNamespace(ImmAssociateContext=associate))
    monkeypatch.setattr(ctypes, "windll", windll, raising=False)
    monkeypatch.setattr(env.sys, "platform", "linux")
    assert not env.no_input_method(window) and calls == []
    monkeypatch.setattr(env.sys, "platform", "win32")
    assert env.no_input_method(window) and calls == [(4242, None)]


@pytest.mark.parametrize("start", [(100, 90), (650, 350)])
def test_where_the_pointer_cannot_be_moved_dragging_is_left(start) -> None:
    window = Window(warps=False)
    window.at = list(start)
    look = MouseLook(window)
    given = [look.move(True) for _ in range(PATIENCE + 3)]
    assert given[-1] is None and not look.works and not window.hidden


def test_in_wsl_the_pointer_is_left_alone_and_dragging_turns_the_view(monkeypatch, tmp_path) -> None:
    from frontend3d import env

    gpu = tmp_path / "dxg"
    monkeypatch.setattr(env, "WSL_GPU", gpu)
    assert env.pointer_can_be_moved()
    gpu.touch()
    window = Window()
    look = MouseLook(window, env.pointer_can_be_moved())
    assert [look.move(True) for _ in range(5)] == [None] * 5
    assert window.at == [100, 90] and not window.hidden and look.hint() == "drag to look round"


@pytest.mark.parametrize("dx, dy", [(8, -3), (-640, 41)])
def test_the_game_turns_by_the_whole_move(dx, dy) -> None:
    from frontend3d import replay
    from scenes import FP_DRAG_DEG_PER_PX

    manager = replay.start_route("V5")
    yaw, pitch = manager.player.yaw_deg, manager.player.pitch_deg
    adapter = InputAdapter()
    adapter.look(dx, dy)
    for event in adapter.take_events():
        manager.handle_event(event)
    turned = (manager.player.yaw_deg - yaw - dx * FP_DRAG_DEG_PER_PX) % 360
    assert min(turned, 360 - turned) < 1e-6
    assert manager.player.pitch_deg == pytest.approx(pitch - dy * FP_DRAG_DEG_PER_PX)
