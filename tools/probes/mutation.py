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
# M2b-1 (2026-12-12): the floors' stairs one over the other, the well, the
# roof, the 1F mass, box tops, the ceiling's edge, the culling.
 ("floor_plan.py", "        self.lifted += _stacked(x, top, self.bottom, self.floor)", "        pass"),
 ("floor_plan.py", "    if floor != ROOF:\n        parts.steps += [Step(kind, rect) for kind, rect in treads(up_x, FLIGHT, \"stair_up\")]", "    if floor < max(FLOORS):\n        parts.steps += [Step(kind, rect) for kind, rect in treads(up_x, FLIGHT, \"stair_up\")]"),
 ("floor_plan.py", "            for kind, rect in treads(down_x - WELL_WALL, FLIGHT + WELL_WALL, \"stair_under\")", "            for kind, rect in treads(down_x - WELL_WALL, FLIGHT + WELL_WALL, \"stair_under\")[:0]"),
 ("map_data.py", "        f\"well_wall_up_{step}\": (step * FP_RISER - FP_STAIR_SLAB, step * FP_RISER + 55)", "        f\"well_wall_up_{step}\": (step * FP_RISER - FP_STAIR_SLAB, step * FP_RISER + 45)"),
 ("fp_renderer.py", "                    _box_from(segment.box, origin) if drawn == CARRIES_TOP else None,", "                    None,"),
 ("fp_renderer.py", "FLOOR_EDGES = frozenset({\"stair_edge\", \"ceiling_edge\"})", "FLOOR_EDGES = frozenset({\"stair_edge\"})"),
 ("fp_renderer.py", "        if row < horizon and sky:", "        if False:"),
 ("fp_renderer.py", "    if low >= 0 and low * focal > (horizon + 1) * farthest:", "    if low >= 0 and low * focal > (horizon + 1) * farthest * 0.5:"),
 ("fp_renderer.py", "    if high <= 0 and -high * focal > (below_horizon + 1) * farthest:", "    if high <= 0 and -high * focal > (below_horizon + 1) * farthest * 0.5:"),
 ("fp_renderer.py", "    if segment.fixture in FLANKED_KINDS and segment.a[0] == segment.b[0]:", "    if segment.fixture in FLANKED_KINDS:"),
 ("fp_renderer.py", "        return CARRIES_TOP if eye > high or eye < low else LEFT_OUT", "        return LEFT_OUT"),
 ("fp_renderer.py", "BEHIND_DEPTH = 0.25", "BEHIND_DEPTH = 0.0"),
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
