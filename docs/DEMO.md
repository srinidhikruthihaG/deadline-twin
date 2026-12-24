# Five-minute demo

| Time | Do | Say |
|---|---|---|
| 0:00 | Open the app on Mudumalai forest | "Most systems tell you where a fire is. Deadline Twin tells you how long you have to stop it." |
| 0:30 | Click a point, press Play | "Before any fire, we score the risk here. If it did ignite, this is how trees within 1 km would burn, and when fire reaches each point on the ring." |
| 1:15 | Tick Severity dots | "This is the forest as a 50 by 50 greyscale image. Dots show fire severity: yellow, orange, red." |
| 1:45 | Choose a photo from `data/fire_images_yolo/images/val` | "YOLO finds the fire. We place the sighting on the map, and it counts as evidence." |
| 2:15 | PS1 mission, BLIND01, step 42 | "Sensors are failing here. We rebuild the hidden fire using only packets that had arrived." |
| 2:45 | Press Play, point to the beam and Line A | "The beam is the predicted direction. Every fireline has a deadline: crews must finish before the fire arrives." |
| 3:30 | Show crews, wind changes and verification | "We test the plan against wind changes, and check ignition, spread and density. An officer approves it." |
| 4:15 | Open Mind map, then Download PDF | "The whole process on one page, and a report for the field team." |

If the wait after clicking a new point is long, use the default point: it is already calculated.

## Likely questions
**How accurate is it?** On CAL01, the 60-minute forecast has a Brier score of 0.046, against 0.076 for guessing the average, and an AUC of 0.95. Settings were chosen on CAL01, so the blind scenarios may be slightly worse.

**Did you use future data?** No. One function supplies all packets and blocks anything that arrives after the checkpoint. A test proves that adding later packets does not change a forecast.

**Is the data real?** The satellite image, elevation, fire photos and Algerian weather records are real. The PS1 benchmark and the seasonal wind data are synthetic.

**Would it work in a real fire?** Not yet. The spread model needs checking against recorded Indian fires, and the risk score needs local fire history.

**Why not only YOLO?** YOLO sees fire that already exists. It cannot say where fire will go or whether a crew can stop it.

**What does the AI decide?** It ranks firelines and crew plans by simulated outcome. Its confidence is a rule-based score, not a probability. A person approves the plan.
