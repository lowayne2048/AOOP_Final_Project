"""Fidget fast at the head of a V5 line for 60 s, walk away; after 20 s every NPC in line should be at its place."""
import sys, math, random
from pathlib import Path as _Path
ROOT = _Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "tests")]
import pygame
pygame.init()
from test_restroom_traffic import _Run, ROOM
from npc_trip import TripPhase
from stall_queue import PLAYER

def run_one(seed, speed):
    rng = random.Random(seed)
    run = _Run(5, populate=False); t = run.traffic; t.stop_arrivals()
    for i in (0, 2):
        t.place_in_stall(run.stall(i), 900)
    t.place_in_stall(run.stall(1), 900)
    q = run.queue(1); line = q.line
    t.place_in_line(run.stall(1), 2)
    run.player = pygame.Rect(0, 0, 25, 13); run.player.center = q.spot(2)
    target = None; jitter_frames = 0; hist = {}
    def pl(p): return round(line.along(p) - line.along(line.head), 1)
    for f in range(80 * 60):
        if f < 60 * 60:
            if f % 150 == 75 and len(q) < 4:
                trip = t._new_trip(); q.join(trip.npc); trip.queue = q; trip._phase = TripPhase.QUEUED
                trip.npc.place(ROOM, line.place(5)); trip.waypoints = []
            if f % 900 == 899:  # someone comes out of the stall now and then
                for tr in t.trips:
                    if tr.stall is run.stall(1) and tr.phase is TripPhase.USING:
                        tr.npc.begin_stall_use(0.1)
            if target is None or rng.random() < 0.03:
                target = line.point(line.along(line.head) + rng.uniform(-5, 120), line.across(line.head) + rng.choice([0, 0, 0, rng.uniform(-30, 30)]))
        else:
            run.player = None
        if run.player is None:
            t.update_player(None); run.step(); continue
        c = pygame.Vector2(run.player.center); d = pygame.Vector2(target) - c
        if d.length() > 1:
            step = d.normalize() * min(d.length(), speed / 60)
            r = run.player.copy(); r.center = (round(c.x + step.x), round(c.y + step.y))
            if not any(r.colliderect(tr.npc.rect) for tr in t.trips if tr.npc.location == ROOM) and r.collidelist(run.game_map.walls) == -1:
                run.player = r
        t.update_player(run.player.center); run.step()
        for tr in t.trips:
            if tr.phase is TripPhase.QUEUED and tr.queue is q:
                h = hist.setdefault(tr, []); h.append(pygame.Vector2(tr.npc.position)); del h[:-30]
                if len(h) == 30:
                    mv = [h[k + 1] - h[k] for k in range(29)]
                    flips = sum(1 for a, b in zip(mv, mv[1:]) if a.length() > 0.05 and b.length() > 0.05 and a.dot(b) < 0)
                    jitter_frames += flips >= 6 and h[0].distance_to(h[-1]) < 4
    bad = [(m.npc_id.split('-')[-1], pl((m.position.x, m.position.y)), pl(q.spot(i))) for i, m in enumerate(q.members)
           if m is not PLAYER and math.dist((m.position.x, m.position.y), q.spot(i)) > 2]
    if bad:
        for i, m in enumerate(q.members):
            if m is PLAYER: continue
            tr = next(x for x in t.trips if x.npc is m)
            here = (m.position.x, m.position.y)
            print("   ", m.npc_id, "idx", i, "across", round(line.across(here) - line.across(line.head), 2), "backing", t.line_walking._backing.get(tr), "moving", t.line_walking._moving_up.get(tr),
                  "ahead", t.line_walking._nearest_ahead(tr, line, here, q.spot(i), t._bodies), "wp", tr.waypoints, "blocked_by", getattr(tr.walker.blocked_by, "npc_id", tr.walker.blocked_by),
                  "settled", m in t.lines._settled, "still_s", round(tr.walker.still_s, 1))
    return bad, jitter_frames, PLAYER in q

n = int(sys.argv[1]); speed = float(sys.argv[2])
fails = 0; jit = 0
for s in range(n):
    bad, j, still_in = run_one(s, speed)
    jit += j > 0
    if bad or still_in:
        fails += 1
        print("seed", s, "not at their places (npc, at, place):", bad, "player still in line:", still_in, "jitter frames", j)
print(f"speed {speed}: {fails}/{n} runs with someone not at their place 20 s after the player left; {jit}/{n} runs with jitter")
