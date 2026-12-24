# Deadline Twin

Deadline Twin is an offline decision-support system for forest fires. It warns where a fire is likely to start, predicts where and when it will spread, and recommends which fireline to build, with which crews, before the fire arrives.

**Stage 1: ignition and prevention**

- YOLO detects fire in photos and video frames.
- A second model scores ignition risk from temperature, humidity, wind and rain, combined with fuel dryness and density in each map cell.
- The forest image becomes a 50 × 50 greyscale image. A dot on each burning spot shows how severe the fire is there: yellow, orange or red.
- For a chosen ignition point, the app animates how trees would burn within 1 km. It lists the coordinates and arrival time where the fire crosses the 1 km ring.
- It raises a severity alert with preventive measures.

**Stage 2: spread and response**

- One model predicts wind direction by season and hour. Another predicts the chance that fire moves from one cell to the next, using wind, tree density, moisture, slope and distance.
- Hundreds of simulated fires give burn probability, direction and arrival time for each cell. The main direction appears on the map as a beam of light.
- Candidate firelines are compared by deadline: can a crew travel there and finish before the fire arrives?
- Crews are assigned to the best plan, and burnt cells are ranked for reignition patrols.

**Three-level verification**

1. Ignition: do independent sources agree that there is a fire here?
2. Spread pattern: does the predicted direction match the wind and the latest observations?
3. Density: is there enough fuel in the predicted path to carry the fire?

A prediction is marked verified only when all three levels pass. Otherwise the app names the level that failed.

**Output**

One Leaflet dashboard shows every stage, all weather and fuel readings, the model outputs, the AI decision and a mind map of the process. The same results download as a PDF report.

**Mission rules from the PS1 brief**

- The grid is 64 × 64 cells of 100 m, with 10-minute steps.
- Models are tuned on CAL01 only. BLIND01 and BLIND02 are forecast at steps 18, 30, 42, 54 and 66.
- At each checkpoint, only packets that have already arrived may be used.
- Forecasts cover burning now, affected now, and newly affected within 30 and 60 minutes.
- The core system runs without internet.
