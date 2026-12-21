"""A2a: the game's menus in the 3D view, for the mouse, in Chinese.

What a menu shows is read from the game (``menu_of``): where its buttons
are comes from the game's own panels (hud.py, StartScene), in its 1280x720
screen, and a click goes back to it as the mouse press it knows, so what a
button does stays the game's. Only the two buttons about the window itself
(WindowAction) are this module's.

G3 (the user): each screen drawn as a thing, no pictures made beforehand
(Menu.style): the cover on a cool soft white; the choosing screen a white
wall and floor in soft shadows, the way out's door, the two restrooms'
doors and the notice board, a black pictogram man walking to the one
chosen; the pause a blackboard; the results a report card; the
leaderboard the notice board, large; the failure the view's edges going
dark (failing3d moves the camera).
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum, auto
from time import perf_counter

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
    # text, middle y, size, colour; G3: and its x and "left"/"center"/"right"
    texts: tuple[tuple, ...]
    panel: tuple[int, int, int, int] | None = None
    panel_color: tuple[int, int, int] = (35, 40, 49)
    shade: tuple[int, int, int, int] = (12, 16, 22, 185)  # over the view behind
    bar: tuple[tuple[int, int, int, int], float] | None = None  # a countdown: where, how full
    anywhere: bool = False  # G1.1: a click anywhere is the game's (the cover, the results)
    style: str = ""  # G3: what it is drawn as (MenuView.STYLES); "": plain panels
    extra: tuple = ()  # G3: what that drawing needs besides

    def button_at(self, position) -> Button | None:
        for button in self.buttons:
            if position is not None and pygame.Rect(button.rect).collidepoint(position):
                return button
        return None


def _buttons(rects, labels, chosen=None) -> tuple[Button, ...]:
    return tuple(Button(tuple(rect), *labels[action], action, action == chosen) for action, rect in rects.items())


REASONS = {"urgency": "忍不住了！", "give_up": "兜不住洗。", "caught": "被當成變態了！",
           "late": "上課鐘響時還在異性廁所"}
INK = (52, 58, 68)  # G1: on the cover's soft white
SOFT_WHITE = (234, 240, 246, 255)  # G1.1 (the user): a cool white
QUIET = (146, 153, 164)  # G3: the lesser words on white and paper
CHALK = (236, 239, 230)
PINK_CHALK = (244, 180, 180)
MENS, WOMENS = (52, 112, 196), (222, 96, 140)  # G3 (the user): blue and pink


def record_line(place: int, record) -> str:
    """G1: one line of the leaderboard."""
    how = "成功" if record.succeeded else "失敗"
    who = "男生" if record.gender == "male" else "女生"
    return f"{place:>2}. {how}　第 {record.break_number} 節下課 第 {record.second:.1f} 秒　{who}　{record.day}"


def menu_of(manager, fullscreen: bool = False) -> Menu | None:
    """The menu the game is showing now (None: it is being played)."""
    from hud import PauseMenuAction
    from game_session import FailureReason
    from scenes import CAUGHT_SAY_S, CAUGHT_SHAKE_S, RESULTS_S, GameState, StartScene

    if manager.state is GameState.COVER:  # G1; G3: drawn as the user said
        return Menu(
            (),
            (("等廁所模擬器", 300, 72, INK), ("Toilet Waiting Simulator", 375, 28, INK), ("點一下開始", 620, 24, INK)),
            shade=SOFT_WHITE, anywhere=True, style="cover",
        )
    if manager.state is GameState.PAUSED:  # G3: a blackboard
        return Menu(
            _buttons(manager.pause_menu.buttons, {
                PauseMenuAction.RESUME: ("繼續遊戲", CHALK),
                PauseMenuAction.SKIP_BREAK: ("略過這節下課", CHALK),
                PauseMenuAction.GIVE_UP: ("兜不住洗", PINK_CHALK),
            }) + _buttons(WINDOW_BUTTONS, {
                WindowAction.FULLSCREEN: ("視窗模式" if fullscreen else "全螢幕", CHALK),
                WindowAction.QUIT: ("離開遊戲", CHALK),
            }),
            (("暫停", 222, 58, CHALK),),
            shade=(10, 14, 18, 170), style="blackboard",
        )
    if manager.state is GameState.FAILING:  # G3: the edges go dark, then all of it
        gone = manager.failing_s - manager.ending_left_s
        share = gone / manager.failing_s
        if manager.failure_reason is FailureReason.CAUGHT:  # B5: dark only as the head is shaken
            share = max(0.0, (gone - CAUGHT_SAY_S) / CAUGHT_SHAKE_S)
        return Menu((), (), shade=(0, 0, 0, 0), style="failing", extra=(round(share, 3),))
    attempt = manager.attempt
    if manager.state in (GameState.GAME_OVER, GameState.SUCCESS) and attempt is not None and not manager.cheering:
        return _report_card(manager, attempt, manager.state is GameState.SUCCESS, RESULTS_S)
    scene = manager.current_scene
    if isinstance(scene, StartScene):
        if scene.board_open:  # G1; G3: the notice board, large
            lines = manager.leaderboard.top(10)
            return Menu(
                (),
                (("排行榜", 152, 44, INK),
                 *((record_line(place, record), 160 + 38 * place, 23, INK, 360, "left")
                   for place, record in enumerate(lines, 1)),
                 *((("還沒有紀錄", 330, 26, QUIET),) if not lines else ()),
                 ("點一下回去", 600, 20, QUIET)),
                shade=SOFT_WHITE, anywhere=True, style="notice",
            )
        return Menu(  # G3: the doors along a white wall
            _buttons(scene.buttons, {
                "exit": ("離開遊戲", GREEN),
                "male": ("男生", MENS),
                "female": ("女生", WOMENS),
                "board": ("排行榜", (120, 100, 70)),
            }, scene.selected),
            (("選角色", 72, 40, INK), ("A／D 或方向鍵走過去，Enter 進門，也可以直接點", 118, 20, QUIET)),
            shade=SOFT_WHITE, style="choose",
        )
    return None


# The report card's table: its top line, each row's height (G4-8: five rows).
REPORT_TOP, REPORT_ROW, REPORT_ROWS = 182, 40, 5
ACHIEVED_CHARS = 28  # (as many as the row holds, at its size)


def achieved_text(names: list[str]) -> str:
    """G4-8: the achievements reached, as many as fit (and how many more)."""
    if not names:
        return "沒有"
    shown = []
    for name in names:
        if len("、".join(shown + [name])) > ACHIEVED_CHARS - 5:
            break
        shown.append(name)
    more = len(names) - len(shown)
    return "、".join(shown) + (f" 等 {len(names)} 個" if more else "")


def _report_card(manager, attempt, won: bool, results_s: float) -> Menu:
    """G3: the results, a report card (hud.ResultsPanel's place)."""
    why = "及時趕上了！" if won else REASONS.get(manager.failure_reason.value, "")
    rows = (("結果", "成功" if won else "失敗", (46, 130, 80) if won else (190, 52, 52)),
            ("原因", why, INK),
            ("撐到", f"第 {attempt.breaks} 節下課 第 {attempt.break_s:.1f} 秒", INK),
            ("名次", f"排行榜第 {manager.last_place} 名", INK),
            ("成就", achieved_text(manager.rewards.achievements.names), INK))  # G4-8
    texts = [("成績單", 122, 42, INK), ("等廁所模擬器　期末成績", 160, 19, QUIET)]
    for index, (label, value, color) in enumerate(rows):
        y = REPORT_TOP + REPORT_ROW / 2 + REPORT_ROW * index
        size = 26 if label != "成就" else 20
        texts += [(label, y, 22, QUIET, 330, "left"), (value, y, size, color, 452, "left")]
    texts.append(("排行榜", 410, 22, QUIET, 330, "left"))
    texts += [(record_line(place, record), 416 + 28 * place, 17, INK, 330, "left")
              for place, record in enumerate(manager.leaderboard.top(5), 1)]
    texts.append(("點一下或按 F 回到選角色", 590, 19, QUIET))  # G4-11
    return Menu(
        (), tuple(texts), tuple(manager.results_panel.PANEL_RECT),
        shade=(12, 22, 16, 190) if won else (12, 16, 22, 190),
        bar=(tuple(manager.results_panel.countdown_bar), manager.ending_left_s / results_s),
        anywhere=True, style="report", extra=(won,),
    )


# --- the choosing screen's man (G3) -------------------------------------------------

WALK_PX_S = 520.0  # how fast he walks to the one chosen
STRIDE_PX = 34.0  # a step (a swing of his legs: pi)
FLOOR_Y = 520  # where the wall meets the floor
WALKER_FEET_Y = 692
WALKER_SCALE = 4.1  # px a unit of pictogram.walker


class Walker:
    """Where the man is (x on the screen) and how far his legs have swung."""

    def __init__(self) -> None:
        self.x: float | None = None
        self.phase = 0.0
        self.last: float | None = None

    def go(self, target: float, now: float) -> tuple[float, float]:
        """On toward ``target``; (x, swing -1..1)."""
        from math import sin

        if self.x is None or self.last is None:
            self.x, self.phase = target, 0.0
        else:
            dt = max(0.0, min(0.1, now - self.last))
            left = target - self.x
            step = max(-WALK_PX_S * dt, min(WALK_PX_S * dt, left))
            self.x += step
            self.phase = self.phase + abs(step) / STRIDE_PX * 3.14159 if abs(left) > 0.5 else 0.0
        self.last = now
        return round(self.x, 1), round(sin(self.phase), 2)

    def reset(self) -> None:
        self.x = self.last = None
        self.phase = 0.0


class MenuView(Layer):
    """Draws a Menu over the 3D view; built again only when it changes."""

    def __init__(self, render2d, font=None) -> None:
        super().__init__(render2d, "menu", 50, font)
        self._shown: tuple | None = None
        self.walker = Walker()

    def show(self, menu: Menu | None, pointer, size: tuple[int, int], now: float | None = None) -> None:
        """``pointer``: on the game's screen; ``size``: the window's."""
        under = menu.button_at(pointer) if menu is not None else None
        walking = None
        if menu is not None and menu.style == "choose":
            chosen = [button for button in menu.buttons if button.chosen]
            if chosen:
                x, _, width, _ = chosen[0].rect
                walking = self.walker.go(x + width / 2, perf_counter() if now is None else now)
        else:
            self.walker.reset()
        if (menu, under, size, walking) == self._shown:
            return
        self._shown = (menu, under, size, walking)
        self.root.getChildren().detach()
        if menu is None or min(size) <= 0:
            return
        scale, left, top = self.fit(size)
        wide = (-left / scale - 1, -top / scale - 1, size[0] / scale + 2, size[1] / scale + 2)
        draw = getattr(self, f"_{menu.style}", None) if menu.style else None
        if draw is None:
            self._plain(menu, wide, under)
            return
        draw(menu, wide, under, walking)

    def _texts(self, menu: Menu) -> None:
        for text, y, height, color, *where in menu.texts:
            x, align = (where + [SCREEN_SIZE[0] / 2, "center"][len(where):])[:2]
            self.text(text, x, y, height, color, align)

    def _plain(self, menu: Menu, wide, under) -> None:
        """A2a: a panel and buttons (anything without a style)."""
        self.card(wide, menu.shade)
        if menu.panel is not None:
            self.framed(menu.panel, menu.panel_color, PANEL_EDGE, EDGE_PX)
        self._texts(menu)
        for button in menu.buttons:
            color = tuple(min(255, c * HOVER) for c in button.color) if button == under else button.color
            self.framed(button.rect, color, (245, 205, 110) if button.chosen else PANEL_EDGE, 5 if button.chosen else EDGE_PX)
            x, y, width, height = button.rect
            self.text(button.label, x + width / 2, y + height / 2, 30, WHITE)
        self._bar(menu, (65, 77, 92), (160, 194, 222))

    def _bar(self, menu: Menu, empty, full_color) -> None:
        if menu.bar is not None:
            (x, y, width, height), full = menu.bar
            self.card((x, y, width, height), empty)
            self.card((x, y, width * full, height), full_color)

    # --- G3 ---------------------------------------------------------------------

    def _cover(self, menu: Menu, wide, under, walking) -> None:
        """A cool soft white, the title in grey-black, the two figures."""
        from frontend3d.pictogram import restroom_figure

        self.gradient(wide, (242, 246, 251), (222, 230, 240))
        self.ellipse(640, 250, 620, 300, (255, 255, 255, 150), (255, 255, 255, 0))
        for x, women in ((612, False), (668, True)):
            self.ellipse(x, 226, 20, 4, (0, 0, 0, 30), (0, 0, 0, 0))
            self.figure(restroom_figure(women), x, 224, 4.0, WOMENS if women else MENS)
        self._texts(menu)

    def _room(self, wide) -> None:
        """A white wall on a white floor, lit from above (a soft pool of
        light on the wall, the floor darker toward the wall)."""
        x, y, width, height = wide
        self.gradient((x, y, width, FLOOR_Y - y), (246, 247, 249), (230, 233, 237))
        self.gradient((x, FLOOR_Y, width, y + height - FLOOR_Y), (222, 225, 229), (244, 245, 247))
        self.ellipse(640, 300, 720, 330, (255, 255, 255, 120), (255, 255, 255, 0))
        self.gradient((x, FLOOR_Y - 34, width, 34), (0, 0, 0, 0), (0, 0, 0, 20))
        self.gradient((x, FLOOR_Y, width, 40), (0, 0, 0, 34), (0, 0, 0, 0))
        self.card((x, FLOOR_Y - 1, width, 2), (210, 214, 219))

    def _choose(self, menu: Menu, wide, under, walking) -> None:
        self._room(wide)
        for button in menu.buttons:
            x, y, width, height = button.rect
            middle = x + width / 2
            if button.chosen or button == under:  # a lamp's light on it, and on the floor before it
                self.ellipse(middle, y + height * 0.45, width * 0.95, height * 0.75, (255, 250, 236, 90), (255, 250, 236, 0))
                self.ellipse(middle, FLOOR_Y + 46, 150, 30, (255, 252, 242, 170), (255, 252, 242, 0))
            if button.action == "board":
                self._small_board(button.rect)
            else:
                self._door(button.rect, button.action)
            self.text(button.label, middle, FLOOR_Y + 30, 22 if button.chosen else 20, INK if button.chosen else QUIET)
        self._texts(menu)
        if walking is not None:
            from frontend3d.pictogram import walker

            x, swing = walking
            self.ellipse(x, WALKER_FEET_Y + 2, 34, 7, (0, 0, 0, 70), (0, 0, 0, 0))
            self.figure(walker(swing), x, WALKER_FEET_Y, WALKER_SCALE, (28, 30, 34))

    def _door(self, rect, kind) -> None:
        from frontend3d.pictogram import restroom_figure, running_man

        x, y, width, height = rect
        middle, bottom = x + width / 2, y + height
        self.ellipse(middle, bottom + 2, width * 0.62, 10, (0, 0, 0, 45), (0, 0, 0, 0))
        self.card((x + 5, y + 6, width, height - 6), (0, 0, 0, 16))  # (its shadow on the wall)
        self.card(rect, (224, 227, 231))
        leaf = {"exit": ((205, 214, 209), (186, 197, 191)), "male": ((216, 225, 236), (196, 207, 221)),
                "female": ((238, 222, 229), (222, 203, 212))}[kind]
        inside = (x + 9, y + 9, width - 18, height - 9)
        self.gradient(inside, *leaf, across=True)
        lx, ly, lw, lh = inside
        self.card((lx + 6, bottom - 40, lw - 12, 32), (0, 0, 0, 14))  # the kick plate
        if kind != "exit":
            self.card((lx + lw - 24, ly + 140, 8, 34), (140, 146, 156))  # the handle
        if kind == "exit":
            self.card((lx + 10, ly + 150, lw - 20, 10), (168, 175, 183))  # the push bar
            sign = (middle - 68, y - 60, 136, 46)
            self.card((sign[0] + 3, sign[1] + 4, sign[2], sign[3]), (0, 0, 0, 30))
            self.card(sign, (34, 148, 86))
            self.figure(running_man(), middle - 30, y - 20, 2.3, WHITE)
            self.outline((middle + 12, y - 52, 30, 34), WHITE, 3)
            self.card((middle + 18, y - 46, 4, 28), WHITE)  # (the door, open)
        else:
            plate = (middle - 36, ly + 30, 72, 92)
            self.card((plate[0] + 3, plate[1] + 4, 72, 92), (0, 0, 0, 30))
            self.card(plate, (250, 250, 248))
            self.figure(restroom_figure(kind == "female"), middle, plate[1] + 83, 4.5, WOMENS if kind == "female" else MENS)

    def _small_board(self, rect) -> None:
        x, y, width, height = rect
        self.card((x + 6, y + 7, width, height), (0, 0, 0, 28))
        self.card(rect, (166, 122, 82))
        self.card((x + 8, y + 8, width - 16, height - 16), (206, 172, 124))
        papers = (((13, 16, 70, 56), (252, 252, 249)), ((93, 12, 60, 74), (250, 238, 170)),
                  ((165, 20, 42, 50), (200, 222, 240)), ((21, 82, 84, 66), (252, 252, 249)),
                  ((115, 94, 88, 56), (246, 210, 220)))
        for index, ((px, py, pw, ph), color) in enumerate(papers):
            self.card((x + px + 2, y + py + 2, pw, ph), (0, 0, 0, 22))
            self.card((x + px, y + py, pw, ph), color)
            for line in range(index > 0 and (2 if ph < 60 else 3)):
                self.card((x + px + 8, y + py + 18 + 13 * line, pw - 16, 3), (170, 172, 176))
            self.ellipse(x + px + pw / 2, y + py + 6, 3.5, 3.5, (205, 52, 52), sides=12)
        self.text("排行榜", x + 48, y + 33, 15, INK)

    def _blackboard(self, menu: Menu, wide, under, walking) -> None:
        """The pause: written in chalk on a blackboard, a frame and a tray."""
        self.card(wide, menu.shade)
        board = (360, 136, 560, 566)
        x, y, width, height = board
        self.card((x + 8, y + 10, width, height), (0, 0, 0, 70))
        self.card(board, (139, 98, 62))
        self.gradient((x + 16, y + 16, width - 32, height - 32), (48, 88, 68), (36, 70, 54))
        for ex, ey, rx, ry in ((520, 300, 150, 40), (760, 470, 170, 50), (600, 620, 140, 34)):  # (rubbed out)
            self.ellipse(ex, ey, rx, ry, (255, 255, 255, 12), (255, 255, 255, 0))
        self.card((x - 6, y + height - 16, width + 12, 14), (118, 82, 52))  # the tray
        for cx, color in ((420, CHALK), (452, (246, 232, 150)), (850, PINK_CHALK)):
            self.card((cx, y + height - 22, 24, 6), color)
        self._texts(menu)
        self.card((585, 254, 110, 3), (*CHALK, 150))
        for button in menu.buttons:
            bx, by, bw, bh = button.rect
            if button == under:
                self.outline((bx + 6, by + 6, bw - 12, bh - 12), (*CHALK, 200), 3)
            else:
                self.card((bx + 70, by + bh - 12, bw - 140, 2), (*CHALK, 60))
            self.text(button.label, bx + bw / 2, by + bh / 2, 32 if button == under else 30, button.color)

    def _report(self, menu: Menu, wide, under, walking) -> None:
        """The results: a report card, its table, a stamp."""
        self.card(wide, menu.shade)
        x, y, width, height = menu.panel
        self.card((x + 10, y + 12, width, height), (0, 0, 0, 80))
        self.card(menu.panel, (251, 248, 240))
        self.outline((x + 18, y + 18, width - 36, height - 36), (196, 78, 70), 2)
        self.outline((x + 24, y + 24, width - 48, height - 48), (196, 78, 70), 1)
        for row in range(REPORT_ROWS + 1):
            self.card((310, REPORT_TOP + REPORT_ROW * row, 660, 1.5), (200, 196, 186))
        self.card((436, REPORT_TOP, 1.5, REPORT_ROW * REPORT_ROWS), (200, 196, 186))
        (won,) = menu.extra
        red = (204, 48, 48, 210)
        self.ring(872, 480, (52, 52), (60, 60), red, red)
        self.text("及格" if won else "不及格", 872, 480, 32 if won else 26, red[:3], turn=-14)
        self._texts(menu)
        if menu.bar is not None:  # (a thin line of it)
            (bx, by, bw, bh), full = menu.bar
            self.card((bx, by + bh / 2 - 2, bw, 4), (226, 220, 206))
            self.card((bx, by + bh / 2 - 2, bw * full, 4), (176, 160, 132))

    def _notice(self, menu: Menu, wide, under, walking) -> None:
        """The leaderboard: the notice board come up close, a sheet pinned
        on it, and a few other notices."""
        self._room(wide)
        x, y, width, height = 170, 50, 940, 610
        self.card((x + 10, y + 12, width, height), (0, 0, 0, 40))
        self.card((x, y, width, height), (166, 122, 82))
        self.card((x + 14, y + 14, width - 28, height - 28), (206, 172, 124))
        from random import Random

        random = Random(5)  # (the cork's specks: the same each time)
        for _ in range(140):
            sx, sy = random.uniform(x + 18, x + width - 22), random.uniform(y + 18, y + height - 22)
            shade = random.choice(((150, 112, 72, 70), (236, 210, 170, 80)))
            self.card((sx, sy, random.uniform(2, 4), random.uniform(2, 4)), shade)
        for (nx, ny, nw, nh), color, word, turn in (
            ((196, 120, 112, 126), (250, 238, 170), "失物招領", -4),
            ((990, 150, 100, 120), (200, 222, 240), "社團招生", 5),
            ((200, 420, 104, 112), (246, 210, 220), "請洗手", 3),
        ):
            note = self.root.attachNewNode("note")
            note.setPos(nx + nw / 2, 0, -(ny + nh / 2))
            note.setR(turn)
            self.card((-nw / 2 + 3, -nh / 2 + 4, nw, nh), (0, 0, 0, 30), into=note)
            self.card((-nw / 2, -nh / 2, nw, nh), color, into=note)
            for line in range(3):
                self.card((-nw / 2 + 12, -nh / 2 + 54 + 16 * line, nw - 24, 3), (170, 172, 176), into=note)
            self.ellipse(0, -nh / 2 + 8, 5, 5, (205, 52, 52), sides=12, into=note)
            self.text(word, 0, -nh / 2 + 32, 17, INK, into=note)
        self.card((326, 103, 640, 530), (0, 0, 0, 40))
        self.card((320, 95, 640, 530), (252, 252, 249))
        for px in (348, 932):
            self.ellipse(px, 110, 6, 6, (205, 52, 52), sides=14)
        self.card((350, 180, 580, 2), (196, 78, 70))
        self._texts(menu)

    def _failing(self, menu: Menu, wide, under, walking) -> None:
        """G3: the edges of the view going dark, then all of it."""
        from frontend3d.failing3d import darkness

        (share,) = menu.extra
        edges, out = darkness(share)
        closing = 1 - 0.35 * edges
        dark = (0, 0, 0, round(255 * edges))
        self.ring(640, 360, (520 * closing, 300 * closing), (760, 470), (0, 0, 0, 0), dark)
        self.ring(640, 360, (760, 470), (1800, 1400), dark, dark)
        if out > 0:
            self.card(wide, (0, 0, 0, round(255 * out)))
