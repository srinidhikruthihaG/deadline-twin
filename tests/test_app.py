import csv, io, json
import numpy as np, pytest
from fastapi.testclient import TestClient
from PIL import Image
from twin import api, core, engine, ignition, response, severity, spread, wind
from twin.core import DATA, N, NONE, OUT, site

@pytest.fixture(scope="session")
def client(tmp_path_factory): api.OUT = tmp_path_factory.mktemp("out"); return TestClient(api.app)
@pytest.fixture(scope="session")
def forest(client): r = client.post("/api/run", json=dict(site="satellite", temp_c=34, humidity_pct=20, wind_speed_ms=6, wind_from_deg=270)); assert r.status_code == 200; return r.json()

def test_grid():
    for n in ("satellite", "mission"):
        s = site(n); assert len(s.lat) == 4096 and s.lat[0] < s.lat[-1] and s.lon[0] < s.lon[-1]
    assert divmod(2015, N) == (31, 31)
def test_west_wind_pushes_fire_east(forest):
    assert np.allclose(core.wind_vector(5, 270), (5, 0), atol=1e-9); assert 45 < forest["stage2"]["direction"]["bearing_deg"] < 135
def test_fire_never_enters_rock():
    s = site("mission"); a, _ = spread.simulate(s, spread.start_from_cell(2015, 1), np.full(4096, 9.), np.zeros(4096), 30); assert (a[:, ~s.burnable] == NONE).all() and (a < NONE).sum() > 1000
def test_risk_direction():
    p = lambda **k: ignition.weather_probability(**{**dict(temp_c=30, humidity_pct=50, wind_speed_ms=4, rain_mm=0), **k})
    for k, v, up in (("temp_c", range(20, 43, 2), 1), ("humidity_pct", range(10, 100, 5), -1), ("rain_mm", range(0, 15), -1)): d = np.diff([p(**{k: x}) for x in v]) * up; assert (d >= -1e-6).all() and d.sum() > 0
def test_wind_model(): assert abs(wind.predict(7, 15, 26, 75, 911, 0)["wind_from_deg"] - 246) < 40 and abs(wind.predict(1, 15, 27, 45, 915, 0)["wind_from_deg"] - 82) < 40
def test_severity_matches_reference():
    s = site("satellite"); d = list(csv.DictReader(open(DATA / "satellite/fire_severity_dots_50x50.csv")))
    v = severity.score(np.array([float(r["burn_probability"]) for r in d]), np.array([float(r["fire_intensity_0_1"]) for r in d])); assert np.mean(severity.label(v) == [r["severity"] for r in d]) >= .99
    assert np.array_equal(np.asarray(severity.make_grey(Image.open(DATA / "satellite/forest_rgb.png"))), np.asarray(severity.site_grey(s)))
def test_crew_rules():
    s = site("mission"); line = [i for i in range(40 * 64 + 5, 40 * 64 + 50)]; a = response.assign(s, line, np.full(4096, 500.)); units = {u["id"]: u for u in response.crews()}; build = [i for i in line if s.burnable[i]]
    assert sorted(a["done"]) == build and sum(c["count"] for c in a["crews"]) == len(build)
    for c in a["crews"]:
        u = units[c["crew"]]; least = c["arrive_min"] + c["count"] * 5 + c["rests"] * u["rest"]; assert abs(c["finish_min"] - least) <= 1 and c["rests"] == (c["count"] - 1) // u["capacity"]
    assert a["slack_min"] == round(min(500 - m for m in a["done"].values()))
def test_crews_walk_around_fire():
    fire = np.zeros(4096, bool); fire[[r * 64 + c for r in range(20, 44) for c in range(20, 44)]] = True; t = response.Travel(0, fire); assert t.to(4095) > response.dist(0, 4095) * 1.02 and not fire[t.path(4095)].any()
def test_line_reduces_fire(forest):
    b = forest["lines"][0]; assert b["burnt_ha"] < forest["nothing"]["burnt_ha"] and b["saved_ha"] == pytest.approx(forest["nothing"]["burnt_ha"] - b["burnt_ha"], abs=1)
    if b["feasible"]: assert b["slack_min"] >= 10
def test_decision_text_uses_results(forest):
    d, b = forest["decision"], forest["lines"][0]; assert b["name"] in d["text"] and f"{b['ready_min']} minutes" in d["text"] and f"{b['saved_ha']} ha" in d["reasons"][0] and len(forest["verification"]["levels"]) == 3
def test_ring(forest):
    i = forest["stage1"]["ignition"]; assert len(forest["stage1"]["ring"]) == 16
    for p in forest["stage1"]["ring"]: assert abs(np.hypot((p["lat"] - i["lat"]) * 110600, (p["lon"] - i["lon"]) * 109050) - 1000) < 15
def test_same_request_same_answer(): q = dict(site="mission", scenario="BLIND02", cutoff_step=18); a, b = engine.run(dict(q)), engine.run(dict(q)); assert a == b
def test_saved_checkpoints_are_current(client):
    for s in engine.SCENARIOS:
        for c in engine.CUTS: key, _ = api.request_key(api.RunRequest(site="mission", scenario=s, cutoff_step=c).model_dump()); assert (DATA / f"runs/{key}.json.gz").exists()
def test_api_errors(client):
    assert client.post("/api/run", json=dict(site="moon")).status_code == 422 and client.post("/api/run", json=dict(site="satellite", temp_c=900)).status_code == 422
    bad = int(np.where(~site("satellite").burnable)[0][0]); assert client.post("/api/run", json=dict(site="satellite", cell=bad)).status_code == 422
    assert client.get("/api/runs/nope/report.pdf").status_code == 404 and client.post("/api/runs/nope/approve").status_code == 404 and client.post("/api/detect", content=b"not an image").status_code in (415, 503)
def test_approve_and_pdf(client, forest):
    assert client.post(f"/api/runs/{forest['run_id']}/approve").json()["status"] == "approved"; p = client.get(f"/api/runs/{forest['run_id']}/report.pdf"); assert p.content[:4] == b"%PDF" and len(p.content) > 200_000
def test_blind_forecasts():
    n = 0
    for r in csv.DictReader(open(OUT / "blind_forecasts.csv")): v = [float(r[k]) for k in ("p_burning_now", "p_affected_now", "p_new_affected_3", "p_new_affected_6")]; assert all(0 <= x <= 1 for x in v) and v[1] + v[3] <= 1.0002 and v[2] <= v[3] + 1e-9; n += 1
    assert n == 40960
def test_detection(client):
    if not client.get("/api/setup").json()["vision"]: pytest.skip("photo detection not installed")
    f = sorted((DATA / "fire_images_yolo/images/val").glob("*.jpg"))[:20]; hit = [client.post("/api/detect", content=p.read_bytes()).json() for p in f]; assert sum(bool(h["boxes"]) for h in hit) >= 12
    b = io.BytesIO(); Image.new("RGB", (400, 300), "#4a7a50").save(b, "PNG"); assert client.post("/api/detect", content=b.getvalue()).json()["boxes"] == []
