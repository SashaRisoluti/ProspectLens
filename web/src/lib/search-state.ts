/** Stato della ricerca nell'URL: lente, pesi e filtri. Così un link è condivisibile e
 * salvabile. Le chiavi sono le stesse dei parametri di GET /api/search. */

export type Goal = "growth" | "impact" | "longevity" | "jump" | "custom";

export interface SearchState {
  goal: Goal;
  w_growth: number;
  w_impact: number;
  w_longevity: number;
  season?: string;
  macro: string[];
  position: string[];
  age_min?: number;
  age_max?: number;
  competition_id: number[];
  competition_level: number[];
  min_minutes: number;
  min_reliability: "low" | "medium" | "high";
  eu?: boolean;
  nationality?: string;
  q?: string;
  sort: string;
  order: "asc" | "desc";
  page: number;
}

const GOALS: Goal[] = ["growth", "impact", "longevity", "jump", "custom"];
const RELS = ["low", "medium", "high"] as const;

const num = (v: string | null): number | undefined => {
  if (v == null || v === "") return undefined;
  const n = Number(v);
  return Number.isFinite(n) ? n : undefined;
};

export function parseSearch(p: URLSearchParams): SearchState {
  const goal = GOALS.find((g) => g === p.get("goal")) ?? "growth";
  const rel = RELS.find((r) => r === p.get("min_reliability")) ?? "low";
  const eu = p.get("eu");
  return {
    goal,
    w_growth: num(p.get("w_growth")) ?? 34,
    w_impact: num(p.get("w_impact")) ?? 33,
    w_longevity: num(p.get("w_longevity")) ?? 33,
    season: p.get("season") || undefined,
    macro: p.getAll("macro"),
    position: p.getAll("position"),
    age_min: num(p.get("age_min")),
    age_max: num(p.get("age_max")),
    competition_id: p.getAll("competition_id").map(Number).filter(Number.isFinite),
    competition_level: p.getAll("competition_level").map(Number).filter(Number.isFinite),
    min_minutes: num(p.get("min_minutes")) ?? 0,
    min_reliability: rel,
    eu: eu === "true" ? true : eu === "false" ? false : undefined,
    nationality: p.get("nationality") || undefined,
    q: p.get("q") || undefined,
    sort: p.get("sort") || "score",
    order: p.get("order") === "asc" ? "asc" : "desc",
    page: Math.max(1, num(p.get("page")) ?? 1),
  };
}

/** Solo i valori diversi dal default, in ordine stabile: URL corti e leggibili. */
export function toQuery(s: SearchState): URLSearchParams {
  const q = new URLSearchParams();
  q.set("goal", s.goal);
  if (s.goal === "custom") {
    q.set("w_growth", String(s.w_growth));
    q.set("w_impact", String(s.w_impact));
    q.set("w_longevity", String(s.w_longevity));
  }
  if (s.season) q.set("season", s.season);
  s.macro.forEach((v) => q.append("macro", v));
  s.position.forEach((v) => q.append("position", v));
  if (s.age_min != null) q.set("age_min", String(s.age_min));
  if (s.age_max != null) q.set("age_max", String(s.age_max));
  s.competition_id.forEach((v) => q.append("competition_id", String(v)));
  s.competition_level.forEach((v) => q.append("competition_level", String(v)));
  if (s.min_minutes) q.set("min_minutes", String(s.min_minutes));
  if (s.min_reliability !== "low") q.set("min_reliability", s.min_reliability);
  if (s.eu != null) q.set("eu", String(s.eu));
  if (s.nationality) q.set("nationality", s.nationality);
  if (s.q) q.set("q", s.q);
  if (s.sort !== "score") q.set("sort", s.sort);
  if (s.order !== "desc") q.set("order", s.order);
  if (s.page > 1) q.set("page", String(s.page));
  return q;
}

/** Pesi della lente personalizzata: cambiandone uno, gli altri si adattano in proporzione
 * così la somma resta 100. */
export function rebalance(
  w: { growth: number; impact: number; longevity: number },
  key: "growth" | "impact" | "longevity",
  value: number,
): { growth: number; impact: number; longevity: number } {
  const v = Math.max(0, Math.min(100, Math.round(value)));
  const others = (["growth", "impact", "longevity"] as const).filter((k) => k !== key);
  const rest = others.reduce((s, k) => s + w[k], 0);
  const left = 100 - v;
  const out = { ...w, [key]: v };
  if (rest === 0) {
    out[others[0]] = Math.ceil(left / 2);
    out[others[1]] = Math.floor(left / 2);
  } else {
    out[others[0]] = Math.round((w[others[0]] / rest) * left);
    out[others[1]] = left - out[others[0]];
  }
  return out;
}

/** Parametri di una ricerca salvata: lente, pesi e filtri, senza ordinamento né pagina. */
export function toParams(s: SearchState): Record<string, unknown> {
  const p: Record<string, unknown> = { goal: s.goal };
  if (s.goal === "custom") Object.assign(p, { w_growth: s.w_growth, w_impact: s.w_impact, w_longevity: s.w_longevity });
  if (s.season) p.season = s.season;
  if (s.macro.length) p.macro = s.macro;
  if (s.position.length) p.position = s.position;
  if (s.age_min != null) p.age_min = s.age_min;
  if (s.age_max != null) p.age_max = s.age_max;
  if (s.competition_id.length) p.competition_id = s.competition_id;
  if (s.competition_level.length) p.competition_level = s.competition_level;
  if (s.min_minutes) p.min_minutes = s.min_minutes;
  if (s.min_reliability !== "low") p.min_reliability = s.min_reliability;
  if (s.eu != null) p.eu = s.eu;
  if (s.nationality) p.nationality = s.nationality;
  if (s.q) p.q = s.q;
  return p;
}

/** Query string per riaprire una ricerca salvata nella pagina dei risultati. */
export function paramsToQuery(params: Record<string, unknown>): string {
  const q = new URLSearchParams();
  for (const [k, v] of Object.entries(params)) {
    if (v == null) continue;
    if (Array.isArray(v)) v.forEach((x) => q.append(k, String(x)));
    else q.set(k, String(v));
  }
  return q.toString();
}
