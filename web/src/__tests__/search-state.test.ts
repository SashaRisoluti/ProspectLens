import { describe, expect, it } from "vitest";

import { fmtLevel, fmtNumber, initials, pctBucket } from "@/lib/format";
import { parseSearch, rebalance, toQuery } from "@/lib/search-state";

describe("stato della ricerca nell'URL", () => {
  it("default: lente crescita, pagina 1, nessun filtro", () => {
    const s = parseSearch(new URLSearchParams());
    expect(s.goal).toBe("growth");
    expect(s.page).toBe(1);
    expect(toQuery(s).toString()).toBe("goal=growth");
  });

  it("andata e ritorno senza perdere filtri", () => {
    const url = "goal=custom&w_growth=50&w_impact=20&w_longevity=30&position=FB&age_max=21&competition_level=4&min_reliability=medium&eu=false&q=rossi&sort=level&order=asc&page=3";
    const s = parseSearch(new URLSearchParams(url));
    expect(s.position).toEqual(["FB"]);
    expect(s.eu).toBe(false);
    expect(new URLSearchParams(toQuery(s)).toString()).toBe(url);
  });

  it("valori non validi tornano ai default", () => {
    const s = parseSearch(new URLSearchParams("goal=xx&min_reliability=top&page=-4&age_max=abc"));
    expect([s.goal, s.min_reliability, s.page, s.age_max]).toEqual(["growth", "low", 1, undefined]);
  });

  it("i pesi della personalizzata sommano sempre 100", () => {
    let w = { growth: 34, impact: 33, longevity: 33 };
    for (const [k, v] of [["growth", 80], ["impact", 0], ["longevity", 100], ["growth", 15]] as const) {
      w = rebalance(w, k, v);
      expect(w.growth + w.impact + w.longevity).toBe(100);
      expect(w[k]).toBe(v);
    }
  });
});

describe("formattazione", () => {
  it("un dato mancante non diventa 0", () => {
    expect(fmtNumber(null)).toBeNull();
    expect(fmtLevel(undefined)).toBeNull();
    expect(fmtNumber(Number.NaN)).toBeNull();
  });

  it("Livello con segno e decimali italiani", () => {
    expect(fmtLevel(0.5)).toBe("+0,50");
    expect(fmtLevel(-1.234)).toBe("-1,23");
  });

  it("fasce dei percentili", () => {
    expect([0, 29, 30, 50, 70, 89, 90, 100].map(pctBucket)).toEqual([1, 1, 2, 3, 4, 4, 5, 5]);
  });

  it("iniziali", () => {
    expect(initials("Mario De Rossi")).toBe("MR");
    expect(initials("Pastore")).toBe("P");
  });
});
