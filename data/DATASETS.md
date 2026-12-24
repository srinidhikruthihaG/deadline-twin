# Data guide

Row counts exclude the header. Do not edit these files.

## mission_raw/ and mission_clean/ (synthetic PS1 benchmark)
`mission_raw` is the supplied zip, unchanged. It is not in the public repository; participants can unzip their own copy there. `mission_clean` has the fixes below. `evaluation/rebuild_clean_data.py` repeats them from the supplied files and checks that every value matches.

| File | Rows | Changes from raw |
|---|---|---|
| terrain.csv | 4,096 | 90 duplicate rows merged; 186 elevations converted from feet; 70 densities and 130 moistures filled from nearby cells of the same land cover (`*_imputed` = 1); slope, aspect, burnable and display lat/lon added |
| thermal_packets.csv | 59,179 | 1,354 duplicates removed; percent and fraction put on one 0-1 scale as `heat_fraction`; 5,012 missing or impossible values blanked (`valid` = 0). Raw contains -999, -0.35, 1.35 and 1.9 fault codes |
| weather_packets.csv | 3,916 | 171 duplicates removed; km/h converted to m/s; impossible wind, angle, temperature and humidity blanked; wind vectors added (661 rows have no usable wind) |
| weather_reference_24h.csv | 1,536 | 35 duplicates removed; units unified |
| historical_transitions.csv | 12,000 | 120 duplicates removed; missing moisture set to the median (`moisture_imputed` = 1) |
| calibration_truth.csv | 20,480 | unchanged; CAL01 truth at 5 checkpoints |
| checkpoints, scenario_catalog, sensor_sources, resources | 15, 3, 4, 6 | unchanged |

- The data still contains plausible-looking wrong readings, conflicts between sources and late packets. Handling those is part of the task.
- `burnable` = 0 for the 206 rock cells, which matches the CAL01 truth file.
- `map_lat`, `map_lon` place the grid over the satellite tile for display only. The brief gives no real location.
- `resources.csv` has no line-building rate and there is no pressure column. Both must be labelled as assumed or estimated.
- North is +y. This was inferred: with it, CAL01 fire moves broadly downwind.

## waveforms/ground_heat_waveforms.csv (16,919 rows)
The GROUND_A readings above, arranged as signals: 256 sensors per scenario, `heat_fraction` by `event_step`. When several readings share a step the median is used, and `available_step` is the earliest arrival. For forecasting, use thermal_packets.csv, not this file.

## satellite/ (real, near Mudumalai, about 11.58 N, 76.55 E)
Sentinel-2 scene S2B_43PFN_20260303_0_L2A, 3 March 2026, dry season. 6.4 km square, native resolution 10 m, images enlarged to 1280 px.

- `forest_rgb.png`, `forest_grey.png`: contrast-stretched for viewing. `georeference.json` has Leaflet bounds.
- `satellite_grid_64x64.csv` (4,096): lat/lon, NDVI, NDMI, elevation (Copernicus DEM), land cover (ESA WorldCover 2021).
- `fuel_density` = clip((NDVI - 0.1) / 0.6, 0, 1). `fuel_moisture` = 0.05 + 0.35 * clip((NDMI + 0.3) / 0.6, 0, 1). These are PROXIES, not field measurements. Leafless deciduous trees look less dense than they are.
- `forest_grey_50x50.png`: the forest as a 50 x 50 greyscale image. Made from forest_rgb.png: Pillow `convert("L")`, `resize((50, 50), Image.BOX)`, then stretched from the 1st-99th percentile to 0-255. Each pixel covers 128 m.
- `fire_severity_dots_50x50.csv` (2,500): one row per pixel, row 0 = north. SIMULATED fire, not a real event: lit at cell C2090, 2 hours of spread, east wind of about 4 m/s, 200 runs. Severity = 100 * burn_probability * (0.4 + 0.6 * fire_intensity_0_1). Below 10 = none, 10-34 yellow, 35-59 orange, 60+ red. The 0.4 / 0.6 weights and colour limits are assumptions.
- `fire_severity_dots_example.png`: the dots drawn on the greyscale image. This is the target look.

## weather/
- `seasonal_wind_synthetic.csv` (14,608): SYNTHETIC, 3-hourly, 2021-2025, for the satellite site. Southwest monsoon winds June-September, easterly northeast-monsoon and winter winds November-February, turning in March-May and October. September-December averages were set close to the Open-Meteo file; other months are assumptions from the general monsoon pattern. `sudden_shift` = 1 marks added wind shifts.
- `open_meteo_recent_hourly.csv` (2,232): Open-Meteo weather MODEL output, 21 Sep - 22 Dec 2026, not a weather station. The last hours of 22 December are forecast.

## ignition/algerian_forest_fires_clean.csv (243 rows)
Algerian Forest Fires dataset, June-September 2012, two regions, `fire` = 1 or 0. One malformed source row (14 July 2012, Sidi-Bel Abbes) was left out. Do not train on ffmc, dmc, dc, isi, bui or fwi.

## fire_images_yolo/
FireNET (MIT licence): 395 training images with 539 boxes, 87 validation images with 135 boxes, one class, `fire`. 20 exact duplicates removed. General fire scenes, not only forest, and no images without fire. Near-duplicates between train and validation were not checked.
`data.yaml` uses a path relative to the project root. If Ultralytics looks elsewhere, set `path` to the full folder path.

## YOLO11n starting weights
Ultralytics YOLO11 nano. The file is not in this repository; `training/train_yolo.py` downloads it. Licence: AGPL-3.0, which matters if you publish or sell the app.

## Early baselines measured on these files
These were measured before the app was built. The final test scores are in `models/*_metrics.json`.

| Model | Test | Result |
|---|---|---|
| Spread transition, logistic | 5-fold, whole scenarios held out | AUC 0.832, Brier 0.116 |
| Ignition, random forest | train one region, test the other | AUC 0.926 and 0.927 |
| Ignition, logistic | same | AUC 0.917 and 0.839 |
| Wind direction, random forest | synthetic 2025 | median error 20 degrees |
| Wind direction, same model | Open-Meteo file | median error 34 degrees |
| Spread simulator from TRUE CAL01 state | 5 checkpoints; settings chosen on the same data | Brier 0.016 (30 min), 0.022 (60 min) |

The fire photo model was trained later. Its scores are in `models/vision_metrics.json`.


## Optional downloads

These improve YOLO or add fire history. They are too large to include or need your own account.

| Dataset | Why add it | What you need |
| --- | --- | --- |
| [D-Fire](https://gaiasd.github.io/DFireDataset) | More than 21,000 images with fire and smoke boxes in YOLO format; adds smoke and no-fire images | Follow the links on the page |
| [FIRESENSE videos](https://zenodo.org/records/836749) | 49 fire, smoke and no-fire videos for testing video detection | 820 MB download |
| [FLAME drone footage](https://ieee-dataport.org/open-access/aerial-images-pile-fire-detection-using-drones-uavs) | Aerial and thermal views of burning piles | Free IEEE account |
| [NASA FIRMS archive](https://firms.modaps.eosdis.nasa.gov/download/) | Past satellite fire points for India | Earthdata login or email code |

## Sources

- Fire photos: [FireNET](https://github.com/OlafenwaMoses/FireNET), MIT licence, converted to YOLO format
- Ignition data: [Algerian Forest Fires, UCI](https://archive.ics.uci.edu/dataset/547/algerian+forest+fires+dataset), taken from [a public copy](https://github.com/AnkitDubey040/ML---Algerian-Forest-Fire)
- Satellite image: contains modified Copernicus Sentinel data 2026
- Elevation: Copernicus DEM; land cover: ESA WorldCover 2021
- Recent weather: [Open-Meteo](https://open-meteo.com/)
- Antigravity setup: [rules files](https://portableagentcontext.com/docs/antigravity-rules/) and [usage guide](https://flaviocopes.com/antigravity/)
