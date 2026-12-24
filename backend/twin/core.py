"""Shared grid, configuration and helpers. Row 0 is south, column 0 is west."""
import base64, csv, json
from functools import lru_cache
from pathlib import Path
import numpy as np
import yaml

ROOT = Path(__file__).resolve().parents[2]
DATA, MODELS, OUT = ROOT / "data", ROOT / "models", ROOT / "outputs"
CFG = yaml.safe_load((ROOT / "config.yaml").read_text(encoding="utf-8"))
N, CELL, STEP_MIN, NONE = 64, 100, 10, 999
DIRS = [(a, b) for a in (-1, 0, 1) for b in (-1, 0, 1) if a or b]          # (row, col) from source to target
UNIT = np.array([(b / np.hypot(a, b), a / np.hypot(a, b)) for a, b in DIRS])  # east, north
_r, _c = np.mgrid[0:N, 0:N]
NB = np.array([np.where((_r + a >= 0) & (_r + a < N) & (_c + b >= 0) & (_c + b < N), (_r + a) * N + _c + b, -1).ravel() for a, b in DIRS])
COMPASS = ["N", "NNE", "NE", "ENE", "E", "ESE", "SE", "SSE", "S", "SSW", "SW", "WSW", "W", "WNW", "NW", "NNW"]

def compass(deg): return COMPASS[int((deg % 360) / 22.5 + .5) % 16]
def cell_id(i): return f"C{int(i):04d}"
def bearing(east, north): return float(np.degrees(np.arctan2(east, north)) % 360)
def wind_vector(speed, from_deg):
    """Direction the fire is pushed, as (east, north)."""
    a = np.radians(from_deg); return -speed * np.sin(a), -speed * np.cos(a)
def b64(a): return base64.b64encode(np.asarray(a, np.uint8).tobytes()).decode()

class Site:
    def __init__(self, name):
        path = DATA / ("satellite/satellite_grid_64x64.csv" if name == "satellite" else "mission_clean/terrain.csv")
        rows = list(csv.DictReader(open(path, encoding="utf-8")))
        col = lambda k: np.array([float(r[k]) for r in rows])
        self.name = name
        self.lat, self.lon = (col("lat"), col("lon")) if name == "satellite" else (col("map_lat"), col("map_lon"))
        self.density, self.moisture, self.elev = col("fuel_density"), col("fuel_moisture"), col("elevation_m")
        self.slope, self.burnable = col("slope_deg"), col("burnable").astype(bool)
        self.cover = [r["land_cover"] for r in rows]
        self.dryness = 1 - np.clip((self.moisture - .05) / .35, 0, 1)
        i = self.density * self.dryness
        self.intensity = np.clip(i / np.percentile(i[self.burnable], 95), 0, 1)
        m = json.load(open(MODELS / "spread.json"))
        self.wcoef = m["coef"]["wind_toward_target_ms"]
        lin = []
        for k, (a, b) in enumerate(DIRS):
            t, L = NB[k], CELL * np.hypot(a, b); ok = t >= 0; z = np.full(N * N, -99.)
            up = np.degrees(np.arctan((self.elev[t[ok]] - self.elev[ok]) / L)); c = m["coef"]
            z[ok] = m["intercept"] + c["fuel_density"] * self.density[t[ok]] + c["moisture"] * self.moisture[t[ok]] + c["slope_deg"] * up + c["distance_m"] * L
            lin.append(z)
        self.base = np.array(lin)      # log-odds without wind, per direction and source cell
    def point(self, i): return dict(cell=cell_id(i), row=int(i) // N, col=int(i) % N, lat=round(float(self.lat[i]), 6), lon=round(float(self.lon[i]), 6))
    def latlon(self, row, col):
        """Fractional grid position to lat/lon (the grid is small enough for bilinear corners)."""
        g = lambda v: v.reshape(N, N)
        r, c = np.clip(row, 0, N - 1), np.clip(col, 0, N - 1); r0, c0 = int(min(r, N - 2)), int(min(c, N - 2)); f, h = row - r0, col - c0
        return [round(float((1 - f) * ((1 - h) * a[r0, c0] + h * a[r0, c0 + 1]) + f * ((1 - h) * a[r0 + 1, c0] + h * a[r0 + 1, c0 + 1])), 6) for a in (g(self.lat), g(self.lon))]

@lru_cache(None)
def site(name):
    if name not in ("satellite", "mission"): raise KeyError(name)
    return Site(name)

class Forest:
    """Runs a saved random forest with NumPy only, so scikit-learn is not needed to use the app."""
    def __init__(self, name):
        z = np.load(MODELS / f"{name}.npz"); self.f, self.t, self.l, self.r, self.v, self.roots = (z[k] for k in ("feature", "threshold", "left", "right", "value", "roots"))
    def __call__(self, X):
        X = np.atleast_2d(np.asarray(X, np.float32)); out = 0
        for root in self.roots:
            n = np.full(len(X), root)
            while True:
                f = self.f[n]; go = f >= 0
                if not go.any(): break
                left = X[np.arange(len(X)), np.maximum(f, 0)] <= self.t[n]
                n = np.where(go, np.where(left, self.l[n], self.r[n]), n)
            out = out + self.v[n]
        return out / len(self.roots)

def metrics():
    out = {}
    for f in ("ignition", "wind", "spread", "vision", "mission"):
        p = MODELS / f"{f}_metrics.json"
        out[f] = json.load(open(p)) if p.exists() else None
    return out
