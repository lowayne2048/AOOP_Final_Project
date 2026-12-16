"""A2a: the menus of the 3D view (frontend3d/menu3d.py, game3d.Game3D)."""

from __future__ import annotations

from types import SimpleNamespace

import pytest

pytest.importorskip("panda3d")

from panda3d.core import NodePath  # noqa: E402

from frontend3d import menu3d, replay  # noqa: E402
from frontend3d.game3d import Frontend, Game3D  # noqa: E402
from frontend3d.menu3d import WindowAction, fitted, menu_of  # noqa: E402
from game_session import FailureReason  # noqa: E402
from hud import GameOverAction, GiveUpAction, PauseMenuAction  # noqa: E402
from scenes import GameState, StartScene  # noqa: E402

SIZES = [(1280, 720), (2880, 1800), (700, 900)]


class Window:
    def __init__(self, size) -> None:
        self.size, self.asked = size, []

    def getXSize(self): return self.size[0]
    def getYSize(self): return self.size[1]
    def requestProperties(self, props): self.asked.append(props)
    def getProperties(self): return SimpleNamespace(hasOrigin=lambda: True, getXOrigin=lambda: 70, getYOrigin=lambda: 40)


def _game(size=(1280, 720)) -> Game3D:
    """The 3D game without a real window."""
    game = object.__new__(Game3D)
    quits = []
    game.base = SimpleNamespace(
        win=Window(size), userExit=lambda: quits.append(True), quits=quits, alt=False,
        pipe=SimpleNamespace(getDisplayWidth=lambda: 2880, getDisplayHeight=lambda: 1800),
    )
    game.base.mouseWatcherNode = SimpleNamespace(isButtonDown=lambda name: name == "alt" and game.base.alt)
    game.frontend = Frontend(replay.start_route("restroom"), NodePath("render"), NodePath("camera"))
    game.windowed = None
    game.at = None
    game._pointer = lambda: game.at
    return game


def _put(game, state) -> None:
    manager = game.frontend.manager
    if state is GameState.GAME_OVER:
        manager.finish_attempt(FailureReason.GIVE_UP)
    elif state is GameState.SUCCESS:
        manager.complete_attempt()
    elif state is GameState.START:
        manager.change_character()
    else:
        manager.state = state
    assert manager.state is state


def _press_button(game, action) -> None:
    """The mouse on the middle of that button, pressed, and a frame."""
    button = next(b for b in game.menu().buttons if b.action == action)
    scale, left, top = fitted(game.base.win.size)
    x, y, width, height = button.rect
    game.at = (left + (x + width / 2) * scale, top + (y + height / 2) * scale)
    game._press("mouse1")
    game.frontend.step(1 / 60)


@pytest.mark.parametrize("size", SIZES)
@pytest.mark.parametrize(
    "state, action, after",
    [
        (GameState.PAUSED, PauseMenuAction.RESUME, GameState.PLAYING),
        (GameState.PAUSED, PauseMenuAction.RESTART, GameState.RESTART_CONFIRM),
        (GameState.RESTART_CONFIRM, GiveUpAction.CANCEL, GameState.PAUSED),
        (GameState.RESTART_CONFIRM, GiveUpAction.GIVE_UP, GameState.GAME_OVER),
        (GameState.GAME_OVER, GameOverAction.RETRY, GameState.PLAYING),
        (GameState.GAME_OVER, GameOverAction.CHANGE_CHARACTER, GameState.START),
        (GameState.SUCCESS, GameOverAction.RETRY, GameState.PLAYING),
        (GameState.SUCCESS, GameOverAction.CHANGE_CHARACTER, GameState.START),
        (GameState.START, "female", GameState.PLAYING),
    ],
)
def test_each_button_does_what_it_does_in_the_game(size, state, action, after) -> None:
    game = _game(size)
    _put(game, state)
    _press_button(game, action)
    manager = game.frontend.manager
    assert manager.state is after
    if action == "female":
        assert manager.player.gender == "female" and not isinstance(manager.current_scene, StartScene)


def test_the_window_buttons_fill_the_screen_go_back_and_quit() -> None:
    game = _game()
    _put(game, GameState.PAUSED)
    assert "全螢幕" in [b.label for b in game.menu().buttons]
    _press_button(game, WindowAction.FULLSCREEN)
    full = game.base.win.asked[-1]
    assert full.getUndecorated() and (full.getXSize(), full.getYSize()) == (2880, 1800)
    assert "視窗模式" in [b.label for b in game.menu().buttons]
    game.base.win.size = (2880, 1800)
    _press_button(game, WindowAction.FULLSCREEN)
    back = game.base.win.asked[-1]
    assert not back.getUndecorated()
    assert (back.getXSize(), back.getYSize(), back.getXOrigin(), back.getYOrigin()) == (1280, 720, 70, 40)
    game.base.win.size = (1280, 720)
    assert game.base.quits == []
    _press_button(game, WindowAction.QUIT)
    assert game.base.quits == [True] and game.frontend.manager.state is GameState.PAUSED


def test_a_click_beside_the_buttons_does_nothing_and_turns_nothing() -> None:
    game = _game()
    _put(game, GameState.PAUSED)
    yaw = game.frontend.manager.player.yaw_deg
    for game.at in ((200, 200), (300, 260), None):
        game._press("mouse1")
        game.frontend.input.pointer(game.at)
        game.frontend.step(1 / 60)
        game.frontend.input.release("mouse1")
    assert game.frontend.manager.state is GameState.PAUSED
    assert game.frontend.manager.player.yaw_deg == yaw and game.base.win.asked == []


def test_playing_there_is_no_menu_and_a_click_is_not_one() -> None:
    game = _game()
    assert game.menu() is None
    game.at = (640, 397)  # where Resume would be
    game._press("mouse1")
    assert game.frontend.input.take_events() == []


def test_the_countdown_waits_while_the_mouse_is_on_a_button() -> None:
    game = _game()
    _put(game, GameState.GAME_OVER)
    manager = game.frontend.manager
    left = manager.game_over_remaining
    game.frontend.pointer_on_screen = (640, 350)  # Retry
    game.frontend.step(0.5)
    assert manager.game_over_remaining == left
    game.frontend.pointer_on_screen = (100, 100)
    game.frontend.step(0.5)
    assert manager.game_over_remaining == pytest.approx(left - 0.5)


def test_alt_enter_is_the_windows_and_does_not_give_up_the_game() -> None:
    game = _game()
    _put(game, GameState.RESTART_CONFIRM)
    game.base.alt = True
    game._press("enter")
    game.frontend.step(1 / 60)
    assert game.frontend.manager.state is GameState.RESTART_CONFIRM
    game.base.alt = False
    game._press("enter")
    game.frontend.step(1 / 60)
    assert game.frontend.manager.state is GameState.GAME_OVER


def test_every_letter_is_in_the_font_and_the_button_under_the_mouse_lights_up() -> None:
    view = menu3d.MenuView(NodePath("render2d"))
    for state in (GameState.SUCCESS, GameState.GAME_OVER, GameState.PAUSED, GameState.RESTART_CONFIRM, GameState.START):
        game = _game()
        _put(game, state)
        menu = game.menu()
        for text in [text for text, *_ in menu.texts] + [button.label for button in menu.buttons]:
            for letter in text.replace(" ", "").replace("　", ""):
                assert view.font.hasGlyph(ord(letter)) if hasattr(view.font, "hasGlyph") else view.font.getGlyph(ord(letter)), letter

        def colors(pointer):
            view.show(menu, pointer, (1280, 720))
            return [tuple(node.getColor()) for node in view.root.findAllMatches("card")]

        x, y, width, height = menu.buttons[0].rect
        plain, lit = colors((2, 2)), colors((x + 5, y + 5))
        assert sum(a != b for a, b in zip(plain, lit)) == 1 and len(plain) == len(lit)
    view.show(None, None, (1280, 720))
    assert view.root.getNumChildren() == 0
