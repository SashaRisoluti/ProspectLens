"use client";

import { ArrowRight, ArrowUpRight, Gauge, Shield, Sparkles, TrendingUp } from "lucide-react";
import Link from "next/link";
import { useTranslations } from "next-intl";
import { Slider } from "radix-ui";
import { useEffect, useState } from "react";

import { useSession } from "@/components/session";
import { useTour } from "@/components/tour";
import { HelpTip } from "@/components/ui/help-tip";
import type { Goal } from "@/lib/api";
import { rebalance } from "@/lib/search-state";

const ICONS = { growth: TrendingUp, impact: Gauge, longevity: Shield, jump: ArrowUpRight } as const;

function LensCard({ goal }: { goal: Goal }) {
  const t = useTranslations("home");
  const Icon = ICONS[goal.code as keyof typeof ICONS] ?? Sparkles;
  return (
    <article className="flex flex-col rounded-lg border border-border bg-surface p-5">
      <div className="flex items-center gap-2">
        <Icon aria-hidden className="h-5 w-5 text-accent" />
        <h2 className="text-lg font-semibold">
          {goal.letter} · {goal.name_it}
        </h2>
        <span data-tour="help">
          <HelpTip term={goal.name_it} description={goal.measures_it} howToRead={goal.when_to_trust_it} />
        </span>
      </div>
      <p className="mt-2 text-sm">{goal.tagline_it}</p>
      <dl className="mt-3 space-y-2 text-sm text-muted">
          <div>
            <dt className="font-medium text-fg">{t("measures")}</dt>
            <dd>{goal.measures_it}</dd>
          </div>
          <div>
            <dt className="font-medium text-fg">{t("not_measures")}</dt>
            <dd>{goal.not_measures_it}</dd>
          </div>
          <div>
            <dt className="font-medium text-fg">{t("trust")}</dt>
            <dd>{goal.when_to_trust_it}</dd>
          </div>
      </dl>
      <Link
        href={`/cerca?goal=${goal.code}`}
        className="mt-auto inline-flex items-center gap-1.5 self-start pt-4 text-sm font-semibold text-accent hover:underline"
      >
        {t("open")} <ArrowRight aria-hidden className="h-4 w-4" />
      </Link>
    </article>
  );
}

function CustomCard() {
  const t = useTranslations("home");
  const { config } = useSession();
  const [w, setW] = useState({ growth: 34, impact: 33, longevity: 33 });
  const name = (code: string) => config.goals.find((g) => g.code === code)?.name_it ?? code;
  const href = `/cerca?goal=custom&w_growth=${w.growth}&w_impact=${w.impact}&w_longevity=${w.longevity}`;
  return (
    <article className="flex flex-col rounded-lg border border-border bg-surface p-5">
      <div className="flex items-center gap-2">
        <Sparkles aria-hidden className="h-5 w-5 text-accent" />
        <h2 className="text-lg font-semibold">{t("custom_title")}</h2>
      </div>
      <p className="mt-2 text-sm">{t("custom_text")}</p>
      <div className="mt-4 space-y-4">
        {(["growth", "impact", "longevity"] as const).map((k) => (
          <div key={k}>
            <div className="flex justify-between text-sm">
              <span id={`w-${k}`}>{name(k)}</span>
              <span className="tabular-nums">{w[k]}%</span>
            </div>
            <Slider.Root
              className="relative mt-2 flex h-5 touch-none items-center"
              value={[w[k]]}
              max={100}
              step={5}
              onValueChange={([v]) => setW(rebalance(w, k, v))}
            >
              <Slider.Track className="relative h-1.5 grow rounded bg-surface-2">
                <Slider.Range className="absolute h-full rounded bg-accent" />
              </Slider.Track>
              <Slider.Thumb aria-labelledby={`w-${k}`} className="block h-5 w-5 rounded-full border-2 border-accent bg-surface" />
            </Slider.Root>
          </div>
        ))}
      </div>
      <Link href={href} className="mt-auto inline-flex items-center gap-1.5 self-start pt-4 text-sm font-semibold text-accent hover:underline">
        {t("open")} <ArrowRight aria-hidden className="h-4 w-4" />
      </Link>
    </article>
  );
}

const QUICK = [
  { key: "fullbacks_d", level: 4, position: "FB", query: "goal=growth&position=FB&age_max=21&competition_level=4" },
  { key: "promo_c", level: 3, position: null, query: "goal=growth&age_max=23&competition_level=3" },
  { key: "forwards_c", level: 3, position: null, query: "goal=growth&macro=FW&age_max=23&competition_level=3" },
  { key: "impact_b", level: 2, position: null, query: "goal=impact&competition_level=2&min_minutes=900" },
  { key: "steady_df", level: null, position: null, query: "goal=longevity&macro=DF&age_max=25" },
] as const;

export default function HomePage() {
  const t = useTranslations("home");
  const tq = useTranslations("quick");
  const { config, me } = useSession();
  const tour = useTour();
  const levels = new Set(config.competitions.map((c) => c.level));

  useEffect(() => {
    const asked = new URLSearchParams(window.location.search).get("tour") === "1";
    if (asked || !me.tour_completed) {
      const id = setTimeout(tour, 300);
      return () => clearTimeout(id);
    }
  }, [me.tour_completed, tour]);

  return (
    <div className="space-y-8">
      <div>
        <h1 className="text-2xl font-bold">{t("title")}</h1>
        <p className="mt-1 text-muted">{t("subtitle")}</p>
      </div>
      <section id="tour-lenses" aria-label={t("title")} className="grid gap-4 md:grid-cols-2 xl:grid-cols-3">
        {config.goals.map((g) => (
          <LensCard key={g.code} goal={g} />
        ))}
        <CustomCard />
      </section>
      <section id="tour-quick" aria-labelledby="quick-title">
        <h2 id="quick-title" className="text-lg font-semibold">
          {t("quick_title")}
        </h2>
        <ul className="mt-3 flex flex-wrap gap-2">
          {QUICK.filter((q) => (q.level == null || levels.has(q.level)) && (q.position == null || config.positions.includes(q.position))).map((q) => (
            <li key={q.key}>
              <Link href={`/cerca?${q.query}`} className="inline-flex rounded-full border border-border bg-surface px-4 py-2 text-sm hover:bg-surface-2">
                {tq(q.key)}
              </Link>
            </li>
          ))}
        </ul>
      </section>
    </div>
  );
}
