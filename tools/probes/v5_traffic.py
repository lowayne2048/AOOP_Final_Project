"""V5 traffic check: several seeds, the player out of the way. RF-2b-1: the
2F men's room of the big map (V5 by itself is gone); the player's top-left
is in big-map coordinates, or None to leave them at their desk."""
from collections import defaultdict
import sys
from pathlib import Path as _Path
sys.path.insert(0, str(_Path(__file__).resolve().parents[2]))
from concurrent.futures import ProcessPoolExecutor
import pygame

def run(seed, seconds=200, player=(281, 48)):
    pygame.font.init()
    from scenes import SceneManager
    from stall_queue import PLAYER
    m = SceneManager(npc_traffic=True, rng_seed=seed)
    m.start_game("male")
    if player is not None:
        m.player.position.update(*player)
    t = m.traffic["mens"]
    k = defaultdict(bool)
    overlap = 0; held = defaultdict(float); stuck = 0; worst = 0.0; back = 0; locks = 0
    seen_locked = set()
    known = set()
    walkers = {}
    wall_frames = 0
    frozen_seen = set()
    frozen_where = []
    phase_still = {}
    gm = m.bodies().map_at("mens")
    def in_wall(rect):
        return (not gm.walkable_bounds.contains(rect) or rect.collidelist(gm.walls) != -1
                or rect.collidelist(gm.fixtures) != -1)
    for frame in range(seconds * 60):
        m.update(1/60, k)
        inside = [tr for tr in t.trips if tr.npc.location == "mens"]
        rects = [(tr, tr.npc.rect) for tr in inside if tr.phase.name not in ("USING",)]
        hit = False
        for i in range(len(rects)):
            for j in range(i + 1, len(rects)):
                if rects[i][1].colliderect(rects[j][1]):
                    hit = True
        overlap += hit
        wall_frames += any(in_wall(tr.npc.rect) for tr in inside)
        bodies_now = None
        for tr in inside:
            w = tr.walker
            key = tr.npc.npc_id
            ph, still = phase_still.get(key, (None, 0.0))
            if ph != tr.phase:
                still = 0.0
            still = still + 1/60 if w.velocity.length() < 1 else 0.0
            phase_still[key] = (tr.phase, still)
            if tr.phase.name in ("TO_RESTROOM", "TO_STALL", "TO_EXIT") and still > 10 and key not in frozen_seen:
                from npc_walker import held_up_by_player
                if bodies_now is None:
                    bodies_now = m.bodies()
                if w.blocked_by is not PLAYER and not (w.blocked_by is not None and held_up_by_player(w.blocked_by, bodies_now)):
                    frozen_seen.add(key)
                    frozen_where.append((seed, round(frame/60,1), key, tr.phase.name, tuple(round(v) for v in tr.npc.position)))
        for s in t.stall_manager.stalls.values():
            if s.lock_state.name == "LOCKED" and s.occupant is not None:
                seen_locked.add((s.stall_id, id(s.occupant)))
        for tr in t.trips:
            walkers[id(tr.walker)] = tr.walker
        ids = {tr.npc.npc_id for tr in t.trips}
        back += len(known - ids); known = ids
    stuck += sum(1 for v in held.values() if v >= 5)
    extra = {}
    router = getattr(t, "router", None)
    if router is not None:
        times = router.search_times
        extra = dict(reroutes=sum(getattr(w, "reroutes", 0) for w in walkers.values()),
                     no_way=sum(getattr(w, "no_way", 0) for w in walkers.values()),
                     wall_fixes=sum(getattr(w, "wall_fixes", 0) for w in walkers.values()),
                     wall_stops=sum(getattr(w, "wall_stops", 0) for w in walkers.values()),
                     searches=len(times),
                     avg_ms=round(1000 * sum(times) / max(1, len(times)), 1),
                     max_ms=round(1000 * max(times, default=0), 1))
    return dict(seed=seed, overlap=overlap, pass_throughs=t.pass_throughs, stuck_5s=stuck,
                worst_held_s=round(worst, 1), back_in_class=back, locked_uses=len(seen_locked), wall_frames=wall_frames, frozen_10s=len(frozen_seen), frozen_where=frozen_where[:3], **extra)

if __name__ == "__main__":
    import os
    player = os.environ.get("PLAYER", "281,48")
    player = None if player == "spawn" else tuple(int(v) for v in player.split(","))
    seeds = [int(a) for a in sys.argv[1:]] or list(range(1, 9))
    with ProcessPoolExecutor(8) as ex:
        for r in ex.map(run, seeds, [200] * len(seeds), [player] * len(seeds)):
            print(r)
