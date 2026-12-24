"""Monte Carlo fire spread. Each cell can ignite its 8 neighbours once per 10-minute step."""
import numpy as np
from .core import CFG, N, NB, NONE, STEP_MIN, UNIT, bearing, compass

def advance(s, arr, t, u, v, du, dv, mult, burn, draw, blocked=None):
    """Move every run from step t-1 to t. arr holds each cell's arrival step (NONE = not reached)."""
    r, c = np.nonzero((arr <= t - 1) & (arr > t - 1 - burn[:, None])); hits = []
    for k in range(8):
        g = NB[k][c]; ok = g >= 0; ok &= arr[r, g] == NONE; ok &= s.burnable[g]
        if blocked is not None: ok &= blocked[g] > t
        rr, cc, gg = r[ok], c[ok], g[ok]
        z = s.base[k][cc] + s.wcoef * ((u[cc] + du[rr]) * UNIT[k, 0] + (v[cc] + dv[rr]) * UNIT[k, 1])
        h = draw(rr, k, cc, t) < mult[rr] / (1 + np.exp(-z)); hits.append((rr[h], gg[h]))
    for rr, gg in hits: arr[rr, gg] = t
    return arr

def start_from_cell(cell, runs):
    a = np.full((runs, N * N), NONE, np.int16); a[:, cell] = 0; return a

def simulate(s, start, u, v, runs=None, steps=None, seed=7, blocked=None):
    """start: (runs, 4096) arrival steps, 0 or less for cells already reached. blocked: step at which each cell becomes a barrier.
    The same seed gives the same random draws, so firelines are compared on the same fires."""
    c = CFG["simulation"]; runs, steps = runs or c["runs"], steps or c["horizon_steps"]; rg = np.random.default_rng(seed)
    arr = start[np.arange(runs) % len(start)].copy()
    du, dv = rg.normal(0, c["wind_spread_ms"], (2, runs)); mult = rg.uniform(*c["multiplier"], runs); burn = rg.integers(c["burn_steps"][0], c["burn_steps"][1] + 1, runs)
    R = rg.random((runs, 8, N * N), dtype=np.float32); draw = lambda r, k, cell, t: R[r, k, (cell + 977 * t) % (N * N)]
    u, v = np.broadcast_to(u, N * N), np.broadcast_to(v, N * N)
    for t in range(1, steps + 1): advance(s, arr, t, u, v, du, dv, mult, burn, draw, blocked)
    return arr, burn

def summarise(s, arr, burn, steps=None):
    """Probability maps, arrival times and direction from the simulated fires."""
    steps = steps or CFG["simulation"]["horizon_steps"]; aff0 = (arr <= 0).mean(0)
    prob = np.array([(arr <= t).mean(0) for t in range(steps + 1)])
    active = np.array([((arr <= t) & (arr > t - burn[:, None])).mean(0) for t in range(steps + 1)])
    q = np.sort(arr, 0); med, p10 = q[int(.5 * (len(arr) - 1))], q[int(.1 * (len(arr) - 1))]
    row, col = np.divmod(np.arange(N * N), N)
    b0 = ((arr <= 0) & (arr > -burn[:, None])).astype(np.float32); new = ((arr > 0) & (arr <= 6)).astype(np.float32)
    a0 = (arr <= 0).astype(np.float32)
    ce = lambda m: np.array([m @ col, m @ row]) / np.maximum(m.sum(1), 1)
    ok = (new.sum(1) > 0) & (a0.sum(1) > 0); d = (ce(new) - ce(a0))[:, ok]
    if not ok.any(): return dict(prob=prob, active=active, median=med, p10=p10, direction=None)
    m = d.mean(1); ang = np.arctan2(d[0], d[1]); mean = np.arctan2(m[0], m[1])
    half = float(np.clip(np.degrees(np.sqrt(np.mean(np.angle(np.exp(1j * (ang - mean))) ** 2))), 8, 80))
    deg = bearing(*m); ux, uy = np.sin(np.radians(deg)), np.cos(np.radians(deg))
    c0 = (np.average(col, weights=aff0), np.average(row, weights=aff0)); along = (col - c0[0]) * ux + (row - c0[1]) * uy; side = np.abs(-(col - c0[0]) * uy + (row - c0[1]) * ux)
    path = []; lane = side <= np.maximum(2, along * np.tan(np.radians(min(half, 45))))
    for t in range(steps + 1):
        k = np.where((prob[t] >= .5) & lane)[0]
        if len(k): i = k[np.argmax(along[k])]; path.append(dict(minute=t * STEP_MIN, cell=int(i), distance_m=int(round(max(along[i], 0) * 100)), burnt_ha=round(float(prob[t].sum()), 1)))
    return dict(prob=prob, active=active, median=med, p10=p10, direction=dict(bearing_deg=round(deg), compass=compass(deg), half_angle_deg=round(half), origin=[float(c0[1]), float(c0[0])], path=path))
