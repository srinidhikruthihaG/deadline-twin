# Deadline Twin

**Deadline Twin tells forest fire crews where to build a fireline and how long they have, even when sensors are failing.** It rebuilds a hidden fire from faulty and late sensor data, forecasts its spread, and gives six crews a timed plan. It runs offline on an ordinary laptop.

Built for the HackHere hackathon, PS1: the main mission, **The Fireline**, and the bonus mission, **The Blackout**.

**Team Enlit Tech**, Easwari Engineering College: Srinidhi Kruthiha G, Antony Gino J, Aishwarya Balaji, Vaishnavi S

**Online demo: [deadline-twin.vercel.app](https://deadline-twin.vercel.app)**. The app itself runs offline; [see how to start it](#start-on-windows).

[Evaluation criteria](#evaluation-criteria) · [The Fireline](#main-mission-the-fireline) · [The Blackout](#bonus-mission-the-blackout) · [Results](#results) · [What is new](#what-is-new) · [Check it yourself](#check-it-yourself) · [Limits](#limits) · [Executive summary (PDF)](docs/executive-summary.pdf) · [Technical documentation (PDF)](docs/technical-documentation.pdf)

![PS1 mission BLIND01 at step 42: the rebuilt fire, its forecast one hour ahead, the recommended fireline and the crew routes](docs/ps1-mission.png)

*BLIND01 at step 42. The dark area is already affected, the colours show the forecast one hour ahead if no line is built, and the blue line is the recommended fireline.*

## Evaluation criteria

| Criterion | Result | Where to look |
|---|---|---|
| Data quality, preprocessing and simulation consistency | 1,770 duplicates removed from the supplied tables, units unified, 5,012 faulty heat readings marked. A script rebuilds the cleaned files and every value matches | [Cleaning notes](data/DATASETS.md), [`rebuild_clean_data.py`](evaluation/rebuild_clean_data.py), [tests](#check-it-yourself) |
| Model accuracy, validation and resource coordination | Spread AUC 0.832 and ignition AUC 0.926 on held-out data; every one of 19 test plans finished in time | [Results](#results) |
| Burned area, containment time and travel distance | Against a simple crew plan: 6% less burned area, line finished 26 minutes sooner, 37% less travel. Against no action: 12% less burned area | [Baseline comparison](#baseline-comparison) |
| Adapting to change, and technical understanding | Every plan is re-tested with the wind turned 30° each way and 25% stronger; wind and weather can be changed in the app | [Technical documentation](docs/technical-documentation.pdf) |

These figures come from simulated fires and assume that each crew builds 1,200 m of line an hour.

## Main mission: The Fireline

| Requirement | What we built | Code | Status |
|---|---|---|---|
| Data preprocessing and integration | Missing values, duplicates, mixed units and faulty readings handled; slope, dryness and wind parts calculated; sensor data joined by place and time | [`rebuild_clean_data.py`](evaluation/rebuild_clean_data.py), [notes](data/DATASETS.md) | Met. The original cleaning code was not kept, so this script was written on 24 December to repeat and prove the steps |
| Predictive intelligence | Ignition and spread models, and a map of the riskiest cells | [`ignition.py`](backend/twin/ignition.py), [`spread.py`](backend/twin/spread.py), [`train_tabular.py`](training/train_tabular.py) | Met. The ignition model learned from Algerian weather, because the PS1 data has no ignition records |
| Physics-based simulation | Cell-by-cell spread driven by height, slope, density, moisture, wind and distance, in 10-minute steps | [`simulate`](backend/twin/spread.py#L20) | Partly met. The physical factors are all there, but the strength of each is learned from the supplied spread data, not taken from fire physics equations |
| Multi-agent coordination | Six crews with their own start, speed, capacity and rest, routed around the fire | [`assign`](backend/twin/response.py#L76), [`test_crew_rules`](tests/test_app.py#L29) | Partly met. One central planner coordinates the crews; they do not decide for themselves |
| Resource optimisation | Up to 45 lines drawn, the 8 most promising tested on simulated fires, every crew order tried | [`plan_lines`](backend/twin/response.py#L113) | Met |
| Interactive visualisation | Fire progression, risk zones, firelines and crew routes on one map | [`MapView.tsx`](frontend/src/MapView.tsx) | Mostly met. The fire is animated, but crew movement is drawn as routes |
| Performance evaluation | No action, a simple plan and our plan on identical fires | [`compare_strategies.py`](evaluation/compare_strategies.py), [all results](evaluation/strategy_comparison.csv) | Met by a script. The app itself compares only with no action |

**Supplied core datasets:** the app uses `terrain`, `resources` and `historical_transitions`. It does not read the 24-hour `weather` file. That file is cleaned and used only in the baseline comparison.

## Bonus mission: The Blackout

| Objective | What we built | Code | Proof |
|---|---|---|---|
| Rebuild the hidden fire from incomplete, conflicting observations | A particle filter: 400 simulated fires, corrected every 3 steps by the readings | [`reconstruct`](training/mission.py#L38) | 96% of CAL01 cells right for "affected now"; Brier 0.030 against 0.224 for a constant guess ([scores](models/mission_metrics.json)) |
| Detect and manage unreliable data | Duplicates and fault codes removed, units unified, trust in each source learned from CAL01, late and conflicting readings counted | [`heat_model`](training/mission.py#L29), [cleaning notes](data/DATASETS.md) | For BLIND01 at step 42: 10,683 heat packets received, 927 rejected. Shown per source in the Data and ML tab |
| Cell-level fire probabilities, and new spread in 30 and 60 minutes | Four probabilities for all 4,096 cells at every blind checkpoint | [`reconstruct`](training/mission.py#L38) | [40,960 forecast rows](outputs/blind_forecasts.csv), checked by [`test_blind_forecasts`](tests/test_app.py#L55) |
| Optimise containment under uncertainty and existing resource limits | Up to 45 firelines drawn, the 8 most promising tested on simulated fires, every crew order tried | [`plan_lines`](backend/twin/response.py#L113), [`assign`](backend/twin/response.py#L76) | [`test_crew_rules`](tests/test_app.py#L29), [`test_line_reduces_fire`](tests/test_app.py#L37) |

| Rule | How we follow it |
|---|---|
| 64 × 64 grid, 100 m cells, 10-minute steps | Used throughout; checked by [`test_grid`](tests/test_app.py#L13) |
| Develop on CAL01, process BLIND01 and BLIND02 | Filter settings were chosen on CAL01 only |
| Use only packets available by each checkpoint | One function, [`packets_available`](training/mission.py#L18), supplies every packet. [`test_future_packets_change_nothing`](tests/test_mission.py#L3) removes every later packet for BLIND01 at step 18 and gets the same forecast |
| Existing units and constraints unchanged | [`resources.csv`](data/mission_clean/resources.csv) has the six supplied crews with their original start, speed, capacity and rest |
| Core execution works offline | No online maps, cloud services or paid APIs. On 24 December 2026 we ran the server with networking disabled: planning, photo detection and the PDF all worked |

## Results

### Baseline comparison
Average of 19 cases: the 15 PS1 checkpoints, and four new fires under the supplied 24-hour weather file. In each case, every strategy meets the same 400 simulated fires.

| | No action | Simple plan | Deadline Twin |
|---|---|---|---|
| New burning in 4 hours | 1,065 ha | 1,001 ha | **941 ha** |
| New burning, worst 10% of fires | 1,340 ha | 1,254 ha | **1,183 ha** |
| Fireline finished | none | 113 min | **87 min** |
| Lines finished in time | none | 7 of 19 | **19 of 19** |
| Crews used | 0 | 5.6 | **4.1** |
| Total crew travel | 0 | 27.1 km | **17.0 km** |
| Total crew time | 0 | 7.3 h | **5.3 h** |

- **Simple plan:** a straight line 900 m ahead of the fire and 2.2 km wide, split equally between the six crews. It was fixed before any result was seen.
- **Fair test:** the 400 fires use different random numbers from the ones that chose the plan.
- **At a slower 342 m an hour**, the fastest published hand-crew rate we found, Deadline Twin saves 57 ha on average against 47 ha for the simple plan. It burns less in 17 of 19 cases and more in two late ones (CAL01 and BLIND02 at step 66).
- **Where it costs more:** at 1,200 m an hour, it uses more crew time in 3 of 19 cases, and its line finishes later in one.
- **"Finished" means that the line is complete, not that the fire is out.** In almost every simulated fire, some spread continues elsewhere after 4 hours.

The comparison script was written on 24 December 2026, after development closed. It runs the existing app code without changing it.

### PS1 forecast, tested on CAL01
Lower Brier is better. "Constant guess" gives every cell the same average chance.

| Output | Brier | Constant guess | AUC |
|---|---|---|---|
| Affected now | **0.030** | 0.224 | 0.991 |
| Burning now | **0.039** | 0.066 | 0.964 |
| Newly affected in 30 minutes | **0.031** | 0.042 | 0.947 |
| Newly affected in 60 minutes | **0.046** | 0.076 | 0.954 |

The sensor model was learned without the checkpoint being tested, but six filter settings were chosen on CAL01, so the blind fires may score slightly worse. We have no answers for BLIND01 and BLIND02, so those forecasts are unscored.

### Trained models
| Model | Test data | Score | Compared with |
|---|---|---|---|
| Ignition: random forest | 243 real days in Algeria; each region tested by a model trained on the other | AUC 0.926, accuracy 84% | 56% accuracy for always answering "fire" |
| Spread: logistic regression | 12,000 PS1 examples, whole fires held out | AUC 0.832, Brier 0.116 | Brier 0.158 for a constant guess |
| Fire photos: YOLO11n | 87 real photos, also used to choose the best epoch | Precision 0.816, recall 0.733, mAP50 0.752 | No baseline |
| Wind direction: random forest | Synthetic 2025 weather | 20.0° median error | 20.8° for a monthly average |
| Wind direction, same model | Open-Meteo weather | 33.6° median error | 27.2° for a monthly average, which is **better** |

The wind model only suggests a starting wind for the Mudumalai map. PS1 uses the supplied station packets.

### Example plan: BLIND01, step 42
| | No action | Line A |
|---|---|---|
| New burning in 4 hours, average | 1,792 ha | 1,629 ha |
| New burning, worst 10% of simulated fires | 2,141 ha | 1,942 ha |

Six crews finish the 3.9 km line in 101 minutes, with at least 29 minutes to spare at every point. It stays the best line when the wind turns 30° either way or blows 25% stronger.

Planning early matters most. The same system saves 182 ha at step 18 and only 15 ha at step 66. These figures are simulated and assume that each crew builds 1,200 m of line an hour. At 342 m an hour, the fastest published hand-crew rate we found, the savings at steps 18 and 66 fall to 102 and 5 ha.

## What is new
Fire simulation, particle filters and fire detection already exist. Our contribution is joining them into one chain, from faulty sensor data to a timed crew plan. We did not find that full chain in the 24 papers and tools we reviewed, which was a focused search and not a patent search.

- **Time is the main measure.** Every point on a fireline has its own deadline and spare minutes.
- **Uncertainty reaches the plan.** The simulated fires that explain the sensor readings are also used to test the firelines.
- **It plans for bad days.** Lines are ranked on average burnt area plus half the average of the worst 10%.
- **It checks itself.** Ignition, spread pattern and density are each verified, failures are shown, and a person approves the plan.

## Check it yourself
With Python 3.10 or newer, from the project folder:

```
python -m pip install -r requirements.txt -r requirements-vision.txt pytest httpx pandas scipy scikit-learn
python -m pytest tests
python training/mission.py
python evaluation/compare_strategies.py
```

- **Tests:** all 19 passed on Linux with Python 3.13 on 24 December 2026, in 17 seconds. Without pandas, SciPy and scikit-learn, the two late-packet tests are skipped.
- **Forecasts:** `training/mission.py` rebuilds the CAL01 scores and `outputs/blind_forecasts.csv` from the packets in about half a minute. In the same setup, it reproduced the committed files exactly. Other library versions may differ slightly.
- **Baseline comparison:** `compare_strategies.py` rewrites the results in `evaluation/` in about 2 minutes.
- **Preprocessing:** with the organisers' PS1 files unzipped, `python evaluation/rebuild_clean_data.py FOLDER` rebuilds the cleaned data and compares it with `data/mission_clean/`.

Retraining everything also needs `requirements-train.txt` (several GB). Run `train_tabular.py`, `mission.py`, `train_yolo.py` and `precompute.py` from `training/`, in that order.

## Start on Windows
1. Clone this repository, or choose Code > Download ZIP and unzip it, to `D:\deadline-twin`. Keep it on D:, because everything it installs stays inside this folder.
2. Install Python 3.10 or newer if you don't have it.
3. Double-click `start.bat`. The first start needs internet and downloads about 100 MB. After that it works offline.
4. The dashboard opens at http://127.0.0.1:8000. Keep the black window open while you use it.

On macOS or Linux, run `./start.sh`.

## Hosted copy
The same app also runs on Vercel at [deadline-twin.vercel.app](https://deadline-twin.vercel.app). This copy is only a demo and needs internet. The app itself runs offline, as described above, and does not depend on it.

- It uses the same models, data and calculations. `vercel_app.py` adds only what the hosting needs: it remembers your recent runs in browser cookies, so that approval and the PDF keep working.
- Photos must be smaller than 4.5 MB, which is Vercel's limit. Offline, the limit is 15 MB.
- The first page can take longer to open when nobody has used it for a while.

To make your own copy, import this repository at [vercel.com/new](https://vercel.com/new) and press Deploy. No settings need changing.

## What each tab does
| Tab | What you see |
|---|---|
| 1. Ignition | Click the forest to choose an ignition point. Press Play to watch trees burn within 1 km. Risk alert, preventive measures, ring coordinates and arrival times. Photo and video fire detection |
| 2. Spread and response | Fire spread over 4 hours, direction beam, arrival times, firelines, crews, reignition points, AI decision and three-level verification |
| Data and ML | All conditions, sensor packets, heat signal, model outputs and test scores, seasonal wind |
| Mind map | The whole process with live results. Click a box to open it |

`Severity dots` shows the 50 x 50 greyscale image with yellow, orange and red dots. `Download PDF` saves everything as a report.

**Mudumalai forest** uses a real satellite image and lets you choose the point and weather. **PS1 mission** shows the 15 supplied checkpoints.

## How it works
![Architecture: inputs, cleaning, finding the fire, ignition risk, spread forecast, firelines and crews, verification, local server and dashboard](docs/architecture.png)

1. **Ignition risk:** a random forest turns temperature, humidity, wind and rain into a fire-weather chance. That is combined with dryness and density in each cell.
2. **Spread:** a logistic regression gives the chance that fire moves between neighbouring 100 m cells. The app runs 150 simulated fires in 10-minute steps for 4 hours.
3. **PS1 hidden state:** 400 simulated fires are corrected every 3 steps with the heat packets that had arrived by then. This is computed in advance by `training/mission.py`, and the app loads the result.
4. **Firelines:** up to 45 routes are generated ahead of the fire. The 8 most promising are tested against the same simulated fires.
5. **Crews:** every crew order along each line is tried. Crews walk around the fire, carry a limited load and rest between loads.
6. **Verification:** ignition, spread pattern and density are each checked. A person approves the plan.

## Limits
- This is a simulation for planning and demonstration, not a fire warning system. It has not been tested on a real fire.
- The spread model comes from the synthetic PS1 benchmark.
- The ignition model learned from Algerian fires. Its scores are not calibrated for Indian forests.
- Building speed (2 cells per 10 minutes, or 1,200 m an hour) is an assumption, because the PS1 data has no rate. It is faster than published hand-crew rates. Change `cells_built_per_step` in `config.yaml`.
- Seasonal wind data is synthetic. Fuel density and moisture come from one satellite image.
- The photo model finds flames, not smoke, and was not tested on a set of photos without fire.
- The app reads supplied files, not live sensors.
- Crew timetables include the walk to the line, but not the short walks between cells along it.
- Each checkpoint is planned afresh. A half-built line is not carried into the next plan.

## Files
| Path | Contents |
|---|---|
| `outputs/blind_forecasts.csv` | PS1 answers: 40,960 rows for BLIND01 and BLIND02 |
| `config.yaml` | Every threshold and assumption |
| `backend/twin/` | Simulation, decision, PDF and server |
| `frontend/` | Dashboard source and the built version |
| `models/` | Trained models and their test scores |
| `training/` | Scripts that made the models and forecasts |
| `tests/` | 19 automatic tests |
| `evaluation/` | Baseline comparison and preprocessing check, both written on 24 December 2026 |
| `data/` | All datasets, explained in `data/DATASETS.md` |
| `vercel_app.py`, `vercel.json`, `pyproject.toml`, `uv.lock`, `.python-version` | Only for the hosted copy; the offline app does not use them. Added on 24 December 2026 |
| `docs/` | Executive summary, technical documentation, five-minute demo script (`DEMO.md`) and Antigravity prompts |

## Licence and credits
The code is under AGPL-3.0 (see `LICENSE`), because the fire detector is built on YOLO11, which uses that licence. Data sources and their terms are in `NOTICE.md`. The hackathon's original data files and brief are not included.

We used Claude, an AI assistant, to help build the app, train the models and write the documents.
