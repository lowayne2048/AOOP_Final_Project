"""T1: these tests need Panda3D (.venv3d); in the game's .venv they are
left out, so its full test run is as before."""

import importlib.util

if importlib.util.find_spec("panda3d") is None:
    collect_ignore_glob = ["test_*.py"]
