"""Local web server: the dashboard, the simulation and the PDF. Everything stays on this computer."""
import base64, gzip, hashlib, io, json, sqlite3
from functools import lru_cache
from typing import Literal, Optional
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import Response
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.staticfiles import StaticFiles
from PIL import Image, UnidentifiedImageError
from pydantic import BaseModel, Field
from . import engine, report, severity, vision, wind
from .core import CFG, DATA, OUT, ROOT, b64, metrics, site
app = FastAPI(title="Deadline Twin"); app.add_middleware(GZipMiddleware, minimum_size=2000); Image.MAX_IMAGE_PIXELS = 60_000_000

def db():
    OUT.mkdir(exist_ok=True); c = sqlite3.connect(OUT / "runs.sqlite"); c.execute("create table if not exists runs(id text primary key, result blob, status text default 'recommended', created text default current_timestamp)"); return c
class RunRequest(BaseModel):
    site: Literal["satellite", "mission"]
    cell: int = Field(2090, ge=0, le=4095)
    month: int = Field(3, ge=1, le=12); hour: int = Field(15, ge=0, le=23)
    temp_c: float = Field(30, ge=-10, le=55); humidity_pct: float = Field(40, ge=1, le=100); pressure_hpa: float = Field(913, ge=600, le=1080); rain_mm: float = Field(0, ge=0, le=200)
    wind_speed_ms: float = Field(4, ge=0, le=25); wind_from_deg: float = Field(90, ge=0, le=360); wind_source: str = Field("Set by you", max_length=80); wind_prediction: Optional[str] = Field(None, max_length=120)
    photo_confidence: Optional[float] = Field(None, ge=0, le=1)
    scenario: Literal["CAL01", "BLIND01", "BLIND02"] = "BLIND01"; cutoff_step: Literal[18, 30, 42, 54, 66] = 42
    wind_turn_deg: float = Field(0, ge=-90, le=90); wind_factor: float = Field(1, ge=.25, le=2)

def request_key(q):
    """Keep only the fields this site uses, and name the run after them and the settings."""
    live = ("scenario", "cutoff_step", "wind_turn_deg", "wind_factor"); q = {k: (float(v) if isinstance(v, float) else v) for k, v in q.items() if (k in live or k == "site") == (q["site"] == "mission") or k == "site"}
    return hashlib.sha256(json.dumps([q, CFG], sort_keys=True).encode()).hexdigest()[:16], q
def execute(q):
    key, q = request_key(q); pre = DATA / f"runs/{key}.json.gz"
    with db() as c: row = c.execute("select result, status from runs where id=?", (key,)).fetchone()
    if row: r = json.loads(gzip.decompress(row[0])); r["decision"]["status"] = row[1]
    else:
        r = json.loads(gzip.decompress(pre.read_bytes())) if pre.exists() else engine.run(q); r["run_id"] = key
        with db() as c: c.execute("insert or ignore into runs(id, result) values(?,?)", (key, gzip.compress(json.dumps(r).encode(), 5)))
    return r

@app.get("/api/setup")
def setup():
    g = {}
    for n in ("satellite", "mission"): s = site(n); g[n] = dict(lat=[float(s.lat[0]), float(s.lat[-1])], lon=[float(s.lon[0]), float(s.lon[-1])], density=b64(s.density * 100), moisture=b64(s.moisture * 200), intensity=b64(s.intensity * 100), burnable=b64(s.burnable))
    return dict(sites=g, scenarios=engine.SCENARIOS, checkpoints=engine.CUTS, metrics=metrics(), season=wind.season(), severity=CFG["severity"], alert_levels=CFG["alert_levels"], vision=vision.available())
@app.get("/api/base/{name}.png")
def base(name: str):
    if name not in ("satellite", "mission", "satellite-grey", "mission-grey"): raise HTTPException(404)
    s = site(name.split("-")[0]); im = severity.site_grey(s).resize((800, 800), Image.NEAREST) if "grey" in name else report.base_image(s, 1280); return Response(severity.png(im), media_type="image/png", headers={"Cache-Control": "max-age=3600"})
@app.get("/api/wind")
def predict_wind(month: int, hour: int, temp_c: Optional[float] = None, humidity_pct: Optional[float] = None, pressure_hpa: Optional[float] = None, rain_mm: float = 0):
    if not (1 <= month <= 12 and 0 <= hour <= 23): raise HTTPException(422, "Month must be 1-12 and hour 0-23.")
    t = wind.typical(month); w = dict(temp_c=t["temp_c"] if temp_c is None else temp_c, humidity_pct=t["humidity_pct"] if humidity_pct is None else humidity_pct, pressure_hpa=t["pressure_hpa"] if pressure_hpa is None else pressure_hpa, rain_mm=rain_mm); return dict(wind.predict(month, hour, **w), typical_speed_ms=t["wind_speed_ms"], weather=w)
@app.post("/api/run")
def run(q: RunRequest):
    try: return execute(q.model_dump())
    except ValueError as e: raise HTTPException(422, str(e))
@app.post("/api/runs/{run_id}/approve")
def approve(run_id: str):
    with db() as c:
        if not c.execute("update runs set status='approved' where id=?", (run_id,)).rowcount: raise HTTPException(404, "Run not found.")
    return dict(status="approved")
@app.get("/api/runs/{run_id}/report.pdf")
def pdf(run_id: str):
    with db() as c: row = c.execute("select result, status from runs where id=?", (run_id,)).fetchone()
    if not row: raise HTTPException(404, "Run not found.")
    r = json.loads(gzip.decompress(row[0])); return Response(report.build(r, row[1]), media_type="application/pdf", headers={"Content-Disposition": f'attachment; filename="deadline-twin-{r["title"].split(" (")[0].replace(", ", "-").replace(" ", "-").lower()}.pdf"'})
@app.post("/api/detect")
async def detect(request: Request):
    if not vision.available(): raise HTTPException(503, "The fire detection model is missing.")
    raw = b""
    async for part in request.stream():
        raw += part
        if len(raw) > 15_000_000: raise HTTPException(413, "The image is larger than 15 MB.")
    try: im = Image.open(io.BytesIO(raw), formats=["JPEG", "PNG", "WEBP", "BMP"]).convert("RGB")
    except (UnidentifiedImageError, OSError, Image.DecompressionBombError): raise HTTPException(415, "Use a JPG, PNG, WebP or BMP image.")
    im.thumbnail((1280, 1280)); b = vision.detect(im); grey = severity.make_grey(im); sp = severity.photo_dots(im, b); u = lambda i: "data:image/png;base64," + base64.b64encode(severity.png(i)).decode()
    return dict(boxes=b, confidence=b[0]["confidence"] if b else 0, ignition_pixel=vision.ignition_pixel(b), image=u(vision.annotate(im, b)), severity_image=u(severity.picture(grey, sp, 10)))
@app.get("/api/waveform/{scenario}")
def waveform(scenario: str, cutoff: int, lat: float, lon: float):
    """Heat over time at the ground sensor nearest to a point, using readings that had arrived by the checkpoint."""
    if scenario not in engine.SCENARIOS: raise HTTPException(404)
    s = site("mission"); d = waves()[scenario]; c = min(d, key=lambda i: (s.lat[i] - lat) ** 2 + (s.lon[i] - lon) ** 2); return dict(s.point(c), points=[p[:2] for p in d[c] if p[2] <= cutoff and p[0] <= cutoff * 10])
@lru_cache(None)
def waves():
    import csv
    o = {}
    for r in csv.DictReader(open(DATA / "waveforms/ground_heat_waveforms.csv")): o.setdefault(r["scenario_id"], {}).setdefault(int(r["cell_id"][1:]), []).append([int(r["event_step"]) * 10, float(r["heat_fraction"]), int(r["available_step"])])
    return o
if (ROOT / "frontend/dist").exists(): app.mount("/", StaticFiles(directory=ROOT / "frontend/dist", html=True))
