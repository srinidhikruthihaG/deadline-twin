"""Rebuild the hidden fire state from packets that had arrived by each checkpoint, then forecast 30 and 60 minutes ahead.
Method: an ensemble of simulated fires from the known ignition cell, corrected every 3 steps by local particle resampling."""
import json, sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
import numpy as np, pandas as pd
from scipy.ndimage import gaussian_filter
from sklearn.metrics import roc_auc_score
R = Path(__file__).resolve().parents[1]; sys.path.insert(0, str(R / "backend"))
from twin.core import NONE, cell_id, site
from twin.spread import advance
D = R / "data/mission_clean"; CUTS, SC = (18, 30, 42, 54, 66), ("CAL01", "BLIND01", "BLIND02")
RUNS, EVERY, RADIUS, LOCAL, GLOBAL = 400, 3, 4., .5, .15      # chosen on CAL01
EDGES = np.array([0, .02, .05, .1, .15, .2, .25, .3, .35, .4, .45, .5, .6, .7, .8, .9, 1.001]); NAMES = ("burning_now", "affected_now", "new_affected_3", "new_affected_6")
T = pd.read_csv(D / "thermal_packets.csv"); T["cell"] = T.cell_id.str[1:].astype(int); W = pd.read_csv(D / "weather_packets.csv"); C = pd.read_csv(D / "calibration_truth.csv")
yy, xx = np.mgrid[0:64, 0:64] * 100.

def packets_available(table, scenario, cutoff):
    """The only way to get packets: nothing that arrived, or was measured, after the checkpoint."""
    return table[(table.scenario_id == scenario) & (table.available_step <= cutoff) & (table.event_step <= cutoff)]

def wind_field(w, t):
    q = w[(w.event_step <= t + 1) & (w.event_step >= t - 4)]
    if len(q) < 3: q = w.iloc[(w.event_step - t).abs().argsort()[:30]]
    u, v = q.wind_toward_east_ms.values, q.wind_toward_north_ms.values; ok = np.hypot(u - np.median(u), v - np.median(v)) < 8; q, u, v = q[ok], u[ok], v[ok]
    k = np.exp(-np.abs(q.event_step.values - t) / 2) / (((xx[..., None] - q.x_m.values) ** 2 + (yy[..., None] - q.y_m.values) ** 2) / 1e6 + .3); k /= k.sum(-1, keepdims=True)
    return (k @ u).ravel(), (k @ v).ravel()

def heat_model(skip=None):
    """How each source reads burning, burnt and unburnt cells, learned from CAL01 without the checkpoint being tested."""
    m = T[(T.scenario_id == "CAL01") & (T.valid == 1)].merge(C[C.cutoff_step != skip], on="cell_id"); m = m[(m.event_step - m.cutoff_step).abs() <= 1]
    st = np.where(m.burning_now == 1, 1, np.where(m.affected_now == 1, 2, 0)); out = {}
    pool = np.array([np.histogram(m.heat_fraction[st == k], EDGES)[0] / (st == k).sum() for k in range(3)])
    for s in sorted(T.source_id.unique()):
        h = np.array([np.histogram(m.heat_fraction[(m.source_id == s) & (st == k)], EDGES)[0] for k in range(3)]) + 12 * pool + .3; out[s] = np.log(h / h.sum(1, keepdims=True))
    return out

def reconstruct(sc, cut, heat, seed=0, runs=RUNS):
    s = site("mission"); rg = np.random.default_rng(seed); draw = lambda r, k, c, t: rg.random(len(r))
    th = packets_available(T, sc, cut); th = th[th.valid == 1]; w = packets_available(W, sc, cut).dropna(subset=["wind_toward_east_ms"])
    arr = np.full((runs, 4096), NONE, np.int16); arr[:, 2015] = 0
    du, dv = rg.normal(0, 1.5, (2, runs)); mu = rg.uniform(.5, 1.1, runs); burn = rg.integers(5, 11, runs)
    b = np.digitize(th.heat_fraction.values, EDGES) - 1; L = np.array([heat[k][:, i] for k, i in zip(th.source_id, b)]); ev, ce = th.event_step.values, th.cell.values
    for t in range(1, cut + 1):
        u, v = wind_field(w, t - 1); advance(s, arr, t, u, v, du, dv, mu, burn, draw)
        sel = (ev <= t) & (ev > t - EVERY)
        if (t % EVERY and t != cut) or not sel.any(): continue
        a, e = arr[:, ce[sel]], ev[sel]; ll = L[sel][np.arange(sel.sum())[None], np.where(a > e, 0, np.where(a > e - burn[:, None], 1, 2))]
        G = np.zeros((runs, 4096)); np.add.at(G.T, ce[sel], (ll - ll.mean(0)).T)
        S = gaussian_filter(G.reshape(-1, 64, 64), (0, RADIUS, RADIUS), mode="constant").reshape(runs, -1) * 2 * np.pi * RADIUS ** 2 * LOCAL
        q = np.exp(S - S.max(0)); q /= q.sum(0); cw = np.cumsum(q, 0); un = (np.arange(runs) + rg.random()) / runs
        pick = np.array([np.searchsorted(cw[:, j], un) for j in range(4096)]).T.clip(0, runs - 1)
        arr = np.where(q.max(0)[None] > 1.02 / runs, np.take_along_axis(arr, pick, 0), arr)
        g = ll.sum(1) * GLOBAL; g = np.exp(g - g.max()); i = np.searchsorted(np.cumsum(g / g.sum()), un).clip(0, runs - 1)
        mu, burn = mu[i] * np.exp(rg.normal(0, .05, runs)), burn[i]; du, dv = du[i] + rg.normal(0, .3, runs), dv[i] + rg.normal(0, .3, runs)
    now = arr.copy(); u, v = wind_field(w, cut)
    for t in range(cut + 1, cut + 7): advance(s, arr, t, u, v, du, dv, mu, burn, draw)
    f = dict(burning_now=((now <= cut) & (now > cut - burn[:, None])).mean(0), affected_now=(now <= cut).mean(0), new_affected_3=((arr <= cut + 3) & (now > cut)).mean(0), new_affected_6=((arr <= cut + 6) & (now > cut)).mean(0))
    return f, now, burn, u, v

def circ(x): return float(np.degrees(np.arctan2(np.sin(np.radians(x)).mean(), np.cos(np.radians(x)).mean())) % 360)
def job(a):
    sc, cut = a; f, now, burn, u, v = reconstruct(sc, cut, heat_model(cut if sc == "CAL01" else None))
    raw = packets_available(T, sc, cut); ok = raw[raw.valid == 1]; w = packets_available(W, sc, cut); rec = w[w.event_step > cut - 6]; bef = w[(w.event_step <= cut - 6) & (w.event_step > cut - 12)]
    p = f["affected_now"]; near = ok[(ok.event_step > cut - 3) & (ok.heat_fraction >= .55) & (gaussian_filter(p.reshape(64, 64), 1.5).ravel()[ok.cell] > .1)]
    d0, d1 = circ(bef.wind_from_deg.dropna()), circ(rec.wind_from_deg.dropna()); turn = abs((d1 - d0 + 180) % 360 - 180)
    last = ok[ok.event_step > cut - 8].sort_values("event_step").groupby("cell").heat_fraction.last(); heat = np.full(4096, -1.); heat[last.index] = last.values
    q = {}
    for k, g in raw.groupby("source_id"):
        v_ = g[g.valid == 1]; hot = v_.heat_fraction >= .55; far = p[v_.cell] < .02
        q[k] = dict(received=len(g), rejected=int((g.valid == 0).sum()), late=int((g.delay_steps > 3).sum()), conflicting=int((hot & far).sum()))
    info = dict(scenario=sc, cutoff_step=cut, temp_c=round(float(rec.temp_c.median()), 1), humidity_pct=round(float(rec.humidity_pct.median()), 1), wind_speed_ms=round(float(rec.wind_speed_ms.median()), 1), wind_from_deg=round(d1), previous_wind_from_deg=round(d0), wind_turn_deg=round(turn), wind_shift=bool(turn > 45),
        sources_hot=sorted(near.source_id.unique().tolist()), hot_readings=len(near), packets=q)
    sel = np.linspace(0, len(now) - 1, 150).astype(int); age = np.where(now[sel] == NONE, 255, np.minimum(cut - now[sel], 250)).astype(np.uint8)
    np.savez_compressed(R / f"data/states/{sc}_{cut}.npz", age=age, u=u.astype(np.float32), v=v.astype(np.float32), heat=heat.astype(np.float32), info=json.dumps(info), **{k: x.astype(np.float32) for k, x in f.items()})
    return sc, cut, f

if __name__ == "__main__":
    with ProcessPoolExecutor(3) as ex: res = {(a, b): f for a, b, f in ex.map(job, [(a, b) for a in SC for b in CUTS])}
    # were strong heat readings since then more common inside the previous one-hour forecast than outside it?
    for sc in SC:
        for a, b in zip(CUTS, CUTS[1:]):
            f = res[sc, a]; p = f["affected_now"] + f["new_affected_6"]; k = packets_available(T, sc, b); k = k[(k.valid == 1) & (k.event_step > a) & (k.event_step <= a + 6)]; hot, inn = k.heat_fraction.values >= .7, p[k.cell] >= .2
            z = dict(np.load(R / f"data/states/{sc}_{b}.npz")); i = json.loads(str(z["info"])); i["previous_forecast"] = dict(inside_pct=round(100 * float(hot[inn].mean()), 1), outside_pct=round(100 * float(hot[~inn].mean()), 1), readings=len(k)) if inn.sum() > 20 and (~inn).sum() > 20 else None; z["info"] = json.dumps(i); np.savez_compressed(R / f"data/states/{sc}_{b}.npz", **z)
    rows = []
    for n in NAMES:
        y = np.concatenate([C[C.cutoff_step == c][n].values for c in CUTS]); p = np.concatenate([res["CAL01", c][n] for c in CUTS])
        rows.append(dict(output=n, brier=round(float(((p - y) ** 2).mean()), 4), no_skill_brier=round(float(y.mean() * (1 - y.mean())), 4), auc=round(float(np.mean([roc_auc_score(C[C.cutoff_step == c][n], res["CAL01", c][n]) for c in CUTS])), 3)))
    json.dump(dict(model="Local particle filter + spread simulator", test="CAL01, 5 checkpoints. Sensor model learned without the tested checkpoint; 6 filter settings were chosen on CAL01, so expect slightly worse on the blind scenarios", outputs=rows), open(R / "models/mission_metrics.json", "w"), indent=1)
    out = pd.concat([pd.DataFrame(dict(scenario_id=s, cutoff_step=c, cell_id=[cell_id(i) for i in range(4096)], p_burning_now=f["burning_now"], p_affected_now=f["affected_now"], p_new_affected_3=f["new_affected_3"], p_new_affected_6=f["new_affected_6"])) for (s, c), f in res.items() if s != "CAL01"])
    assert len(out) == 40960 and out.notna().all().all() and (out.p_affected_now + out.p_new_affected_6 <= 1.000001).all()
    out.round(4).to_csv(R / "outputs/blind_forecasts.csv", index=False); print(pd.DataFrame(rows).to_string())
