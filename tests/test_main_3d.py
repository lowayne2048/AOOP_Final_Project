"""A1: which view each way of starting the game opens."""

from __future__ import annotations

import inspect
import sys
from types import ModuleType

import pytest

import main
from game import Game


@pytest.fixture
def opened(monkeypatch):
    """What main() opens, without a window: ("3d" | "pygame", settings)."""
    seen = []

    class Window:
        def run(self) -> None:
            seen.append("run")

    takes = inspect.signature(Game.__init__)

    def game(**settings):
        takes.bind(None, **settings)  # as the real one would be called
        seen.append(("pygame", settings))
        return Window()

    def game3d(layout, seed, big_map, mouse_look, mouse_speed, debug, speed):
        seen.append(("3d", dict(layout=layout, seed=seed, big_map=big_map, mouse_look=mouse_look,
                                speed=mouse_speed)))
        seen.append(("tools", debug, speed))
        return Window()

    old, new = ModuleType("game"), ModuleType("frontend3d.game3d")
    old.Game, new.Game3D = game, game3d
    monkeypatch.setitem(sys.modules, "game", old)
    monkeypatch.setitem(sys.modules, "frontend3d.game3d", new)
    for name in ("panda3d", "panda3d.core"):
        monkeypatch.setitem(sys.modules, name, ModuleType(name))
    return seen


@pytest.mark.parametrize(
    "options, settings",
    [
        (["--map"], dict(layout=None, seed=None, big_map="male", mouse_look=True, speed=1.0)),
        (["--map", "female", "--seed", "3", "--mouse-speed", "0.5"],
         dict(layout=None, seed=3, big_map="female", mouse_look=True, speed=0.5)),
        (["--layout", "V5", "--no-mouse-look"], dict(layout="V5", seed=None, big_map=None, mouse_look=False, speed=1.0)),
    ],
)
def test_the_big_map_and_v5_open_in_3d(opened, options, settings) -> None:
    main.main(options)
    assert opened == [("3d", settings), ("tools", False, 1), "run"]  # no tools unless asked for


@pytest.mark.parametrize(
    "options",
    [[], ["--debug"], ["--scenario", "between-aisles"], ["--layout", "V1"], ["--layout", "V4"],
     ["--speed", "4"]],
)
def test_everything_else_opens_as_before(opened, options) -> None:
    main.main(options)
    (view, settings), ran = opened
    assert view == "pygame" and ran == "run"
    assert (settings["layout"].name if settings["layout"] else None) == next((o for o in options if o[:1] == "V"), None)
    assert settings["debug"] == bool(options)


@pytest.mark.parametrize("options, speed", [(["--map", "--speed", "4"], 4), (["--layout", "V5", "--debug"], 1)])
def test_the_developer_tools_open_in_3d(opened, options, speed) -> None:
    main.main(options)
    assert opened[0][0] == "3d" and opened[1:] == [("tools", True, speed), "run"]


def test_without_panda3d_it_says_what_to_install(opened, monkeypatch) -> None:
    monkeypatch.setitem(sys.modules, "panda3d.core", None)
    with pytest.raises(SystemExit, match="requirements.txt"):
        main.main(["--map"])
    assert opened == []


def test_the_old_first_person_is_gone(opened, capsys) -> None:
    """A3: an old command says so instead of opening something else."""
    with pytest.raises(SystemExit):
        main.main(["--map", "--pygame"])
    assert "--pygame" in capsys.readouterr().err and opened == []
