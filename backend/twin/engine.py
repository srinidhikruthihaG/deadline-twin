"""Runs both stages for one request and returns a single result."""
import json
from functools import lru_cache
import numpy as np
from . import decision, ignition, response, spread, wind
from .core import CFG, DATA, N, NONE, STEP_MIN, b64, cell_id, compass, metrics, site, wind_vector
SCENARIOS, CUTS = ("CAL01", "BLIND01", "BLIND02"), (18, 30, 42, 54, 66)

@lru_cache(None)
def state(sc, cut):
    z = np.load(DATA / f"states/{sc}_{cut}.npz"); d = {k: z[k] for k in z.files}; d["info"] = json.loads(str(d["info"])); return d

def pressure_from_elevation(m): return round(1013.25 * (1 - 2.25577e-5 * m) ** 5.25588, 1)
def reading(name, value, unit, source): return dict(name=name, value=value, unit=unit, source=source)

def run(req):
    s = site(req["site"]); info = heat = None
    if s.name == "mission":
        z = state(req["scenario"], req["cutoff_step"]); info, heat = z["info"], z["heat"]; cell = 2015; a = np.radians(req.get("wind_turn_deg", 0)); f = req.get("wind_factor", 1.)
        u, v = z["u"].astype(float), z["v"].astype(float); u, v = f * (u * np.cos(a) + v * np.sin(a)), f * (v * np.cos(a) - u * np.sin(a))
        start = np.where(z["age"] == 255, NONE, -z["age"].astype(np.int16)).astype(np.int16); aff = z["affected_now"] > .5; speed = float(np.hypot(u.mean(), v.mean())); frm = float(np.degrees(np.arctan2(-u.mean(), -v.mean())) % 360)
        wx = dict(temp_c=info["temp_c"], humidity_pct=info["humidity_pct"], wind_speed_ms=round(speed, 1), wind_from_deg=round(frm), rain_mm=0., pressure_hpa=pressure_from_elevation(float(s.elev.mean())))
        src = dict(temp="Station packets, last hour", wind="Station packets, interpolated" + (", changed by you" if a or f != 1 else ""), pressure="Estimated from elevation", rain="Not in the PS1 data; assumed 0")
    else:
        cell = int(req["cell"])
        if not s.burnable[cell]: raise ValueError("This spot cannot burn (water or bare ground). Choose another point.")
        wx = {k: float(req[k]) for k in ("temp_c", "humidity_pct", "pressure_hpa", "rain_mm", "wind_speed_ms", "wind_from_deg")}; u, v = (np.full(N * N, x) for x in wind_vector(wx["wind_speed_ms"], wx["wind_from_deg"])); start = spread.start_from_cell(cell, 1); src = dict(temp="Set by you", wind=req.get("wind_source", "Set by you"), pressure="Set by you", rain="Set by you")
    arr, burn = spread.simulate(s, start, u, v); sm = spread.summarise(s, arr, burn)
    a1, sm1 = (arr, sm) if info is None else (lambda x: (x[0], spread.summarise(s, *x)))(spread.simulate(s, spread.start_from_cell(cell, 1), u, v, 80))
    typical = int(np.argsort((a1 < NONE).sum(1))[len(a1) // 2]); s1 = ignition.stage1(s, cell, wx, sm1, a1[typical])
    ver = decision.verify(s, sm, u, v, info, req.get("photo_confidence")); nothing, lines = response.plan_lines(s, start, u, v, sm); dec = decision.decide(s, start, u, v, sm, nothing, lines, ver, s1, info); re = response.reignition(s, sm, u, v, heat, 6 if info else 12)
    for k in lines: k.pop("_plan"); k["path"] = [[float(s.lat[i]), float(s.lon[i])] for i in k.pop("cells")]
    for k in lines:
        for c in k["crews"]: c["route"] = [[s.point(i)["lat"], s.point(i)["lon"]] for i in c["route"]]; c["start"], c["first"] = cell_id(c["start"]), cell_id(c["first"])
    d = sm["direction"]
    if d:
        r, c = d.pop("origin"); h = d["path"][0] if d["path"] else None; tip = (h["cell"] // N, h["cell"] % N) if h else (r, c); far = next((p for p in reversed(d["path"]) if p["minute"] <= 60), h); reach = max(3., (far["distance_m"] - h["distance_m"]) / 100) if h else 3.
        last = d["path"][-1] if d["path"] else None; shine = max(reach, (last["distance_m"] - h["distance_m"]) / 100) if h else reach
        th = [np.radians(d["bearing_deg"] + x) for x in np.linspace(-min(d["half_angle_deg"], 45), min(d["half_angle_deg"], 45), 9)]; d["beam"] = [s.latlon(*tip)] + [s.latlon(tip[0] + shine * np.cos(q), tip[1] + shine * np.sin(q)) for q in th]; d["reach_m"] = round(reach * 100)
        for p in d["path"]: p.update(s.point(p["cell"]))
    m = [i for i in np.argsort(sm["median"], kind="stable") if 0 < sm["median"][i] < NONE]; order = [m[k] for k in np.unique(np.linspace(0, len(m) - 1, 15).astype(int))] if m else []
    st = lambda q: np.where(q >= NONE, 255, np.clip(q, 0, 254)); mean = lambda x: round(float(x[s.burnable].mean()), 2)
    cond = [reading("Temperature", wx["temp_c"], "°C", src["temp"]), reading("Humidity", wx["humidity_pct"], "%", src["temp"]), reading("Pressure", wx["pressure_hpa"], "hPa", src["pressure"]), reading("Wind speed", wx["wind_speed_ms"], "m/s", src["wind"]), reading("Wind from", f"{wx['wind_from_deg']:.0f}° {compass(wx['wind_from_deg'])}", "", src["wind"]), reading("Rain", wx["rain_mm"], "mm", src["rain"]),
        reading("Fuel moisture", mean(s.moisture), "(0 to 1)", "Satellite estimate, area average" if s.name == "satellite" else "PS1 terrain file, area average"), reading("Fuel density", mean(s.density), "(0 to 1)", "Satellite estimate, area average" if s.name == "satellite" else "PS1 terrain file, area average"), reading("Slope at ignition", round(float(s.slope[cell]), 1), "°", "Copernicus elevation" if s.name == "satellite" else "PS1 terrain file"), reading("Elevation", round(float(s.elev[cell])), "m", "Copernicus elevation" if s.name == "satellite" else "PS1 terrain file")]
    mt = metrics(); feats = f"{wx['temp_c']} °C, {wx['humidity_pct']}% humidity, {wx['wind_speed_ms']} m/s wind, {wx['rain_mm']} mm rain"
    ml = [dict(name="Ignition risk", input=feats, output=f"{s1['weather_probability']:.0%} chance of fire weather; risk {s1['ignition']['risk']:.0f} of 100 at the point"),
        dict(name="Fire spread", input="Density, moisture, slope, wind and distance for every pair of neighbouring cells", output=f"{CFG['simulation']['runs']} simulated fires; about {sm['prob'][6].sum() - sm['prob'][0].sum():.0f} ha newly affected in 60 minutes"),
        dict(name="Wind direction", input=f"Month {req['month']}, hour {req['hour']}, weather", output=req["wind_prediction"]) if req.get("wind_prediction") else dict(name="Wind direction", input="Station packets" if info else "Wind set by you", output=f"{'Measured' if info else 'Set'}, from {compass(wx['wind_from_deg'])}; the seasonal model is not used here")]
    if info: ml.append(dict(name="Hidden fire state", input=f"{sum(p['received'] for p in info['packets'].values()):,} heat packets, {sum(p['rejected'] for p in info['packets'].values()):,} rejected as faulty", output=f"About {sm['prob'][0].sum():.0f} ha affected, {sm['active'][0].sum():.0f} ha burning now"))
    if req.get("photo_confidence"): ml.append(dict(name="Fire detection", input="Your photo", output=f"Fire found with {req['photo_confidence']:.0%} confidence"))
    return dict(site=s.name, title=f"{req['scenario']}, step {req['cutoff_step']} ({req['cutoff_step'] * STEP_MIN} min)" if info else "Mudumalai satellite site", request=req, conditions=cond, weather=wx, stage1=s1, info=info,
        stage2=dict(prob=[b64(np.round(p * 200)) for p in sm["prob"]], active=[b64(np.round(p * 200)) for p in sm["active"]], median=b64(st(sm["median"])), p10=b64(st(sm["p10"])), affected_ha=[round(float(p.sum()), 1) for p in sm["prob"]], direction=d, arrivals=[dict(s.point(i), arrival_min=int(sm["median"][i]) * STEP_MIN, earliest_min=int(max(sm["p10"][i], 0)) * STEP_MIN, probability=round(float(sm["prob"][-1][i]), 2)) for i in order]),
        nothing=nothing, lines=lines, reignition=re, verification=ver, decision=dec, ml=ml, build_rate=CFG["response"]["cells_built_per_step"])
