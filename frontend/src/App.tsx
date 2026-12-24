import { useCallback, useEffect, useRef, useState } from "react";
import { call, type Result, type Setup } from "./api";
import { MapView, type Layers } from "./MapView";
import { Conditions, Decision, Detect, Mind, Models, Report, Stage1, Stage2, Verify } from "./Panels";

const TABS = [["stage1", "1. Ignition"], ["stage2", "2. Spread and response"], ["data", "Data and ML"], ["mind", "Mind map"]] as const;
export type Tab = (typeof TABS)[number][0];
const NAMES: Record<keyof Layers, string> = { fire: "Fire spread", dots: "Severity dots", arrival: "Arrival times", beam: "Direction beam", lines: "Firelines", crews: "Crews", reignition: "Reignition", risk: "Ignition risk", ring: "1 km ring", trees: "Burning trees" };
const SHOW: Record<string, (keyof Layers)[]> = { stage1: ["trees", "ring", "risk", "dots"], stage2: ["fire", "beam", "lines", "crews", "reignition", "arrival", "dots"] };
const START: Layers = { fire: true, dots: false, arrival: false, beam: true, lines: true, crews: true, reignition: true, risk: false, ring: true, trees: true };
const MONTHS = "January February March April May June July August September October November December".split(" ");

export default function App() {
  const [setup, setSetup] = useState<Setup>(), [r, setR] = useState<Result | null>(null), [busy, setBusy] = useState(false), [err, setErr] = useState(""), [tab, setTab] = useState<Tab>("stage1");
  const [site, setSite] = useState<"satellite" | "mission">("satellite"), [minute, setMinute] = useState(0), [play, setPlay] = useState(false), [speed, setSpeed] = useState(20), [grey, setGrey] = useState(false), [on, setOn] = useState(START), [photo, setPhoto] = useState<number>();
  const [sat, setSat] = useState({ cell: 2090, month: 3, hour: 15, temp_c: 33, humidity_pct: 25, pressure_hpa: 912, rain_mm: 0, wind_speed_ms: 5, wind_from_deg: 90, wind_source: "Set by you", wind_prediction: undefined as string | undefined, photo_confidence: undefined as number | undefined });
  const [mis, setMis] = useState({ scenario: "BLIND01", cutoff_step: 42, wind_turn_deg: 0, wind_factor: 1 }); const seq = useRef(0);
  const run = useCallback(async (q: object) => { const n = ++seq.current; setBusy(true); setErr(""); try { const x = await call<Result>("/api/run", q); if (n === seq.current) { setR(x); setMinute(0); setPlay(false); } } catch (e) { if (n === seq.current) setErr((e as Error).message); } finally { if (n === seq.current) setBusy(false); } }, []);
  const runSat = (p: Partial<typeof sat> = {}) => { const q = { ...sat, ...p }; setSat(q); run({ site: "satellite", ...q }); };
  const runMis = (p: Partial<typeof mis> = {}) => { const q = { ...mis, ...p }; setMis(q); run({ site: "mission", ...q }); };
  const season = async (month: number, hour: number) => { try { const w = await call<any>(`/api/wind?month=${month}&hour=${hour}`); runSat({ month, hour, ...w.weather, wind_from_deg: w.wind_from_deg, wind_speed_ms: w.typical_speed_ms, wind_source: "Seasonal wind model (synthetic training data)", wind_prediction: `From ${w.compass} (${w.wind_from_deg}°), ${w.season}` }); } catch (e) { setErr((e as Error).message); } };
  useEffect(() => { call<Setup>("/api/setup").then(s => { setSetup(s); season(3, 15); }).catch(e => setErr(`${e.message} Is the Deadline Twin server running?`)); }, []);
  useEffect(() => { if (!play) return; const i = setInterval(() => setMinute(m => { if (m >= 240) { setPlay(false); return 240; } return Math.min(240, m + speed / 10); }), 100); return () => clearInterval(i); }, [play, speed]);
  const change = (s: "satellite" | "mission") => { if (s === site) return; setSite(s); setR(null); s === "satellite" ? runSat() : (setTab("stage2"), runMis()); };
  if (!setup) return <main className="wait"><h1>Deadline Twin</h1><p role="status">{err || "Opening the forest map…"}</p></main>;
  const view = tab === "stage1" ? "stage1" : "stage2", active = Object.fromEntries((Object.keys(on) as (keyof Layers)[]).map(k => [k, on[k] && SHOW[view].includes(k)])) as Layers;
  const num = (k: "temp_c" | "humidity_pct" | "pressure_hpa" | "rain_mm" | "wind_speed_ms" | "wind_from_deg", label: string, min: number, max: number, step = 1) => <label>{label}<input id={k} type="number" min={min} max={max} step={step} value={Number.isNaN(sat[k]) ? "" : sat[k]} onChange={e => setSat({ ...sat, [k]: e.target.valueAsNumber, ...(k.startsWith("wind") ? { wind_source: "Set by you", wind_prediction: undefined } : {}) })} required /></label>;
  return <>
    <header><h1>Deadline Twin</h1>
      <div className="seg" role="group" aria-label="Site"><button aria-pressed={site === "satellite"} onClick={() => change("satellite")}>Mudumalai forest</button><button aria-pressed={site === "mission"} onClick={() => change("mission")}>PS1 mission</button></div>
      <nav aria-label="Sections">{TABS.map(([k, n]) => <button key={k} aria-current={tab === k ? "page" : undefined} onClick={() => setTab(k)}>{n}</button>)}</nav>
      <Report r={r} busy={busy} />
    </header>
    {site === "satellite" ? <form className="bar" onSubmit={e => { e.preventDefault(); runSat(); }}>
      <label>Month<select id="month" value={sat.month} onChange={e => season(+e.target.value, sat.hour)}>{MONTHS.map((m, i) => <option key={m} value={i + 1}>{m}</option>)}</select></label>
      <label>Hour<select id="hour" value={sat.hour} onChange={e => season(sat.month, +e.target.value)}>{[...Array(24)].map((_, i) => <option key={i} value={i}>{i}:00</option>)}</select></label>
      {num("temp_c", "Temp °C", -10, 55, .1)}{num("humidity_pct", "Humidity %", 1, 100, .1)}{num("pressure_hpa", "Pressure hPa", 600, 1080, .1)}{num("rain_mm", "Rain mm", 0, 200, .1)}{num("wind_speed_ms", "Wind m/s", 0, 25, .1)}{num("wind_from_deg", "Wind from °", 0, 360)}
      <button className="go" disabled={busy}>Run simulation</button></form>
      : <div className="bar"><label>Scenario<select id="scenario" value={mis.scenario} onChange={e => runMis({ scenario: e.target.value })}>{setup.scenarios.map(s => <option key={s}>{s}</option>)}</select></label>
        <div className="seg light" role="group" aria-label="Checkpoint">{setup.checkpoints.map(c => <button key={c} aria-pressed={mis.cutoff_step === c} onClick={() => runMis({ cutoff_step: c })}>Step {c}</button>)}</div>
        <label className="wide">Turn wind {mis.wind_turn_deg}°<input id="turn" type="range" min={-90} max={90} step={15} value={mis.wind_turn_deg} onChange={e => setMis({ ...mis, wind_turn_deg: +e.target.value })} /></label>
        <label className="wide">Wind strength {Math.round(mis.wind_factor * 100)}%<input id="factor" type="range" min={.5} max={1.5} step={.25} value={mis.wind_factor} onChange={e => setMis({ ...mis, wind_factor: +e.target.value })} /></label>
        <button className="go" disabled={busy} onClick={() => runMis()}>Run simulation</button></div>}
    {err && <p className="err" role="alert">{err}</p>}
    <main className={tab === "mind" ? "full" : ""}>
      <section className="stage" hidden={tab === "mind"}>
        <MapView site={site} info={setup.sites[site]} r={r} minute={minute} layers={active} grey={grey} severity={setup.severity} focus={tab === "stage1" ? "ring" : "all"} onPick={site === "satellite" && tab === "stage1" ? c => { runSat({ cell: c, photo_confidence: photo }); setPhoto(undefined); } : undefined} />
        {site === "satellite" && tab === "stage1" && <p className={"hint" + (photo ? " now" : "")}>{photo ? "Click the map where the photo was taken" : "Click the map to move the ignition point"}</p>}
        {busy && <p className="load" role="status">Simulating the fire…</p>}
        <div className="layers">{SHOW[view].map(k => <label key={k}><input type="checkbox" id={"l-" + k} checked={on[k]} onChange={e => { setOn({ ...on, [k]: e.target.checked }); if (k === "dots") setGrey(e.target.checked); }} />{NAMES[k]}</label>)}<label><input type="checkbox" id="l-grey" checked={grey} onChange={e => setGrey(e.target.checked)} />50 × 50 greyscale</label></div>
        <div className="time"><button className="go" onClick={() => { if (minute >= 240) setMinute(0); setPlay(!play); }} disabled={!r}>{play ? "Pause" : "Play"}</button><input id="time" type="range" min={0} max={240} step={10} value={Math.floor(minute / 10) * 10} onChange={e => { setPlay(false); setMinute(+e.target.value); }} aria-label="Minutes from now" /><output>+{Math.floor(minute)} min</output><select id="speed" aria-label="Speed" value={speed} onChange={e => setSpeed(+e.target.value)}><option value={10}>Slow</option><option value={20}>Normal</option><option value={50}>Fast</option></select></div>
        <ul className="key">{active.trees && <><li><i style={{ background: "#2f8f4e" }} />Unburnt</li><li><i style={{ background: "#ffd60a" }} />Heating</li><li><i style={{ background: "#ff8c00" }} />Catching fire</li><li><i style={{ background: "#e10600" }} />Burning</li><li><i style={{ background: "#221a17" }} />Burnt</li></>}{active.arrival ? <><li><i style={{ background: "#231412" }} />Already reached</li><li><i className="ramp" />10 to 240 min</li></> : (active.fire || active.dots) && !active.trees && <><li><i style={{ background: "#ffd60a" }} />{active.dots ? "Lower" : "10% chance"}</li><li><i style={{ background: "#ff8c00" }} />{active.dots ? "Medium" : "35%"}</li><li><i style={{ background: "#e10600" }} />{active.dots ? "High severity" : "60% or more"}</li>{active.fire && <li><i style={{ background: "#2d140f" }} />Already affected</li>}</>}{view === "stage2" && active.fire && active.lines && <li>Fire is shown as if no line is built</li>}{active.risk && <li><i style={{ background: "#c22800" }} />Darker: higher risk</li>}</ul>
      </section>
      <aside key={view} aria-live="off">{r ? <>
        {tab === "stage1" && <><Stage1 r={r} />{site === "satellite" && setup.vision && <Detect onPlace={setPhoto} waiting={!!photo} />}</>}
        {tab === "stage2" && <><Decision key={r.run_id} r={r} /><Verify r={r} /><Stage2 r={r} minute={minute} /></>}
        {tab === "data" && <><Conditions r={r} /><Models r={r} setup={setup} /></>}
        {tab === "mind" && <Mind r={r} go={setTab} />}</> : <p className="empty">{busy ? "Results will appear here." : "Run the simulation to see results."}</p>}</aside>
    </main>
  </>;
}
