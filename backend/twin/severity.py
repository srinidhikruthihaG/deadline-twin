"""50 x 50 greyscale forest image with dots coloured by how severe the fire is at each spot."""
import io
import numpy as np
from PIL import Image, ImageDraw
from .core import CFG, DATA, N
COLOURS = dict(yellow="#ffd60a", orange="#ff8c00", red="#e10600")
_i = np.arange(50)
SPOT = ((N - 1 - ((_i + .5) * N / 50).astype(int))[:, None] * N + ((_i + .5) * N / 50).astype(int)[None]).ravel()   # grid cell under each spot, north first

def make_grey(im):
    g = im.convert("L").resize((50, 50), Image.BOX); a = np.asarray(g, float); lo, hi = np.percentile(a, [1, 99])
    return Image.fromarray((np.clip((a - lo) / max(hi - lo, 1), 0, 1) * 255).astype("uint8"))
def site_grey(s):
    if s.name == "satellite": return Image.open(DATA / "satellite/forest_grey_50x50.png")
    d = s.density.copy(); d[~s.burnable] = 0; return Image.fromarray((235 - 190 * d[SPOT].reshape(50, 50)).astype("uint8"))      # synthetic site: darker = denser
def score(prob, intensity): c = CFG["severity"]; return 100 * prob * (c["base"] + c["intensity"] * intensity)
def label(v): c = CFG["severity"]; return np.select([v >= c["red"], v >= c["orange"], v >= c["yellow"]], ["red", "orange", "yellow"], "none")
def dots(prob, s):
    i = SPOT; v = score(prob[i], s.intensity[i]); k = np.where(s.burnable[i], label(v), "none")
    return [dict(row=n // 50, col=n % 50, lat=float(s.lat[i[n]]), lon=float(s.lon[i[n]]), severity=round(float(v[n]), 1), colour=str(k[n])) for n in np.where(k != "none")[0]]
def picture(grey, spots, zoom=20):
    im = grey.resize((50 * zoom,) * 2, Image.NEAREST).convert("RGB"); d = ImageDraw.Draw(im); q = zoom * .34
    for p in spots: x, y = (p["col"] + .5) * zoom, (p["row"] + .5) * zoom; d.ellipse((x - q, y - q, x + q, y + q), fill=COLOURS[p["colour"]])
    return im
def photo_dots(im, boxes):
    """Visual estimate for an ordinary photo: only inside fire boxes, from brightness and flame colour."""
    a = np.asarray(im.convert("RGB").resize((50, 50), Image.BOX), float) / 255; R, G, B = a[..., 0], a[..., 1], a[..., 2]
    v = 100 * np.clip((R - B) * .9 + (R > .5) * .15 + np.minimum(R, G) * .35 - np.clip(B - .6, 0, 1), 0, 1); m = np.zeros((50, 50), bool); W, H = im.size
    for b in boxes: m[int(b["y1"] / H * 50):int(np.ceil(b["y2"] / H * 50)), int(b["x1"] / W * 50):int(np.ceil(b["x2"] / W * 50))] = True
    m &= R > B * 1.15; k = label(v * m); return [dict(row=int(r), col=int(c), severity=round(float(v[r, c]), 1), colour=str(k[r, c])) for r, c in zip(*np.where(k != "none"))]
def png(im): b = io.BytesIO(); im.save(b, "PNG"); return b.getvalue()
