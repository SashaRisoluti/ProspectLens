"use client";

import { FileDown, GitCompareArrows, Trash2 } from "lucide-react";
import Link from "next/link";
import { useParams } from "next/navigation";
import { useTranslations } from "next-intl";
import { useState } from "react";

import { AddToShortlist } from "@/components/add-to-shortlist";
import { JumpTrend, LensTrend, MetricRadar, PercentileBars, type MetricPoint } from "@/components/charts";
import { Legend } from "@/components/legend";
import { useSession } from "@/components/session";
import { Avatar } from "@/components/ui/avatar";
import { Button } from "@/components/ui/button";
import { Field, Select } from "@/components/ui/field";
import { HelpTip } from "@/components/ui/help-tip";
import { NotAvailable } from "@/components/ui/not-available";
import { PercentileChip } from "@/components/ui/percentile";
import { ReliabilityBadge } from "@/components/ui/reliability-badge";
import { ScoreCell } from "@/components/ui/score";
import { Skeleton } from "@/components/ui/skeleton";
import { api, LENSES, type LensCode, type SeasonDetail } from "@/lib/api";
import { fmtAge, fmtLevel, fmtNumber } from "@/lib/format";
import { useApi } from "@/lib/use-api";

const COMPONENT_KEYS: Record<LensCode, string[]> = {
  growth: ["promotion_prob", "team_rank", "growth_vs_expected", "context_jump", "seasons_used"],
  impact: ["adjusted_impact", "onoff_goal_diff_p90", "onoff_ppm", "decisive_points_p90", "rank_in_team"],
  longevity: ["seasons_above_threshold", "consistency", "availability", "seasons_observed"],
  jump: ["verdict", "delta", "talent_before", "talent_now", "seasons_since_jump", "minutes", "transfer_type"],
};

function LensCards({ season }: { season: SeasonDetail }) {
  const t = useTranslations("profile");
  const tc = useTranslations("comp");
  const { config } = useSession();
  const compName = (id: number) => {
    const c = config.competitions.find((x) => x.id === id);
    return c ? `${c.name}${c.group_code ? ` ${c.group_code}` : ""}` : "—";
  };
  return (
    <section aria-labelledby="lenses-title">
      <h2 id="lenses-title" className="text-lg font-semibold">
        {t("lenses")}
      </h2>
      <p className="text-sm text-muted">{t("lenses_how")}</p>
      <div className="mt-3 grid gap-3 md:grid-cols-2 xl:grid-cols-4">
        {LENSES.map((code) => {
          const goal = config.goals.find((g) => g.code === code);
          const lens = season.row.lenses[code];
          const comps = season.lens_components[code] ?? {};
          return (
            <article key={code} className="rounded-lg border border-border bg-surface p-4">
              <div className="flex items-center gap-2">
                <h3 className="font-semibold">
                  {goal?.letter} · {goal?.name_it}
                </h3>
                {goal && <HelpTip term={goal.name_it} description={goal.measures_it} howToRead={goal.when_to_trust_it} />}
              </div>
              <div className="mt-3 flex items-center justify-between">
                <ScoreCell lens={lens} />
                <ReliabilityBadge level={lens.score != null ? lens.reliability : null} />
              </div>
              {lens.score == null && typeof comps.reason === "string" && (
                <p className="mt-2 text-xs text-muted">{comps.reason}.</p>
              )}
              {code === "jump" && typeof comps.from_competition_id === "number" && (
                <p className="mt-2 text-xs text-muted">
                  {tc("jump_from_to", {
                    from: compName(comps.from_competition_id),
                    to: compName(comps.to_competition_id as number),
                    season: `${comps.jump_season}-${String(((comps.jump_season as number) + 1) % 100).padStart(2, "0")}`,
                  })}
                </p>
              )}
              {lens.score != null && (
                <dl className="mt-3 space-y-1 text-xs" aria-label={t("why")}>
                  {COMPONENT_KEYS[code]
                    .filter((k) => comps[k] != null)
                    .map((k) => (
                      <div key={k} className="flex justify-between gap-2">
                        <dt className="text-muted">{tc(k)}</dt>
                        <dd className="tabular-nums">
                          {k === "promotion_prob"
                            ? `${fmtNumber((comps[k] as number) * 100, 1)}%`
                            : k === "transfer_type"
                              ? tc(`transfer.${String(comps[k])}`)
                            : typeof comps[k] === "number"
                              ? fmtNumber(comps[k] as number, Number.isInteger(comps[k]) ? 0 : 2)
                              : String(comps[k])}
                        </dd>
                      </div>
                    ))}
                </dl>
              )}
            </article>
          );
        })}
      </div>
    </section>
  );
}

function Notes({ playerId }: { playerId: number }) {
  const t = useTranslations("profile");
  const { me } = useSession();
  const [body, setBody] = useState("");
  const notes = useApi(async () => (await api.GET("/api/players/{player_id}/notes", { params: { path: { player_id: playerId } } })).data ?? [], [playerId]);
  return (
    <section aria-labelledby="notes-title" className="rounded-lg border border-border bg-surface p-4">
      <h2 id="notes-title" className="font-semibold">
        {t("notes")}
      </h2>
      <form
        className="mt-3 flex flex-col gap-2"
        onSubmit={async (e) => {
          e.preventDefault();
          if (!body.trim()) return;
          await api.POST("/api/players/{player_id}/notes", { params: { path: { player_id: playerId } }, body: { body } });
          setBody("");
          notes.reload();
        }}
      >
        <label htmlFor="note" className="sr-only">
          {t("note_placeholder")}
        </label>
        <textarea id="note" value={body} onChange={(e) => setBody(e.target.value)} placeholder={t("note_placeholder")} rows={3} className="rounded-lg border border-border bg-surface p-2 text-sm" />
        <Button type="submit" variant="primary" size="sm" className="self-start" disabled={!body.trim()}>
          {t("note_add")}
        </Button>
      </form>
      <ul className="mt-4 space-y-3">
        {notes.data?.length === 0 && <li className="text-sm text-muted">{t("no_notes")}</li>}
        {notes.data?.map((n) => (
          <li key={n.id} className="border-t border-border pt-3 text-sm">
            <p className="whitespace-pre-wrap">{n.body}</p>
            <p className="mt-1 flex items-center gap-2 text-xs text-muted">
              {n.author_name ?? "—"} · {new Date(n.created_at).toLocaleDateString("it-IT")}
              {(n.author_id === me.id || me.role !== "scout") && (
                <button
                  type="button"
                  aria-label={t("note_delete")}
                  className="hover:text-danger"
                  onClick={async () => {
                    await api.DELETE("/api/notes/{note_id}", { params: { path: { note_id: n.id } } });
                    notes.reload();
                  }}
                >
                  <Trash2 aria-hidden className="h-3.5 w-3.5" />
                </button>
              )}
            </p>
          </li>
        ))}
      </ul>
    </section>
  );
}

export default function ProfilePage() {
  const t = useTranslations("profile");
  const ts = useTranslations("search");
  const { id } = useParams<{ id: string }>();
  const playerId = Number(id);
  const { config, metric } = useSession();
  const [seasonIdx, setSeasonIdx] = useState(0);
  const [trendLens, setTrendLens] = useState<LensCode>("growth");
  const { data, loading } = useApi(async () => (await api.GET("/api/players/{player_id}", { params: { path: { player_id: playerId } } })).data ?? null, [playerId]);

  if (loading) return <Skeleton className="h-96 w-full" />;
  if (!data) return <p role="alert">{t("not_found")}</p>;
  const season = data.seasons[seasonIdx];
  const roleName = config.roles.specific.find((r) => r.code === data.position)?.name_it ?? config.roles.macro.find((r) => r.code === data.position)?.name_it ?? data.position;

  const points: MetricPoint[] = season
    ? config.metrics
        .filter((m) => season.row.macro && m.roles.includes(season.row.macro))
        .map((m) => {
          const v = season.metrics[m.code];
          return { code: m.code, name: m.name_it, description: m.description_it, howToRead: m.how_to_read_it, formula: m.formula_it, pct: v?.pct ?? null, raw: v?.raw ?? null, est: v?.est ?? null };
        })
    : [];
  const used = season?.data_used ?? {};
  const source = t("source", {
    source: String(used.source ?? "—"),
    date: used.fetched_at ? new Date(String(used.fetched_at)).toLocaleDateString("it-IT") : "—",
    metrics: ((used.level_metrics as string[] | undefined) ?? []).map((c) => metric(c)?.name_it ?? c).join(", ") || "—",
  });
  const level = config.glossary.find((g) => g.name_it === "Livello");
  const talent = config.glossary.find((g) => g.name_it === "Indice talento");

  return (
    <div className="space-y-6">
      <header className="flex flex-wrap items-start gap-4">
        <Avatar name={data.name} size={64} />
        <div className="min-w-0 flex-1">
          <h1 className="text-2xl font-bold">{data.name}</h1>
          <p className="text-sm text-muted">
            {[
              roleName,
              season?.row.age != null ? t("age", { age: fmtAge(season.row.age) ?? "" }) : null,
              data.birth_date ? t("born", { date: new Date(data.birth_date).toLocaleDateString("it-IT") }) : null,
              data.nationalities.join(", ") || null,
              data.foot ? (["right", "left", "both"].includes(data.foot) ? t(`foot.${data.foot}`) : data.foot) : null,
              data.height_cm ? `${data.height_cm} cm` : null,
            ]
              .filter(Boolean)
              .join(" · ")}
          </p>
          {season && (
            <p className="text-sm">
              {season.row.team_name} · {season.row.competition_name}
              {season.row.group_code ? ` · girone ${season.row.group_code}` : ""}
            </p>
          )}
        </div>
        <div className="flex flex-wrap items-end gap-2">
          {data.seasons.length > 1 && (
            <Field label={t("season")} htmlFor="p-season">
              <Select id="p-season" value={seasonIdx} onChange={(e) => setSeasonIdx(Number(e.target.value))} className="w-32">
                {data.seasons.map((s, i) => (
                  <option key={s.row.season_id} value={i}>
                    {s.row.season_label}
                  </option>
                ))}
              </Select>
            </Field>
          )}
          <AddToShortlist playerId={data.player_id} name={data.name} />
          <a
            href={`/api/players/${data.player_id}/report.pdf${season ? `?season=${encodeURIComponent(season.row.season_label)}` : ""}`}
            download
            className="inline-flex h-10 items-center gap-1.5 rounded-lg border border-border bg-surface px-4 text-sm font-medium hover:bg-surface-2"
          >
            <FileDown aria-hidden className="h-4 w-4" />
            {t("pdf")}
          </a>
          <Link href={`/confronto?ids=${data.player_id}`} className="inline-flex h-10 items-center gap-1.5 rounded-lg border border-border bg-surface px-4 text-sm font-medium hover:bg-surface-2">
            <GitCompareArrows aria-hidden className="h-4 w-4" />
            {t("compare")}
          </Link>
        </div>
      </header>

      {!season ? (
        <p className="text-muted">{t("no_data")}</p>
      ) : (
        <>
          <section className="grid gap-3 sm:grid-cols-3">
            <div className="rounded-lg border border-border bg-surface p-4">
              <p className="flex items-center gap-1 text-sm text-muted">
                {t("level")} {level && <HelpTip term={level.name_it} description={level.description_it} />}
              </p>
              <p className="mt-1 text-2xl font-semibold tabular-nums">{fmtLevel(season.row.level) ?? <NotAvailable />}</p>
              <ReliabilityBadge level={season.row.reliability} />
            </div>
            <div className="rounded-lg border border-border bg-surface p-4">
              <p className="flex items-center gap-1 text-sm text-muted">
                {t("talent")} {talent && <HelpTip term={talent.name_it} description={talent.description_it} />}
              </p>
              <p className="mt-1">{season.row.talent_index != null ? <PercentileChip value={season.row.talent_index} className="text-xl" /> : <NotAvailable />}</p>
            </div>
            <div className="rounded-lg border border-border bg-surface p-4 text-sm">
              <p className="text-muted">{t("data_used")}</p>
              <p className="mt-1">{source}</p>
              <p className="mt-1 text-muted">{fmtNumber(season.row.minutes)} min</p>
            </div>
          </section>

          <LensCards season={season} />
          <Legend />

          <div className={points.filter((p) => p.pct != null).length >= 3 ? "grid gap-4 lg:grid-cols-2" : "grid gap-4"}>
            <MetricRadar points={points} />
            <PercentileBars points={points} source={source} />
          </div>

          {data.seasons.length > 1 && (
            <div className="space-y-2">
              <Field label={ts("lens")} htmlFor="p-trend">
                <Select id="p-trend" value={trendLens} onChange={(e) => setTrendLens(e.target.value as LensCode)} className="w-56">
                  {LENSES.map((c) => (
                    <option key={c} value={c}>
                      {config.goals.find((g) => g.code === c)?.name_it}
                    </option>
                  ))}
                </Select>
              </Field>
              <LensTrend
                lensName={config.goals.find((g) => g.code === trendLens)?.name_it ?? trendLens}
                points={[...data.seasons].reverse().map((s) => {
                  const l = s.row.lenses[trendLens];
                  return { season: s.row.season_label, score: l.score ?? null, band: l.ci_low != null && l.ci_high != null ? [l.ci_low, l.ci_high] : null };
                })}
              />
            </div>
          )}
        </>
      )}

      {Array.isArray(season?.lens_components.jump?.path) && (season.lens_components.jump.path as unknown[]).length >= 2 && (
        <JumpTrend path={season.lens_components.jump.path as { season_year: number; level: number | null; expected: number | null }[]} />
      )}

      <Notes playerId={data.player_id} />
    </div>
  );
}
