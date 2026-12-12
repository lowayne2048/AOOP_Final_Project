"""Mutation check: for each (file, old, new) in ``cases``, apply the one
replacement, run the test files ``T`` (from the project root), then restore
the file. Each mutation should make some test fail. Edit ``cases`` per stage."""
import shutil, subprocess, filecmp
from pathlib import Path
import tempfile
S = Path(tempfile.mkdtemp(prefix="mutate-"))
T = ["tests/test_stairs.py", "tests/test_floor_plan.py"]
cases = [
# M2a (2026-12-12): 21 cases, all made tests fail (see git history).
# M2b-1 (2026-12-12): the roof, the 1F mass, the well (the old first
# person's cases went with it, A3).
 ("floor_plan.py", "    if floor != ROOF:\n        parts.steps += [Step(kind, rect) for kind, rect in treads(up_x, FLIGHT, \"stair_up\")]", "    if floor < max(FLOORS):\n        parts.steps += [Step(kind, rect) for kind, rect in treads(up_x, FLIGHT, \"stair_up\")]"),
 ("floor_plan.py", "            for kind, rect in treads(down_x - WELL_WALL, FLIGHT + WELL_WALL, \"stair_under\")", "            for kind, rect in treads(down_x - WELL_WALL, FLIGHT + WELL_WALL, \"stair_under\")[:0]"),
 ("map_data.py", "        f\"well_wall_up_{step}\": (step * FP_RISER - FP_STAIR_SLAB, step * FP_RISER + 55)", "        f\"well_wall_up_{step}\": (step * FP_RISER - FP_STAIR_SLAB, step * FP_RISER + 45)"),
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
