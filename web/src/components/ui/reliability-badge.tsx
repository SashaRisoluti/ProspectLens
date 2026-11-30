"use client";

import { ShieldAlert, ShieldCheck, ShieldHalf } from "lucide-react";
import { useTranslations } from "next-intl";

import type { Reliability } from "@/lib/api";
import { cn } from "@/lib/utils";

const ICON = { high: ShieldCheck, medium: ShieldHalf, low: ShieldAlert };
const COLOR = { high: "text-rel-high", medium: "text-rel-medium", low: "text-rel-low" };

/** Affidabilità: icona + testo, mai solo colore. */
export function ReliabilityBadge({ level, className }: { level: string | null | undefined; className?: string }) {
  const t = useTranslations("rel");
  if (level !== "high" && level !== "medium" && level !== "low") return null;
  const Icon = ICON[level as Reliability];
  return (
    <span className={cn("inline-flex items-center gap-1 text-xs font-medium", COLOR[level as Reliability], className)}>
      <Icon aria-hidden className="h-4 w-4" />
      {t(level)}
    </span>
  );
}
