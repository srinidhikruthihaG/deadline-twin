"""Firelines, crew plan and reignition watchlist."""
import csv, heapq
from itertools import permutations
import numpy as np
from .core import CELL, CFG, DATA, N, NB, NONE, STEP_MIN, cell_id
from .spread import simulate

def crews(): return [dict(id=r["unit_id"], start=int(r["start_cell"][1:]), speed=float(r["speed_m_per_min"]), capacity=int(r["capacity_cells"]), rest=float(r["cooldown_min"])) for r in csv.DictReader(open(DATA / "mission_clean/resources.csv"))]
def dist(a, b): return CELL * float(np.hypot(a // N - b // N, a % N - b % N))
def per_cell(): return STEP_MIN / CFG["response"]["cells_built_per_step"]

def route(s, a, b, avoid):
    """Cheapest side-to-side path (no diagonal gaps), preferring rock, thin fuel and ridges."""
    ridge = s.elev - np.convolve(np.pad(s.elev, 1, "edge"), np.ones(3) / 3, "valid")
    cost = np.where(s.burnable, .55 + s.density * .7 - np.clip(ridge, 0, 10) * .02, .25); D = {a: 0.}; prev = {}; q = [(0., a)]
    while q:
        d, i = heapq.heappop(q)
        if i == b: break
        if d > D[i]: continue
        r, c = divmod(i, N)
        for y, x in ((r + 1, c), (r - 1, c), (r, c + 1), (r, c - 1)):
            j = y * N + x
            if 0 <= y < N and 0 <= x < N and not avoid[j] and d + cost[j] < D.get(j, 1e9): D[j] = d + cost[j]; prev[j] = i; heapq.heappush(q, (D[j], j))
    if b not in D: return []
    p = [b]
    while p[-1] != a: p.append(prev[p[-1]])
    return p[::-1]

def candidates(s, sm):
    """Lines across the predicted direction, at several distances, lengths and angles."""
    d = sm["direction"]; row, col = np.divmod(np.arange(N * N), N); out, seen = [], set()
    if not d: return out
    avoid = sm["prob"][0] > .1; r0, c0 = d["origin"]
    for turn in (0, -25, 25):
        a = np.radians(d["bearing_deg"] + turn); ux, uy = np.sin(a), np.cos(a); along = (col - c0) * ux + (row - r0) * uy; side = np.abs(-(col - c0) * uy + (row - r0) * ux)
        head = along[avoid & (side < 6)].max(initial=0)
        for ahead in (3, 6, 9, 12, 16):
            for half in (6, 11, 17):
                e = []
                for g in (-half, half):
                    y, x = r0 + (head + ahead) * uy + g * ux, c0 + (head + ahead) * ux - g * uy
                    e.append(int(np.clip(round(y), 0, N - 1)) * N + int(np.clip(round(x), 0, N - 1)))
                if e[0] == e[1] or avoid[e[0]] or avoid[e[1]]: continue
                p = route(s, *e, avoid); key = tuple(p)
                if len(p) >= 5 and key not in seen and sum(s.burnable[i] for i in p) >= 3: seen.add(key); out.append(dict(cells=p, ahead_m=ahead * 100, turn=turn, half=half))
    return out

class Travel:
    """Walking distance for one crew: straight when the way is clear, otherwise around the fire."""
    def __init__(self, start, avoid):
        self.start, self.avoid = start, avoid; self.D = np.full(N * N, np.inf); self.prev = {}; self.D[start] = 0; q = [(0., start)]
        while q:
            d, i = heapq.heappop(q)
            if d > self.D[i]: continue
            for k in range(8):
                j = int(NB[k][i])
                if j < 0 or (avoid[j] and not avoid[i]): continue
                e = d + CELL * (1. if abs(j - i) in (1, N) else 2 ** .5)
                if e < self.D[j]: self.D[j] = e; self.prev[j] = i; heapq.heappush(q, (e, j))
    def clear(self, i): k = max(abs(i // N - self.start // N), abs(i % N - self.start % N), 1); t = np.arange(k + 1) / k; return not self.avoid[np.round(self.start // N + t * (i // N - self.start // N)).astype(int) * N + np.round(self.start % N + t * (i % N - self.start % N)).astype(int)].any()
    def to(self, i): return dist(self.start, i) if self.clear(i) else float(self.D[i])
    def path(self, i):
        if self.clear(i) or i not in self.prev: return [self.start, i]
        p = [i]
        while p[-1] != self.start: p.append(self.prev[p[-1]])
        return p[::-1]

def finish_times(crew, first, count):
    """Minutes at which one crew completes each cell of its segment, with rest after each full load."""
    t = crew["travel"].to(first) / crew["speed"]; out = []
    for k in range(count):
        if k and k % crew["capacity"] == 0: t += crew["rest"]
        t += per_cell(); out.append(t)
    return out

def assign(s, line, deadline, units=None, avoid=None):
    """Try every crew order along the line; share cells so that all crews finish at about the same time."""
    units = [dict(x, travel=x.get("travel") or Travel(x["start"], np.zeros(N * N, bool) if avoid is None else avoid)) for x in (units or crews())]; build = [i for i in line if s.burnable[i]]; L = len(build); best = None
    if not L: return None
    dl = np.array([deadline[i] for i in build], float); travel = {u["id"]: min(u["travel"].to(i) for i in (build[0], build[L // 2], build[-1])) / u["speed"] for u in units}
    def room(u, T):
        t, n = travel[u["id"]], 0
        while True:
            t += (u["rest"] if n and n % u["capacity"] == 0 else 0) + per_cell()
            if t > T: return n
            n += 1
    T = per_cell()
    while sum(room(u, T) for u in units) < L: T += per_cell()
    share = {u["id"]: room(u, T) for u in units}; extra = sum(share.values()) - L
    for u in sorted(units, key=lambda u: -travel[u["id"]]): k = min(extra, share[u["id"]]); share[u["id"]] -= k; extra -= k
    active = [u for u in units if share[u["id"]]]
    for order in permutations(active):
        i, slack, plan = 0, 1e9, []
        for u in order:
            n = share[u["id"]]; ends = [(build[i:i + n], dl[i:i + n]), (build[i:i + n][::-1], dl[i:i + n][::-1])]; seg = None
            for cells, d in ends:
                f = finish_times(u, cells[0], n); m = float((d - f).min())
                if seg is None or m > seg[0]: seg = (m, cells, f)
            slack = min(slack, seg[0]); plan.append((u, seg)); i += n
            if best and slack <= best[0]: break
        else: best = (slack, plan)
    done = {}
    for u, (m, cells, f) in best[1]: done.update(zip(cells, f))
    rows = [dict(crew=u["id"], cells=[cell_id(c) for c in g], count=len(g), start=u["start"], first=g[0], depart_min=0, arrive_min=round(u["travel"].to(g[0]) / u["speed"]), route=u["travel"].path(g[0]), finish_min=round(f[-1]), slack_min=round(m), rests=(len(g) - 1) // u["capacity"]) for u, (m, g, f) in best[1]]
    return dict(slack_min=round(best[0]), crews=sorted(rows, key=lambda r: r["crew"]), done=done)

def outcome(arr): b = ((arr > 0) & (arr < NONE)).sum(1).astype(float); k = max(1, len(b) // 10); return float(b.mean()), float(np.sort(b)[-k:].mean())
def barrier(plan):
    b = np.full(N * N, NONE, int)
    for i, m in plan["done"].items(): b[i] = int(np.ceil(m / STEP_MIN))
    return b

def plan_lines(s, start, u, v, sm, seed=7):
    c = CFG["response"]; runs = c["compare_runs"]; deadline = np.where(sm["p10"] == NONE, 1e4, sm["p10"].astype(float) * STEP_MIN); w = c["worst_case_weight"]
    m0, v0 = outcome(simulate(s, start, u, v, runs, seed=seed)[0]); nothing = dict(burnt_ha=round(m0), worst_ha=round(v0), score=round(m0 + w * v0)); pool = []
    avoid = sm["prob"][0] > .1; units = [dict(x, travel=Travel(x["start"], avoid)) for x in crews()]
    for k in candidates(s, sm):
        a = assign(s, k["cells"], deadline, units)
        if a: pool.append(dict(k, plan=a, feasible=a["slack_min"] >= c["min_slack_min"], threat=float(np.mean([sm["prob"][-1][i] for i in k["cells"]]))))
    # keep lines the fire will actually meet and that can be finished; then fill up with the least late ones
    pool.sort(key=lambda k: (-(k["feasible"] and k["threat"] > .15), -k["threat"] if k["feasible"] else 0, -k["plan"]["slack_min"])); out = []
    for k in pool[:c["compare_lines"]]:
        m, x = outcome(simulate(s, start, u, v, runs, seed=seed, blocked=barrier(k["plan"]))[0]); p = k["plan"]
        out.append(dict(cells=k["cells"], length_m=len(k["cells"]) * CELL, built=len(p["done"]), natural=len(k["cells"]) - len(p["done"]), ahead_m=k["ahead_m"], feasible=bool(k["feasible"]), slack_min=p["slack_min"], ready_min=round(max(p["done"].values())), burnt_ha=round(m), worst_ha=round(x), saved_ha=round(m0 - m), score=round(m + w * x), crews=p["crews"], _plan=p))
    out.sort(key=lambda k: (not k["feasible"], k["score"], -k["slack_min"]))
    for i, k in enumerate(out): k["name"] = "Line " + "ABCDEFGHIJKL"[i]
    return nothing, out

def reignition(s, sm, u, v, heat=None, at=6, n=10):
    """Priority score (not a probability) for burnt cells most likely to flare up again."""
    aff, act = sm["prob"][at], sm["active"][at]; burnt = np.clip(aff - act, 0, 1); g = (1 - aff).reshape(N, N) * (s.density * s.burnable).reshape(N, N)
    P = np.pad(g, 1); near = sum(P[1 + a:N + 1 + a, 1 + b:N + 1 + b] for a in (-1, 0, 1) for b in (-1, 0, 1) if a or b).ravel() / 8
    warm = np.where(heat >= 0, heat, .25) if heat is not None else np.clip(act * 2, 0, 1); wind = np.clip(np.hypot(u, v) / 12, 0, 1)
    f = dict(heat=warm, unburnt_fuel=near * 2, dryness=s.dryness, density=s.density); sc = 100 * burnt * s.burnable * np.clip(.35 * f["heat"] + .3 * np.clip(f["unburnt_fuel"], 0, 1) + .15 * f["dryness"] + .1 * f["density"] + .1 * wind, 0, 1); sc[burnt < .3] = 0; out = []
    for i in np.argsort(-sc, kind="stable"):
        if sc[i] <= 0 or len(out) == n: break
        if all(np.hypot(i // N - o["row"], i % N - o["col"]) >= 3 for o in out): out.append(dict(s.point(i), score=round(float(sc[i])), heat=round(float(warm[i]), 2) if heat is None or heat[i] >= 0 else None, reason=max((("recent heat", .35 * warm[i]), ("unburnt fuel next to it", .3 * min(1, f["unburnt_fuel"][i])), ("dry ground", .15 * s.dryness[i])), key=lambda x: x[1])[0]))
    return out
