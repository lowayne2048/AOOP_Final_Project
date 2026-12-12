"""These tests need Panda3D (requirements.txt); without it they are left
out and the rest of the game's tests still run."""

import importlib.util

if importlib.util.find_spec("panda3d") is None:
    collect_ignore_glob = ["test_*.py"]
