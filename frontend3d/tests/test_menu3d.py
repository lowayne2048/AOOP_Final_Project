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
from hud import PauseMenuAction  # noqa: E402
from scenes import FAILING_S, RESULTS_S, GameState, StartScene  # noqa: E402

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
        manager.update(FAILING_S + 0.01, {})
    elif state is GameState.FAILING:
        manager.finish_attempt(FailureReason.URGENCY)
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
        (GameState.PAUSED, PauseMenuAction.SKIP_BREAK, GameState.IN_CLASS),
        (GameState.PAUSED, PauseMenuAction.GIVE_UP, GameState.FAILING),
        (GameState.START, "female", GameState.PLAYING),
        (GameState.START, "exit", GameState.START),
        (GameState.START, "board", GameState.START),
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
    assert manager.quit_requested == (action == "exit")
    if action == "board":
        assert manager.current_scene.board_open and "排行榜" in [text for text, *_ in game.menu().texts]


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


def test_the_results_tell_when_it_ended_and_the_bar_runs_down() -> None:
    """G1: the break and its second, the place, the leaderboard's first."""
    game = _game()
    manager = game.frontend.manager
    manager.break_number, manager.break_s = 3, 12.34
    _put(game, GameState.GAME_OVER)
    texts = [text for text, *_ in game.menu().texts]
    assert "第 3 節下課 第 12.3 秒" in texts and "排行榜第 1 名" in texts
    assert any(text.startswith(" 1. 失敗　第 3 節下課 第 12.3 秒") for text in texts)
    assert game.menu().bar[1] == pytest.approx(1.0)
    game.frontend.step(1.0)
    assert game.menu().bar[1] == pytest.approx(1 - 1 / RESULTS_S)


def test_a_click_anywhere_leaves_the_cover_the_board_and_the_results() -> None:
    """G1.1: they have no buttons; the click is the game's all the same."""
    game = _game()
    manager = game.frontend.manager

    def click() -> None:
        game.at = (300, 200)
        game._press("mouse1")
        game.frontend.step(1 / 60)
        game.frontend.input.release("mouse1")

    manager.state = GameState.COVER
    click()
    assert manager.state is GameState.START
    _put(game, GameState.START)
    manager.current_scene.board_open = True
    click()
    assert not manager.current_scene.board_open
    game.frontend = Frontend(replay.start_route("restroom"), NodePath("render"), NodePath("camera"))
    _put(game, GameState.GAME_OVER)
    click()
    assert game.frontend.manager.state is GameState.START


def test_alt_enter_is_the_windows_and_does_not_leave_the_cover() -> None:
    game = _game()
    game.frontend.manager.state = GameState.COVER
    game.base.alt = True
    game._press("enter")
    game.frontend.step(1 / 60)
    assert game.frontend.manager.state is GameState.COVER
    game.base.alt = False
    game._press("enter")
    game.frontend.step(1 / 60)
    assert game.frontend.manager.state is GameState.START


def test_every_letter_is_in_the_font_and_the_button_under_the_mouse_lights_up() -> None:
    view = menu3d.MenuView(NodePath("render2d"))
    for state in (GameState.SUCCESS, GameState.GAME_OVER, GameState.PAUSED, GameState.START,
                  GameState.COVER, GameState.FAILING, "board"):
        game = _game()
        if state == "board":
            _put(game, GameState.START)
            game.frontend.manager.current_scene.board_open = True
        else:
            _put(game, state)
        menu = game.menu()
        for text in [text for text, *_ in menu.texts] + [button.label for button in menu.buttons]:
            for letter in text.replace(" ", "").replace("　", ""):
                assert view.font.hasGlyph(ord(letter)) if hasattr(view.font, "hasGlyph") else view.font.getGlyph(ord(letter)), letter

        def drawn(pointer):  # G3: what is drawn, not only the cards' colours
            view.show(menu, pointer, (1280, 720))
            return [(node.getName(), tuple(node.getColor()) if node.hasColor() else None, node.getScale()[0])
                    for node in view.root.findAllMatches("**")]

        if not menu.buttons:
            continue
        x, y, width, height = menu.buttons[0].rect
        assert drawn((2, 2)) != drawn((x + 5, y + 5))
    view.show(None, None, (1280, 720))
    assert view.root.getNumChildren() == 0


def test_the_man_walks_to_the_door_chosen_his_legs_swinging() -> None:
    """G3: A/D (or the pointer) chooses; he walks there, not jumps."""
    game = _game()
    _put(game, GameState.START)
    scene = game.frontend.manager.current_scene
    view = menu3d.MenuView(NodePath("render2d"))

    def middle(choice):
        x, _, width, _ = scene.buttons[choice]
        return x + width / 2

    view.show(game.menu(), None, (1280, 720), now=0.0)
    assert view._shown[-1] == (middle("male"), 0.0)
    scene.selected = "female"
    view.show(game.menu(), None, (1280, 720), now=0.1)
    x, swing = view._shown[-1]
    assert middle("male") < x < middle("female") and swing != 0
    for step in range(2, 20):
        view.show(game.menu(), None, (1280, 720), now=0.1 * step)
    assert view._shown[-1] == (middle("female"), 0.0)


def test_each_screen_is_drawn_as_the_thing_it_is() -> None:
    """G3: the cover, the doors, the notice board, a blackboard, a report
    card with its stamp, the failure."""
    view = menu3d.MenuView(NodePath("render2d"))
    expected = {GameState.COVER: "cover", GameState.START: "choose", "board": "notice", GameState.PAUSED: "blackboard",
                GameState.GAME_OVER: "report", GameState.SUCCESS: "report", GameState.FAILING: "failing"}
    for state, style in expected.items():
        game = _game()
        if state == "board":
            _put(game, GameState.START)
            game.frontend.manager.current_scene.board_open = True
        else:
            _put(game, state)
        menu = game.menu()
        assert menu.style == style
        view.show(menu, None, (1280, 720))
        words = {node.node().getText() for node in view.root.findAllMatches("**/+TextNode")}
        if state is GameState.GAME_OVER:
            assert {"成績單", "不及格"} <= words
        if state is GameState.SUCCESS:
            assert {"成績單", "及格"} <= words


def test_the_report_card_names_the_achievements_reached() -> None:
    """G4-8 (the user): their names only (as many as fit, and how many)."""
    from achievements import Earned
    from frontend3d.menu3d import ACHIEVED_CHARS, achieved_text

    assert achieved_text([]) == "沒有"
    assert achieved_text(["頂樓的風", "放風"]) == "頂樓的風、放風"
    many = ["頂樓的風", "廁所巡禮", "放風", "跑道上的便意", "先買包衛生紙", "水聲好近", "差點翹課"]
    text = achieved_text(many)
    assert text.startswith("頂樓的風、") and text.endswith(f"等 {len(many)} 個") and len(text) <= ACHIEVED_CHARS
    view = menu3d.MenuView(NodePath("render2d"))
    for earned, shown in (([], "沒有"), ([Earned("放風", 1, 2.0)], "放風")):
        game = _game()
        game.frontend.manager.rewards.achievements.earned += earned
        _put(game, GameState.GAME_OVER)
        view.show(game.menu(), None, (1280, 720))
        words = {node.node().getText() for node in view.root.findAllMatches("**/+TextNode")}
        assert {"成就", shown} <= words


def test_failing_the_view_trembles_looks_down_and_goes_dark() -> None:
    """G3: the live view (the camera after the game placed it), then black."""
    from frontend3d.failing3d import darkness

    game = _game()
    frontend = game.frontend
    frontend.step(1 / 60)
    frontend.view.camera.setHpr(0, 0, 0)
    level = frontend.view.camera.getP()
    _put(game, GameState.FAILING)
    pitches, heights = [], []
    for _ in range(int(FAILING_S * 60) - 2):
        frontend.step(1 / 60)
        pitches.append(frontend.view.camera.getP())
        heights.append(frontend.view.camera.getZ())
    assert frontend.manager.state is GameState.FAILING
    assert pitches[0] > level - 3 and pitches[-1] < level - 30  # down, slowly
    assert len({round(p - q, 3) for p, q in zip(pitches, pitches[1:])}) > 20  # (trembling)
    assert heights[-1] < heights[0]
    assert darkness(0.0) == (0.0, 0.0) and darkness(1.0) == (pytest.approx(0.9), 1.0)
    assert darkness(0.5)[0] > 0.3 and darkness(0.5)[1] == 0.0  # the edges first


def test_caught_the_cry_is_heard_then_the_head_shakes_and_the_report_says_why() -> None:
    """B5 (the user): caught in the other gender's restroom, the view stays
    for the cry, then swings left and right (nothing else), then the
    results say so."""
    from scenes import CAUGHT_S, CAUGHT_SAY_S

    game = _game()
    frontend, manager = game.frontend, game.frontend.manager
    frontend.step(1 / 60)
    manager.finish_attempt(FailureReason.CAUGHT)
    headings, pitches, shares = [], [], []
    for _ in range(int(CAUGHT_S * 60) - 2):
        frontend.step(1 / 60)
        headings.append(frontend.view.camera.getH())
        pitches.append(frontend.view.camera.getP())
        shares.append(game.menu().extra[0])
    saying = int(CAUGHT_SAY_S * 60) - 2
    base = headings[0]
    assert all(h == pytest.approx(base) for h in headings[:saying]) and not any(shares[:saying])
    swings = [h - base for h in headings[saying:]]
    assert max(swings) > 20 and min(swings) < -20  # both ways
    assert max(pitches) - min(pitches) < 1e-6  # not looking down
    assert shares[-1] > 0.9
    manager.update(1.0, {})
    assert manager.state is GameState.GAME_OVER
    texts = [text for text, *_ in game.menu().texts]
    assert "被當成變態了！" in texts


def test_a_click_skips_the_photos_and_the_fly_in() -> None:
    """B6 (the user): as a key does."""
    game = _game()
    manager = game.frontend.manager
    manager.state, manager.world_ready, manager.intro_skipped = GameState.LOADING, True, False
    game._press("mouse1")
    game.frontend.step(1 / 60)
    assert manager.state is GameState.FLY_IN
    game._press("mouse1")
    game.frontend.step(1 / 60)
    assert manager.state is GameState.PLAYING
