"use client";

import { useTranslations } from "next-intl";
import type { ReactNode } from "react";
import {
  Area,
  CartesianGrid,
  ComposedChart,
  Legend as ChartLegend,
  Line,
  PolarAngleAxis,
  PolarGrid,
  PolarRadiusAxis,
  Radar,
  RadarChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";

import { fmtNumber } from "@/lib/format";

import { HelpTip } from "./ui/help-tip";
import { NotAvailable } from "./ui/not-available";
import { PercentileChip } from "./ui/percentile";

/** Riquadro di un grafico: titolo, riga "come leggere", grafico. */
export function ChartCard({ title, how, children }: { title: string; how: string; children: ReactNode }) {
  return (
    <figure className="rounded-lg border border-border bg-surface p-4">
      <figcaption>
        <h3 className="font-semibold">{title}</h3>
        <p className="text-xs text-muted">{how}</p>
      </figcaption>
      <div className="mt-3">{children}</div>
    </figure>
  );
}

export interface MetricPoint {
  code: string;
  name: string;
  description: string;
  howToRead: string;
  formula: string;
  pct: number | null;
  raw: number | null;
  est: number | null;
}

export function MetricRadar({ points }: { points: MetricPoint[] }) {
  const t = useTranslations("charts");
  const data = points.filter((p) => p.pct != null).map((p) => ({ name: p.name, pct: p.pct, median: 50 }));
  if (data.length < 3) return null; // con meno di 3 assi un radar non si legge
  return (
    <ChartCard title={t("radar_title")} how={t("radar_how")}>
      <div className="h-72" role="img" aria-label={data.map((d) => `${d.name} ${fmtNumber(d.pct)}`).join(", ")}>
        <ResponsiveContainer>
          <RadarChart data={data} outerRadius="70%">
            <PolarGrid stroke="var(--border)" />
            <PolarAngleAxis dataKey="name" tick={{ fill: "var(--muted)", fontSize: 11 }} />
            <PolarRadiusAxis domain={[0, 100]} tick={false} axisLine={false} />
            <Radar name={t("median")} dataKey="median" stroke="var(--muted)" strokeDasharray="4 4" fill="none" isAnimationActive={false} />
            <Radar name={t("player")} dataKey="pct" stroke="var(--pct-4)" fill="var(--pct-3)" fillOpacity={0.35} />
            <ChartLegend wrapperStyle={{ fontSize: 12 }} />
            <Tooltip contentStyle={{ background: "var(--surface)", border: "1px solid var(--border)", color: "var(--fg)" }} />
          </RadarChart>
        </ResponsiveContainer>
      </div>
    </ChartCard>
  );
}

/** Barre dei percentili in HTML: leggibili da screen reader, con il ? per ogni metrica. */
export function PercentileBars({ points, source }: { points: MetricPoint[]; source: string }) {
  const t = useTranslations("charts");
  const tp = useTranslations("profile");
  return (
    <ChartCard title={t("bars_title")} how={t("bars_how")}>
      <table className="w-full text-sm">
        <thead className="text-xs text-muted">
          <tr>
            <th scope="col" className="py-1 text-left font-medium">{tp("metric")}</th>
            <th scope="col" className="py-1 text-left font-medium">{tp("pct")}</th>
            <th scope="col" className="py-1 text-right font-medium">{tp("raw")}</th>
            <th scope="col" className="py-1 text-right font-medium">{tp("est")}</th>
          </tr>
        </thead>
        <tbody>
          {points.map((p) => (
            <tr key={p.code} className="border-t border-border">
              <td className="py-2 pr-2">
                <span className="inline-flex items-center gap-1">
                  {p.name}
                  <HelpTip term={p.name} description={p.description} howToRead={p.howToRead} formula={p.formula} source={source} />
                </span>
              </td>
              <td className="w-1/2 py-2">
                {p.pct == null ? (
                  <NotAvailable />
                ) : (
                  <span className="flex items-center gap-2">
                    <span className="relative h-2 flex-1 rounded bg-surface-2">
                      <span className="absolute h-2 rounded bg-[var(--pct-4)]" style={{ width: `${p.pct}%` }} />
                    </span>
                    <PercentileChip value={p.pct} />
                  </span>
                )}
              </td>
              <td className="py-2 text-right tabular-nums">{fmtNumber(p.raw, 2) ?? "—"}</td>
              <td className="py-2 text-right tabular-nums">{fmtNumber(p.est, 2) ?? "—"}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </ChartCard>
  );
}

export interface TrendPoint {
  season: string;
  score: number | null;
  band: [number, number] | null;
}

export function LensTrend({ points, lensName }: { points: TrendPoint[]; lensName: string }) {
  const t = useTranslations("charts");
  if (points.filter((p) => p.score != null).length < 2) return null;
  return (
    <ChartCard title={`${t("trend_title")} · ${lensName}`} how={t("trend_how")}>
      <div className="h-64" role="img" aria-label={points.map((p) => `${p.season}: ${fmtNumber(p.score) ?? "—"}`).join(", ")}>
        <ResponsiveContainer>
          <ComposedChart data={points} margin={{ left: -16, right: 8 }}>
            <CartesianGrid stroke="var(--border)" vertical={false} />
            <XAxis dataKey="season" tick={{ fill: "var(--muted)", fontSize: 12 }} />
            <YAxis domain={[0, 100]} tick={{ fill: "var(--muted)", fontSize: 12 }} />
            <Area dataKey="band" name={t("band")} stroke="none" fill="var(--pct-2)" fillOpacity={0.6} connectNulls isAnimationActive={false} />
            <Line dataKey="score" name={lensName} stroke="var(--pct-4)" strokeWidth={2} dot connectNulls isAnimationActive={false} />
            <ChartLegend wrapperStyle={{ fontSize: 12 }} />
            <Tooltip contentStyle={{ background: "var(--surface)", border: "1px solid var(--border)", color: "var(--fg)" }} />
          </ComposedChart>
        </ResponsiveContainer>
      </div>
    </ChartCard>
  );
}

/** Lente D: Livello dopo il salto contro il Livello atteso mantenendo l'Indice talento. */
export function JumpTrend({ path }: { path: { season_year: number; level: number | null; expected: number | null }[] }) {
  const t = useTranslations("charts");
  const data = path.map((p) => ({ season: `${p.season_year}-${String((p.season_year + 1) % 100).padStart(2, "0")}`, level: p.level, expected: p.expected }));
  return (
    <ChartCard title={t("jump_title")} how={t("jump_how")}>
      <div className="h-64" role="img" aria-label={data.map((d) => `${d.season}: ${fmtNumber(d.level, 2) ?? "—"} / ${fmtNumber(d.expected, 2) ?? "—"}`).join(", ")}>
        <ResponsiveContainer>
          <ComposedChart data={data} margin={{ left: -8, right: 8 }}>
            <CartesianGrid stroke="var(--border)" vertical={false} />
            <XAxis dataKey="season" tick={{ fill: "var(--muted)", fontSize: 12 }} />
            <YAxis tick={{ fill: "var(--muted)", fontSize: 12 }} />
            <Line dataKey="expected" name={t("expected")} stroke="var(--muted)" strokeDasharray="5 4" dot={false} isAnimationActive={false} />
            <Line dataKey="level" name={t("level")} stroke="var(--pct-4)" strokeWidth={2} dot isAnimationActive={false} />
            <ChartLegend wrapperStyle={{ fontSize: 12 }} />
            <Tooltip contentStyle={{ background: "var(--surface)", border: "1px solid var(--border)", color: "var(--fg)" }} />
          </ComposedChart>
        </ResponsiveContainer>
      </div>
    </ChartCard>
  );
}
