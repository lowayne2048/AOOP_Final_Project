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
    for name, texture in view.textures.items():  # (G2.1: the wide ones wider)
        assert (texture.getXSize(), texture.getYSize()) == (intro3d.WIDE if intro3d.SHOTS[name][2] else 1280, 720)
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



def test_a_photo_fills_the_screen_however_it_is_zoomed_or_panned() -> None:
    """G2.1: zooming out or panning never shows the screen's edge bare (the
    photo under it, before)."""
    from map_data import SCREEN_SIZE

    width, height = SCREEN_SIZE
    for name, *_, motion in (*intro3d.SLIDES, *intro3d.CLASS_SLIDES):
        aspect = (intro3d.WIDE if intro3d.SHOTS[name][2] else 1280) / 720
        for step in range(11):
            left, top, wide, high = intro3d.framing(*intro3d.slide_at(motion, step / 10, 1.0), aspect)
            assert left <= 1e-6 and top <= 1e-6, name
            assert left + wide >= width - 1e-6 and top + high >= height - 1e-6, name
    # A wide one pans across it, and slowly (G2.1): no frame of a slide
    # moves it more than 2.5 px.
    from scenes import SLIDE_S

    _, _, motion = intro3d.SLIDES[[n for n, *_ in intro3d.SLIDES].index("restroom")]
    lefts = [
        intro3d.framing(*intro3d.slide_at(motion, frame / 60, SLIDE_S), intro3d.WIDE / 720)[0]
        for frame in range(round(SLIDE_S * 60) + 1)
    ]
    assert lefts[0] - lefts[-1] >= 150
    assert max(abs(b - a) for a, b in zip(lefts, lefts[1:])) <= 2.5


def test_the_class_shows_two_of_the_classroom_photos_one_after_the_other() -> None:
    from scenes import CLASS_TIME_S

    view = intro3d.IntroView(NodePath("render2d"))
    manager = new_game(7, "male")
    manager.state, manager.break_number = GameState.IN_CLASS, 2
    first, second = view.class_photos(2)
    assert first != second and {first, second} <= set(intro3d.CLASS_SLIDES)
    # G2.1 (the user): never a photo the class before showed.
    for number in range(1, 9):
        assert not set(view.class_photos(number)) & set(view.class_photos(number - 1))
    shown = []
    for left in (CLASS_TIME_S - 0.2, 0.2):
        manager.class_left_s = left
        view.show(manager, (1280, 720))
        shown.append({card.getTexture() for card in view.root.findAllMatches("**/+GeomNode") if card.hasTexture()})
    assert shown == [{view.textures[first[0]]}, {view.textures[second[0]]}]
    assert view.class_photos(2) == (first, second)  # (the same all through that class)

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


def test_behind_the_photos_the_building_goes_in_a_piece_a_frame_and_those_who_sit_are_made_first(monkeypatch) -> None:
    """B7: taken up, nobody has to be made, nor the whole building drawn
    for the first time; put back, its pieces are as they were."""
    from frontend3d.figure3d import Figure

    manager = new_game(7)
    manager.intro = True
    frontend = Frontend(manager, NodePath("render"), NodePath("camera"))
    view = frontend.view
    view.prepare()
    view.build_ahead(60.0)  # (built on the cover)
    root = view._pending["scene"].root
    order = [child.getName() for child in root.getChildren()]
    steps, syncing = [], []  # (steps taken in the frame's sync, not in build_ahead's time)
    real_step, real_sync = Figure.step, view.sync
    monkeypatch.setattr(Figure, "step", lambda figure: (syncing and figure._steps and steps.append(figure)) or real_step(figure))
    monkeypatch.setattr(view, "sync", lambda dt=0.0: syncing.append(1) or real_sync(dt) or syncing.clear())
    manager.state = GameState.START
    manager.start_game("male")
    partly = 0
    for _ in range(400):
        steps.clear()
        frontend.step(1 / 60)
        if view.built_for is not None:
            break
        partly += root.hasParent()
    assert view.scene is not None and view.scene.root == root
    assert partly >= len(order)  # (a piece a frame, the campus's in parts)
    sitting = [sitter.figure for sitter in view.desks.sitters.values()]
    assert len(sitting) > 20 and not any(figure in steps for figure in sitting)  # (made already)
    assert [child.getName() for child in root.getChildren()] == order + ["doors"]
    assert all(node.getStashedChildren().getNumPaths() == 0 for node in (root, *root.getChildren()))


def test_the_next_game_takes_the_same_building_up_again_with_its_own_doors(monkeypatch) -> None:
    """B7: back from the results to the start screen, the building is kept
    out of sight, not built again."""
    from frontend3d import view3d
    from game_session import FailureReason

    manager = new_game(7, "male")
    frontend = Frontend(manager, NodePath("render"), NodePath("camera"))
    view = frontend.view
    frontend.step(1 / 60)
    root, doors = view.scene.root, dict(view.scene.doors)
    manager.finish_attempt(FailureReason.GIVE_UP)
    manager.change_character()
    frontend.step(1 / 60)
    assert not root.hasParent() and view.desks.sitters == {}

    def never(*args, **kwargs):
        raise AssertionError("built again")

    monkeypatch.setattr(view3d, "build_building", never)
    manager.start_game("male")
    frontend.step(1 / 60)
    assert view.scene.root == root and root.getParent() == view.render
    assert view.scene.doors.keys() == doors.keys()
    assert all(view.scene.doors[key] is not doors[key] for key in doors)
    assert len(root.findAllMatches("doors")) == 1
    seated = {npc for ways in manager.school.floor_ways.values() for npc in ways.seated.values()}
    assert view.desks.sitters and view.desks.sitters.keys() <= seated  # (the game's own pupils)
