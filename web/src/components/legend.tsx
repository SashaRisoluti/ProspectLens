"use client";

import { useTranslations } from "next-intl";

import { useSession } from "./session";
import { HelpTip } from "./ui/help-tip";
import { PercentileScale } from "./ui/percentile";
import { ReliabilityBadge } from "./ui/reliability-badge";

/** Legenda sempre vicina alle tabelle: scala dei percentili e livelli di affidabilità. */
export function Legend() {
  const t = useTranslations("legend");
  const { config } = useSession();
  return (
    <section aria-label={t("title")} className="flex flex-wrap items-center gap-x-6 gap-y-2 rounded-lg border border-border bg-surface px-4 py-3 text-xs text-muted">
      <span className="inline-flex items-center gap-2">
        {t("percentile")} <PercentileScale />
        <span>{t("percentile_how")}</span>
      </span>
      <span className="inline-flex flex-wrap items-center gap-3">
        {t("reliability")}:
        {(["high", "medium", "low"] as const).map((r) => (
          <span key={r} className="inline-flex items-center gap-1">
            <ReliabilityBadge level={r} />
            <HelpTip term={config.reliability_levels[r].name_it} description={config.reliability_levels[r].description_it} />
          </span>
        ))}
      </span>
      <span>{t("ci")}</span>
    </section>
  );
}
