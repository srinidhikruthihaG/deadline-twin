"""Train fire detection. Needs requirements-train.txt. Run from the project root."""
import json, shutil, sys, time
from pathlib import Path
from ultralytics import YOLO
R = Path(__file__).resolve().parents[1]
if __name__ == "__main__":
    epochs = int(sys.argv[1]) if len(sys.argv) > 1 else 40
    weights = sys.argv[2] if len(sys.argv) > 2 else "yolo11n.pt"
    out = R / "outputs" / "yolo"
    data = out / "data.yaml"; out.mkdir(parents=True, exist_ok=True)
    data.write_text(f"path: {(R/'data/fire_images_yolo').as_posix()}\ntrain: images/train\nval: images/val\nnames:\n  0: fire\n")
    t = time.time()
    m = YOLO(weights)
    m.train(data=str(data), epochs=epochs, imgsz=416, batch=16, patience=12, seed=7, workers=2, project=str(out), name="run", exist_ok=True, plots=False, verbose=False)
    best = out / "run/weights/best.pt"
    b = YOLO(best)
    v = b.val(data=str(data), imgsz=416, plots=False, verbose=False)
    json.dump(dict(model="YOLO11n", test="87 validation photos (also used for early stopping)", precision=round(float(v.box.mp), 3), recall=round(float(v.box.mr), 3), map50=round(float(v.box.map50), 3), map50_95=round(float(v.box.map), 3), epochs_run=sum(1 for _ in open(out/'run/results.csv'))-1, minutes=round((time.time()-t)/60, 1)), open(R / "models/vision_metrics.json", "w"), indent=1)
    shutil.move(b.export(format="onnx", imgsz=416, simplify=False, opset=17), R / "models/fire_yolo.onnx")
