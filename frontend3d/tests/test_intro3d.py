"""G2: the loading screen's photos, the fly-in, the building built ahead."""

from __future__ import annotations

import math

import pytest

pytest.importorskip("panda3d")

from panda3d.core import NodePath  # noqa: E402

from frontend3d import intro3d  # noqa: E402
from frontend3d.game3d import Frontend, new_game  # noqa: E402
from scenes import FLY_IN_S, GameState  # noqa: E402


def test_the_fly_in_starts_where_the_last_photo_was_taken_and_ends_at_the_eye() -> None:
    from panda3d.core import Point3

    eye_at, eye_turn = (10.0, -12.0, 8.0), (30.0, -5.0, 0.0)
    scratch = NodePath("scratch")
    photo = NodePath("photo")
    photo.setPos(*intro3d.world_point(intro3d.SHOTS["track"][0]))
    photo.lookAt(Point3(*intro3d.world_point(intro3d.SHOTS["track"][1])))
    for share, (at, quat) in ((0.0, (tuple(photo.getPos()), photo.getQuat())), (1.0, (eye_at, None))):
        camera = NodePath("camera")
        camera.setPos(*eye_at)
        camera.setHpr(*eye_turn)
        end_quat = camera.getQuat()
        intro3d.fly_in(camera, share, (500.0, 50.0), scratch)
        assert math.dist(tuple(camera.getPos()), at) < 1e-3
        assert abs(abs(camera.getQuat().dot(quat if quat is not None else end_quat)) - 1) < 1e-4
    # On its way it goes through the window (its x, between out and in).
    points = [intro3d.fly_path(((0, 0, 30), (10, -1, 8), (10, -4, 8), (12, -6, 8)), s / 20) for s in range(21)]
    assert any(abs(x - 10) < 0.5 and -4 <= y <= -1 for x, y, _ in points)


def test_the_photos_are_shown_while_loading_and_in_class_only() -> None:
    view = intro3d.IntroView(NodePath("render2d"))
    assert all(texture.getXSize() == 1280 for texture in view.textures)
    manager = new_game(7, "male")
    view.show(manager, (1280, 720))
    assert view.root.getNumChildren() == 0
    manager.state, manager.intro_s = GameState.LOADING, 3.0
    view.show(manager, (1280, 720))
    assert view.root.getNumChildren() > 0
    manager.state, manager.ending_left_s = GameState.FLY_IN, FLY_IN_S / 2  # (the photo gone by then)
    view.show(manager, (1280, 720))
    assert view.root.getNumChildren() == 0
    manager.state, manager.class_left_s = GameState.IN_CLASS, 1.0
    view.show(manager, (1280, 720))
    assert view.root.getNumChildren() > 0


def test_the_building_built_ahead_is_the_one_taken_up() -> None:
    manager = new_game(7)
    manager.intro = True
    frontend = Frontend(manager, NodePath("render"), NodePath("camera"))
    frontend.view.prepare()
    holder = frontend.view._pending
    frontend.step(1 / 60)  # (on the cover: a piece of it a frame, not all of it at once)
    assert holder["scene"] is None
    frames = 1
    manager.start_game("male")
    while not manager.world_ready:
        frontend.step(1 / 60)
        frames += 1
    assert frames > 10 and frontend.view.scene is holder["scene"]
    assert frontend.view.scene.root.getParent() == frontend.view.render
