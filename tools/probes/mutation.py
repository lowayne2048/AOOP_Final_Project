"""Mutation check: for each (file, old, new) in ``cases``, apply the one
replacement, run the test files ``T`` (from the project root), then restore
the file. Each mutation should make some test fail. Edit ``cases`` per stage."""
import shutil, subprocess, filecmp
from pathlib import Path
import tempfile
S = Path(tempfile.mkdtemp(prefix="mutate-"))
T = ["tests/test_floor_plan.py", "tests/test_layout_prototypes.py"]
cases = [
 ("floor_plan.py", "SKY_GAP = 2", "SKY_GAP = 0"),
 ("render_geometry.py", "    for fixture in data.overhead:  # M1b.1", "    for fixture in ():  # M1b.1"),
 ("floor_plan.py", "        self.overhead.append(Fixture(\"door_header\", rect))\n", "        pass\n"),
 ("map_data.py", "    \"door_header\": (120, 125),", "    \"door_header\": (145, 150),"),
 ("floor_plan.py", "            overhead=tuple(self.overhead),\n", ""),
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
