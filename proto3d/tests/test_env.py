"""T1-0: Panda3D in this environment (docs/T1_PANDA3D_PLAN.md)."""

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

from proto3d.env import WSL_GPU

ROOT = Path(__file__).resolve().parents[2]
GAME_PYTHON = ROOT / ".venv" / "bin" / "python"


def _json(command: list[str]) -> dict:
    # Each in a process of its own: Panda3D has one ShowBase per process.
    # Not handed this process's GALLIUM_DRIVER (set by proto3d.env.configure
    # for another test's renders, T1-1b): each sets its own.
    env = {key: value for key, value in os.environ.items() if key != "GALLIUM_DRIVER"}
    done = subprocess.run(command, cwd=ROOT, capture_output=True, text=True, timeout=120, env=env)
    assert done.returncode == 0, done.stderr[-2000:]
    return json.loads(done.stdout.strip().splitlines()[-1])


def test_box_faces_point_outward() -> None:
    # Counter-clockwise seen from outside (Panda3D's front faces), normals out.
    from panda3d.core import GeomVertexReader, LVector3

    from proto3d.geometry import box_node

    node = box_node("box", (1, 2, 3), (2, 4, 7), (1, 1, 1, 1))
    geom = node.getGeom(0)
    vertex = GeomVertexReader(geom.getVertexData(), "vertex")
    normal = GeomVertexReader(geom.getVertexData(), "normal")
    points, normals = [], []
    while not vertex.isAtEnd():
        points.append(LVector3(vertex.getData3()))
        normals.append(LVector3(normal.getData3()))
    middle = LVector3(1.5, 3, 5)
    triangles = geom.getPrimitive(0).decompose()
    assert triangles.getNumPrimitives() == 12
    for index in range(12):
        a, b, c = (triangles.getVertex(triangles.getPrimitiveStart(index) + k) for k in range(3))
        facing = (points[b] - points[a]).cross(points[c] - points[a])
        assert facing.dot(normals[a]) > 0  # counter-clockwise from outside
        assert (points[a] - middle).dot(normals[a]) > 0  # normal points out


@pytest.mark.skipif(not WSL_GPU.exists(), reason="WSL only")
def test_under_wsl_the_gpu_draws_not_llvmpipe() -> None:
    # Mesa under WSLg picks llvmpipe unless told (proto3d.env.configure).
    report = _json([sys.executable, "-m", "proto3d.env_check", "--report", "--offscreen", "--seconds", "0.3"])
    assert "WSL: GALLIUM_DRIVER=d3d12" in report["notes"]
    assert not report["software"], report["driver"]
    assert report["flattened"]["frames"] > 0


@pytest.mark.skipif(not GAME_PYTHON.exists(), reason="needs the game's .venv")
def test_the_simulation_is_the_same_with_panda3d_drawing() -> None:
    # The game's own environment against Panda3D drawing every frame in the
    # same process: every frame's state the same (fixed input and frames).
    game = _json([str(GAME_PYTHON), "-m", "proto3d.sim_trace"])
    drawn = _json([sys.executable, "-m", "proto3d.sim_trace", "--panda", "--offscreen"])
    assert drawn["digest"] == game["digest"]
    assert game["player_moved"] and game["npcs"] >= 10
    assert {"TO_STALL", "USING", "TO_EXIT"} <= set(game["phases"])


def test_a_running_prototype_stops_when_told_to() -> None:
    # pygame (SDL) would turn SIGTERM into a quit event of its own, which
    # nothing reads when Panda3D runs the loop: the process went on (T1-1).
    import signal
    import time

    process = subprocess.Popen(
        [sys.executable, "-m", "proto3d.sim_trace", "--panda", "--offscreen", "--frames", "100000000"],
        cwd=ROOT, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )
    try:
        time.sleep(4.0)  # well into the frames
        assert process.poll() is None
        process.send_signal(signal.SIGTERM)
        assert process.wait(timeout=5) == -signal.SIGTERM
    finally:
        if process.poll() is None:
            process.kill()
            process.wait()
