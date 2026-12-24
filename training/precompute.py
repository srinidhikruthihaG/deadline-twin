"""Save results for all 15 PS1 checkpoints and the default forest view, so they open at once on a slow computer."""
import gzip, hashlib, json, sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
R = Path(__file__).resolve().parents[1]; sys.path.insert(0, str(R / "backend"))
from twin import engine, wind
from twin.api import RunRequest, request_key
from twin.core import compass
D = R / "data/runs"
def job(q): key, q = request_key(RunRequest(**q).model_dump()); r = engine.run(q); (D / f"{key}.json.gz").write_bytes(gzip.compress(json.dumps(r).encode(), 9, mtime=0)); return r["title"], r["decision"]["action"]
if __name__ == "__main__":
    D.mkdir(exist_ok=True); [p.unlink() for p in D.glob("*.json.gz")]
    t = wind.typical(3); w = dict(temp_c=t["temp_c"], humidity_pct=t["humidity_pct"], pressure_hpa=t["pressure_hpa"], rain_mm=0); p = wind.predict(3, 15, **w)
    first = dict(site="satellite", cell=2090, month=3, hour=15, **w, wind_speed_ms=t["wind_speed_ms"], wind_from_deg=p["wind_from_deg"], wind_source="Seasonal wind model (synthetic training data)", wind_prediction=f"From {p['compass']} ({p['wind_from_deg']}°), {p['season']}")
    with ProcessPoolExecutor(3) as ex:
        for x in ex.map(job, [first] + [dict(site="mission", scenario=s, cutoff_step=c) for s in engine.SCENARIOS for c in engine.CUTS]): print(*x, sep=": ")
