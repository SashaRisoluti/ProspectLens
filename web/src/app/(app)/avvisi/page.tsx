"use client";

import { BellRing } from "lucide-react";
import Link from "next/link";
import { useTranslations } from "next-intl";

import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import { api } from "@/lib/api";
import { useApi } from "@/lib/use-api";

export default function AlertsPage() {
  const t = useTranslations("alerts");
  const list = useApi(async () => (await api.GET("/api/alerts")).data ?? [], []);
  const unread = list.data?.filter((a) => !a.read).length ?? 0;

  return (
    <div className="max-w-3xl space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h1 className="text-2xl font-bold">{t("title")}</h1>
        <Button
          disabled={unread === 0}
          onClick={async () => {
            await api.POST("/api/alerts/read");
            list.reload();
          }}
        >
          {t("read_all")}
        </Button>
      </div>
      <p className="text-sm text-muted">{t("intro")}</p>
      {list.loading && !list.data ? (
        <Skeleton className="h-32 w-full" />
      ) : list.data?.length === 0 ? (
        <p className="rounded-lg border border-dashed border-border bg-surface p-6 text-muted">{t("empty")}</p>
      ) : (
        <ul className="divide-y divide-border rounded-lg border border-border bg-surface">
          {list.data?.map((a) => (
            <li key={a.id} className="flex items-center gap-3 px-4 py-3">
              {a.read ? <span className="h-4 w-4" aria-hidden /> : <BellRing aria-hidden className="h-4 w-4 text-accent" />}
              <div className="min-w-0 flex-1">
                <Link
                  href={`/giocatori/${a.player_id}`}
                  className={a.read ? "hover:underline" : "font-semibold hover:underline"}
                  onClick={() => void api.POST("/api/alerts/{alert_id}/read", { params: { path: { alert_id: a.id } } })}
                >
                  {a.player_name}
                </Link>
                <p className="text-xs text-muted">
                  {t("entered", { search: a.saved_search_name, season: a.season_label })} · {new Date(a.created_at).toLocaleDateString("it-IT")}
                </p>
              </div>
              {!a.read && <span className="sr-only">{t("new")}</span>}
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
