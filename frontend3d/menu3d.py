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


# Under the game's own three buttons in the pause menu (hud.PauseMenu).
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
    anywhere: bool = False  # G1.1: a click anywhere is the game's (the cover, the results)

    def button_at(self, position) -> Button | None:
        for button in self.buttons:
            if position is not None and pygame.Rect(button.rect).collidepoint(position):
                return button
        return None


def _buttons(rects, labels, chosen=None) -> tuple[Button, ...]:
    return tuple(Button(tuple(rect), *labels[action], action, action == chosen) for action, rect in rects.items())


REASONS = {"urgency": "忍不住了！", "give_up": "兜不住洗。"}
INK = (52, 58, 68)  # G1: on the cover's soft white
SOFT_WHITE = (234, 240, 246, 255)  # G1.1 (the user): a cool white


def record_line(place: int, record) -> str:
    """G1: one line of the leaderboard."""
    how = "成功" if record.succeeded else "失敗"
    who = "男生" if record.gender == "male" else "女生"
    return f"{place:>2}. {how}　第 {record.break_number} 節下課 第 {record.second:.1f} 秒　{who}　{record.day}"


def menu_of(manager, fullscreen: bool = False) -> Menu | None:
    """The menu the game is showing now (None: it is being played)."""
    from hud import PauseMenuAction
    from scenes import RESULTS_S, GameState, StartScene

    if manager.state is GameState.COVER:  # G1 (G3 draws it as the user said)
        return Menu(
            (),
            (("等廁所模擬器", 300, 72, INK), ("Toilet Waiting Simulator", 375, 28, INK), ("點一下開始", 620, 24, INK)),
            shade=SOFT_WHITE, anywhere=True,
        )
    if manager.state is GameState.PAUSED:
        return Menu(
            _buttons(manager.pause_menu.buttons, {
                PauseMenuAction.RESUME: ("繼續遊戲", BLUE),
                PauseMenuAction.SKIP_BREAK: ("略過這節下課", GREY),
                PauseMenuAction.GIVE_UP: ("兜不住洗", RED),
            }) + _buttons(WINDOW_BUTTONS, {
                WindowAction.FULLSCREEN: ("視窗模式" if fullscreen else "全螢幕", GREY),
                WindowAction.QUIT: ("離開遊戲", GREY),
            }),
            (("暫停", 228, 58, WHITE),),
            (420, 175, 440, 520),
        )
    if manager.state is GameState.FAILING:  # G1 (G3: the view trembles, sinks, goes dark)
        return Menu((), ((REASONS.get(manager.failure_reason.value, ""), 360, 48, WHITE),), shade=(12, 16, 22, 120))
    attempt = manager.attempt
    if manager.state in (GameState.GAME_OVER, GameState.SUCCESS) and attempt is not None:
        won = manager.state is GameState.SUCCESS
        why = "及時趕上了！" if won else REASONS.get(manager.failure_reason.value, "")
        board = tuple(
            (record_line(place, record), 330 + 34 * place, 22, PALE)
            for place, record in enumerate(manager.leaderboard.top(6), 1)
        )
        return Menu(
            (),
            (
                ("成功！" if won else "失敗", 112, 58, WHITE),
                (why, 180, 30, PALE),
                (f"第 {attempt.breaks} 節下課 第 {attempt.break_s:.1f} 秒", 232, 28, (245, 225, 150)),
                (f"排行榜第 {manager.last_place} 名", 280, 26, PALE),
                *board,
                ("點一下回到選角色", 580, 22, PALE),
            ),
            tuple(manager.results_panel.PANEL_RECT),
            (34, 56, 44) if won else (35, 43, 55),
            (12, 22, 16, 190) if won else (12, 16, 22, 190),
            bar=(tuple(manager.results_panel.countdown_bar), manager.ending_left_s / RESULTS_S),
            anywhere=True,
        )
    scene = manager.current_scene
    if isinstance(scene, StartScene):
        if scene.board_open:  # G1 (G3: the notice board, large)
            lines = manager.leaderboard.top(10)
            return Menu(
                (),
                (("排行榜", 110, 48, WHITE),
                 *((record_line(place, record), 160 + 40 * place, 24, PALE) for place, record in enumerate(lines, 1)),
                 *((("還沒有紀錄", 300, 26, PALE),) if not lines else ()),
                 ("點一下回去", 650, 22, PALE)),
                (240, 60, 800, 620),
                shade=(38, 51, 62, 255), anywhere=True,
            )
        return Menu(
            _buttons(scene.buttons, {
                "exit": ("離開遊戲", (60, 140, 96)),
                "male": ("男生", (75, 126, 181)),
                "female": ("女生", (181, 91, 132)),
                "board": ("排行榜", (120, 100, 70)),
            }, scene.selected),
            (("選角色", 200, 50, WHITE), ("A／D 或方向鍵選擇，Enter 確認，也可以直接點", 520, 24, PALE)),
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
