"use client";

import { Ban, Hourglass } from "lucide-react";
import { useTranslations } from "next-intl";

/** Al posto di una cella vuota: icona + testo, con il motivo nel title. */
export function NotAvailable({ status }: { status?: string | null }) {
  const t = useTranslations("na");
  const history = status === "insufficient_history";
  const Icon = history ? Hourglass : Ban;
  const key = history ? "insufficient_history" : status === "not_available" ? "not_available" : "missing";
  return (
    <span className="inline-flex items-center gap-1 text-xs text-muted" title={t(`${key}_hint`)}>
      <Icon aria-hidden className="h-3.5 w-3.5" />
      {t(key)}
    </span>
  );
}
