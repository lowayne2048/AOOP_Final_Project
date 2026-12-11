"""Mutation check: for each (file, old, new) in ``cases``, apply the one
replacement, run the test files ``T`` (from the project root), then restore
the file. Each mutation should make some test fail. Edit ``cases`` per stage."""
import shutil, subprocess, filecmp
from pathlib import Path
import tempfile
S = Path(tempfile.mkdtemp(prefix="mutate-"))
T = ["tests/test_stairs.py", "tests/test_floor_plan.py", "tests/test_fp_view.py"]
cases = [
# M2a (2026-12-12): the 15 earlier cases (stairs, eyes, tilt, floor edge,
# pit walls, landing) all made tests fail; these are the ones added after
# the user saw the landing below through the floor, and the sky under the
# parapet from down the stairs.
 ("floor_plan.py", "Step(\"stair_edge\", (x, flights_bottom, STAIR_WIDTH, 1))", "Step(\"stair_edge\", (down_x, flights_bottom, FLIGHT, 1))"),
 ("fp_renderer.py", "            if eye > high and segment.fixture in SOLID_FROM_ABOVE:", "            if False:"),
 ("fp_renderer.py", '        *(f"stair_{way}_{step}" for way in ("up", "down") for step in range(1, 12)),\n', ""),
 ("fp_renderer.py", "        below_eye = -eye\n", "        below_eye = min(0.0, eye - 80) - eye\n"),
 ("fp_renderer.py", "        above_eye = (FP_CEILING_HEIGHT if ceiling is None else ceiling) - eye", "        above_eye = (FP_CEILING_HEIGHT if ceiling is None else ceiling) + max(0.0, eye - 80) - eye"),
 ("floor_plan.py", '                self.scenery.append(Fixture("shaft_wall", rect))', "                pass"),
]
for path, old, new in cases:
    src = Path(path); bak = S / (src.name + ".bak")
    shutil.copy(src, bak)
    text = src.read_text(); assert text.count(old) == 1, (path, old)
    src.write_text(text.replace(old, new))
    try:
        r = subprocess.run(["timeout", "300", ".venv/bin/python", "-m", "pytest", "-q", "-n", "8", "-p", "no:cacheprovider", *T], capture_output=True, text=True, env={**__import__("os").environ, "SDL_VIDEODRIVER": "dummy"})
        last = [l for l in r.stdout.splitlines() if l.strip()][-1]
        failed = sorted({l.split("::")[1].split(" ")[0].split("[")[0] for l in r.stdout.splitlines() if l.startswith("FAILED")})
        print(path, "|", new.strip()[:50].replace("\n", " ") or "(removed)", "=>", last, failed, flush=True)
    finally:
        shutil.copy(bak, src)
        assert filecmp.cmp(bak, src, shallow=False)
print("restored all")
