"""Mutation check: for each (file, old, new) in ``cases``, apply the one
replacement, run the test files ``T`` (from the project root), then restore
the file. Each mutation should make some test fail. Edit ``cases`` per stage."""
import shutil, subprocess, filecmp
from pathlib import Path
import tempfile
S = Path(tempfile.mkdtemp(prefix="mutate-"))
T = ["tests/test_stall_queue.py", "tests/test_tail_join_traffic.py"]
cases = [
 ("tail_join_traffic.py", "standing = standing or arrived or trip.walker.blocked_by is not None", "standing = standing or arrived"),
 ("tail_join_traffic.py", "            back = min(row.along(where), row.along(spot) + row.spacing)\n", "            back = row.along(where)\n"),
 ("tail_join_traffic.py", "        if trip in self._backing:\n            return  # R1d-3c-2e.1", "        if False:\n            return  # R1d-3c-2e.1"),
 ("tail_join_traffic.py", "            if back < row.along(here):\n", "            if False:\n"),
]
for path, old, new in cases:
    src = Path(path); bak = S / (src.name + ".bak3c2g")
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
