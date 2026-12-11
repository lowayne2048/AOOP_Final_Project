"""Mutation check: for each (file, old, new) in ``cases``, apply the one
replacement, run the test files ``T`` (from the project root), then restore
the file. Each mutation should make some test fail. Edit ``cases`` per stage."""
import shutil, subprocess, filecmp
from pathlib import Path
import tempfile
S = Path(tempfile.mkdtemp(prefix="mutate-"))
T = ["tests/test_floor_plan.py", "tests/test_fp_view.py"]
cases = [
 ("fp_renderer.py", "            if all(depth < 1.0 for _, depth in corners):", "            if all(depth < 300.0 for _, depth in corners):"),
 ("fp_renderer.py", "        spread = tan(radians(camera.fov_deg) / 2) * 1.05", "        spread = 0.3"),
 ("fp_renderer.py", "        margin = CULL_CELL / 2", "        margin = 0"),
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
