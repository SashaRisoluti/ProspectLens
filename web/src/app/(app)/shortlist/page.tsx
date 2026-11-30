"use client";

import { Plus } from "lucide-react";
import Link from "next/link";
import { useTranslations } from "next-intl";
import { useState } from "react";

import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/field";
import { Skeleton } from "@/components/ui/skeleton";
import { api } from "@/lib/api";
import { useApi } from "@/lib/use-api";

export default function ShortlistsPage() {
  const t = useTranslations("shortlist");
  const [name, setName] = useState("");
  const lists = useApi(async () => (await api.GET("/api/shortlists")).data ?? [], []);
  return (
    <div className="max-w-3xl space-y-4">
      <h1 className="text-2xl font-bold">{t("title")}</h1>
      <form
        className="flex gap-2"
        onSubmit={async (e) => {
          e.preventDefault();
          if (!name.trim()) return;
          await api.POST("/api/shortlists", { body: { name: name.trim() } });
          setName("");
          lists.reload();
        }}
      >
        <label htmlFor="new-list" className="sr-only">
          {t("new_name")}
        </label>
        <Input id="new-list" placeholder={t("new_name")} value={name} onChange={(e) => setName(e.target.value)} className="max-w-xs" />
        <Button type="submit" variant="primary" disabled={!name.trim()}>
          <Plus aria-hidden className="h-4 w-4" />
          {t("create")}
        </Button>
      </form>
      {lists.loading && !lists.data ? (
        <Skeleton className="h-32 w-full" />
      ) : lists.data?.length === 0 ? (
        <p className="rounded-lg border border-dashed border-border bg-surface p-6 text-muted">{t("empty")}</p>
      ) : (
        <ul className="divide-y divide-border rounded-lg border border-border bg-surface">
          {lists.data?.map((l) => (
            <li key={l.id}>
              <Link href={`/shortlist/${l.id}`} className="flex items-center justify-between px-4 py-3 hover:bg-surface-2">
                <span className="font-medium">{l.name}</span>
                <span className="text-sm text-muted">{t("items", { n: l.items })}</span>
              </Link>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
