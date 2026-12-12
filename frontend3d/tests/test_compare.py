"""T1-4: what the comparison times is the same on both sides."""

from __future__ import annotations

import hashlib

import pytest

from frontend3d import compare, replay


def test_both_sides_draw_the_same_people_standing_clear_of_everything() -> None:
    from panda3d.core import NodePath

    from frontend3d.game3d import Frontend

    manager = replay.start_route("V5")
    blocks = manager.current_scene.game_map.blocks
    frontend = Frontend(manager, NodePath("render"), NodePath("camera"))
    seen = {}
    for count, frame in compare.turning(manager):
        if frame != 0:
            continue
        frontend._show(0.0)
        people = manager.visible_npcs("mens")
        rects = [npc.rect for npc in people]
        assert not any(blocks(rect) for rect in rects)
        assert all(rect.collidelist(rects[:index]) < 0 for index, rect in enumerate(rects))
        assert all(not rect.colliderect(manager.player.rect) for rect in rects)
        seen[count] = (len(people), sum(not node.isHidden() for node in frontend.view.npcs.values()))
        # And they are really there, where the bodies are.
        middles = {(round(n.getX() * 50 * 2), round(-n.getY() * 50 * 2)) for n in frontend.view.npcs.values() if not n.isHidden()}
        assert middles == {(2 * r.x + r.width, 2 * r.y + r.height) for r in rects} and len(middles) == count
    assert seen == {count: (count, count) for count in compare.PEOPLE}


def test_timing_the_replay_does_not_change_it() -> None:
    replay._environment()
    import pygame

    script = replay.ROUTES["V5"]["script"][:4]
    route = {**replay.ROUTES["V5"], "script": script}
    stages: list[str] = []
    with pytest.MonkeyPatch.context() as patch:
        patch.setitem(replay.ROUTES, "V5", route)
        plain = replay.run_game_loop("V5")
        timed = replay.run_game_loop("V5", pygame.Surface((1280, 720)), lambda name, manager: stages.append(name))
    assert timed["digest"] == plain["digest"] != hashlib.sha256().hexdigest()
    assert stages == ["start", "updated", "rendered"] * replay.frame_count(script)
