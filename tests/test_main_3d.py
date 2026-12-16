"""A1, RF-2a: every way of starting the game opens the 3D view."""

from __future__ import annotations

import sys
from types import ModuleType

import pytest

import main


@pytest.fixture
def opened(monkeypatch):
    """What main() opens, without a window: ("3d", settings)."""
    seen = []

    class Window:
        def run(self) -> None:
            seen.append("run")

    def game3d(layout, seed, big_map, mouse_look, mouse_speed, debug, speed):
        seen.append(("3d", dict(layout=layout, seed=seed, big_map=big_map, mouse_look=mouse_look,
                                speed=mouse_speed)))
        seen.append(("tools", debug, speed))
        return Window()

    new = ModuleType("frontend3d.game3d")
    new.Game3D = game3d
    monkeypatch.setitem(sys.modules, "frontend3d.game3d", new)
    for name in ("panda3d", "panda3d.core"):
        monkeypatch.setitem(sys.modules, name, ModuleType(name))
    return seen


@pytest.mark.parametrize(
    "options, settings",
    [
        # RF-2a: with no options, the big map from the start screen.
        ([], dict(layout=None, seed=None, big_map=None, mouse_look=True, speed=1.0)),
        (["--map"], dict(layout=None, seed=None, big_map="male", mouse_look=True, speed=1.0)),
        (["--map", "female", "--seed", "3", "--mouse-speed", "0.5"],
         dict(layout=None, seed=3, big_map="female", mouse_look=True, speed=0.5)),
        (["--layout", "V5", "--no-mouse-look"], dict(layout="V5", seed=None, big_map=None, mouse_look=False, speed=1.0)),
    ],
)
def test_every_start_opens_in_3d(opened, options, settings) -> None:
    main.main(options)
    assert opened == [("3d", settings), ("tools", False, 1), "run"]  # no tools unless asked for


@pytest.mark.parametrize(
    "options, speed",
    [([], None), (["--map", "--speed", "4"], 4), (["--layout", "V5", "--debug"], 1), (["--debug"], 1)],
)
def test_the_developer_tools_open_only_when_asked_for(opened, options, speed) -> None:
    main.main(options)
    assert opened[0][0] == "3d" and opened[-1] == "run"
    assert opened[1] == (("tools", False, 1) if speed is None else ("tools", True, speed))


@pytest.mark.parametrize(
    "options",
    [["--map", "--pygame"], ["--scenario", "between-aisles"], ["--list-scenarios"],
     ["--list-layouts"], ["--layout", "V4"]],
)
def test_removed_options_say_so(opened, capsys, options) -> None:
    """A3, RF-2a: an old command says so instead of opening something else."""
    with pytest.raises(SystemExit):
        main.main(options)
    assert options[-1] in capsys.readouterr().err and opened == []


def test_without_panda3d_it_says_what_to_install(opened, monkeypatch) -> None:
    monkeypatch.setitem(sys.modules, "panda3d.core", None)
    with pytest.raises(SystemExit, match="requirements.txt"):
        main.main([])
    assert opened == []
