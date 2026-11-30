/** Formattazione dei numeri in italiano. Un valore mancante non diventa mai 0. */

const nf = (digits: number) =>
  new Intl.NumberFormat("it-IT", { minimumFractionDigits: digits, maximumFractionDigits: digits });

export function fmtNumber(v: number | null | undefined, digits = 0): string | null {
  return v == null || !Number.isFinite(v) ? null : nf(digits).format(v);
}

/** Livello: con segno, due decimali (0 = media della Serie B). */
export function fmtLevel(v: number | null | undefined): string | null {
  if (v == null || !Number.isFinite(v)) return null;
  return (v > 0 ? "+" : "") + nf(2).format(v);
}

export function fmtAge(v: number | null | undefined): string | null {
  return v == null ? null : String(Math.floor(v));
}

/** Fascia della scala percentili (1-5, un'unica tinta blu). */
export function pctBucket(p: number): 1 | 2 | 3 | 4 | 5 {
  if (p >= 90) return 5;
  if (p >= 70) return 4;
  if (p >= 50) return 3;
  if (p >= 30) return 2;
  return 1;
}

export function initials(name: string): string {
  const parts = name.trim().split(/\s+/).filter(Boolean);
  return ((parts[0]?.[0] ?? "") + (parts.length > 1 ? parts[parts.length - 1][0] : "")).toUpperCase();
}
