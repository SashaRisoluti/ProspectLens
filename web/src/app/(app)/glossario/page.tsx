"use client";

import { useTranslations } from "next-intl";
import { useState } from "react";

import { useSession } from "@/components/session";
import { Input } from "@/components/ui/field";
import { ReliabilityBadge } from "@/components/ui/reliability-badge";

interface Entry {
  id: string;
  term: string;
  text: string;
  extra?: string;
}

function Section({ title, entries }: { title: string; entries: Entry[] }) {
  if (entries.length === 0) return null;
  return (
    <section aria-labelledby={`g-${title}`}>
      <h2 id={`g-${title}`} className="text-lg font-semibold">{title}</h2>
      <dl className="mt-2 divide-y divide-border rounded-lg border border-border bg-surface">
        {entries.map((e) => (
          <div key={e.id} id={e.id} className="px-4 py-3">
            <dt className="font-medium">{e.term}</dt>
            <dd className="mt-1 text-sm">{e.text}</dd>
            {e.extra && <dd className="mt-1 text-sm text-muted">{e.extra}</dd>}
          </div>
        ))}
      </dl>
    </section>
  );
}

export default function GlossaryPage() {
  const t = useTranslations("glossary");
  const { config } = useSession();
  const [q, setQ] = useState("");
  const match = (e: Entry) => (e.term + " " + e.text).toLowerCase().includes(q.trim().toLowerCase());
  const lenses: Entry[] = config.goals.map((g) => ({
    id: `lente-${g.code}`,
    term: `${g.letter} · ${g.name_it}`,
    text: g.measures_it,
    extra: `Non misura: ${g.not_measures_it} Quando fidarsi: ${g.when_to_trust_it}`,
  }));
  const metrics: Entry[] = config.metrics.map((m) => ({ id: `metrica-${m.code}`, term: m.name_it, text: m.description_it, extra: `${m.how_to_read_it} Formula: ${m.formula_it}` }));
  const terms: Entry[] = config.glossary.map((g, i) => ({ id: `termine-${i}`, term: g.name_it, text: g.description_it }));
  const all = [lenses, metrics, terms].map((l) => l.filter(match));

  return (
    <div className="max-w-3xl space-y-6">
      <h1 className="text-2xl font-bold">{t("title")}</h1>
      <div>
        <label htmlFor="g-search" className="sr-only">{t("search")}</label>
        <Input id="g-search" type="search" placeholder={t("search")} value={q} onChange={(e) => setQ(e.target.value)} />
      </div>
      <section aria-labelledby="g-rel">
        <h2 id="g-rel" className="text-lg font-semibold">{t("reliability")}</h2>
        <ul className="mt-2 space-y-2 rounded-lg border border-border bg-surface p-4 text-sm">
          {(["high", "medium", "low"] as const).map((r) => (
            <li key={r} className="flex gap-3">
              <ReliabilityBadge level={r} className="w-16 shrink-0" />
              {config.reliability_levels[r].description_it}
            </li>
          ))}
        </ul>
      </section>
      <Section title={t("lenses")} entries={all[0]} />
      <Section title={t("terms")} entries={all[2]} />
      <Section title={t("metrics")} entries={all[1]} />
      {all.every((l) => l.length === 0) && <p className="text-muted">{t("none")}</p>}
    </div>
  );
}
