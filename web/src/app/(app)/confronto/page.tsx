"use client";

import { X } from "lucide-react";
import Link from "next/link";
import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { useTranslations } from "next-intl";
import { Suspense } from "react";

import { AddToShortlist } from "@/components/add-to-shortlist";
import { Legend } from "@/components/legend";
import { useSession } from "@/components/session";
import { Avatar } from "@/components/ui/avatar";
import { Button } from "@/components/ui/button";
import { HelpTip } from "@/components/ui/help-tip";
import { NotAvailable } from "@/components/ui/not-available";
import { PercentileChip } from "@/components/ui/percentile";
import { ReliabilityBadge } from "@/components/ui/reliability-badge";
import { ScoreCell } from "@/components/ui/score";
import { Skeleton } from "@/components/ui/skeleton";
import { api, LENSES } from "@/lib/api";
import { fmtAge, fmtLevel, fmtNumber } from "@/lib/format";
import { useApi } from "@/lib/use-api";

function Compare() {
  const t = useTranslations("compare");
  const tc = useTranslations("col");
  const { config } = useSession();
  const params = useSearchParams();
  const router = useRouter();
  const path = usePathname();
  const ids = params.getAll("ids").map(Number).filter(Number.isFinite).slice(0, 4);
  const key = ids.join(",");
  const { data, loading } = useApi(async () => {
    if (ids.length < 2) return [];
    return (await api.GET("/api/compare", { params: { query: { ids } } })).data ?? [];
  }, [key]);

  if (ids.length < 2) return <p className="rounded-lg border border-dashed border-border bg-surface p-6 text-muted">{t("empty")}</p>;
  if (loading && !data) return <Skeleton className="h-96 w-full" />;
  const details = data ?? [];
  const codes = [...new Set(details.flatMap((d) => Object.keys(d.metrics)))];
  const metrics = config.metrics.filter((m) => codes.includes(m.code));
  const remove = (id: number) => router.replace(`${path}?${ids.filter((x) => x !== id).map((x) => `ids=${x}`).join("&")}`);

  return (
    <div className="space-y-4">
      <Legend />
      <div className="overflow-x-auto rounded-lg border border-border bg-surface">
        <table className="w-full min-w-[640px] text-sm">
          <caption className="sr-only">{t("title")}</caption>
          <thead>
            <tr className="border-b border-border">
              <th scope="col" className="w-48 px-3 py-3"><span className="sr-only">—</span></th>
              {details.map((d) => (
                <th key={d.row.player_id} scope="col" className="px-3 py-3 text-left align-top">
                  <div className="flex items-start gap-2">
                    <Avatar name={d.row.name} size={36} />
                    <div className="min-w-0">
                      <Link href={`/giocatori/${d.row.player_id}`} className="font-semibold hover:underline">{d.row.name}</Link>
                      <p className="text-xs font-normal text-muted">
                        {fmtAge(d.row.age)} · {d.row.team_name} · {d.row.season_label}
                      </p>
                    </div>
                    <Button variant="ghost" size="icon" aria-label={`${t("remove")}: ${d.row.name}`} onClick={() => remove(d.row.player_id)}>
                      <X aria-hidden className="h-4 w-4" />
                    </Button>
                  </div>
                  <div className="mt-2"><AddToShortlist playerId={d.row.player_id} name={d.row.name} compact /></div>
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            <tr className="border-b border-border">
              <th scope="row" className="px-3 py-2 text-left font-medium">{tc("level")}</th>
              {details.map((d) => (
                <td key={d.row.player_id} className="px-3 py-2 tabular-nums">
                  {fmtLevel(d.row.level) ?? <NotAvailable />} <ReliabilityBadge level={d.row.reliability} />
                </td>
              ))}
            </tr>
            <tr className="border-b border-border">
              <th scope="row" className="px-3 py-2 text-left font-medium">{tc("talent")}</th>
              {details.map((d) => (
                <td key={d.row.player_id} className="px-3 py-2">{d.row.talent_index != null ? <PercentileChip value={d.row.talent_index} /> : <NotAvailable />}</td>
              ))}
            </tr>
            {LENSES.map((code) => {
              const goal = config.goals.find((g) => g.code === code);
              return (
                <tr key={code} className="border-b border-border">
                  <th scope="row" className="px-3 py-2 text-left font-medium">
                    <span className="inline-flex items-center gap-1">
                      {goal?.letter} · {goal?.name_it}
                      {goal && <HelpTip term={goal.name_it} description={goal.measures_it} howToRead={goal.when_to_trust_it} />}
                    </span>
                  </th>
                  {details.map((d) => (
                    <td key={d.row.player_id} className="px-3 py-2">
                      <span className="flex items-center gap-2">
                        <ScoreCell lens={d.row.lenses[code]} />
                        <ReliabilityBadge level={d.row.lenses[code].score != null ? d.row.lenses[code].reliability : null} />
                      </span>
                    </td>
                  ))}
                </tr>
              );
            })}
            <tr className="border-b border-border">
              <th scope="row" className="px-3 py-2 text-left font-medium">{tc("minutes")}</th>
              {details.map((d) => (
                <td key={d.row.player_id} className="px-3 py-2 tabular-nums">{fmtNumber(d.row.minutes) ?? "—"}</td>
              ))}
            </tr>
            {metrics.map((m) => (
              <tr key={m.code} className="border-b border-border last:border-0">
                <th scope="row" className="px-3 py-2 text-left font-medium">
                  <span className="inline-flex items-center gap-1">
                    {m.name_it}
                    <HelpTip term={m.name_it} description={m.description_it} howToRead={m.how_to_read_it} formula={m.formula_it} />
                  </span>
                </th>
                {details.map((d) => {
                  const v = d.metrics[m.code];
                  return (
                    <td key={d.row.player_id} className="px-3 py-2">
                      {v ? (
                        <span className="inline-flex items-center gap-2">
                          <PercentileChip value={v.pct} />
                          <span className="text-xs text-muted tabular-nums">{fmtNumber(v.est, 2)}</span>
                        </span>
                      ) : (
                        <NotAvailable />
                      )}
                    </td>
                  );
                })}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}

export default function ComparePage() {
  const t = useTranslations("compare");
  return (
    <div className="space-y-4">
      <h1 className="text-2xl font-bold">{t("title")}</h1>
      <Suspense>
        <Compare />
      </Suspense>
    </div>
  );
}
