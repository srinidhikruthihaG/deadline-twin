"""Entry point for the hosted demo on Vercel only. The offline app never loads this file; start.bat and start.sh run twin.api directly.

Vercel can only write to /tmp, and two requests may reach two different machines, so a run saved by one may be missing on the next.
The visitor's browser therefore keeps the settings of its recent runs in cookies. Approve and Download PDF use them to work out the
same run again. The simulation, the models and the results are the ones in backend/twin, unchanged."""
import base64, io, json, os, sys, tempfile, time
from pathlib import Path
from typing import Optional

sys.path.insert(0, str(Path(__file__).resolve().parent / "backend"))
from fastapi import FastAPI, HTTPException, Request, Response
from fastapi.middleware.gzip import GZipMiddleware
from PIL import Image
from twin import api, report

os.environ["TZ"] = "IST-5:30"  # Vercel runs on UTC; the time printed in the PDF should be Indian time
time.tzset()
api.OUT = Path(tempfile.gettempdir()) / "deadline-twin"
app = FastAPI(title="Deadline Twin (hosted demo)")
app.add_middleware(GZipMiddleware, minimum_size=2000)
PREFIX, KEEP, DAY = "run_", 10, 86400
MAX_REPLY = 4_000_000  # Vercel refuses replies over 4.5 MB


def remember(request: Request, response: Response, run_id: str, settings: dict, approved: bool):
    value = base64.urlsafe_b64encode(json.dumps([int(time.time()), approved, settings]).encode()).decode().rstrip("=")
    response.set_cookie(PREFIX + run_id, value, max_age=DAY, path="/api", httponly=True, samesite="lax")
    others = [n for n in request.cookies if n.startswith(PREFIX) and n != PREFIX + run_id]
    for name in sorted(others, key=lambda n: (recall(request, n[len(PREFIX):]) or (0,))[0], reverse=True)[KEEP - 1:]:
        response.delete_cookie(name, path="/api")


def recall(request: Request, run_id: str) -> Optional[tuple]:
    """(time, approved, settings) for a run this browser made, or None. The settings are checked like any new request."""
    try:
        made, approved, settings = json.loads(base64.urlsafe_b64decode(request.cookies[PREFIX + run_id] + "=="))
        api.RunRequest(**settings)
        return (int(made), bool(approved), settings) if api.request_key(settings)[0] == run_id else None
    except (KeyError, ValueError, TypeError):
        return None


@app.post("/api/run")
def run(q: api.RunRequest, request: Request, response: Response):
    result = api.run(q)
    seen = recall(request, result["run_id"])
    approved = bool(seen and seen[1])
    result["decision"]["status"] = "approved" if approved else "recommended"
    remember(request, response, result["run_id"], api.request_key(q.model_dump())[1], approved)
    return result


@app.post("/api/runs/{run_id}/approve")
def approve(run_id: str, request: Request, response: Response):
    seen = recall(request, run_id)
    if not seen:
        raise HTTPException(404, "Run not found. Allow cookies for this site, then run the simulation again.")
    remember(request, response, run_id, seen[2], True)
    return dict(status="approved")


@app.get("/api/runs/{run_id}/report.pdf")
def pdf(run_id: str, request: Request):
    seen = recall(request, run_id)
    if not seen:
        raise HTTPException(404, "Run not found. Allow cookies for this site, then run the simulation again.")
    result = api.execute(seen[2])  # works the run out again if this machine has not seen it
    name = result["title"].split(" (")[0].replace(", ", "-").replace(" ", "-").lower()
    return Response(report.build(result, "approved" if seen[1] else "recommended"), media_type="application/pdf", headers={"Content-Disposition": f'attachment; filename="deadline-twin-{name}.pdf"'})


@app.post("/api/detect")
async def detect(request: Request):
    found = await api.detect(request)
    if len(found["image"]) + len(found["severity_image"]) > MAX_REPLY:  # same picture, sent as JPEG so that it fits
        picture = Image.open(io.BytesIO(base64.b64decode(found["image"].split(",", 1)[1])))
        out = io.BytesIO()
        picture.convert("RGB").save(out, "JPEG", quality=90)
        found["image"] = "data:image/jpeg;base64," + base64.b64encode(out.getvalue()).decode()
    return found


app.mount("/", api.app)  # everything else, including the dashboard page, is the normal app
