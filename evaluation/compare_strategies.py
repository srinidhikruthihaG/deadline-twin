"""Compare no action, a simple crew plan and Deadline Twin's plan on identical simulated fires.

Written on 24 December 2026, after development closed. It only calls the existing app code and changes none of it.
Run from the project folder: python evaluation/compare_strategies.py   (needs only requirements.txt)

Strategies
  no_action    no fireline
  simple       a straight line 900 m ahead of the fire and 2.2 km wide, split equally between the six crews in unit order
  simple_crews Deadline Twin's line, with the same equal split (shows what the crew planner adds)
  optimised    the line and crew plan that the app recommends
The simple plan was fixed before any result was seen. 900 m and 2.2 km are the middle values of the app's own search.

Cases
  15 PS1 checkpoints, and 4 new fires at the PS1 ignition cell under the supplied 24-hour weather file (weather_reference_24h.csv).
Every strategy in a case meets the same 400 fires. Their random seed differs from the one the app used to choose its plan.
"""
import csv, json, sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
import numpy as np
R = Path(__file__).resolve().parents[1]; sys.path.insert(0, str(R / "backend"))
from twin import engine, response, spread
from twin.core import CFG, DATA, N, NONE, STEP_MIN, site
SEED, FIRES, AHEAD, HALF = 1001, 400, 9, 11
RATES = {1200: 2, 342: .57}            # metres of line per crew per hour: cells_built_per_step
CASES = [(s, c) for s in engine.SCENARIOS for c in engine.CUTS] + [("WEATHER24H", h) for h in (0, 6, 12, 18)]

def reference_wind(hour):
    """Mean wind for the next 4 hours from the supplied weather file, interpolated between stations."""
    rows = [r for r in csv.DictReader(open(DATA / "mission_clean/weather_reference_24h.csv")) if hour <= int(r["hour"]) < hour + 4 and r["wind_toward_east_ms"]]
    x, y, e, n = (np.array([float(r[k]) for r in rows]) for k in ("x_m", "y_m", "wind_toward_east_ms", "wind_toward_north_ms"))
    row, col = np.divmod(np.arange(N * N), N); w = 1 / (((col[:, None] * 100 - x) ** 2 + (row[:, None] * 100 - y) ** 2) / 1e6 + .3); w /= w.sum(1, keepdims=True)
    return w @ e, w @ n

def load(name, at):
    if name == "WEATHER24H": return (spread.start_from_cell(2015, 1), *reference_wind(at))
    z = engine.state(name, at); return np.where(z["age"] == 255, NONE, -z["age"].astype(np.int16)).astype(np.int16), z["u"].astype(float), z["v"].astype(float)

def straight_line(sm):
    """Side-to-side cells of one straight line across the predicted direction, leaving out cells the fire already holds."""
    d = sm["direction"]; a = np.radians(d["bearing_deg"]); ux, uy = np.sin(a), np.cos(a); r0, c0 = d["origin"]; row, col = np.divmod(np.arange(N * N), N)
    avoid = sm["prob"][0] > .1; along = (col - c0) * ux + (row - r0) * uy; side = np.abs(-(col - c0) * uy + (row - r0) * ux); head = along[avoid & (side < 6)].max(initial=0) + AHEAD
    at = lambda g: (int(np.clip(round(r0 + head * uy + g * ux), 0, N - 1)), int(np.clip(round(c0 + head * ux - g * uy), 0, N - 1)))
    (y, x), (y1, x1) = at(-HALF), at(HALF); dy, dx = abs(y1 - y), abs(x1 - x); sy, sx = np.sign(y1 - y), np.sign(x1 - x); cells = [y * N + x]; i = j = 0
    while i < dx or j < dy:
        if (i + .5) * dy < (j + .5) * dx and i < dx or j == dy: x += sx; i += 1
        else: y += sy; j += 1
        cells.append(int(y * N + x))
    return [c for c in cells if not avoid[c]]

def equal_split(s, line, avoid):
    """Same crews and the same travel, load and rest rules, but equal shares in unit order. Each crew starts at its nearer end."""
    build = [i for i in line if s.burnable[i]]; done, crews = {}, []
    for u, part in zip(response.crews(), np.array_split(build, 6)):
        if not len(part): continue
        t = response.Travel(u["start"], avoid); part = [int(i) for i in part]
        if t.to(part[-1]) < t.to(part[0]): part = part[::-1]
        if not np.isfinite(t.to(part[0])): continue        # the fire surrounds this part, so nobody can reach it
        f = response.finish_times(dict(u, travel=t), part[0], len(part)); done.update(zip(part, f)); crews.append(dict(crew=u["id"], first=part[0], count=len(part), finish=f[-1], rests=(len(part) - 1) // u["capacity"]))
    return dict(done=done, crews=crews, planned=len(build))

def measure(s, start, u, v, sm, plan):
    arr, burn = spread.simulate(s, start, u, v, FIRES, seed=SEED, blocked=response.barrier(plan) if plan else None); new = ((arr > 0) & (arr < NONE)).sum(1); mean, worst = response.outcome(arr)
    last = np.where((arr > 0) & (arr < NONE), arr, 0).max(1); m = dict(burnt_ha=mean, worst10_ha=worst, spread_stopped_pct=100 * float((last <= 18).mean()))
    if not plan: return m, new
    avoid = sm["prob"][0] > .1; start_of = {k["id"]: k["start"] for k in response.crews()}; dl = np.where(sm["p10"] == NONE, 1e4, sm["p10"].astype(float) * STEP_MIN)
    walk = sum(response.Travel(start_of[c["crew"]], avoid).to(c["first"]) + 100 * (c["count"] - 1) for c in plan["crews"])
    spare = [dl[i] - t for i, t in plan["done"].items()]; whole = len(spare) == plan["planned"]
    m.update(line_ready_min=max(plan["done"].values()), cells_late=sum(x < 0 for x in spare) + plan["planned"] - len(spare), line_in_time=whole and min(spare) >= CFG["response"]["min_slack_min"], crews=len(plan["crews"]), cells_built=len(plan["done"]), travel_km=walk / 1000, crew_hours=sum(c["finish"] for c in plan["crews"]) / 60, rests=sum(c["rests"] for c in plan["crews"]))
    return m, new

def job(a):
    (name, at), rate = a; CFG["response"]["cells_built_per_step"] = RATES[rate]; s = site("mission"); start, u, v = load(name, at)
    sm = spread.summarise(s, *spread.simulate(s, start, u, v)); _, lines = response.plan_lines(s, start, u, v, sm); best = lines[0]; avoid = sm["prob"][0] > .1; p = best["_plan"]
    # the app's plan keeps cell names; turn it into the same form as the simple plan
    app = dict(done=p["done"], crews=[dict(crew=c["crew"], first=c["first"], count=c["count"], finish=max(p["done"][int(k[1:])] for k in c["cells"]), rests=c["rests"]) for c in p["crews"]], planned=len(p["done"]))
    out, base = [], None
    for k, plan in (("no_action", None), ("simple", equal_split(s, straight_line(sm), avoid)), ("simple_crews", equal_split(s, best["cells"], avoid)), ("optimised", app)):
        m, new = measure(s, start, u, v, sm, plan); base = new if base is None else base
        out.append(dict(case=name, at=at, build_m_per_hour=rate, strategy=k, **{q: round(float(x), 1) for q, x in m.items()}, saved_ha=round(float((base - new).mean()), 1)))
    return out

if __name__ == "__main__":
    with ProcessPoolExecutor(3) as ex: rows = [r for x in ex.map(job, [(c, r) for r in RATES for c in CASES]) for r in x]
    keys = ["case", "at", "build_m_per_hour", "strategy", "burnt_ha", "worst10_ha", "saved_ha", "spread_stopped_pct", "line_ready_min", "cells_late", "line_in_time", "crews", "cells_built", "travel_km", "crew_hours", "rests"]
    with open(R / "evaluation/strategy_comparison.csv", "w", newline="") as f: w = csv.DictWriter(f, keys, lineterminator="\n"); w.writeheader(); w.writerows(rows)
    summary = {}
    for rate in RATES:
        for k in ("no_action", "simple", "simple_crews", "optimised"):
            g = [r for r in rows if r["build_m_per_hour"] == rate and r["strategy"] == k]; summary[f"{rate} m/h, {k}"] = {q: round(float(np.mean([r[q] for r in g])), 1) for q in keys[4:] if q in g[0]}
        pair = lambda k: {(r["case"], r["at"]): r["burnt_ha"] for r in rows if r["build_m_per_hour"] == rate and r["strategy"] == k}
        o = pair("optimised")
        for k in ("simple", "simple_crews"): b = pair(k); summary[f"{rate} m/h, cases where optimised burns less than {k}"] = f"{sum(o[c] < b[c] for c in o)} of {len(o)}"
    json.dump(summary, open(R / "evaluation/strategy_summary.json", "w", newline="\n"), indent=1); print(json.dumps(summary, indent=1))
