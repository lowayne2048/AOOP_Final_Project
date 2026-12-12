"""A2a: the game's menus in the 3D view, for the mouse, in Chinese.

What a menu shows is read from the game (``menu_of``): where its buttons
are comes from the game's own panels (hud.py, StartScene), in its 1280x720
screen, and a click goes back to it as the mouse press it knows, so what a
button does stays the game's. Only the two buttons about the window itself
(WindowAction) are this module's.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum, auto

import pygame

from frontend3d.screen2d import EDGE_PX, Layer, fitted, on_screen  # noqa: F401 (of the menu's users)
from map_data import SCREEN_SIZE

WHITE = (255, 255, 255)
PALE = (220, 226, 234)
BLUE, RED, GREY, GREEN = (69, 125, 174), (151, 77, 77), (86, 96, 110), (60, 140, 96)
PANEL_EDGE = (215, 220, 228)
HOVER = 1.25  # how much brighter the button under the pointer is


class WindowAction(Enum):
    FULLSCREEN = auto()
    QUIT = auto()


# Under the game's own two buttons in the pause menu (hud.PauseMenu).
WINDOW_BUTTONS = {
    WindowAction.FULLSCREEN: pygame.Rect(490, 525, 300, 64),
    WindowAction.QUIT: pygame.Rect(490, 605, 300, 64),
}


@dataclass(frozen=True)
class Button:
    rect: tuple[int, int, int, int]
    label: str
    color: tuple[int, int, int]
    action: object  # the game's own action, or a WindowAction
    chosen: bool = False  # framed: picked with the keys (the start screen)


@dataclass(frozen=True)
class Menu:
    buttons: tuple[Button, ...]
    texts: tuple[tuple[str, int, int, tuple[int, int, int]], ...]  # text, middle y, size, colour
    panel: tuple[int, int, int, int] | None = None
    panel_color: tuple[int, int, int] = (35, 40, 49)
    shade: tuple[int, int, int, int] = (12, 16, 22, 185)  # over the view behind
    bar: tuple[tuple[int, int, int, int], float] | None = None  # a countdown: where, how full

    def button_at(self, position) -> Button | None:
        for button in self.buttons:
            if position is not None and pygame.Rect(button.rect).collidepoint(position):
                return button
        return None


def _buttons(rects, labels, chosen=None) -> tuple[Button, ...]:
    return tuple(Button(tuple(rect), *labels[action], action, action == chosen) for action, rect in rects.items())


def menu_of(manager, fullscreen: bool = False) -> Menu | None:
    """The menu the game is showing now (None: it is being played)."""
    from game_session import FailureReason
    from hud import GameOverAction, GiveUpAction, PauseMenuAction
    from scenes import GameState, StartScene

    if manager.state is GameState.PAUSED:
        return Menu(
            _buttons(manager.pause_menu.buttons, {
                PauseMenuAction.RESUME: ("繼續遊戲", BLUE),
                PauseMenuAction.RESTART: ("重新開始", RED),
            }) + _buttons(WINDOW_BUTTONS, {
                WindowAction.FULLSCREEN: ("視窗模式" if fullscreen else "全螢幕", GREY),
                WindowAction.QUIT: ("離開遊戲", GREY),
            }),
            (("暫停", 308, 58, WHITE),),
            (420, 250, 440, 448),
        )
    if manager.state is GameState.RESTART_CONFIRM:
        return Menu(
            _buttons(manager.pause_menu.give_up_buttons, {
                GiveUpAction.CANCEL: ("取消", GREY),
                GiveUpAction.GIVE_UP: ("放棄", RED),
            }),
            (("確定放棄這一局？", 305, 38, WHITE), ("會算一次失敗。", 356, 25, PALE)),
            (340, 250, 600, 260),
            shade=(12, 16, 22, 210),
        )
    character = manager.character_session
    if manager.state in (GameState.GAME_OVER, GameState.SUCCESS) and character is not None:
        won = manager.state is GameState.SUCCESS
        panel = manager.success_panel if won else manager.game_over_panel
        buttons = _buttons(panel.buttons, {
            GameOverAction.RETRY: ("再玩一次", GREEN) if won else ("立即重試", BLUE),
            GameOverAction.CHANGE_CHARACTER: ("換角色", GREY),
        })
        hints = ((f"R：{buttons[0].label}", 400, 22, PALE), ("Esc：回到開始畫面", 510, 22, PALE))
        if won:
            attempt = manager.attempt
            return Menu(
                buttons,
                (
                    ("成功！", 122, 58, WHITE),
                    ("及時趕上了！", 190, 30, PALE),
                    (f"時間 {attempt.elapsed_s:.1f} 秒　便意 {attempt.final_urgency or 0.0:.0f}%", 240, 24, PALE),
                    (f"成功 {character.successes} 次　失敗 {character.failures} 次", 282, 28, (245, 225, 150)),
                    *hints,
                ),
                tuple(panel.PANEL_RECT), (34, 56, 44), (12, 22, 16, 190),
            )
        why = "忍不住了！" if manager.failure_reason is FailureReason.URGENCY else "你放棄了這一局。"
        who = "男生" if character.gender == "male" else "女生"
        left = max(0.0, min(manager.GAME_OVER_DURATION, manager.game_over_remaining))
        return Menu(
            buttons,
            (
                ("失敗", 122, 58, WHITE),
                (why, 190, 30, PALE),
                (f"{who}　{character.class_number} 班", 240, 24, PALE),
                (f"失敗 {character.failures} 次", 282, 28, (245, 205, 137)),
                *hints,
                (f"{left:.1f} 秒後自動重試", 558, 22, PALE),
            ),
            tuple(panel.PANEL_RECT), (35, 43, 55), (12, 16, 22, 190),
            bar=(tuple(panel.countdown_bar), left / manager.GAME_OVER_DURATION),
        )
    scene = manager.current_scene
    if isinstance(scene, StartScene):
        return Menu(
            _buttons(scene.buttons, {"male": ("男生", (75, 126, 181)), "female": ("女生", (181, 91, 132))},
                     scene.selected_gender),
            (("等廁所模擬器", 235, 62, WHITE), ("A／D 或方向鍵選擇，Enter 確認，也可以直接點", 490, 24, PALE)),
            shade=(38, 51, 62, 255),
        )
    return None


class MenuView(Layer):
    """Draws a Menu over the 3D view; built again only when it changes."""

    def __init__(self, render2d, font=None) -> None:
        super().__init__(render2d, "menu", 50, font)
        self._shown: tuple | None = None

    def show(self, menu: Menu | None, pointer, size: tuple[int, int]) -> None:
        """``pointer``: on the game's screen; ``size``: the window's."""
        under = menu.button_at(pointer) if menu is not None else None
        if (menu, under, size) == self._shown:
            return
        self._shown = (menu, under, size)
        self.root.getChildren().detach()
        if menu is None or min(size) <= 0:
            return
        scale, left, top = self.fit(size)
        wide = (-left / scale - 1, -top / scale - 1, size[0] / scale + 2, size[1] / scale + 2)
        self.card(wide, menu.shade)
        if menu.panel is not None:
            self.framed(menu.panel, menu.panel_color, PANEL_EDGE, EDGE_PX)
        for text, y, height, color in menu.texts:
            self.text(text, SCREEN_SIZE[0] / 2, y, height, color)
        for button in menu.buttons:
            color = tuple(min(255, c * HOVER) for c in button.color) if button == under else button.color
            self.framed(button.rect, color, (245, 205, 110) if button.chosen else PANEL_EDGE, 5 if button.chosen else EDGE_PX)
            x, y, width, height = button.rect
            self.text(button.label, x + width / 2, y + height / 2, 30, WHITE)
        if menu.bar is not None:
            (x, y, width, height), full = menu.bar
            self.card((x, y, width, height), (65, 77, 92))
            self.card((x, y, width * full, height), (160, 194, 222))
