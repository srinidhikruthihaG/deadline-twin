"""Rebuild data/mission_clean/ from the organisers' files and compare it with the copy in this repository.

Written on 24 December 2026, after development closed, because the original cleaning code was not kept.
It documents and proves the cleaning steps. It never changes data/mission_clean/.
Run from the project folder: python evaluation/rebuild_clean_data.py FOLDER
FOLDER is the unzipped PS1 dataset (it holds thermal_packets.csv and core_reference/). Needs pandas.
"""
import sys
from pathlib import Path
import numpy as np, pandas as pd
R = Path(__file__).resolve().parents[1]; CLEAN = R / "data/mission_clean"

def wind(w):
    """One speed unit, impossible values blanked, and the direction the wind pushes as east and north parts."""
    v = w.wind_speed.where(w.speed_unit == "m/s", w.wind_speed / 3.6); w["wind_speed_ms"] = v.where(v.between(0, 40)).round(3); w["wind_from_deg"] = w.wind_from_deg.where(w.wind_from_deg.between(0, 360))
    w["temp_c"] = w.temp_c.where(w.temp_c.between(-30, 60)); w["humidity_pct"] = w.humidity_pct.where(w.humidity_pct.between(0, 100)); a = np.radians(w.wind_from_deg)
    w["wind_toward_east_ms"], w["wind_toward_north_ms"] = (-w.wind_speed_ms * np.sin(a)).round(3), (-w.wind_speed_ms * np.cos(a)).round(3); return w

def thermal(raw):
    """Percent and fraction on one 0-1 scale. Missing or impossible values are kept as rows but marked invalid."""
    t = pd.read_csv(raw / "thermal_packets.csv").drop_duplicates(); f = t.thermal_value.where(t.thermal_unit == "fraction", t.thermal_value / 100); ok = f.between(0, 1)
    t["heat_fraction"], t["valid"], t["delay_steps"] = f.where(ok).round(4), ok.astype(int), t.available_step - t.event_step; return t

def fill(t, col):
    """Median of the cells with the same land cover nearby: the window widens (1, 2, 4 cells, then the whole map) until it holds at least 3."""
    r, c = np.divmod(np.arange(4096), 64); v = t[col].to_numpy(float); bad = ~t[col].between(0, 1).to_numpy(); out = v.copy()
    for i in np.where(bad)[0]:
        for q in (1, 2, 4, 64):
            near = (np.maximum(abs(r - r[i]), abs(c - c[i])) <= q) & ~bad & (t.land_cover == t.land_cover[i]).to_numpy()
            if near.sum() >= 3: break
        out[i] = np.median(v[near])
    return out.round(3), bad.astype(int)

def terrain(raw):
    """Duplicates merged, feet to metres, gaps filled, then slope, aspect and burnable derived. Row 0 is south."""
    t = pd.read_csv(raw / "core_reference/terrain.csv").drop_duplicates().sort_values("cell_id").reset_index(drop=True); assert len(t) == 4096
    t["elevation_m"] = t.elevation.where(t.elevation_unit == "m", t.elevation * .3048).round(2); t["row"], t["col"] = np.divmod(np.arange(4096), 64)
    for k in ("fuel_density", "fuel_moisture"): t[k], t[k + "_imputed"] = fill(t, k)
    n, e = np.gradient(t.elevation_m.to_numpy().reshape(64, 64), 100.); t["slope_deg"] = np.degrees(np.arctan(np.hypot(n, e))).ravel(); t["aspect_deg"] = (np.degrees(np.arctan2(-e, -n)) % 360).ravel()
    t["burnable"] = (t.land_cover != "rock").astype(int); return t

def history(raw):
    h = pd.read_csv(raw / "core_reference/historical_transitions.csv").drop_duplicates(); h["moisture_imputed"] = h.moisture.isna().astype(int); h["moisture"] = h.moisture.fillna(h.moisture.median()); h["row_no"] = np.arange(len(h)); return h

def compare(name, new, keys, tolerance={}):
    old = pd.read_csv(CLEAN / f"{name}.csv")
    if "row_no" in keys: old["row_no"] = np.arange(len(old))
    a, b = (d.sort_values(keys).reset_index(drop=True) for d in (new, old)); assert len(a) == len(b), name; diff = {}
    for k in b:
        if k.startswith("map_"): continue                      # display position only, not cleaning
        same = np.isclose(a[k], b[k], atol=tolerance.get(k, 1e-6), equal_nan=True) if b[k].dtype.kind in "fiu" else (a[k].astype(str) == b[k].astype(str)).to_numpy()
        if not same.all(): diff[k] = f"{int((~same).sum())} different"
    print(f"{name}: {len(b):,} rows, {diff or 'every value matches'}"); return not diff

if __name__ == "__main__":
    if len(sys.argv) != 2: sys.exit(__doc__)
    raw = Path(sys.argv[1]); C = lambda f: wind(pd.read_csv(raw / f).drop_duplicates())
    ok = [compare("thermal_packets", thermal(raw), ["packet_id"]), compare("weather_packets", C("weather_packets.csv"), ["packet_id"]), compare("weather_reference_24h", C("core_reference/weather.csv"), ["hour", "station_id"]),
        compare("terrain", terrain(raw), ["cell_id"], dict(fuel_density=6e-4, fuel_moisture=6e-4, slope_deg=.0051, aspect_deg=.051)), compare("historical_transitions", history(raw), ["row_no"])]
    for f in ("calibration_truth", "checkpoints", "scenario_catalog", "sensor_sources"): same = pd.read_csv(raw / f"{f}.csv").equals(pd.read_csv(CLEAN / f"{f}.csv")); print(f"{f}: {'unchanged' if same else 'DIFFERENT'}"); ok.append(same)
    same = pd.read_csv(raw / "core_reference/resources.csv").equals(pd.read_csv(CLEAN / "resources.csv")); print(f"resources: {'unchanged' if same else 'DIFFERENT'}"); ok.append(same)
    sys.exit(0 if all(ok) else 1)
