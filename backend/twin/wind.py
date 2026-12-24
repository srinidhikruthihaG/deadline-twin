"""Seasonal wind direction, predicted as a vector so that 359 and 1 degree stay close."""
import json
from functools import lru_cache
import numpy as np
from .core import CFG, MODELS, Forest, bearing, compass
@lru_cache(None)
def _m(): return Forest("wind")
@lru_cache(None)
def season(): return json.load(open(MODELS / "season.json"))
def season_name(m): return {1: "Winter, dry", 2: "Winter, dry", 3: "Summer, pre-monsoon", 4: "Summer, pre-monsoon", 5: "Summer, pre-monsoon", 6: "Southwest monsoon", 7: "Southwest monsoon", 8: "Southwest monsoon", 9: "Southwest monsoon"}.get(m, "Northeast monsoon")
def typical(m): return dict(season()["month_afternoon"][str(m)])
def predict(month, hour, temp_c, humidity_pct, pressure_hpa, rain_mm):
    a, b = month / 12 * 2 * np.pi, hour / 24 * 2 * np.pi; s, c = _m()([[np.sin(a), np.cos(a), np.sin(b), np.cos(b), temp_c, humidity_pct, pressure_hpa, rain_mm]])[0]
    d = bearing(s, c); return dict(wind_from_deg=round(d), compass=compass(d), agreement=round(float(np.hypot(s, c)), 2), season=season_name(month))
