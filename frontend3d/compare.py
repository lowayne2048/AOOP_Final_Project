"""T1-4: the same frames drawn by the game's Pygame first person and by
Panda3D, timed (docs/T1_PANDA3D_PLAN.md, docs/T1_RESULTS.md).

    .venv/bin/python -m frontend3d.compare OUT.json [--repeats 3]   # everything, in windows
    ... --one pygame320 --scene people                             # one run, as JSON
    ... --shots OUT_DIR                                            # the same view of 30 people

Setups: ``pygame320`` (the game as it is), ``pygame640`` (its first person at
640x360, changed here only), ``panda`` (shadows and per-pixel lighting) and
``panda-plain`` (neither). All in a 1280x720 window, no frame limit.
Scenes: the two replay routes (``V5``, ``stairs``: the game and the drawing
each frame) and ``people`` (V5 with 0, 10 and 30 people standing about, the
player turning round once, nothing simulated: the drawing only).

The Pygame first person does not draw people (they are only dots on its
small map): its ``people`` times leave out what Panda3D's include.
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
from pathlib import Path
from time import perf_counter

from frontend3d import replay
from frontend3d.env_check import frame_stats

ROOT = Path(__file__).resolve().parent.parent
PYTHONS = {"pygame": ROOT / ".venv/bin/python", "panda": ROOT / ".venv/bin/python"}
SETUPS = ("pygame320", "pygame640", "panda", "panda-plain")
SCENES = ("V5", "stairs", "people")
SIZE = (1280, 720)
WARM_UP_FRAMES = 120
PEOPLE = (0, 10, 30)
TURN_FRAMES = 300  # one turn of the player for each number of people
TURNING_AT = (390, 300)  # map x, y: in the middle of V5, between the lines and the urinals
SPACING = 40  # px between people


def people(manager, count: int) -> list:
    """``count`` people standing in V5 on the free floor nearest the player
    (the same ones wherever it is called), shown instead of the game's."""
    import pygame

    from layout_prototypes import BODIES
    from npc import FemaleNormalStudent, MaleNormalStudent

    scene = manager.current_scene
    middle = pygame.Vector2(TURNING_AT)
    bounds = scene.game_map.walkable_bounds
    spots = [
        (x, y)
        for x in range(bounds.left + 20, bounds.right - 19, SPACING)
        for y in range(bounds.top + 20, bounds.bottom - 19, SPACING)
        if middle.distance_to((x, y)) >= SPACING
        and not scene.game_map.blocks(pygame.Rect(x - 13, y - 13, 26, 26))
    ]
    spots.sort(key=lambda spot: (middle.distance_to(spot), spot))
    if len(spots) < count:
        raise ValueError(f"room for {len(spots)} people only")
    placed = []
    for index, spot in enumerate(spots[:count]):
        kind, gender = ((MaleNormalStudent, "male"), (FemaleNormalStudent, "female"))[index % 2]
        npc = kind(f"standing-{index}", f"standing-{index}")
        npc.set_body(BODIES[gender])
        npc.place(manager.current_scene.stall_manager.restroom_id, spot)
        placed.append(npc)
    return placed


def turning(manager):
    """Each frame of the ``people`` scene: (how many people, frame)."""
    player = manager.player
    player.position.update(TURNING_AT[0] - player.width / 2, TURNING_AT[1] - player.height / 2)
    player.pitch_deg = 0.0
    for count in PEOPLE:
        standing = people(manager, count)
        manager.visible_npcs = lambda location, standing=standing: list(standing)
        for frame in range(TURN_FRAMES):
            player.yaw_deg = -90.0 + frame * 360 / TURN_FRAMES
            yield count, frame


# --- Pygame ------------------------------------------------------------------


def use_first_person_size(size: tuple[int, int]) -> None:
    import fp_renderer
    import scenes

    fp_renderer.VIEW_SIZE = scenes.FP_VIEW_SIZE = size


def run_pygame(setup: str, scene: str) -> dict:
    os.environ["SDL_VIDEODRIVER"] = "x11"  # a real window (WSLg)
    import pygame

    pygame.init()
    use_first_person_size((640, 360) if setup == "pygame640" else (320, 180))
    window = pygame.display.set_mode(SIZE, pygame.RESIZABLE)
    from map_data import SCREEN_SIZE

    surface = pygame.Surface(SCREEN_SIZE)

    def present() -> None:  # as Game._present_scaled
        window.fill((0, 0, 0))
        window.blit(pygame.transform.smoothscale(surface, SIZE), (0, 0))
        pygame.display.flip()
        pygame.event.pump()

    if scene == "people":
        manager = replay.start_route("V5")
        times: dict[int, list[float]] = {count: [] for count in PEOPLE}
        previous = perf_counter()
        for count, _ in turning(manager):
            manager.render(surface)
            present()
            now = perf_counter()
            times[count].append((now - previous) * 1000)
            previous = now
        result = {"people": {str(count): frame_stats(ms[20:]) for count, ms in times.items()}}
    else:
        frame_ms, simulated_ms = [], []
        started = 0.0

        def stage(name: str, manager) -> None:
            nonlocal started
            if name == "start":
                started = perf_counter()
            elif name == "updated":
                simulated_ms.append((perf_counter() - started) * 1000)
            else:
                present()
                frame_ms.append((perf_counter() - started) * 1000)

        replay.run_game_loop(scene, surface, stage)
        result = {"played": frame_stats(frame_ms[WARM_UP_FRAMES:]), "simulation": frame_stats(simulated_ms[WARM_UP_FRAMES:])}
    result["driver"] = pygame.display.get_driver()
    pygame.quit()
    return result


# --- Panda3D -----------------------------------------------------------------


def run_panda(setup: str, scene: str) -> dict:
    lit = setup == "panda"
    from frontend3d.game3d import report

    if scene != "people":
        return report(scene, shadows=lit, per_pixel=lit, size=SIZE, seconds_per_spot=0.0)
    base, frontend, driver = _panda_people(lit)
    times: dict[int, list[float]] = {count: [] for count in PEOPLE}
    previous = perf_counter()
    for count, _ in turning(frontend.manager):
        frontend._show(replay.FRAME_S)
        base.graphicsEngine.renderFrame()
        now = perf_counter()
        times[count].append((now - previous) * 1000)
        previous = now
    base.destroy()
    return {"people": {str(count): frame_stats(ms[20:]) for count, ms in times.items()}, "driver": driver}


def _panda_people(lit: bool, offscreen: bool = False):
    from frontend3d.env import configure, driver_info

    configure("T1-4 people", size=SIZE, offscreen=offscreen)
    from direct.showbase.ShowBase import ShowBase

    from frontend3d.camera3d import setup_lens
    from frontend3d.game3d import Frontend, use_sky
    from frontend3d.lighting3d import Lighting

    manager = replay.start_route("V5")
    base = ShowBase()
    setup_lens(base.camLens, SIZE[0] / SIZE[1])
    use_sky(base)
    frontend = Frontend(manager, base.render, base.camera, Lighting(base.render, shadows=lit, per_pixel=lit))
    return base, frontend, driver_info(base)["renderer"]


# --- all of it ---------------------------------------------------------------


def shots(out: Path) -> None:
    """30 people seen the same way by Pygame (at both sizes) and Panda3D."""
    import pygame

    out.mkdir(parents=True, exist_ok=True)
    base, frontend, _ = _panda_people(True, offscreen=True)
    manager = frontend.manager
    for count, frame in turning(manager):
        if count != PEOPLE[-1] or frame % 75 != 0:
            continue
        for _ in range(2):
            frontend._show(1.0)
            base.graphicsEngine.renderFrame()
        base.win.saveScreenshot(str(out / f"turn{frame}_panda.png"))
        for width, height in ((320, 180), (640, 360)):
            use_first_person_size((width, height))
            manager.fp_renderer = None
            surface = pygame.Surface(SIZE)
            manager.render(surface)
            pygame.image.save(surface, str(out / f"turn{frame}_pygame{width}.png"))
    base.destroy()


def run_all(out: Path, repeats: int) -> None:
    results = []
    for repeat in range(repeats):
        for scene in SCENES:
            for setup in SETUPS:  # in turn, so a busy moment does not hit one setup only
                python = PYTHONS[setup.rstrip("0123456789").split("-")[0]]
                done = subprocess.run(
                    [str(python), "-m", "frontend3d.compare", "--one", setup, "--scene", scene],
                    cwd=ROOT, capture_output=True, text=True, timeout=180,
                )
                if done.returncode != 0:
                    raise SystemExit(f"{setup} {scene} failed:\n{done.stderr[-2000:]}")
                run = json.loads(done.stdout.strip().splitlines()[-1])
                results.append({"repeat": repeat, "scene": scene, "setup": setup, **run})
                out.write_text(json.dumps(results, indent=1))
    print(table(results))


def table(results: list[dict]) -> str:
    """One row a scene and setup: the middle of the runs, and the worst."""
    from statistics import median

    parts: dict[tuple[str, str], list[dict]] = {}
    for run in results:
        stats = {f"people {count}": s for count, s in run["people"].items()} if "people" in run else {
            f"{run['scene']} frame": run["played"], f"{run['scene']} simulation": run["simulation"]}
        for name, values in stats.items():
            parts.setdefault((name, run["setup"]), []).append(values)
    lines = ["| scene | setup | mean | p95 | p99 | max | >16.7 ms | >33 ms |", "|---|---|---|---|---|---|---|---|"]
    for (name, setup), runs in sorted(parts.items(), key=lambda item: (item[0][0], SETUPS.index(item[0][1]))):
        middle = [f"{median(r[key] for r in runs):.2f}" for key in ("mean_ms", "p95_ms", "p99_ms")]
        worst = f"{max(r['max_ms'] for r in runs):.2f}"
        late = [str(sum(r[key] for r in runs)) for key in ("over_16ms", "over_33ms")]
        lines.append("| " + " | ".join([name, setup, *middle, worst, *late]) + " |")
    return "\n".join(lines)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("out", type=Path, nargs="?")
    parser.add_argument("--repeats", type=int, default=3)
    parser.add_argument("--one", choices=SETUPS)
    parser.add_argument("--scene", choices=SCENES, default="V5")
    parser.add_argument("--shots", type=Path)
    args = parser.parse_args()
    if args.shots is not None:
        shots(args.shots)
    elif args.one is not None:
        run = run_pygame if args.one.startswith("pygame") else run_panda
        print(json.dumps(run(args.one, args.scene)))
    elif args.out is not None:
        run_all(args.out, args.repeats)
    else:
        parser.error("OUT.json, --one or --shots")


if __name__ == "__main__":
    main()
