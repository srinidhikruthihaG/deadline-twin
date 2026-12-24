"""Stage 1: ignition risk before a fire starts, the 1 km ring, and the severity alert."""
import json
from functools import lru_cache
import numpy as np
from .core import CELL, CFG, COMPASS, MODELS, N, NONE, STEP_MIN, Forest, b64
from .severity import dots

@lru_cache(None)
def _model(): return Forest("ignition")
def weather_probability(temp_c, humidity_pct, wind_speed_ms, rain_mm): return float(_model()([[temp_c, humidity_pct, wind_speed_ms, rain_mm]])[0])
def risk_grid(s, weather):
    c = CFG["risk"]; return 100 * weather * (c["dryness_weight"] * s.dryness + c["density_weight"] * s.density) * s.burnable
def level(score): return ([k for k, v in sorted(CFG["alert_levels"].items(), key=lambda x: x[1]) if score >= v] or ["Low"])[-1]
MEASURES = {
    "Low": ["Keep normal patrols and check lookout towers daily.", "Keep fire tracks and firebreaks clear."],
    "Moderate": ["Patrol the five highest-risk points once a day.", "Clear dry leaves and grass along roads and tracks.", "Check that crew radios, pumps and vehicles are ready."],
    "High": ["Ban open burning and campfires in the area.", "Patrol the highest-risk points morning and afternoon.", "Put the nearest two crews on standby.", "Warn nearby villages and forest visitors.", "Wet or widen the firebreak downwind of the ignition point."],
    "Extreme": ["Close the area to visitors and ban all burning.", "Move the nearest crews close to the ignition point now.", "Keep a continuous lookout, by drone if available.", "Warn villages downwind and prepare evacuation routes.", "Prepare the recommended fireline before any fire starts."]}

def top_points(s, risk, n=5, gap=500):
    out = []
    for i in np.argsort(-risk, kind="stable"):
        if all(np.hypot(i // N - j // N, i % N - j % N) * CELL >= gap for j in out): out.append(int(i))
        if len(out) == n: break
    return [dict(s.point(i), risk=round(float(risk[i]), 1), density=round(float(s.density[i]), 2), dryness=round(float(s.dryness[i]), 2), slope_deg=round(float(s.slope[i]), 1)) for i in out]

def ring(s, cell, arrival, prob):
    """Where and when the fire crosses the 1 km circle, at 16 compass points."""
    r, c = cell // N, cell % N; out = []
    for k, name in enumerate(COMPASS):
        a = np.radians(k * 22.5); y, x = r + 10 * np.cos(a), c + 10 * np.sin(a)
        if not (0 <= round(y) < N and 0 <= round(x) < N): out.append(dict(point=name, lat=None, lon=None, arrival_min=None, probability=None)); continue
        i = int(round(y)) * N + int(round(x)); la, lo = s.latlon(y, x)
        out.append(dict(point=name, cell=f"C{i:04d}", lat=la, lon=lo, arrival_min=int(arrival[i]) * STEP_MIN if arrival[i] != NONE else None, probability=round(float(prob[i]), 2)))
    return out

def stage1(s, cell, weather, sm, one_run):
    p = weather_probability(weather["temp_c"], weather["humidity_pct"], weather["wind_speed_ms"], weather["rain_mm"]); risk = risk_grid(s, p); score = round(float(risk[cell]), 1); lv = level(score)
    row, col = np.divmod(np.arange(N * N), N); near = np.where((np.hypot(row - cell // N, col - cell % N) <= 10) & s.burnable)[0]
    trees = [[int(i), round(float(s.density[i]), 2), int(one_run[i]) * STEP_MIN if one_run[i] != NONE else -1] for i in near]
    r = ring(s, cell, sm["median"], sm["prob"][-1]); hit = [x for x in r if x["arrival_min"] is not None]; first = min(hit, key=lambda x: x["arrival_min"]) if hit else None
    text = f"{lv} ignition risk ({score:.0f} out of 100) at {s.point(cell)['lat']:.5f}, {s.point(cell)['lon']:.5f}."
    text += f" If a fire starts here, it is likely to reach the 1 km ring in the {first['point']} after about {first['arrival_min']} minutes." if first else " A fire starting here is unlikely to reach the 1 km ring within 4 hours."
    return dict(ignition=dict(s.point(cell), risk=score, density=round(float(s.density[cell]), 2), dryness=round(float(s.dryness[cell]), 2)), weather_probability=round(p, 3), risk=b64(np.round(risk)), top=top_points(s, risk), ring=r, trees=trees, burnt_within_1km_pct={str(m): round(100 * float(sm["prob"][m // 10][near].mean()), 1) for m in (30, 60, 120, 240)}, alert=dict(level=lv, text=text, measures=MEASURES[lv]))
