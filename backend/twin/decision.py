"""Three-level verification and the recommended plan. All text is filled from calculated numbers."""
import numpy as np
from .core import CFG, N, NONE, bearing, compass, wind_vector
from .response import barrier, outcome
from .spread import simulate

def diff(a, b): return abs((a - b + 180) % 360 - 180)

def verify(s, sm, u, v, info=None, photo=None):
    c, out = CFG["verification"], []
    if info:
        n = len(info["sources_hot"]); st = "pass" if n >= c["min_sources"] else "warning" if n else "fail"
        text = f"{n} of 4 sensor sources reported strong heat in or near the fire in the last 3 steps ({info['hot_readings']} readings)."
    elif photo: st = "pass" if photo >= c["photo_confidence"] else "warning"; text = f"A photo placed at this point shows fire with {photo:.0%} confidence."
    else: st, text = "warning", "Planned ignition point. No sensor or photo has confirmed a fire here."
    out.append(dict(level=1, name="Ignition", status=st, text=text))
    d = sm["direction"]
    if not d: out.append(dict(level=2, name="Spread pattern", status="warning", text="The fire does not spread enough to give a direction."))
    else:
        k = sm["prob"][0] > .3; g = np.gradient(s.elev.reshape(N, N), 100.); slope = np.degrees(np.arctan([g[1].ravel()[k].mean(), g[0].ravel()[k].mean()]))
        e = np.array([np.mean(u[k]), np.mean(v[k])]) * s.wcoef + slope * .0456; want = bearing(*e); x = diff(d["bearing_deg"], want); st = "pass" if x <= c["direction_deg"] else "warning" if x <= 90 else "fail"
        text = f"Predicted direction {d['compass']} ({d['bearing_deg']} degrees) is {x:.0f} degrees from the wind-and-slope direction ({compass(want)})."
        p = (info or {}).get("previous_forecast")
        if p:
            ratio = p["inside_pct"] / max(p["outside_pct"], .1); text += f" Since the previous checkpoint, strong heat was {ratio:.1f} times as common inside the area it forecast as outside."
            if ratio < 1.2: st = "fail" if st == "fail" else "warning"
        elif info: text += " There is no earlier checkpoint to compare with."
        out.append(dict(level=2, name="Spread pattern", status=st, text=text))
    path = (sm["prob"][6] >= .3) & (sm["prob"][0] < .3)
    if path.sum() < 3: out.append(dict(level=3, name="Density", status="warning", text="Almost no new cells are predicted in the next hour, so the fuel in the path cannot be judged."))
    else:
        row, col = np.divmod(np.where(path)[0], N); nb = np.unique(np.clip(row[:, None] + [-1, 0, 1, 0, 0], 0, N - 1) * N + np.clip(col[:, None] + [0, 0, 0, -1, 1], 0, N - 1)); de, bu = float(s.density[path].mean()), float(s.burnable[nb].mean())
        st = "pass" if de >= c["min_density"] and bu >= c["min_burnable"] else "warning" if de >= c["min_density"] * .6 else "fail"
        out.append(dict(level=3, name="Density", status=st, text=f"Average fuel density in the predicted path is {de:.2f} (needs {c['min_density']:.2f}), and {bu:.0%} of the ground there can burn."))
    return dict(levels=out, verified=all(x["status"] == "pass" for x in out), failed=[x["name"] for x in out if x["status"] != "pass"])

def sensitivity(s, start, u, v, lines, seed=7):
    """Does the best line stay ahead of the runner-up if the wind changes?"""
    c = CFG["response"]; top = lines[:3]; out = []
    for name, turn, f in (("Wind turns 30 degrees left", -30, 1), ("Wind turns 30 degrees right", 30, 1), ("Wind 25% stronger", 0, 1.25)):
        a = np.radians(turn); U, V = f * (u * np.cos(a) + v * np.sin(a)), f * (v * np.cos(a) - u * np.sin(a)); r = []
        m0, w0 = outcome(simulate(s, start, U, V, 50, seed=seed)[0])
        for k in top: m, w = outcome(simulate(s, start, U, V, 50, seed=seed, blocked=barrier(k["_plan"]))[0]); r.append((m + c["worst_case_weight"] * w, k["name"], m))
        b = min(r); mine = next(x for x in r if x[1] == top[0]["name"]); out.append(dict(change=name, best=b[1], holds=bool(mine[0] <= b[0] * 1.02), saved_ha=round(m0 - mine[2])))
    return out

def decide(s, start, u, v, sm, nothing, lines, ver, stage, info=None):
    if not sm["direction"] or not lines:
        return dict(action="Monitor and patrol", status="recommended", line=None, text="The simulated fire barely spreads, so no fireline is needed now. Keep a crew watching the point.", confidence="Medium", confidence_pct=60, reasons=[], alternative=None, sensitivity=[], deadline_min=None, saved_ha=0)
    b = lines[0]; sens = sensitivity(s, start, u, v, lines); share = b["saved_ha"] / max(nothing["burnt_ha"], 1); useful = share >= .05
    hold = sum(x["holds"] for x in sens); score = 35 + 12 * sum(x["status"] == "pass" for x in ver["levels"]) + 6 * hold + (10 if b["feasible"] else -20) + (0 if useful else -15); score = int(np.clip(score, 5, 95)); conf = "High" if score >= 75 else "Medium" if score >= 50 else "Low"
    n = len(b["crews"]); reasons = [f"It is expected to save {b['saved_ha']} ha in 4 hours: about {b['burnt_ha']} ha of new burning instead of {nothing['burnt_ha']} ha with no action ({share:.0%} less).",
        f"{n} crew{'s' if n > 1 else ''} can finish it in {b['ready_min']} minutes, " + (f"with at least {b['slack_min']} minutes to spare at every point." if b["slack_min"] >= 0 else f"but the fire could reach part of it {-b['slack_min']} minutes too early."),
        f"Only {b['built']} of its {b['built'] + b['natural']} cells need building; the rest is rock or other ground that cannot burn." if b["natural"] else f"In the worst 10% of simulated fires it still limits new burning to about {b['worst_ha']} ha, against {nothing['worst_ha']} ha with no action."]
    alt = None
    if len(lines) > 1:
        a = lines[1]; why = "it cannot be finished in time" if not a["feasible"] and b["feasible"] else f"it saves {a['saved_ha']} ha against {b['saved_ha']} ha" if a["saved_ha"] < b["saved_ha"] else "its worst case is higher or it leaves less spare time"
        alt = dict(line=a["name"], text=f"{a['name']} is the next best. It was not chosen because {why}.")
    if b["feasible"] and useful: act = f"Build {b['name']} now"
    elif b["feasible"]: act = f"Build {b['name']}, and plan for the fire passing around it"
    else: act = f"No line can be finished safely. {b['name']} is the least harmful option"
    text = f"{act}. Send {', '.join(x['crew'] for x in b['crews'])}. The line is {b['length_m'] / 1000:.1f} km long, about {b['ahead_m']} m ahead of the fire, and must be complete in {b['ready_min']} minutes."
    if not ver["verified"]: text += f" Check first: {', '.join(ver['failed'])} did not fully pass verification."
    return dict(action=act, status="recommended", line=b["name"], text=text, confidence=conf, confidence_pct=score, reasons=reasons, alternative=alt, sensitivity=sens, deadline_min=b["ready_min"] + max(b["slack_min"], 0), saved_ha=b["saved_ha"])
