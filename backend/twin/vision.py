"""Fire detection with the exported YOLO model. PyTorch is not needed."""
from functools import lru_cache
import numpy as np
from PIL import Image, ImageDraw
from .core import MODELS
SIZE = 416
@lru_cache(None)
def _net():
    import onnxruntime as ort
    o = ort.SessionOptions(); o.log_severity_level = 3; return ort.InferenceSession(str(MODELS / "fire_yolo.onnx"), o, providers=["CPUExecutionProvider"])
@lru_cache(None)
def available():
    """Photo detection is optional: the rest of the app works without onnxruntime."""
    try: _net(); return True
    except Exception: return False
def detect(im, conf=.25, iou=.5):
    im = im.convert("RGB"); W, H = im.size; k = SIZE / max(W, H); w, h = round(W * k), round(H * k); px, py = (SIZE - w) // 2, (SIZE - h) // 2
    c = Image.new("RGB", (SIZE, SIZE), (114, 114, 114)); c.paste(im.resize((w, h), Image.BILINEAR), (px, py)); n = _net()
    o = n.run(None, {n.get_inputs()[0].name: np.asarray(c, np.float32).transpose(2, 0, 1)[None] / 255})[0][0].T; o = o[o[:, 4] >= conf]; o = o[np.argsort(-o[:, 4])]
    b = np.c_[o[:, 0] - o[:, 2] / 2 - px, o[:, 1] - o[:, 3] / 2 - py, o[:, 0] + o[:, 2] / 2 - px, o[:, 1] + o[:, 3] / 2 - py] / k; b[:, [0, 2]] = b[:, [0, 2]].clip(0, W); b[:, [1, 3]] = b[:, [1, 3]].clip(0, H); keep = []
    for i in range(len(b)):
        ok = True
        for j in keep:
            x = max(0, min(b[i, 2], b[j, 2]) - max(b[i, 0], b[j, 0])) * max(0, min(b[i, 3], b[j, 3]) - max(b[i, 1], b[j, 1])); a = lambda q: (q[2] - q[0]) * (q[3] - q[1])
            if x / max(a(b[i]) + a(b[j]) - x, 1e-6) > iou: ok = False; break
        if ok: keep.append(i)
    return [dict(x1=float(b[i, 0]), y1=float(b[i, 1]), x2=float(b[i, 2]), y2=float(b[i, 3]), confidence=round(float(o[i, 4]), 3)) for i in keep]
def annotate(im, boxes):
    im = im.convert("RGB").copy(); d = ImageDraw.Draw(im); w = max(2, im.width // 200)
    for b in boxes: d.rectangle((b["x1"], b["y1"], b["x2"], b["y2"]), outline="#e10600", width=w); d.text((b["x1"] + w + 2, b["y1"] + w), f"fire {b['confidence']:.0%}", fill="white", stroke_width=2, stroke_fill="#7a0300")
    return im
def ignition_pixel(boxes): return [round((boxes[0]["x1"] + boxes[0]["x2"]) / 2), round(boxes[0]["y2"])] if boxes else None
