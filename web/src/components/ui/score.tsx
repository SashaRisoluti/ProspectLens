import type { LensScore } from "@/lib/api";
import { fmtNumber } from "@/lib/format";

import { NotAvailable } from "./not-available";
import { PercentileChip } from "./percentile";

/** Punteggio 0-100 con l'intervallo di incertezza come barra sottile. */
export function ScoreCell({ lens, score }: { lens: LensScore; score?: number | null }) {
  const value = score ?? lens.score;
  if (value == null) return <NotAvailable status={lens.status} />;
  const lo = lens.ci_low ?? value;
  const hi = lens.ci_high ?? value;
  return (
    <span className="inline-flex flex-col gap-1">
      <PercentileChip value={value} />
      {lens.ci_low != null && lens.ci_high != null && (
        <span
          className="relative block h-1 w-16 rounded bg-surface-2"
          role="img"
          aria-label={`${fmtNumber(lo)}–${fmtNumber(hi)}`}
          title={`${fmtNumber(lo)}–${fmtNumber(hi)}`}
        >
          <span
            className="absolute h-1 rounded bg-muted"
            style={{ left: `${Math.max(0, lo)}%`, width: `${Math.max(2, Math.min(100, hi) - Math.max(0, lo))}%` }}
          />
        </span>
      )}
    </span>
  );
}
