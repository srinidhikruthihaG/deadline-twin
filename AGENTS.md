# Deadline Twin: standing rules

Offline decision support for forest fires: predict ignition, simulate spread, choose firelines and crews before the fire arrives.
The app is complete and working. Read `README.md` first. Data guide: `data/DATASETS.md`.

## Fixed facts
- Grid: 64 x 64 cells, 100 m each. One step = 10 minutes. `cell_id` = `C` + (row * 64 + col), four digits.
- Row 0 is the SOUTH edge and x grows east. Image row 0 is the NORTH edge, so flip rows when drawing on an image.
- `wind_from_deg` is where wind comes FROM, clockwise from north. Fire is pushed towards (-sin, -cos) as (east, north).
- Average wind as vectors, never as angles.
- `event_step` = when measured. `available_step` = when it arrived. At a checkpoint use only `available_step <= cutoff_step`.
- Tune on CAL01 only. Never tune on BLIND01 or BLIND02.
- Two sites: `mission` (PS1 synthetic terrain, no real location) and `satellite` (real forest near Mudumalai). Never mix their layers.

## Stack
- To use the app: Python, NumPy, FastAPI, Pillow, ReportLab, SQLite and, for photos, ONNX Runtime. Keep it this light: the laptop has little free space on C:.
- Never add PyTorch, Ultralytics, pandas, SciPy or scikit-learn to `requirements.txt`. They are only for `training/`.
- Keep the project, `.venv` and pip's temporary files on D:. Set TEMP, TMP and PIP_CACHE_DIR to `.tmp` in this folder, as `start.bat` does.
- Frontend: React, TypeScript, Vite, Leaflet. `frontend/dist` is already built. Install Node packages only to change the interface.
- No online map tiles, CDN links or paid APIs. After setup, everything runs without internet.
- After changing `config.yaml`, `engine.py`, `spread.py`, `response.py` or `decision.py`, run `python training/precompute.py` (it needs only the light packages), then the tests.

## Honesty
- Never invent a metric, reading, coordinate or result. If something was not measured, say "not available".
- Label synthetic, estimated and assumed values wherever they appear, including the PDF.
- Report test scores from held-out data only, and name the test data.
- "3-level authentication" means verifying a prediction (ignition, spread pattern, density). It is not user login.
- The system recommends; a person approves. It never sends alerts or messages outside the app.

## Working style
- Keep files in `data/` unchanged. Write results to `outputs/` and models to `models/`.
- Put thresholds and assumptions in `config.yaml`. Fix random seeds.
- Write tests with each module. Never weaken a test to make it pass.
- Finish by running `python -m pytest tests` (install `pytest httpx` in `.venv` first) and showing the real output.
