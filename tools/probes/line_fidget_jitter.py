"""The player fidgets fast at the head of a V5 line; find NPCs that jitter or never move up."""
import sys, math, random
from pathlib import Path as _Path
ROOT = _Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "tests")]
import pygame
pygame.init()
from test_restroom_traffic import _Run, ROOM, _here
from npc_trip import TripPhase
from stall_queue import PLAYER

def run_one(seed, speed, verbose):
    rng = random.Random(seed)
    run = _Run(5, populate=False); t = run.traffic; t.stop_arrivals()
    for i in (0, 2):
        t.place_in_stall(run.stall(i), 900)
    t.place_in_stall(run.stall(1), rng.uniform(3, 8))
    q = run.queue(1); line = q.line
    t.place_in_line(run.stall(1), 2)
    run.player = pygame.Rect(0, 0, 25, 13); run.player.center = q.spot(2)
    target = None
    hist = {}; still = {}
    def pl(p): return round(line.along(p) - line.along(line.head), 1)
    def state():
        return ("order", [m if m is PLAYER else m.npc_id.split('-')[-1] for m in q.members],
                "at", [(pl(run.player.center), round(line.across(run.player.center) - line.across(line.head))) if m is PLAYER
                       else (pl((m.position.x, m.position.y)), round(line.across((m.position.x, m.position.y)) - line.across(line.head), 1)) for m in q.members])
    for f in range(90 * 60):
        if f % 150 == 75 and len(q) < 4:
            trip = t._new_trip(); q.join(trip.npc); trip.queue = q; trip._phase = TripPhase.QUEUED
            trip.npc.place(ROOM, line.place(5)); trip.waypoints = []
        if not any(tr.stall is run.stall(1) and tr.phase in (TripPhase.USING, TripPhase.ENTERING, TripPhase.OPENING_DOOR, TripPhase.TO_STALL) for tr in t.trips) and rng.random() < 0.002:
            pass
        if target is None or rng.random() < 0.03:
            target = line.point(line.along(line.head) + rng.uniform(-5, 120), line.across(line.head) + rng.choice([0, 0, 0, rng.uniform(-30, 30)]))
        c = pygame.Vector2(run.player.center); d = pygame.Vector2(target) - c
        if d.length() > 1:
            step = d.normalize() * min(d.length(), speed / 60)
            r = run.player.copy(); r.center = (round(c.x + step.x), round(c.y + step.y))
            if not any(r.colliderect(tr.npc.rect) for tr in t.trips if tr.npc.location == ROOM) and r.collidelist(run.game_map.walls) == -1:
                run.player = r
        t.update_player(run.player.center); run.step()
        for tr in t.trips:
            if tr.phase is not TripPhase.QUEUED or tr.queue is not q:
                continue
            h = hist.setdefault(tr, [])
            h.append(pygame.Vector2(tr.npc.position))
            del h[:-90]
            if len(h) == 90:
                moves = [h[k + 1] - h[k] for k in range(89)]
                flips = sum(1 for a, b in zip(moves, moves[1:]) if a.length() > 0.05 and b.length() > 0.05 and a.dot(b) < 0)
                if flips >= 10 and h[0].distance_to(h[-1]) < 6:
                    print(f"seed {seed} t={f/60:.1f} JITTER {tr.npc.npc_id} flips {flips} idx {q.position_of(tr.npc)}", *state(),
                          "| backing", (lambda b: None if b is None else (pl(b[0]), round(b[1], 2), b[2]))(t.line_walking._backing.get(tr)), "moving", tr in t.line_walking._moving_up, "wp", [tuple(round(v) for v in w) for w in tr.waypoints],
                          "detour", bool(tr.walker.detour), "blocked_by", getattr(tr.walker.blocked_by, "npc_id", tr.walker.blocked_by))
                    return True
            idx = q.position_of(tr.npc)
            spot = q.spot(idx)
            far = math.dist(tr.npc.position, spot) > 14
            still[tr] = still.get(tr, 0) + 1 if far and tr.walker.velocity.length() < 1 else 0
            if still[tr] == 5 * 60:
                here = (tr.npc.position.x, tr.npc.position.y)
                ahead, who = t.line_walking._nearest_ahead(tr, line, here, spot, t._bodies)
                if ahead is None or ahead + line.spacing < line.along(here) - 1:
                    print(f"seed {seed} t={f/60:.1f} STUCK {tr.npc.npc_id} idx {idx}", *state(), "player", (pl(run.player.center), round(line.across(run.player.center) - line.across(line.head))), "ahead", ahead, getattr(who, "npc_id", who),
                          "| backing", (lambda b: None if b is None else (pl(b[0]), round(b[1], 2), b[2]))(t.line_walking._backing.get(tr)), "moving", tr in t.line_walking._moving_up, "wp", [tuple(round(v) for v in w) for w in tr.waypoints],
                          "detour", bool(tr.walker.detour), "blocked_by", getattr(tr.walker.blocked_by, "npc_id", tr.walker.blocked_by))
                    return True
    return False

speed = float(sys.argv[2]) if len(sys.argv) > 2 else 500
n = int(sys.argv[1]) if len(sys.argv) > 1 else 20
print("hits", sum(run_one(s, speed, False) for s in range(n)), "of", n, "speed", speed)
