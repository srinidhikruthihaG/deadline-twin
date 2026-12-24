export type LL = [number, number];
export interface Pt { cell: string; row: number; col: number; lat: number; lon: number }
export interface Crew { crew: string; count: number; start: string; first: string; arrive_min: number; finish_min: number; slack_min: number; rests: number; route: LL[] }
export interface Line { name: string; path: LL[]; length_m: number; built: number; ahead_m: number; feasible: boolean; slack_min: number; ready_min: number; burnt_ha: number; saved_ha: number; crews: Crew[] }
export interface Ring { point: string; lat: number | null; lon: number | null; arrival_min: number | null; probability: number | null }
export interface Level { level: number; name: string; status: "pass" | "warning" | "fail"; text: string }
export interface Result {
  run_id: string; site: "satellite" | "mission"; title: string; build_rate: number;
  conditions: { name: string; value: number | string; unit: string; source: string }[]; weather: Record<string, number>;
  info: null | { cutoff_step: number; wind_shift: boolean; wind_turn_deg: number; packets: Record<string, { received: number; rejected: number; late: number; conflicting: number }> };
  stage1: { ignition: Pt & { risk: number; density: number; dryness: number }; weather_probability: number; risk: string; top: (Pt & { risk: number; density: number; dryness: number })[]; ring: Ring[]; trees: [number, number, number][]; burnt_within_1km_pct: Record<string, number>; alert: { level: string; text: string; measures: string[] } };
  stage2: { prob: string[]; active: string[]; median: string; affected_ha: number[]; direction: null | { bearing_deg: number; compass: string; half_angle_deg: number; reach_m: number; beam: LL[]; path: (Pt & { minute: number; distance_m: number; burnt_ha: number })[] }; arrivals: (Pt & { arrival_min: number; earliest_min: number; probability: number })[] };
  nothing: { burnt_ha: number; worst_ha: number }; lines: Line[]; reignition: (Pt & { score: number; heat: number | null; reason: string })[];
  verification: { levels: Level[]; verified: boolean; failed: string[] };
  decision: { action: string; status: string; line: string | null; text: string; confidence: string; confidence_pct: number; reasons: string[]; alternative: null | { line: string; text: string }; sensitivity: { change: string; best: string; holds: boolean; saved_ha: number }[]; saved_ha: number };
  ml: { name: string; input: string; output: string }[];
}
export interface SiteInfo { lat: LL; lon: LL; density: string; intensity: string; burnable: string }
export interface Setup { sites: Record<string, SiteInfo>; scenarios: string[]; checkpoints: number[]; metrics: any; season: { rose: Record<string, number[]> }; severity: Record<string, number>; vision: boolean }
export const bytes = (s: string) => Uint8Array.from(atob(s), c => c.charCodeAt(0));
export async function call<T>(url: string, body?: unknown): Promise<T> {
  const r = await fetch(url, body === undefined ? undefined : body instanceof Blob ? { method: "POST", body } : { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });
  if (!r.ok) { const e = await r.json().catch(() => null); throw new Error(typeof e?.detail === "string" ? e.detail : e?.detail?.[0]?.msg ? `Check your values: ${e.detail[0].loc?.at(-1)} – ${e.detail[0].msg}` : `The server answered with error ${r.status}.`); }
  return r.json();
}
