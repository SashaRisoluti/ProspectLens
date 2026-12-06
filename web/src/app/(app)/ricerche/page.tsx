"use client";

import { Trash2 } from "lucide-react";
import Link from "next/link";
import { useTranslations } from "next-intl";

import { useSession } from "@/components/session";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import { api } from "@/lib/api";
import { paramsToQuery } from "@/lib/search-state";
import { useApi } from "@/lib/use-api";

export default function SavedSearchesPage() {
  const t = useTranslations("saved");
  const { config } = useSession();
  const list = useApi(async () => (await api.GET("/api/saved-searches")).data ?? [], []);
  const lens = (goal: string) => config.goals.find((g) => g.code === goal)?.name_it ?? t("custom");

  return (
    <div className="max-w-3xl space-y-4">
      <h1 className="text-2xl font-bold">{t("title")}</h1>
      <p className="text-sm text-muted">{t("intro")}</p>
      {list.loading && !list.data ? (
        <Skeleton className="h-32 w-full" />
      ) : list.data?.length === 0 ? (
        <p className="rounded-lg border border-dashed border-border bg-surface p-6 text-muted">{t("empty")}</p>
      ) : (
        <ul className="divide-y divide-border rounded-lg border border-border bg-surface">
          {list.data?.map((s) => (
            <li key={s.id} className="flex items-center gap-3 px-4 py-3">
              <div className="min-w-0 flex-1">
                <Link href={`/cerca?${paramsToQuery(s.params)}`} className="font-medium hover:underline">
                  {s.name}
                </Link>
                <p className="text-xs text-muted">{lens(String(s.params.goal))}</p>
              </div>
              {s.unread > 0 && (
                <Link href="/avvisi" className="rounded-full bg-accent px-2.5 py-0.5 text-xs font-semibold text-accent-fg">
                  {t("unread", { n: s.unread })}
                </Link>
              )}
              <Button
                variant="ghost"
                size="icon"
                aria-label={t("delete", { name: s.name })}
                onClick={async () => {
                  if (!window.confirm(t("delete_confirm", { name: s.name }))) return;
                  await api.DELETE("/api/saved-searches/{search_id}", { params: { path: { search_id: s.id } } });
                  list.reload();
                }}
              >
                <Trash2 aria-hidden className="h-4 w-4" />
              </Button>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
