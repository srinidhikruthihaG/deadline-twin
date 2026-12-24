"""PDF report, built offline with ReportLab and Pillow."""
import base64, io
from datetime import datetime
from xml.sax.saxutils import escape
import numpy as np
from PIL import Image, ImageDraw, ImageFont
from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.platypus import Image as RLImage, KeepTogether, PageBreak, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle
from .core import CFG, DATA, N, metrics, site
from .severity import dots, picture, site_grey
INK, PINE, EMBER, LINE = colors.HexColor("#1b2620"), colors.HexColor("#17352a"), colors.HexColor("#c2410c"), colors.HexColor("#cfd6cf")
CREW = ["#0b6bcb", "#7b2cbf", "#00838f", "#ad1457", "#33691e", "#5d4037"]
grid = lambda t: np.frombuffer(base64.b64decode(t), np.uint8).astype(float)

def base_image(s, px=960):
    if s.name == "satellite": return Image.open(DATA / "satellite/forest_rgb.png").convert("RGB").resize((px, px), Image.LANCZOS)
    e = s.elev.reshape(N, N)[::-1]; gy, gx = np.gradient(e, 100.); shade = np.clip(.78 + .55 * (-gx + gy) / 2, .45, 1.1)[..., None]
    c = np.where(s.burnable.reshape(N, N)[::-1][..., None], np.array([222, 226, 204]) + (np.array([74, 112, 78]) - np.array([222, 226, 204])) * s.density.reshape(N, N)[::-1][..., None], np.array([150, 148, 145]))
    c = c * .5 + 108
    return Image.fromarray(np.clip(c * shade, 0, 255).astype("uint8")).resize((px, px), Image.BICUBIC)

class Map:
    def __init__(self, s, px=960):
        self.s, self.px = s, px; self.im = base_image(s, px).convert("RGBA"); self.f = ImageFont.load_default(20); self.sm = ImageFont.load_default(16)
        self.a, self.b = s.lat[0], s.lon[0]; self.kx = (s.lon[N - 1] - s.lon[0]) / (N - 1); self.ky = (s.lat[N * (N - 1)] - s.lat[0]) / (N - 1)
    def xy(self, p): k = self.px / N; return ((p[1] - self.b) / self.kx + .5) * k, self.px - ((p[0] - self.a) / self.ky + .5) * k
    def layer(self, rgba): self.im = Image.alpha_composite(self.im, Image.fromarray(rgba.reshape(N, N, 4)[::-1].astype("uint8")).resize((self.px,) * 2, Image.NEAREST))
    def draw(self, f): o = Image.new("RGBA", self.im.size); f(ImageDraw.Draw(o)); self.im = Image.alpha_composite(self.im, o)
    def fire(self, p, start=None):
        c = np.zeros((N * N, 4)); c[p >= .1] = (255, 214, 10, 150); c[p >= .35] = (255, 140, 0, 170); c[p >= .6] = (225, 6, 0, 180)
        if start is not None: c[start >= .5] = (45, 20, 15, 205)
        self.layer(c)
    def text(self, d, xy, t, f=None):
        f = f or self.f; w = d.textlength(t, font=f); x, y = min(max(xy[0], 6), self.px - w - 8), min(max(xy[1], 4), self.px - 28); d.rounded_rectangle((x - 5, y - 3, x + w + 5, y + f.size + 5), 5, fill=(255, 255, 255, 225)); d.text((x, y), t, fill="#1b2620", font=f)
    def pin(self, p, t):
        def f(d): x, y = self.xy(p); d.ellipse((x - 9, y - 9, x + 9, y + 9), fill="#fff", outline="#1b2620", width=3); d.ellipse((x - 4, y - 4, x + 4, y + 4), fill="#e10600"); self.text(d, (x + 13, y - 12), t)
        self.draw(f)
    def out(self, mm_w):
        b = io.BytesIO(); self.im.convert("RGB").save(b, "JPEG", quality=88); b.seek(0); return RLImage(b, mm_w * mm, mm_w * mm)

def map_ring(r, s):
    m = Map(s); i = r["stage1"]["ignition"]; k = m.px / N
    if r["info"] is None: m.fire(grid(r["stage2"]["prob"][12]) / 200)
    def f(d):
        x, y = m.xy((i["lat"], i["lon"])); d.ellipse((x - 10 * k, y - 10 * k, x + 10 * k, y + 10 * k), outline="#ffffff", width=6); d.ellipse((x - 10 * k, y - 10 * k, x + 10 * k, y + 10 * k), outline="#1b2620", width=2)
        for p in r["stage1"]["ring"]:
            if p["lat"] is None: continue
            a, b = m.xy((p["lat"], p["lon"])); d.ellipse((a - 6, b - 6, a + 6, b + 6), fill="#fff", outline="#1b2620", width=2)
            ux, uy = (a - x) / (10 * k), (b - y) / (10 * k); m.text(d, (a + ux * 34 - 18, b + uy * 26 - 9), p["point"], m.sm)
    m.draw(f); m.pin((i["lat"], i["lon"]), "Ignition"); return m
def map_spread(r, s):
    m = Map(s); m.fire(grid(r["stage2"]["prob"][6]) / 200, grid(r["stage2"]["prob"][0]) / 200); d_ = r["stage2"]["direction"]
    if d_:
        q = [m.xy(p) for p in d_["beam"]]
        def f(d):
            for z in range(12, 0, -1): t = z / 12; d.polygon([q[0]] + [(q[0][0] + (x - q[0][0]) * t, q[0][1] + (y - q[0][1]) * t) for x, y in q[1:]], fill=(255, 250, 215, int(205 - 150 * t)))
            d.line([q[0], q[len(q) // 2]], fill="#1b2620", width=4); m.text(d, (q[len(q) // 2][0] + 8, q[len(q) // 2][1] - 10), f"Moving {d_['compass']}")
        m.draw(f)
    return m
def map_arrival(r, s):
    m = Map(s); t = grid(r["stage2"]["median"]); c = np.zeros((N * N, 4)); ramp = [(103, 0, 13), (177, 18, 24), (222, 60, 38), (247, 110, 62), (252, 158, 103), (253, 205, 163)]
    for k in range(6): c[(t > k * 4) & (t <= k * 4 + 4)] = (*ramp[k], 190)
    c[t == 0] = (35, 20, 18, 215); m.layer(c); return m
def map_lines(r, s):
    m = map_spread(r, s)
    def f(d):
        for i, l in list(enumerate(r["lines"]))[::-1]:
            p = [m.xy(q) for q in l["path"]]; best = i == 0
            d.line(p, fill="#ffffff", width=14 if best else 5); d.line(p, fill="#0b3d91" if best else "#4b5563", width=9 if best else 3)
        for i, l in enumerate(r["lines"][:4]): m.text(d, m.xy(l["path"][-1]), l["name"], m.f if i == 0 else m.sm)
        for j, c in enumerate(r["lines"][0]["crews"] if r["lines"] else []):
            a = m.xy(c["route"][0]); d.line([m.xy(q) for q in c["route"]], fill=CREW[j % 6], width=4); d.ellipse((a[0] - 9, a[1] - 9, a[0] + 9, a[1] + 9), fill=CREW[j % 6], outline="#fff", width=2); m.text(d, (a[0] + 12, a[1] - 10), c["crew"], m.sm)
    m.draw(f)
    for p in r["reignition"][:5]: m.draw(lambda d, p=p: d.regular_polygon((*m.xy((p["lat"], p["lon"])), 10), 3, fill="#ffd60a", outline="#1b2620"))
    return m

P = lambda n, **k: ParagraphStyle(n, fontName="Helvetica", fontSize=9.5, leading=13.5, textColor=INK, **k)
BODY, SMALL = P("b", spaceAfter=4), ParagraphStyle("s", fontName="Helvetica", fontSize=8, leading=10.5, textColor=INK)
H = ParagraphStyle("h", fontName="Helvetica-Bold", fontSize=15, leading=19, textColor=PINE, spaceBefore=12, spaceAfter=5, keepWithNext=1); H3 = ParagraphStyle("h3", fontName="Helvetica-Bold", fontSize=10.5, leading=14, textColor=INK, spaceBefore=6, spaceAfter=3, keepWithNext=1); CAP = ParagraphStyle("c", parent=SMALL, alignment=TA_CENTER, spaceAfter=6)
def table(head, rows, widths, bold=None):
    f = lambda x, b=False: Paragraph(("<b>%s</b>" if b else "%s") % escape("not reached" if x is None else str(x)), SMALL); t = Table([[f(h, True) for h in head]] + [[f(c, i == bold) for c in r] for i, r in enumerate(rows)], [w * mm for w in widths], repeatRows=1)
    st = [("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#e6ece5")), ("LINEBELOW", (0, 0), (-1, -1), .4, LINE), ("VALIGN", (0, 0), (-1, -1), "TOP"), ("TOPPADDING", (0, 0), (-1, -1), 2.5), ("BOTTOMPADDING", (0, 0), (-1, -1), 3)]
    if bold is not None: st.append(("BACKGROUND", (0, bold + 1), (-1, bold + 1), colors.HexColor("#fdf0e6")))
    t.setStyle(TableStyle(st)); return t

def mindmap_image(r, w=1500, h=860):
    im = Image.new("RGB", (w, h), "#ffffff"); d = ImageDraw.Draw(im); f, b = ImageFont.load_default(21), ImageFont.load_default(25); cx, cy = w // 2, h // 2; nodes = mindmap(r); col = ["#1d6f42", "#c2410c", "#b91c1c", "#0b3d91", "#6d28d9", "#0f766e"]
    for i, (t, kids) in enumerate(nodes):
        left = i % 2 == 0; y = int(h * (.17 + .33 * (i // 2))); x = cx - 330 if left else cx + 330; c = col[i]; d.line([(cx, cy), ((cx + x) // 2, y), (x, y)], fill=c, width=5, joint="curve")
        for k, txt in enumerate(kids):
            yy = y + int((k - (len(kids) - 1) / 2) * 58); bx = x - 100 if left else x + 100; d.line([(bx, y), (bx - 40 if left else bx + 40, yy)], fill=c, width=2); tw = d.textlength(txt, font=f); d.text((bx - 48 - tw if left else bx + 48, yy - 13), txt, fill="#1b2620", font=f)
        tw = d.textlength(t, font=b) / 2 + 16; d.rounded_rectangle((x - tw, y - 25, x + tw, y + 25), 12, fill=c); d.text((x, y), t, fill="#fff", font=b, anchor="mm")
    d.rounded_rectangle((cx - 120, cy - 36, cx + 120, cy + 36), 16, fill="#17352a"); d.text((cx, cy), "Deadline Twin", fill="#fff", font=b, anchor="mm"); return im
def mindmap(r):
    s1, d, b = r["stage1"], r["stage2"]["direction"], r["lines"][0] if r["lines"] else None; v = {x["name"]: x["status"] for x in r["verification"]["levels"]}; w = r["weather"]; first = min((p["arrival_min"] for p in s1["ring"] if p["arrival_min"] is not None), default=None)
    return [("Data", [f"{w['temp_c']} °C, {w['humidity_pct']}% humidity", f"Wind {w['wind_speed_ms']} m/s", f"{w['pressure_hpa']} hPa"]), ("Stage 1: ignition", [f"Risk {s1['ignition']['risk']:.0f} of 100", f"Alert: {s1['alert']['level']}", f"1 km ring: {first} min" if first else "1 km ring: not reached"]),
        ("Stage 2: spread", [f"Direction {d['compass']}" if d else "No clear direction", f"{r['stage2']['affected_ha'][0]:.0f} ha now", f"{r['stage2']['affected_ha'][6]:.0f} ha in 1 hour"]), ("Response", [f"Best: {b['name']}" if b else "No line needed", f"{len(b['crews'])} crews" if b else "Patrol only", f"{len(r['reignition'])} reignition points"]),
        ("Verification", [f"Ignition: {v['Ignition']}", f"Spread: {v['Spread pattern']}", f"Density: {v['Density']}"]), ("AI decision", [r["decision"]["line"] or "Monitor", f"Saves {r['decision']['saved_ha']} ha", f"Confidence: {r['decision']['confidence']}"])]

def build(r, status="recommended"):
    s = site(r["site"]); b = io.BytesIO(); d, s1, s2 = r["decision"], r["stage1"], r["stage2"]; mission = r["info"] is not None; e = []
    A = lambda *x: e.extend(x); para = lambda t, st=BODY: Paragraph(escape(t), st); now = datetime.now().strftime("%d %B %Y, %H:%M")
    def page(c, doc): c.saveState(); c.setFillColor(PINE); c.rect(0, A4[1] - 13 * mm, A4[0], 13 * mm, stroke=0, fill=1); c.setFillColor(colors.white); c.setFont("Helvetica-Bold", 11); c.drawString(18 * mm, A4[1] - 8.7 * mm, "Deadline Twin"); c.setFont("Helvetica", 8.5); c.drawRightString(A4[0] - 18 * mm, A4[1] - 8.7 * mm, r["title"]); c.setFillColor(INK); c.setFont("Helvetica", 7.5); c.drawString(18 * mm, 9 * mm, "Simulation for planning and demonstration. Not an operational fire warning."); c.drawRightString(A4[0] - 18 * mm, 9 * mm, f"Page {doc.page}"); c.restoreState()
    A(Paragraph("Forest fire report", ParagraphStyle("t", fontName="Helvetica-Bold", fontSize=24, leading=29, textColor=PINE)), para(f"{r['title']}. Created {now}. Plan status: {status}."))
    A(Paragraph("1. AI decision", H), Paragraph(f"<b>{escape(d['text'])}</b>", ParagraphStyle("k", parent=BODY, fontSize=11.5, leading=16)), para(f"Confidence: {d['confidence']} ({d['confidence_pct']} on a 0-100 rule-based score, not a probability)."))
    for x in d["reasons"]: A(Paragraph("&bull; " + escape(x), BODY))
    if d["alternative"]: A(para(d["alternative"]["text"]))
    if d["sensitivity"]: A(Paragraph("If the wind changes", H3), table(["Change", "Best line", "Does the plan hold?", "Area saved by the plan"], [[x["change"], x["best"], "Yes" if x["holds"] else "No, switch lines", f"{x['saved_ha']} ha"] for x in d["sensitivity"]], [55, 30, 50, 39]))
    A(Paragraph("Three-level verification", H3), table(["Level", "Result", "Evidence"], [[f"{x['level']}. {x['name']}", x["status"].capitalize(), x["text"]] for x in r["verification"]["levels"]], [32, 20, 122]))
    i = s1["ignition"]; A(PageBreak(), Paragraph("2. Stage 1: ignition and prevention", H), para(("This is where the fire started. " if mission else "") + s1["alert"]["text"]), para(f"Ignition point: {i['lat']:.6f}, {i['lon']:.6f} (cell {i['cell']}). Fuel density {i['density']}, dryness {i['dryness']}."))
    A(Paragraph("Preventive measures", H3)); [A(Paragraph("&bull; " + escape(x), BODY)) for x in s1["alert"]["measures"]]
    pr = grid(s2["prob"][6]) / 200; im = picture(site_grey(s), dots(pr, s), 14); q = io.BytesIO(); im.save(q, "PNG"); q.seek(0)
    A(KeepTogether([Paragraph("Fire severity in 60 minutes", H3), RLImage(q, 88 * mm, 88 * mm), para("50 x 50 greyscale forest image. Dots show fire severity: yellow lower, orange medium, red highest." + (" The base is the synthetic PS1 terrain, darker where fuel is denser." if mission else ""), CAP)]))
    A(Paragraph("Highest-risk points", H3), table(["Cell", "Latitude", "Longitude", "Risk", "Density", "Dryness"], [[p["cell"], f"{p['lat']:.6f}", f"{p['lon']:.6f}", p["risk"], p["density"], p["dryness"]] for p in s1["top"]], [25, 35, 35, 25, 27, 27]))
    A(PageBreak(), Paragraph("3. Spread within 1 km of the ignition point", H), map_ring(r, s).out(96), para("White circle: 1 km from the ignition point." + ("" if mission else " Colours: chance of burning within 2 hours."), CAP), para("Share of the 1 km circle expected to burn: " + ", ".join(f"{v}% in {k} min" for k, v in s1["burnt_within_1km_pct"].items()) + "."), table(["Point", "Latitude", "Longitude", "Arrival", "Chance in 4 h"], [[p["point"], f"{p['lat']:.6f}" if p["lat"] else "outside map", f"{p['lon']:.6f}" if p["lat"] else "", f"{p['arrival_min']} min" if p["arrival_min"] is not None else None, f"{p['probability']:.0%}" if p["probability"] is not None else ""] for p in s1["ring"]], [22, 40, 40, 36, 36]))
    x = s2["direction"]; A(PageBreak(), Paragraph("4. Stage 2: spread over time and direction", H))
    if x: A(para(f"The fire is expected to move {x['compass']} ({x['bearing_deg']} degrees, give or take {x['half_angle_deg']}). The front advances about {x['reach_m']} m in the next hour."))
    A(map_spread(r, s).out(118), para("Dark: already affected. Yellow, orange, red: rising chance of burning within 60 minutes. Pale beam: predicted direction and reach over 4 hours.", CAP))
    if x: A(table(["Time", "Front latitude", "Front longitude", "Distance from centre", "Area affected"], [[f"{p['minute']} min", f"{p['lat']:.6f}", f"{p['lon']:.6f}", f"{p['distance_m']} m", f"{p['burnt_ha']} ha"] for p in x["path"][::2]], [25, 38, 38, 38, 35]))
    A(PageBreak(), Paragraph("5. Fire arrival times", H), map_arrival(r, s).out(118), para("Darkest: already reached. Then 40-minute bands, from dark red (soonest) to pale orange (up to 240 minutes).", CAP), table(["Cell", "Latitude", "Longitude", "Likely arrival", "Earliest (1 in 10 runs)", "Chance in 4 h"], [[p["cell"], f"{p['lat']:.6f}", f"{p['lon']:.6f}", f"{p['arrival_min']} min", f"{p['earliest_min']} min", f"{p['probability']:.0%}"] for p in s2["arrivals"]], [22, 32, 32, 28, 34, 26]))
    A(PageBreak(), Paragraph("6. Firelines and best choice", H))
    if r["lines"]:
        A(map_lines(r, s).out(112), para("Thick blue: best line. Thin grey: alternatives. Coloured: crew routes. Yellow triangles: reignition points.", CAP), para(f"With no action, about {r['nothing']['burnt_ha']} ha of new burning is expected in 4 hours."))
        A(table(["Line", "Length", "To build", "Ready in", "Spare time", "New burning", "Saved", "In time?"], [[l["name"], f"{l['length_m'] / 1000:.1f} km", f"{l['built']} cells", f"{l['ready_min']} min", f"{l['slack_min']} min", f"{l['burnt_ha']} ha", f"{l['saved_ha']} ha", "Yes" if l["feasible"] else "No"] for l in r["lines"]], [22, 20, 22, 22, 24, 25, 20, 19], 0))
        A(Paragraph("7. Crew plan for " + r["lines"][0]["name"], H), table(["Crew", "Starts at", "First cell", "Arrives", "Finishes", "Cells", "Rests", "Spare time"], [[c["crew"], c["start"], c["first"], f"{c['arrive_min']} min", f"{c['finish_min']} min", c["count"], c["rests"], f"{c['slack_min']} min"] for c in r["lines"][0]["crews"]], [18, 24, 24, 22, 24, 18, 18, 26]), para(f"Assumption: each crew builds {r['build_rate']} cells (100 m each) every 10 minutes, because the data gives no building rate. Crews walk in a straight line, or around the fire when it is in the way." + ("" if mission else " Crew bases are the PS1 positions, placed on this map as an example.")))
    else: A(para(d["text"]), Paragraph("7. Crew plan", H), para("No crew deployment is needed. Keep one crew watching the point."))
    A(Paragraph("8. Reignition watchlist", H), para("Burnt spots most likely to flare up again, by priority score. The score is a ranking, not a probability." + ("" if mission else " Positions are where the simulation expects burnt ground after 2 hours.")))
    A(table(["Cell", "Latitude", "Longitude", "Priority", "Last heat reading", "Main reason"], [[p["cell"], f"{p['lat']:.6f}", f"{p['lon']:.6f}", p["score"], p["heat"] if mission and p["heat"] is not None else "none", p["reason"]] for p in r["reignition"]], [22, 32, 32, 22, 30, 36]) if r["reignition"] else para("No burnt spots yet."))
    A(Paragraph("9. Conditions", H), table(["Measure", "Value", "Source"], [[c["name"], f"{c['value']} {c['unit']}".strip(), c["source"]] for c in r["conditions"]], [40, 44, 90]))
    M = metrics(); A(PageBreak(), Paragraph("10. ML predictions and test scores", H), table(["Model", "Input", "Output"], [[m["name"], m["input"], m["output"]] for m in r["ml"]], [34, 70, 70]), Spacer(1, 6))
    rows = [["Ignition risk", f"AUC {M['ignition']['auc']}, accuracy {M['ignition']['accuracy']:.0%}", M["ignition"]["test"]], ["Fire spread between cells", f"AUC {M['spread']['auc']}", M["spread"]["test"]], ["Wind direction", f"Median error {M['wind']['median_error_deg']} degrees; {M['wind']['open_meteo_median_error_deg']} on recent Open-Meteo data", M["wind"]["test"]]]
    if M["vision"]: rows.append(["Fire detection (YOLO)", f"mAP50 {M['vision']['map50']}, precision {M['vision']['precision']}, recall {M['vision']['recall']}", M["vision"]["test"]])
    if M["mission"]: rows += [[f"PS1: {o['output'].replace('_3', ', 30 min').replace('_6', ', 60 min').replace('_', ' ')}", f"Brier {o['brier']} (no skill {o['no_skill_brier']}), AUC {o['auc']}", "CAL01, 5 checkpoints"] for o in M["mission"]["outputs"]]
    A(table(["Model", "Score", "Tested on"], rows, [44, 66, 64])); q = io.BytesIO(); mindmap_image(r).save(q, "PNG"); q.seek(0)
    A(Paragraph("11. The process at a glance", H), RLImage(q, 140 * mm, 140 * 860 / 1500 * mm), Paragraph("Data and limits", H3))
    lim = ["The seasonal wind data is synthetic. The ignition model learned from Algerian fires, so its risk scores are not calibrated for Indian forests.", "The spread model was trained and tuned on the synthetic PS1 benchmark. It has not been checked against a real fire.", "The PS1 grid has no real location; its coordinates are for display only." if mission else "Fuel density and moisture are estimates from a Sentinel-2 image of 3 March 2026, not field measurements.", "Contains modified Copernicus Sentinel data 2026. Elevation: Copernicus DEM. Land cover: ESA WorldCover 2021."]
    if mission: lim.pop()
    [A(Paragraph("&bull; " + escape(x), BODY)) for x in lim]
    SimpleDocTemplate(b, pagesize=A4, leftMargin=18 * mm, rightMargin=18 * mm, topMargin=20 * mm, bottomMargin=17 * mm, title=f"Deadline Twin: {r['title']}", author="Deadline Twin").build(e, onFirstPage=page, onLaterPages=page); return b.getvalue()
