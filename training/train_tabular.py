"""Train ignition, wind and spread models and save them in formats that need only NumPy."""
import json, sys, warnings
from pathlib import Path
import numpy as np, pandas as pd
from sklearn.ensemble import RandomForestClassifier, RandomForestRegressor
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import brier_score_loss, roc_auc_score
from sklearn.model_selection import GroupKFold, cross_val_predict
warnings.filterwarnings("ignore")
R = Path(__file__).resolve().parents[1]; D, M = R / "data", R / "models"
def dump(o, f): json.dump(o, open(M / f, "w"), indent=1)
def save_forest(m, name, pick):
    F, T, L, Rr, V, roots, n = [], [], [], [], [], [], 0
    for e in m.estimators_:
        t = e.tree_; roots.append(n); leaf = t.children_left < 0
        F.append(np.where(leaf, -1, t.feature)); T.append(t.threshold); L.append(np.where(leaf, 0, t.children_left + n)); Rr.append(np.where(leaf, 0, t.children_right + n)); V.append(pick(t.value)); n += t.node_count
    np.savez_compressed(M / f"{name}.npz", feature=np.concatenate(F).astype(np.int16), threshold=np.concatenate(T).astype(np.float64), left=np.concatenate(L).astype(np.int32), right=np.concatenate(Rr).astype(np.int32), value=np.concatenate(V).astype(np.float32), roots=np.array(roots))
# spread
h = pd.read_csv(D / "mission_clean/historical_transitions.csv"); F = ["fuel_density", "moisture", "slope_deg", "wind_toward_target_ms", "distance_m"]; y = h.ignited_next_step
m = LogisticRegression(C=100, max_iter=3000); p = cross_val_predict(m, h[F].values, y, groups=h.scenario_id, cv=GroupKFold(5), method="predict_proba")[:, 1]; m.fit(h[F].values, y)
dump(dict(coef=dict(zip(F, m.coef_[0].tolist())), intercept=float(m.intercept_[0])), "spread.json")
dump(dict(model="Logistic regression", rows=len(h), test="5-fold, whole historical scenarios held out", auc=round(roc_auc_score(y, p), 3), brier=round(brier_score_loss(y, p), 3), inputs=F), "spread_metrics.json")
# ignition: risk may only rise with temperature and fall with humidity and rain
a = pd.read_csv(D / "ignition/algerian_forest_fires_clean.csv"); G = ["temp_c", "humidity_pct", "wind_speed_ms", "rain_mm"]
mk = lambda: RandomForestClassifier(150, min_samples_leaf=6, monotonic_cst=[1, -1, 0, -1], random_state=0, n_jobs=2)
res = {}
for tr, te in (("Bejaia", "Sidi-Bel Abbes"), ("Sidi-Bel Abbes", "Bejaia")):
    A, B = a[a.region == tr], a[a.region == te]; q = mk().fit(A[G].values, A.fire).predict_proba(B[G].values)[:, 1]
    res[f"{tr} to {te}"] = dict(auc=round(roc_auc_score(B.fire, q), 3), accuracy=round(float(((q > .5) == B.fire).mean()), 3))
f = mk().fit(a[G].values, a.fire); save_forest(f, "ignition", lambda v: v[:, 0, 1] / v[:, 0].sum(1))
dump(dict(model="Random forest", rows=len(a), test="trained on one Algerian region, tested on the other", results=res, auc=round(np.mean([r["auc"] for r in res.values()]), 3), accuracy=round(np.mean([r["accuracy"] for r in res.values()]), 3), inputs=G), "ignition_metrics.json")
# wind direction
w = pd.read_csv(D / "weather/seasonal_wind_synthetic.csv"); o = pd.read_csv(D / "weather/open_meteo_recent_hourly.csv"); o["month"] = o.datetime_ist.str[5:7].astype(int); o["hour"] = o.datetime_ist.str[11:13].astype(int)
fe = lambda w: np.c_[np.sin(w.month / 12 * 2 * np.pi), np.cos(w.month / 12 * 2 * np.pi), np.sin(w.hour / 24 * 2 * np.pi), np.cos(w.hour / 24 * 2 * np.pi), w[["temp_c", "humidity_pct", "pressure_hpa", "rain_mm"]]]
xy = lambda w: np.c_[np.sin(np.radians(w.wind_from_deg)), np.cos(np.radians(w.wind_from_deg))]
def err(P, w): return np.degrees(np.abs(np.angle(np.exp(1j * (np.arctan2(P[:, 0], P[:, 1]) - np.radians(w.wind_from_deg.values))))))
t = w[w.year < 2025]; r = RandomForestRegressor(50, min_samples_leaf=40, n_jobs=2, random_state=0).fit(fe(t), xy(t)); e1, e2 = err(r.predict(fe(w[w.year == 2025])), w[w.year == 2025]), err(r.predict(fe(o)), o)
save_forest(r, "wind", lambda v: v[:, :, 0])
dump(dict(model="Random forest", rows=len(t), test="synthetic 2025, not used in training", median_error_deg=round(float(np.median(e1)), 1), open_meteo_median_error_deg=round(float(np.median(e2)), 1), inputs=["month", "hour", "temp_c", "humidity_pct", "pressure_hpa", "rain_mm"]), "wind_metrics.json")
rose = {}
for s, d in w.groupby("season"):
    k = ((d.wind_from_deg + 22.5) // 45).astype(int) % 8; rose[s] = (np.bincount(k, minlength=8) / len(d) * 100).round(1).tolist()
month = {int(k): {c: round(float(d[c].mean()), 1) for c in ("temp_c", "humidity_pct", "pressure_hpa", "rain_mm", "wind_speed_ms")} for k, d in w[w.hour == 15].groupby("month")}
dump(dict(rose=rose, month_afternoon=month), "season.json")
# parity between the saved forests and scikit-learn
sys.path.insert(0, str(R / "backend")); from twin.core import Forest
assert np.abs(Forest("ignition")(a[G].values) - f.predict_proba(a[G].values)[:, 1]).max() < 1e-4
assert np.abs(Forest("wind")(fe(o)) - r.predict(fe(o))).max() < 1e-3
for n in ("spread", "ignition", "wind"): print(n, json.load(open(M / f"{n}_metrics.json")))
