"""Mutation check: for each (file, old, new) in ``cases``, apply the one
replacement, run the test files ``T`` (from the project root), then restore
the file. Each mutation should make some test fail. Edit ``cases`` per stage."""
import shutil, subprocess, filecmp
from pathlib import Path
import tempfile
S = Path(tempfile.mkdtemp(prefix="mutate-"))
T = ["tests/test_fp_controls.py", "tests/test_fp_camera.py", "tests/test_fp_view.py"]
cases = [
 ("fp_camera.py", "        return height * self.horizon + self.focal * tan(radians(self.pitch_deg))", "        return height * self.horizon"),
 ("scenes.py", "            pitch_deg=self.player.pitch_deg,\n", ""),
 ("scenes.py", "        self.player.pitch_deg = max(-FP_PITCH_LIMIT_DEG, min(FP_PITCH_LIMIT_DEG, pitch))", "        self.player.pitch_deg = pitch"),
 ("scenes.py", "        self.player.pitch_deg = 0.0  # M1a: walking in, looking ahead\n", ""),
 ("scenes.py", "            self._tilt(tilt * FP_PITCH_DEG_S * max(0.0, dt))", "            pass"),
 ("scenes.py", "                self._tilt(-event.rel[1] * FP_DRAG_DEG_PER_PX)", "                pass"),
 ("scenes.py", "            or not self.first_person_controls\n            or self.state is not GameState.PLAYING\n            or self.transition is not None\n            or self.player is None\n        ):\n            return\n        pitch", "        ):\n            return\n        pitch"),
 ("scenes.py", "max(abs(event.rel[0]), abs(event.rel[1])) <= FP_DRAG_MAX_REL_PX", "abs(event.rel[0]) <= FP_DRAG_MAX_REL_PX"),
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
