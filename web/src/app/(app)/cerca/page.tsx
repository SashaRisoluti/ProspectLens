"use client";

import { ArrowDown, ArrowUp, ChevronDown, SearchX } from "lucide-react";
import Link from "next/link";
import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { useTranslations } from "next-intl";
import { Suspense, useMemo, type ReactNode } from "react";

import { AddToShortlist } from "@/components/add-to-shortlist";
import { Legend } from "@/components/legend";
import { useSession } from "@/components/session";
import { Avatar } from "@/components/ui/avatar";
import { Button } from "@/components/ui/button";
import { Field, Input, Select } from "@/components/ui/field";
import { HelpTip } from "@/components/ui/help-tip";
import { NotAvailable } from "@/components/ui/not-available";
import { PercentileChip } from "@/components/ui/percentile";
import { ReliabilityBadge } from "@/components/ui/reliability-badge";
import { ScoreCell } from "@/components/ui/score";
import { Skeleton } from "@/components/ui/skeleton";
import { api, type PlayerRow } from "@/lib/api";
import { fmtAge, fmtLevel, fmtNumber } from "@/lib/format";
import { parseSearch, toQuery, type SearchState } from "@/lib/search-state";
import { useApi } from "@/lib/use-api";
import { cn } from "@/lib/utils";

const PAGE_SIZE = 25;

function useSearchState(): [SearchState, (patch: Partial<SearchState>) => void] {
  const params = useSearchParams();
  const router = useRouter();
  const path = usePathname();
  const state = useMemo(() => parseSearch(new URLSearchParams(params.toString())), [params]);
  const update = (patch: Partial<SearchState>) => {
    const next = { ...state, page: 1, ...patch };
    router.replace(`${path}?${toQuery(next).toString()}`, { scroll: false });
  };
  return [state, update];
}

function Filters({ s, set }: { s: SearchState; set: (p: Partial<SearchState>) => void }) {
  const t = useTranslations("search");
  const tr = useTranslations("rel");
  const th = useTranslations("home");
  const { config } = useSession();
  const role = s.position[0] ?? (s.macro[0] ? `macro:${s.macro[0]}` : "");
  const defaultAge = config.age.max_search_age_by_goal[s.goal] ?? config.age.max_search_age;
  const competition = s.competition_id[0] ? `id:${s.competition_id[0]}` : s.competition_level[0] ? `lvl:${s.competition_level[0]}` : "";
  const levels = [...new Set(config.competitions.map((c) => c.level))];
  const levelName = (lvl: number) => config.competitions.find((c) => c.level === lvl)?.name ?? String(lvl);

  return (
    <section aria-label={t("filters")} className="space-y-3 rounded-lg border border-border bg-surface p-4">
      <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-5">
        <Field label={t("lens")} htmlFor="f-goal">
          <Select id="f-goal" value={s.goal} onChange={(e) => set({ goal: e.target.value as SearchState["goal"], sort: "score" })}>
            {config.goals.map((g) => (
              <option key={g.code} value={g.code}>
                {g.letter} · {g.name_it}
              </option>
            ))}
            <option value="custom">{th("custom_title")}</option>
          </Select>
        </Field>
        <Field label={t("role")} htmlFor="f-role">
          <Select
            id="f-role"
            value={role}
            onChange={(e) => {
              const v = e.target.value;
              set(v.startsWith("macro:") ? { macro: [v.slice(6)], position: [] } : { macro: [], position: v ? [v] : [] });
            }}
          >
            <option value="">{t("any")}</option>
            {config.roles.macro.map((m) => (
              <optgroup key={m.code} label={m.name_it}>
                <option value={`macro:${m.code}`}>{m.name_it} (tutti)</option>
                {config.roles.specific
                  .filter((r) => r.macro === m.code && r.code !== m.code && config.positions.includes(r.code))
                  .map((r) => (
                    <option key={r.code} value={r.code}>
                      {r.name_it}
                    </option>
                  ))}
              </optgroup>
            ))}
          </Select>
        </Field>
        <Field label={t("age_max")} htmlFor="f-age">
          <Input
            id="f-age"
            type="number"
            min={15}
            max={40}
            placeholder={String(defaultAge)}
            value={s.age_max ?? ""}
            onChange={(e) => set({ age_max: e.target.value ? Number(e.target.value) : undefined })}
          />
        </Field>
        <Field label={t("competition")} htmlFor="f-comp">
          <Select
            id="f-comp"
            value={competition}
            onChange={(e) => {
              const [kind, v] = e.target.value.split(":");
              set({
                competition_id: kind === "id" ? [Number(v)] : [],
                competition_level: kind === "lvl" ? [Number(v)] : [],
              });
            }}
          >
            <option value="">{t("any")}</option>
            {levels.map((lvl) => (
              <optgroup key={lvl} label={levelName(lvl)}>
                <option value={`lvl:${lvl}`}>{levelName(lvl)} (tutti i gironi)</option>
                {config.competitions
                  .filter((c) => c.level === lvl && c.group_code)
                  .map((c) => (
                    <option key={c.id} value={`id:${c.id}`}>
                      {c.name} · girone {c.group_code}
                    </option>
                  ))}
              </optgroup>
            ))}
          </Select>
        </Field>
        <Field label={t("season")} htmlFor="f-season">
          <Select id="f-season" value={s.season ?? ""} onChange={(e) => set({ season: e.target.value || undefined })}>
            {config.seasons.map((season, i) => (
              <option key={season} value={i === 0 ? "" : season}>
                {season}
              </option>
            ))}
          </Select>
        </Field>
      </div>
      <details className="group" open={Boolean(s.min_minutes || s.min_reliability !== "low" || s.eu != null || s.nationality || s.q || s.age_min)}>
        <summary className="inline-flex cursor-pointer items-center gap-1 text-sm font-medium text-muted">
          <ChevronDown aria-hidden className="h-4 w-4 transition-transform group-open:rotate-180" />
          {t("advanced")}
        </summary>
        <div className="mt-3 grid gap-3 sm:grid-cols-2 lg:grid-cols-6">
          <Field label={t("name")} htmlFor="f-q">
            <Input id="f-q" type="search" placeholder={t("name_placeholder")} defaultValue={s.q ?? ""} onBlur={(e) => set({ q: e.target.value || undefined })} onKeyDown={(e) => e.key === "Enter" && set({ q: e.currentTarget.value || undefined })} />
          </Field>
          <Field label={t("age_min")} htmlFor="f-age-min">
            <Input id="f-age-min" type="number" min={15} max={40} value={s.age_min ?? ""} onChange={(e) => set({ age_min: e.target.value ? Number(e.target.value) : undefined })} />
          </Field>
          <Field label={t("min_minutes")} htmlFor="f-min">
            <Input id="f-min" type="number" min={0} step={90} value={s.min_minutes || ""} placeholder="0" onChange={(e) => set({ min_minutes: Number(e.target.value) || 0 })} />
          </Field>
          <Field label={t("min_reliability")} htmlFor="f-rel">
            <Select id="f-rel" value={s.min_reliability} onChange={(e) => set({ min_reliability: e.target.value as SearchState["min_reliability"] })}>
              {(["low", "medium", "high"] as const).map((r) => (
                <option key={r} value={r}>
                  {tr(r)}
                </option>
              ))}
            </Select>
          </Field>
          <Field label={t("eu")} htmlFor="f-eu">
            <Select id="f-eu" value={s.eu == null ? "" : String(s.eu)} onChange={(e) => set({ eu: e.target.value === "" ? undefined : e.target.value === "true" })}>
              <option value="">{t("any")}</option>
              <option value="true">{t("eu_yes")}</option>
              <option value="false">{t("eu_no")}</option>
            </Select>
          </Field>
          <Field label={t("nationality")} htmlFor="f-nat">
            <Input id="f-nat" maxLength={2} defaultValue={s.nationality ?? ""} onBlur={(e) => set({ nationality: e.target.value.toUpperCase() || undefined })} />
          </Field>
        </div>
      </details>
      <Button variant="ghost" size="sm" onClick={() => set({ ...parseSearch(new URLSearchParams()), goal: s.goal, w_growth: s.w_growth, w_impact: s.w_impact, w_longevity: s.w_longevity })}>
        {t("reset")}
      </Button>
    </section>
  );
}

function SortHeader({ column, label, s, set, help }: { column: string; label: string; s: SearchState; set: (p: Partial<SearchState>) => void; help?: ReactNode }) {
  const t = useTranslations("search");
  const active = s.sort === column;
  const Icon = s.order === "asc" ? ArrowUp : ArrowDown;
  return (
    <th scope="col" aria-sort={active ? (s.order === "asc" ? "ascending" : "descending") : "none"} className="px-3 py-2 text-left font-medium">
      <span className="inline-flex items-center gap-1">
        <button
          type="button"
          aria-label={t("sort_by", { column: label })}
          className="inline-flex items-center gap-1 hover:text-fg"
          onClick={() => set({ sort: column, order: active && s.order === "desc" ? "asc" : "desc", page: 1 })}
        >
          {label}
          {active && <Icon aria-hidden className="h-3.5 w-3.5" />}
        </button>
        {help}
      </span>
    </th>
  );
}

function Results({ s, set }: { s: SearchState; set: (p: Partial<SearchState>) => void }) {
  const t = useTranslations("search");
  const tc = useTranslations("col");
  const th = useTranslations("home");
  const tcm = useTranslations("common");
  const { config } = useSession();
  const query = toQuery(s);
  query.set("page_size", String(PAGE_SIZE));
  const key = query.toString();
  const { data, error, loading, reload } = useApi(async () => {
    const r = await api.GET("/api/search", { params: { query: Object.fromEntries(new URLSearchParams(key)) as never }, querySerializer: () => key });
    if (r.error) throw r.error;
    return r.data;
  }, [key]);
  const goal = config.goals.find((g) => g.code === s.goal);
  const role = (code: string) => config.roles.specific.find((r) => r.code === code)?.name_it ?? config.roles.macro.find((r) => r.code === code)?.name_it ?? code;
  const lensName = goal?.name_it ?? th("custom_title");
  const glossary = (name: string) => config.glossary.find((g) => g.name_it === name);

  if (error) {
    return (
      <div role="alert" className="rounded-lg border border-border bg-surface p-6 text-center">
        <p>{t("error")}</p>
        <Button className="mt-3" onClick={reload}>
          {tcm("retry")}
        </Button>
      </div>
    );
  }
  const pages = data ? Math.max(1, Math.ceil(data.total / PAGE_SIZE)) : 1;
  const level = glossary("Livello");
  const talent = glossary("Indice talento");
  const promotion = glossary("Salto di categoria");

  return (
    <section aria-labelledby="results-title" className="space-y-3">
      <div className="flex flex-wrap items-baseline justify-between gap-2">
        <h1 id="results-title" className="text-xl font-semibold">
          {t("title")} · {lensName}
          {data && <span className="ml-2 text-base font-normal text-muted">{t("count", { total: data.total })} · {data.season_label}</span>}
        </h1>
        {s.goal === "custom" && <p className="text-sm text-muted">{t("weights_text", { growth: s.w_growth, impact: s.w_impact, longevity: s.w_longevity })}</p>}
      </div>
      <Legend />
      {loading && !data ? (
        <div className="space-y-2" aria-busy="true" aria-label={tcm("loading")}>
          {Array.from({ length: 8 }, (_, i) => (
            <Skeleton key={i} className="h-12 w-full" />
          ))}
        </div>
      ) : data && data.items.length === 0 ? (
        <div className="flex flex-col items-center gap-2 rounded-lg border border-dashed border-border bg-surface p-10 text-center">
          <SearchX aria-hidden className="h-8 w-8 text-muted" />
          <p className="font-semibold">{t("empty_title")}</p>
          <p className="text-sm text-muted">{t("empty_hint")}</p>
        </div>
      ) : (
        data && (
          <div className={cn("overflow-x-auto rounded-lg border border-border bg-surface", loading && "opacity-60")}>
            <table className="w-full min-w-[1000px] text-sm">
              <caption className="sr-only">{t("title")}</caption>
              <thead className="border-b border-border bg-surface-2 text-xs text-muted">
                <tr>
                  <SortHeader column="name" label={tc("name")} s={s} set={set} />
                  <SortHeader column="age" label={tc("age")} s={s} set={set} />
                  <th scope="col" className="px-3 py-2 text-left font-medium">{tc("team")}</th>
                  <SortHeader column="minutes" label={tc("minutes")} s={s} set={set} />
                  <SortHeader column="level" label={tc("level")} s={s} set={set} help={level && <HelpTip term={level.name_it} description={level.description_it} />} />
                  <SortHeader column="talent_index" label={tc("talent")} s={s} set={set} help={talent && <HelpTip term={talent.name_it} description={talent.description_it} />} />
                  <SortHeader column="promotion" label={tc("promotion")} s={s} set={set} help={promotion && <HelpTip term={promotion.name_it} description={promotion.description_it} />} />
                  <SortHeader
                    column="score"
                    label={`${tc("score")} ${goal?.letter ?? ""}`.trim()}
                    s={s}
                    set={set}
                    help={goal && <HelpTip term={goal.name_it} description={goal.measures_it} howToRead={goal.when_to_trust_it} />}
                  />
                  <th scope="col" className="px-3 py-2 text-left font-medium">{tc("reliability")}</th>
                  <th scope="col" className="px-3 py-2 text-left font-medium"><span className="sr-only">{tc("actions")}</span></th>
                </tr>
              </thead>
              <tbody>
                {data.items.map((p: PlayerRow) => {
                  const lens = s.goal === "custom" ? null : p.lenses[s.goal];
                  return (
                    <tr key={`${p.player_id}-${p.season_id}`} className="border-b border-border last:border-0 hover:bg-surface-2">
                      <td className="px-3 py-[var(--row-py)]">
                        <span className="flex items-center gap-2">
                          <Avatar name={p.name} size={32} />
                          <span>
                            <Link href={`/giocatori/${p.player_id}`} className="font-medium hover:underline">
                              {p.name}
                            </Link>
                            <span className="block text-xs text-muted">
                              {role(p.position)} · {p.nationalities.join(", ") || "—"}
                            </span>
                          </span>
                        </span>
                      </td>
                      <td className="px-3 py-[var(--row-py)] tabular-nums">{fmtAge(p.age) ?? <NotAvailable />}</td>
                      <td className="px-3 py-[var(--row-py)]">
                        {p.team_name}
                        <span className="block text-xs text-muted">
                          {p.competition_name}
                          {p.group_code ? ` · ${p.group_code}` : ""}
                        </span>
                      </td>
                      <td className="px-3 py-[var(--row-py)] tabular-nums">{fmtNumber(p.minutes) ?? "—"}</td>
                      <td className="px-3 py-[var(--row-py)] tabular-nums">{fmtLevel(p.level) ?? <NotAvailable />}</td>
                      <td className="px-3 py-[var(--row-py)]">{p.talent_index != null ? <PercentileChip value={p.talent_index} /> : <NotAvailable />}</td>
                      <td className="px-3 py-[var(--row-py)] tabular-nums">
                        {p.promotion_prob != null ? `${fmtNumber(p.promotion_prob * 100)}%` : <NotAvailable />}
                      </td>
                      <td className="px-3 py-[var(--row-py)]">
                        {lens ? <ScoreCell lens={lens} /> : p.score != null ? <PercentileChip value={p.score} /> : <NotAvailable status="insufficient_history" />}
                      </td>
                      <td className="px-3 py-[var(--row-py)]">
                        <ReliabilityBadge level={lens ? lens.reliability : p.reliability} />
                      </td>
                      <td className="px-3 py-[var(--row-py)] text-right">
                        <AddToShortlist playerId={p.player_id} name={p.name} compact />
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        )
      )}
      {data && data.total > PAGE_SIZE && (
        <nav aria-label="Pagine" className="flex items-center justify-between text-sm">
          <Button size="sm" disabled={s.page <= 1} onClick={() => set({ page: s.page - 1 })}>
            {t("prev")}
          </Button>
          <span className="text-muted">{t("page", { page: s.page, pages })}</span>
          <Button size="sm" disabled={s.page >= pages} onClick={() => set({ page: s.page + 1 })}>
            {t("next")}
          </Button>
        </nav>
      )}
    </section>
  );
}

function SearchPage() {
  const [s, set] = useSearchState();
  return (
    <div className="space-y-4">
      <Filters s={s} set={set} />
      <Results s={s} set={set} />
    </div>
  );
}

export default function Page() {
  return (
    <Suspense>
      <SearchPage />
    </Suspense>
  );
}
