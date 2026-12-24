# Deadline Twin

Forest fire decision support: ignition risk, fire spread, firelines, crews and reignition, on an offline map with a PDF report.

Built for the HackHere mission PS1, "The Blackout".

![Deadline Twin dashboard showing the recommended fireline and crews](docs/dashboard.png)

## Start on Windows
1. Clone this repository, or choose Code > Download ZIP and unzip it, to `D:\deadline-twin`. Keep it on D:, because everything it installs stays inside this folder.
2. Install Python 3.10 or newer if you don't have it.
3. Double-click `start.bat`. The first start needs internet and downloads about 100 MB. After that it works offline.
4. The dashboard opens at http://127.0.0.1:8000. Keep the black window open while you use it.

On macOS or Linux, run `./start.sh`.

## What each tab does
| Tab | What you see |
|---|---|
| 1. Ignition | Click the forest to choose an ignition point. Press Play to watch trees burn within 1 km. Risk alert, preventive measures, ring coordinates and arrival times. Photo and video fire detection |
| 2. Spread and response | Fire spread over 4 hours, direction beam, arrival times, firelines, crews, reignition points, AI decision and three-level verification |
| Data and ML | All conditions, sensor packets, heat signal, model outputs and test scores, seasonal wind |
| Mind map | The whole process with live results. Click a box to open it |

`Severity dots` shows the 50 x 50 greyscale image with yellow, orange and red dots. `Download PDF` saves everything as a report.

**Mudumalai forest** uses a real satellite image and lets you choose the point and weather. **PS1 mission** shows the 15 supplied checkpoints.

## Files
| Path | Contents |
|---|---|
| `outputs/blind_forecasts.csv` | PS1 answers: 40,960 rows for BLIND01 and BLIND02 |
| `config.yaml` | Every threshold and assumption |
| `backend/twin/` | Simulation, decision, PDF and server |
| `frontend/` | Dashboard source and the built version |
| `models/` | Trained models and their test scores |
| `training/` | Scripts that made the models and forecasts |
| `data/` | All datasets, explained in `data/DATASETS.md` |
| `docs/DEMO.md` | Five-minute demo script and likely questions |
| `docs/ANTIGRAVITY.md` | Prompts for running and changing the app in Antigravity |

## How it works
1. **Ignition risk:** a random forest turns temperature, humidity, wind and rain into a fire-weather chance. That is combined with dryness and density in each cell.
2. **Spread:** a logistic regression gives the chance that fire moves between neighbouring 100 m cells. The app runs 150 simulated fires in 10-minute steps for 4 hours.
3. **PS1 hidden state:** 400 simulated fires are corrected every 3 steps with the heat packets that had arrived by then.
4. **Firelines:** up to 45 routes are generated ahead of the fire. The 8 most promising are tested against the same simulated fires, using average burnt area plus half the worst 10%.
5. **Crews:** every crew order along each line is tried. Crews walk around the fire, carry a limited load and rest between loads.
6. **Verification:** ignition, spread pattern and density are each checked. A person approves the plan.

## Limits
- This is a simulation for planning and demonstration, not a fire warning system.
- The spread model comes from the synthetic PS1 benchmark and has not been checked against a real fire.
- The ignition model learned from Algerian fires. Its scores are not calibrated for Indian forests.
- Seasonal wind data is synthetic. Fuel density and moisture come from one satellite image.
- Building speed (2 cells per 10 minutes) is an assumption, because the PS1 data has no rate.

## Tests and retraining
`python -m pip install pytest httpx` and then `python -m pytest tests` checks the app. Retraining needs `requirements-train.txt` (several GB): run `train_tabular.py`, `mission.py`, `train_yolo.py` and `precompute.py` from `training/`, in that order.

## Licence and credits
The code is under AGPL-3.0 (see `LICENSE`), because the fire detector is built on YOLO11, which uses that licence. Data sources and their terms are in `NOTICE.md`. The hackathon's original data files and brief are not included.

`docs/architecture.png` is the original concept diagram. The app does not use everything in it, such as PostgreSQL, Mapbox or a language model.
