import { fmtNumber, pctBucket } from "@/lib/format";
import { cn } from "@/lib/utils";

const BG = ["", "bg-[var(--pct-1)]", "bg-[var(--pct-2)]", "bg-[var(--pct-3)]", "bg-[var(--pct-4)]", "bg-[var(--pct-5)]"];
// testo scuro sulle fasce chiare, chiaro su quelle scure (contrasto AA in entrambi i temi)
const FG = ["", "text-[var(--pct-fg-dark)] dark:text-[var(--pct-fg-light)]", "text-[var(--pct-fg-dark)] dark:text-[var(--pct-fg-light)]", "text-[var(--pct-fg-dark)] dark:text-[var(--pct-fg-light)]", "text-[var(--pct-fg-light)] dark:text-[var(--pct-fg-dark)]", "text-[var(--pct-fg-light)] dark:text-[var(--pct-fg-dark)]"];

/** Numero 0-100 su sfondo della scala percentili (un'unica tinta blu). */
export function PercentileChip({ value, className }: { value: number; className?: string }) {
  const b = pctBucket(value);
  return (
    <span className={cn("inline-flex min-w-9 justify-center rounded px-1.5 py-0.5 text-sm font-semibold tabular-nums", BG[b], FG[b], className)}>
      {fmtNumber(value)}
    </span>
  );
}

/** Legenda della scala, da 0 a 100. */
export function PercentileScale() {
  return (
    <span className="inline-flex overflow-hidden rounded text-xs tabular-nums">
      {[10, 40, 60, 80, 95].map((v, i) => (
        <span key={v} className={cn("px-2 py-0.5", BG[i + 1], FG[i + 1])}>
          {["0", "30", "50", "70", "90"][i]}
        </span>
      ))}
    </span>
  );
}
