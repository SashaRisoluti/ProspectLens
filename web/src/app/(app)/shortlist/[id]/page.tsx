"use client";

import { ArrowLeft, FileDown, GitCompareArrows, Trash2, X } from "lucide-react";
import Link from "next/link";
import { useParams, useRouter } from "next/navigation";
import { useTranslations } from "next-intl";
import { useState } from "react";

import { Legend } from "@/components/legend";
import { useToast } from "@/components/toast";
import { Avatar } from "@/components/ui/avatar";
import { Button } from "@/components/ui/button";
import { Select } from "@/components/ui/field";
import { NotAvailable } from "@/components/ui/not-available";
import { PercentileChip } from "@/components/ui/percentile";
import { ReliabilityBadge } from "@/components/ui/reliability-badge";
import { Skeleton } from "@/components/ui/skeleton";
import { api, LENSES } from "@/lib/api";
import { fmtAge, fmtLevel } from "@/lib/format";
import { useApi } from "@/lib/use-api";

const STATUSES = ["to_watch", "watched", "negotiating", "discarded"] as const;

export default function ShortlistPage() {
  const t = useTranslations("shortlist");
  const tc = useTranslations("col");
  const tcm = useTranslations("common");
  const { id } = useParams<{ id: string }>();
  const shortlistId = Number(id);
  const router = useRouter();
  const toast = useToast();
  const [selected, setSelected] = useState<number[]>([]);
  const { data, loading, reload } = useApi(
    async () => (await api.GET("/api/shortlists/{shortlist_id}", { params: { path: { shortlist_id: shortlistId } } })).data ?? null,
    [shortlistId],
  );
  const path = { shortlist_id: shortlistId };

  if (loading && !data) return <Skeleton className="h-64 w-full" />;
  if (!data) return <p role="alert">{tcm("error")}</p>;

  return (
    <div className="space-y-4">
      <Link href="/shortlist" className="inline-flex items-center gap-1 text-sm text-muted hover:text-fg">
        <ArrowLeft aria-hidden className="h-4 w-4" />
        {t("back")}
      </Link>
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h1 className="text-2xl font-bold">{data.name}</h1>
        <div className="flex gap-2">
          <a
            href={`/api/shortlists/${shortlistId}/report.pdf`}
            download
            className="inline-flex h-10 items-center gap-1.5 rounded-lg border border-border bg-surface px-4 text-sm font-medium hover:bg-surface-2"
          >
            <FileDown aria-hidden className="h-4 w-4" />
            {t("pdf")}
          </a>
          <Button disabled={selected.length < 2 || selected.length > 4} onClick={() => router.push(`/confronto?${selected.map((s) => `ids=${s}`).join("&")}`)}>
            <GitCompareArrows aria-hidden className="h-4 w-4" />
            {t("compare_selected")}
          </Button>
          <Button
            variant="danger"
            onClick={async () => {
              if (!window.confirm(t("delete_confirm", { name: data.name }))) return;
              await api.DELETE("/api/shortlists/{shortlist_id}", { params: { path } });
              router.push("/shortlist");
            }}
          >
            <Trash2 aria-hidden className="h-4 w-4" />
            {t("delete")}
          </Button>
        </div>
      </div>
      {data.entries.length === 0 ? (
        <p className="rounded-lg border border-dashed border-border bg-surface p-6 text-muted">{t("empty_list")}</p>
      ) : (
        <>
          <Legend />
          <div className="overflow-x-auto rounded-lg border border-border bg-surface">
            <table className="w-full min-w-[820px] text-sm">
              <caption className="sr-only">{data.name}</caption>
              <thead className="border-b border-border bg-surface-2 text-xs text-muted">
                <tr>
                  <th scope="col" className="w-8 px-3 py-2"><span className="sr-only">{t("compare_selected")}</span></th>
                  <th scope="col" className="px-3 py-2 text-left font-medium">{tc("name")}</th>
                  <th scope="col" className="px-3 py-2 text-left font-medium">{tc("team")}</th>
                  <th scope="col" className="px-3 py-2 text-left font-medium">{tc("level")}</th>
                  {LENSES.map((l) => (
                    <th key={l} scope="col" className="px-3 py-2 text-left font-medium">{{ growth: "A", impact: "B", longevity: "C", jump: "D" }[l]}</th>
                  ))}
                  <th scope="col" className="px-3 py-2 text-left font-medium">{t("status")}</th>
                  <th scope="col" className="px-3 py-2"><span className="sr-only">{tc("actions")}</span></th>
                </tr>
              </thead>
              <tbody>
                {data.entries.map((e) => {
                  const p = e.player;
                  const name = p?.name ?? `#${e.player_id}`;
                  return (
                    <tr key={e.player_id} className="border-b border-border last:border-0">
                      <td className="px-3 py-[var(--row-py)]">
                        <input
                          type="checkbox"
                          aria-label={t("select", { name })}
                          checked={selected.includes(e.player_id)}
                          onChange={(ev) => setSelected((s) => (ev.target.checked ? [...s, e.player_id] : s.filter((x) => x !== e.player_id)))}
                        />
                      </td>
                      <td className="px-3 py-[var(--row-py)]">
                        <span className="flex items-center gap-2">
                          <Avatar name={name} size={28} />
                          <Link href={`/giocatori/${e.player_id}`} className="font-medium hover:underline">{name}</Link>
                          {p?.age != null && <span className="text-xs text-muted">{fmtAge(p.age)}</span>}
                        </span>
                      </td>
                      <td className="px-3 py-[var(--row-py)]">{p?.team_name ?? "—"}<span className="block text-xs text-muted">{p?.season_label}</span></td>
                      <td className="px-3 py-[var(--row-py)] tabular-nums">
                        {fmtLevel(p?.level) ?? <NotAvailable />} <ReliabilityBadge level={p?.reliability} />
                      </td>
                      {LENSES.map((l) => {
                        const lens = p?.lenses[l];
                        return (
                          <td key={l} className="px-3 py-[var(--row-py)]">
                            {lens?.score != null ? <PercentileChip value={lens.score} /> : <NotAvailable status={lens?.status} />}
                          </td>
                        );
                      })}
                      <td className="px-3 py-[var(--row-py)]">
                        <label className="sr-only" htmlFor={`st-${e.player_id}`}>{t("status")}</label>
                        <Select
                          id={`st-${e.player_id}`}
                          value={e.status}
                          className="h-8 w-36"
                          onChange={async (ev) => {
                            await api.PATCH("/api/shortlists/{shortlist_id}/items/{player_id}", {
                              params: { path: { ...path, player_id: e.player_id } },
                              body: { status: ev.target.value as (typeof STATUSES)[number] },
                            });
                            reload();
                          }}
                        >
                          {STATUSES.map((s) => (
                            <option key={s} value={s}>{t(s)}</option>
                          ))}
                        </Select>
                      </td>
                      <td className="px-3 py-[var(--row-py)] text-right">
                        <Button
                          variant="ghost"
                          size="icon"
                          aria-label={t("remove", { name })}
                          onClick={async () => {
                            await api.DELETE("/api/shortlists/{shortlist_id}/items/{player_id}", { params: { path: { ...path, player_id: e.player_id } } });
                            reload();
                            toast(t("removed", { player: name, list: data.name }), async () => {
                              await api.POST("/api/shortlists/{shortlist_id}/items", { params: { path }, body: { player_id: e.player_id } });
                              // ripristina anche lo stato che aveva
                              await api.PATCH("/api/shortlists/{shortlist_id}/items/{player_id}", { params: { path: { ...path, player_id: e.player_id } }, body: { status: e.status as (typeof STATUSES)[number] } });
                              reload();
                            });
                          }}
                        >
                          <X aria-hidden className="h-4 w-4" />
                        </Button>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        </>
      )}
    </div>
  );
}
