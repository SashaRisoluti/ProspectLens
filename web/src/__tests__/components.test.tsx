import { cleanup, render, screen } from "@testing-library/react";
import { NextIntlClientProvider } from "next-intl";
import type { ReactNode } from "react";
import { afterEach, describe, expect, it } from "vitest";

import { NotAvailable } from "@/components/ui/not-available";
import { ReliabilityBadge } from "@/components/ui/reliability-badge";
import { ScoreCell } from "@/components/ui/score";

import messages from "../../messages/it.json";

const wrap = (ui: ReactNode) =>
  render(
    <NextIntlClientProvider locale="it" messages={messages}>
      {ui}
    </NextIntlClientProvider>,
  );

afterEach(cleanup);

describe("componenti", () => {
  it("affidabilità: testo oltre al colore", () => {
    wrap(<ReliabilityBadge level="low" />);
    expect(screen.getByText("Bassa")).toBeTruthy();
  });

  it("affidabilità sconosciuta: niente badge inventato", () => {
    const { container } = wrap(<ReliabilityBadge level={null} />);
    expect(container.textContent).toBe("");
  });

  it("lente non calcolabile: messaggio, non una cella vuota", () => {
    wrap(<ScoreCell lens={{ status: "not_available", score: null, ci_low: null, ci_high: null, reliability: "low" }} />);
    expect(screen.getByText("Non disponibile")).toBeTruthy();
  });

  it("storico insufficiente ha il suo messaggio", () => {
    wrap(<NotAvailable status="insufficient_history" />);
    expect(screen.getByText("Storico insufficiente")).toBeTruthy();
  });

  it("punteggio con intervallo di incertezza", () => {
    wrap(<ScoreCell lens={{ status: "ok", score: 82.4, ci_low: 70, ci_high: 90, reliability: "medium" }} />);
    expect(screen.getByText("82")).toBeTruthy();
    expect(screen.getByRole("img", { name: "70–90" })).toBeTruthy();
  });
});
