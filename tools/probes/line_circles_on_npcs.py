"""The player fidgets in line (V5); report circles drawn on an NPC."""
import sys, math, random
from pathlib import Path as _Path
ROOT = _Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "tests")]
import pygame
pygame.init()
from test_tail_join_traffic import _Run, ROOM, _here
from npc_trip import TripPhase
from stall_queue import PLAYER
from stall_lines import PLAYER_SPOT_RADIUS

def run_one(seed):
    rng = random.Random(seed)
    run = _Run(5, populate=False); t = run.traffic; t.stop_arrivals()
    for i in range(3):
        t.place_in_stall(run.stall(i), 300)
    q = run.queue(1); line = q.line
    t.place_in_line(run.stall(1), 1)
    run.player = pygame.Rect(0, 0, 25, 13)
    run.player.center = q.spot(1)
    t.update_player(run.player.center)
    trips = []
    target = None
    for f in range(60 * 60):
        sec = f / 60
        if f % 120 == 30 and len(q) < 4:
            trip = t._new_trip(); q.join(trip.npc); trip.queue = q; trip._phase = TripPhase.QUEUED
            trip.npc.place(ROOM, line.place(5)); trip.waypoints = []
            trips.append(trip)
        if target is None or rng.random() < 0.02:
            target = line.point(line.along(line.head) + rng.uniform(20, 110), line.across(line.head) + rng.uniform(-6, 6))
        # walk the player toward target at 140 px/s, blocked by NPC bodies
        c = pygame.Vector2(run.player.center); d = pygame.Vector2(target) - c
        if d.length() > 1:
            step = d.normalize() * min(d.length(), 140 / 60)
            r = run.player.copy(); r.center = (round(c.x + step.x), round(c.y + step.y))
            if not any(r.colliderect(tr.npc.rect) for tr in t.trips if tr.npc.location == ROOM and tr.phase is TripPhase.QUEUED):
                run.player = r
        t.update_player(run.player.center)
        run.step()
        for spot in t.player_spots():
            for tr in t.trips:
                if tr.npc.location == ROOM and math.hypot(spot[0] - min(max(spot[0], tr.npc.rect.left), tr.npc.rect.right), spot[1] - min(max(spot[1], tr.npc.rect.top), tr.npc.rect.bottom)) < PLAYER_SPOT_RADIUS:
                    idx = q.position_of(PLAYER)
                    kind = "own" if idx is not None and spot == q.spot(idx) else "next"
                    def pl(p): return round(line.along(p) - line.along(line.head), 1)
                    print(f"seed {seed} t={sec:.1f} {kind} circle at {pl(spot)} on {tr.npc.npc_id} at {pl(_here(tr))}",
                          "| order", [m if m is PLAYER else m.npc_id.split('-')[-1] for m in q.members],
                          "| at", [pl(run.player.center) if m is PLAYER else pl((m.position.x, m.position.y)) for m in q.members],
                          "| settled", sorted(n.npc_id.split('-')[-1] for n in t.lines._settled), "next", t.lines._next_place(q))
                    return True
    return False

hits = sum(run_one(s) for s in range(int(sys.argv[1]) if len(sys.argv) > 1 else 20))
print("hits", hits)
