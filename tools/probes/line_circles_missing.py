import sys, random
from pathlib import Path as _Path
ROOT = _Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "tests")]
import pygame
pygame.init()
from test_tail_join_traffic import _Run, ROOM
from npc_trip import TripPhase
import stall_lines
if sys.argv[1] == "off":
    stall_lines.StallLines._on_someone = lambda self, spot: False
total = missing = 0; runs_missing_long = 0
for seed in range(40):
    rng = random.Random(seed)
    run = _Run(5, populate=False); t = run.traffic; t.stop_arrivals()
    for i in range(3):
        t.place_in_stall(run.stall(i), 300)
    q = run.queue(1); line = q.line
    t.place_in_line(run.stall(1), 1)
    run.player = pygame.Rect(0, 0, 25, 13); run.player.center = q.spot(1); t.update_player(run.player.center)
    target = None; streak = longest = 0
    for f in range(60 * 60):
        if f % 120 == 30 and len(q) < 4:
            trip = t._new_trip(); q.join(trip.npc); trip.queue = q; trip._phase = TripPhase.QUEUED
            trip.npc.place(ROOM, line.place(5)); trip.waypoints = []
        if target is None or rng.random() < 0.02:
            target = line.point(line.along(line.head) + rng.uniform(20, 110), line.across(line.head) + rng.uniform(-6, 6))
        c = pygame.Vector2(run.player.center); d = pygame.Vector2(target) - c
        if d.length() > 1:
            step = d.normalize() * min(d.length(), 140 / 60)
            r = run.player.copy(); r.center = (round(c.x + step.x), round(c.y + step.y))
            if not any(r.colliderect(tr.npc.rect) for tr in t.trips if tr.npc.location == ROOM and tr.phase is TripPhase.QUEUED):
                run.player = r
        t.update_player(run.player.center); run.step()
        if not q.is_full:
            total += 1
            shown = any(abs(line.across(s) - line.across(line.head)) < 1 for s in t.player_spots())
            missing += not shown
            streak = 0 if shown else streak + 1
            if streak == 61:
                from stall_queue import PLAYER
                def pl(pt): return round(line.along(pt) - line.along(line.head), 1)
                idx = q.position_of(PLAYER)
                print("seed", seed, "t", round(f/60,1), "order", [m if m is PLAYER else m.npc_id.split('-')[-1] for m in q.members],
                      "at", [pl(run.player.center) if m is PLAYER else pl((m.position.x, m.position.y)) for m in q.members],
                      "settled", sorted(n.npc_id.split('-')[-1] for n in t.lines._settled), "next", t.lines._next_place(q),
                      "next circle", pl(t.lines._place_now(q, t.lines._next_place(q))), "own", None if idx is None else pl(t.lines._place_now(q, idx)), "player", pl(run.player.center))
            longest = max(longest, streak)
    runs_missing_long += longest > 60
print(sys.argv[1], "frames not full", total, "no circle in that line", missing, f"({100*missing/max(1,total):.1f}%)", "runs with >1 s without one", runs_missing_long)
