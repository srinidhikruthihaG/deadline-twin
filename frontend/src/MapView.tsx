import L from "leaflet";
import "leaflet/dist/leaflet.css";
import { useEffect, useMemo, useRef } from "react";
import { bytes, type LL, type Result, type SiteInfo } from "./api";

export type Layers = Record<"risk" | "ring" | "trees" | "fire" | "dots" | "arrival" | "beam" | "lines" | "crews" | "reignition", boolean>;
export const CREW = ["#0b6bcb", "#7b2cbf", "#00838f", "#ad1457", "#33691e", "#5d4037"];
const SEV = { yellow: "#ffd60a", orange: "#ff8c00", red: "#e10600" };
const RAMP = ["#67000d", "#b11218", "#de3c26", "#f76e3e", "#fc9e67", "#fdcda3"];
const esc = (s: unknown) => String(s).replace(/[&<>"']/g, c => `&#${c.charCodeAt(0)};`);

/** Draws tree symbols that change colour as the simulated fire reaches them. */
const TreeLayer = L.Layer.extend({
  initialize(this: any, trees: any[]) { this.trees = trees; this.t = 0; },
  onAdd(this: any, m: L.Map) { this.m = m; this.c = L.DomUtil.create("canvas", "", m.getPane("overlayPane")!); this.c.style.pointerEvents = "none"; m.on("moveend zoomend resize", this.draw, this); this.draw(); return this; },
  onRemove(this: any, m: L.Map) { m.off("moveend zoomend resize", this.draw, this); this.c.remove(); },
  time(this: any, t: number) { this.t = t; if (this.m) this.draw(); },
  draw(this: any) {
    const m: L.Map = this.m, s = m.getSize(), k = devicePixelRatio || 1, c: HTMLCanvasElement = this.c; L.DomUtil.setPosition(c, m.containerPointToLayerPoint([0, 0])); c.width = s.x * k; c.height = s.y * k; c.style.width = s.x + "px"; c.style.height = s.y + "px";
    const g = c.getContext("2d")!; g.scale(k, k); const h = Math.max(4, Math.min(20, 9 * 2 ** (m.getZoom() - 15.5)));
    for (const [la, lo, a] of this.trees) { const p = m.latLngToContainerPoint([la, lo]); if (p.x < -20 || p.y < -20 || p.x > s.x + 20 || p.y > s.y + 20) continue; const d = a < 0 ? -99 : this.t - a, col = d < -10 ? "#2f8f4e" : d < 0 ? "#ffd60a" : d < 20 ? "#ff8c00" : d < 50 ? "#e10600" : "#221a17";
      g.fillStyle = col; g.strokeStyle = "rgba(12,24,16,.65)"; g.lineWidth = .7; g.beginPath(); g.moveTo(p.x, p.y - h); g.lineTo(p.x + h * .48, p.y); g.lineTo(p.x - h * .48, p.y); g.closePath(); g.fill(); g.stroke(); g.fillStyle = "#3b2a1e"; g.fillRect(p.x - h * .07, p.y, h * .14, h * .22); }
  },
});

export function MapView({ site, info, r, minute, layers, grey, severity, focus, onPick }: { site: "satellite" | "mission"; info: SiteInfo; r: Result | null; minute: number; layers: Layers; grey: boolean; severity: Record<string, number>; focus: "ring" | "all"; onPick?: (cell: number) => void }) {
  const box = useRef<HTMLDivElement>(null), map = useRef<L.Map>(undefined), dyn = useRef<L.LayerGroup>(undefined), fix = useRef<L.LayerGroup>(undefined), trees = useRef<any>(null), pick = useRef(onPick); pick.current = onPick;
  const kx = (info.lon[1] - info.lon[0]) / 63, ky = (info.lat[1] - info.lat[0]) / 63;
  const bounds = useMemo(() => L.latLngBounds([info.lat[0] - ky / 2, info.lon[0] - kx / 2], [info.lat[1] + ky / 2, info.lon[1] + kx / 2]), [info]);
  const at = (row: number, col: number): LL => [info.lat[0] + row * ky, info.lon[0] + col * kx];
  const cells = useMemo(() => ({ i: bytes(info.intensity), b: bytes(info.burnable) }), [info]);
  const data = useMemo(() => r && ({ prob: r.stage2.prob.map(bytes), med: bytes(r.stage2.median), risk: bytes(r.stage1.risk) }), [r]);

  useEffect(() => {
    const m = L.map(box.current!, { zoomSnap: .25, minZoom: 12, maxZoom: 18, attributionControl: true, zoomControl: false }); L.control.zoom({ position: "topright" }).addTo(m); L.control.scale({ imperial: false }).addTo(m); m.attributionControl.setPrefix("Leaflet"); m.fitBounds([[0, 0], [1, 1]]);
    m.createPane("base").style.zIndex = "200"; m.createPane("fire").style.zIndex = "350"; dyn.current = L.layerGroup().addTo(m); fix.current = L.layerGroup().addTo(m); map.current = m;
    const o = new ResizeObserver(() => m.invalidateSize()); o.observe(box.current!); return () => { o.disconnect(); m.remove(); };
  }, []);
  useEffect(() => { // base image and click handling
    const m = map.current!; const o = L.imageOverlay(`/api/base/${site}${grey ? "-grey" : ""}.png`, bounds, { className: grey ? "sharp" : "", pane: "base", alt: "Forest map", attribution: site === "satellite" ? "Contains modified Copernicus Sentinel data 2026" : "Synthetic PS1 terrain, placed here for display only" }).addTo(m);
    const f = (e: L.LeafletMouseEvent) => { const c = Math.round((e.latlng.lng - info.lon[0]) / kx), w = Math.round((e.latlng.lat - info.lat[0]) / ky); if (c >= 0 && c < 64 && w >= 0 && w < 64) pick.current?.(w * 64 + c); };
    m.on("click", f); m.setMaxBounds(bounds.pad(1)); return () => { o.remove(); m.off("click", f); };
  }, [site, grey, bounds]);
  const ig = r?.stage1.ignition;
  useEffect(() => { const m = map.current!; const wide = m.getSize().x > 800, o: L.FitBoundsOptions = { animate: false, paddingTopLeft: [focus === "ring" ? 8 : wide ? 180 : 8, focus === "ring" ? 24 : 20], paddingBottomRight: [wide ? 40 : 8, 150] }; m.invalidateSize(false); m.fitBounds(focus === "ring" && ig ? L.latLngBounds(at(ig.row - 10.5, ig.col - 10.5), at(ig.row + 10.5, ig.col + 10.5)) : bounds, o); }, [focus, site, ig?.cell]);

  useEffect(() => { // everything that changes with time
    const g = dyn.current!; g.clearLayers(); if (!r || !data) return; const t = Math.min(24, Math.floor(minute / 10)), p = data.prob[t], p0 = data.prob[0];
    const paint = (f: (i: number) => string | null) => { const c = document.createElement("canvas"); c.width = c.height = 64; const x = c.getContext("2d")!; for (let i = 0; i < 4096; i++) { const v = f(i); if (v) { x.fillStyle = v; x.fillRect(i % 64, 63 - (i >> 6), 1, 1); } } L.imageOverlay(c.toDataURL(), bounds, { className: "sharp", pane: "fire" }).addTo(g); };
    if (layers.risk) paint(i => cells.b[i] ? `rgba(194,40,0,${Math.max(0, (data.risk[i] - 10) / 110).toFixed(2)})` : null);
    if (layers.arrival) paint(i => { const v = data.med[i]; return v === 255 ? null : v === 0 ? "rgba(35,20,18,.85)" : RAMP[Math.min(5, (v - 1) >> 2)] + "c8"; });
    if (layers.fire && !layers.arrival) paint(i => p0[i] >= 100 ? "rgba(45,20,15,.8)" : p[i] >= 120 ? "rgba(225,6,0,.72)" : p[i] >= 70 ? "rgba(255,140,0,.68)" : p[i] >= 20 ? "rgba(255,214,10,.6)" : null);
    if (layers.dots) { const s = severity, re = L.canvas({ pane: "overlayPane" }); for (let y = 0; y < 50; y++) for (let x = 0; x < 50; x++) { const row = 63 - Math.floor((y + .5) * 1.28), col = Math.floor((x + .5) * 1.28), i = row * 64 + col, v = p[i] / 2 * (s.base + s.intensity * cells.i[i] / 100); if (!cells.b[i] || v < s.yellow) continue; const c = v >= s.red ? "red" : v >= s.orange ? "orange" : "yellow"; L.circle([bounds.getNorth() - (y + .5) / 50 * (bounds.getNorth() - bounds.getSouth()), bounds.getWest() + (x + .5) / 50 * (bounds.getEast() - bounds.getWest())], { radius: 44, renderer: re, stroke: false, fillColor: SEV[c], fillOpacity: 1 }).bindTooltip(`Fire severity ${v.toFixed(0)} of 100`).addTo(g); } }
  }, [r, minute, layers.risk, layers.arrival, layers.fire, layers.dots]);

  useEffect(() => { // features fixed for one run
    const g = fix.current!; g.clearLayers(); if (!r) return; const s1 = r.stage1, d = r.stage2.direction, tip = (h: string) => ({ html: h, className: "tag", iconSize: undefined as any });
    if (layers.beam && d) { const [o, ...e] = d.beam; for (let z = 10; z > 0; z--) { const q = z / 10; L.polygon([o, ...e.map(([a, b]): LL => [o[0] + (a - o[0]) * q, o[1] + (b - o[1]) * q])], { stroke: false, fillColor: "#fffbe0", fillOpacity: .16, interactive: false }).addTo(g); } const mid = e[4]; L.polyline([o, mid], { color: "#fff", weight: 3, dashArray: "2 7", interactive: false }).addTo(g); L.marker(mid, { icon: L.divIcon(tip(`${d.compass}, ${d.reach_m} m in 1 hour`)), interactive: false }).addTo(g); }
    if (layers.lines) [...r.lines].reverse().forEach((l, k) => { const best = k === r.lines.length - 1, h = `<b>${esc(l.name)}${best ? ", best choice" : ""}</b><br>Ready in ${l.ready_min} min, ${l.slack_min} min to spare<br>Saves ${l.saved_ha} ha`; if (best) L.polyline(l.path, { color: "#fff", weight: 12, interactive: false }).addTo(g); L.polyline(l.path, { color: best ? "#0b3d91" : l.feasible ? "#dfe6ee" : "#8d8d8d", weight: best ? 7 : 3, dashArray: l.feasible ? undefined : "4 6" }).bindTooltip(h, { sticky: true }).addTo(g); if (best) L.marker(l.path[l.path.length - 1], { icon: L.divIcon(tip(esc(l.name))), interactive: false }).addTo(g); });
    if (layers.crews && r.lines[0]) r.lines[0].crews.forEach((c, k) => { L.polyline(c.route, { color: "#fff", weight: 5, opacity: .7, interactive: false }).addTo(g); L.polyline(c.route, { color: CREW[k % 6], weight: 3 }).bindTooltip(`<b>${esc(c.crew)}</b> arrives in ${c.arrive_min} min, builds ${c.count} cells, finishes at ${c.finish_min} min`, { sticky: true }).addTo(g); L.marker(c.route[0], { icon: L.divIcon({ html: `<i style="background:${CREW[k % 6]}">${esc(c.crew)}</i>`, className: "crew", iconSize: [30, 30] }) }).addTo(g); });
    if (layers.reignition) r.reignition.forEach((q, k) => L.marker([q.lat, q.lon], { icon: L.divIcon({ html: `${k + 1}`, className: "again", iconSize: [22, 22] }), alt: `Reignition point ${k + 1}` }).bindTooltip(`<b>Reignition priority ${q.score}</b><br>${esc(q.reason)}<br>${q.lat.toFixed(5)}, ${q.lon.toFixed(5)}`).addTo(g));
    if (layers.risk) s1.top.forEach((q, k) => L.marker([q.lat, q.lon], { icon: L.divIcon({ html: `${k + 1}`, className: "risk", iconSize: [24, 24] }) }).bindTooltip(`<b>High-risk point ${k + 1}</b><br>Risk ${q.risk} of 100<br>${q.lat.toFixed(5)}, ${q.lon.toFixed(5)}`).addTo(g));
    if (layers.ring) { L.circle([s1.ignition.lat, s1.ignition.lon], { radius: 1000, color: "#fff", weight: 3, fill: false, interactive: false }).addTo(g); s1.ring.forEach(q => q.lat !== null && L.circleMarker([q.lat, q.lon!], { radius: 6, color: "#1b2620", weight: 2, fillColor: "#fff", fillOpacity: 1 }).bindTooltip(q.point, { permanent: q.point.length < 3, direction: "center", className: "pt", offset: [0, -16] }).bindPopup(`<b>${q.point} on the 1 km ring</b><br>${q.lat.toFixed(6)}, ${q.lon!.toFixed(6)}<br>${q.arrival_min === null ? "Not reached within 4 hours" : `Fire arrives after about ${q.arrival_min} min`}`).addTo(g)); }
    L.marker([s1.ignition.lat, s1.ignition.lon], { icon: L.divIcon({ html: `<svg viewBox="0 0 32 42" width="30" height="40"><path d="M16 41C10 30 2 25 2 15a14 14 0 0 1 28 0c0 10-8 15-14 26z" fill="#c2410c" stroke="#fff" stroke-width="2"/><path d="M16 6c1 4 6 6 6 11a6 6 0 0 1-12 0c0-3 2-4 2-6 2 1 2 2 2 3 1-2 2-4 2-8z" fill="#fff"/></svg>`, className: "", iconSize: [30, 40], iconAnchor: [15, 40] }), alt: "Ignition point", zIndexOffset: 900 }).bindTooltip(`<b>Ignition point</b><br>${s1.ignition.lat.toFixed(6)}, ${s1.ignition.lon.toFixed(6)}`).addTo(g);
  }, [r, layers.beam, layers.lines, layers.crews, layers.reignition, layers.risk, layers.ring]);

  useEffect(() => { // trees
    if (!r || !layers.trees) return; let q = 7; const rnd = () => (q = (q * 16807) % 2147483647) / 2147483647, list: [number, number, number][] = [];
    for (const [i, dens, a] of r.stage1.trees) for (let k = 0; k < 1 + Math.round(dens * 5); k++) { const p = at((i >> 6) + rnd() - .5, i % 64 + rnd() - .5); list.push([p[0], p[1], a < 0 ? -1 : a + rnd() * 9]); }
    list.sort((a, b) => b[0] - a[0]); trees.current = new (TreeLayer as any)(list); trees.current.t = minute; trees.current.addTo(map.current!); return () => { trees.current.remove(); trees.current = null; };
  }, [r, layers.trees]);
  useEffect(() => { trees.current?.time(minute); }, [minute]);
  return <div ref={box} className="map" role="application" aria-label="Fire map" />;
}
