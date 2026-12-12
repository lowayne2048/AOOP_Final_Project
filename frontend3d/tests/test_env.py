"""T1-0: Panda3D in this environment (docs/T1_PANDA3D_PLAN.md)."""

import json
import os
import signal
import subprocess
import sys
from pathlib import Path

import pytest

from frontend3d.env import WSL_GPU

ROOT = Path(__file__).resolve().parents[2]


def _json(command: list[str]) -> dict:
    # Each in a process of its own: Panda3D has one ShowBase per process.
    # Not handed this process's GALLIUM_DRIVER (set by frontend3d.env.configure
    # for another test's renders, T1-1b): each sets its own.
    env = {key: value for key, value in os.environ.items() if key != "GALLIUM_DRIVER"}
    done = subprocess.run(command, cwd=ROOT, capture_output=True, text=True, timeout=120, env=env)
    assert done.returncode == 0, done.stderr[-2000:]
    return json.loads(done.stdout.strip().splitlines()[-1])


def test_box_faces_point_outward() -> None:
    # Counter-clockwise seen from outside (Panda3D's front faces), normals out.
    from panda3d.core import GeomVertexReader, LVector3

    from frontend3d.geometry import box_node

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
    # Mesa under WSLg picks llvmpipe unless told (frontend3d.env.configure).
    report = _json([sys.executable, "-c", """
import json
from frontend3d.env import configure, driver_info
notes = configure(offscreen=True)
from direct.showbase.ShowBase import ShowBase
print(json.dumps({"notes": notes, "driver": driver_info(ShowBase())["renderer"]}))
"""])
    assert "WSL: GALLIUM_DRIVER=d3d12" in report["notes"]
    assert not any(name in report["driver"].lower() for name in ("llvmpipe", "softpipe", "swrast")), report["driver"]


@pytest.mark.skipif(sys.platform == "win32", reason="signals")
def test_the_game_stops_when_told_to() -> None:
    # pygame (SDL) would turn SIGTERM into a quit event of its own, which
    # nothing reads when Panda3D runs the loop: the process went on (T1-1).
    process = subprocess.Popen(
        [sys.executable, "-c", """
import time
from frontend3d.env import load_pygame
load_pygame()
import pygame
pygame.display.set_mode((64, 64))
print("ready", flush=True)
while True:
    time.sleep(0.01)
"""],
        cwd=ROOT, stdout=subprocess.PIPE, text=True,
        env={key: value for key, value in os.environ.items() if key != "SDL_NO_SIGNAL_HANDLERS"},
    )
    try:
        assert any(line.strip() == "ready" for line in process.stdout)
        process.send_signal(signal.SIGTERM)
        assert process.wait(timeout=5) == -signal.SIGTERM
    finally:
        if process.poll() is None:
            process.kill()
            process.wait()
        process.stdout.close()
