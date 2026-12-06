"use client";

import { BookmarkPlus } from "lucide-react";
import { useTranslations } from "next-intl";
import { useState } from "react";

import { api, errorText } from "@/lib/api";
import { toParams, type SearchState } from "@/lib/search-state";

import { useToast } from "./toast";
import { Button } from "./ui/button";
import { Input } from "./ui/field";

/** Salva la ricerca corrente (lente, pesi e filtri) con un nome. Gli avvisi partono dai
 * prossimi calcoli: i risultati di oggi sono la base di partenza. */
export function SaveSearch({ state }: { state: SearchState }) {
  const t = useTranslations("saved");
  const tc = useTranslations("common");
  const toast = useToast();
  const [open, setOpen] = useState(false);
  const [name, setName] = useState("");

  if (!open) {
    return (
      <Button size="sm" onClick={() => setOpen(true)}>
        <BookmarkPlus aria-hidden className="h-4 w-4" />
        {t("save")}
      </Button>
    );
  }
  return (
    <form
      className="flex items-center gap-2"
      onSubmit={async (e) => {
        e.preventDefault();
        if (!name.trim()) return;
        const r = await api.POST("/api/saved-searches", { body: { name: name.trim(), params: toParams(state) as never } });
        if (r.data) {
          toast(t("saved", { name: r.data.name }));
          setOpen(false);
          setName("");
        } else {
          toast(errorText(r.error, t("error")));
        }
      }}
    >
      <label htmlFor="ss-name" className="sr-only">
        {t("name")}
      </label>
      <Input id="ss-name" autoFocus placeholder={t("name")} value={name} onChange={(e) => setName(e.target.value)} className="h-8 w-56" maxLength={128} />
      <Button type="submit" variant="primary" size="sm" disabled={!name.trim()}>
        {t("save_confirm")}
      </Button>
      <Button size="sm" variant="ghost" onClick={() => setOpen(false)}>
        {tc("cancel")}
      </Button>
    </form>
  );
}
