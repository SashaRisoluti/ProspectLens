"use client";

import { ListPlus, Plus } from "lucide-react";
import { useTranslations } from "next-intl";
import { DropdownMenu } from "radix-ui";
import { useState } from "react";

import { api, type ShortlistOut } from "@/lib/api";

import { useToast } from "./toast";
import { Button } from "./ui/button";

/** "Aggiungi alla shortlist" a un clic, con annulla. Il menu elenca le shortlist del club
 * e permette di crearne una nuova al volo. */
export function AddToShortlist({ playerId, name, compact = false }: { playerId: number; name: string; compact?: boolean }) {
  const t = useTranslations("shortlist");
  const toast = useToast();
  const [lists, setLists] = useState<ShortlistOut[] | null>(null);
  const [newName, setNewName] = useState("");
  const [open, setOpen] = useState(false);

  const add = async (list: { id: number; name: string }) => {
    setOpen(false);
    const r = await api.POST("/api/shortlists/{shortlist_id}/items", {
      params: { path: { shortlist_id: list.id } },
      body: { player_id: playerId },
    });
    if (!r.response.ok) return;
    const wasNew = r.response.status === 201;
    toast(
      t("added", { player: name, list: list.name }),
      wasNew
        ? () =>
            api.DELETE("/api/shortlists/{shortlist_id}/items/{player_id}", {
              params: { path: { shortlist_id: list.id, player_id: playerId } },
            })
        : undefined,
    );
  };

  const create = async () => {
    const r = await api.POST("/api/shortlists", { body: { name: newName.trim() } });
    if (r.data) {
      setNewName("");
      await add(r.data);
    }
  };

  return (
    <DropdownMenu.Root
      open={open}
      onOpenChange={async (next) => {
        setOpen(next);
        if (next) setLists((await api.GET("/api/shortlists")).data ?? []);
      }}
    >
      <DropdownMenu.Trigger asChild>
        <Button variant={compact ? "ghost" : "primary"} size={compact ? "icon" : "md"} aria-label={compact ? t("add_player", { name }) : undefined}>
          <ListPlus aria-hidden className="h-4 w-4" />
          {!compact && t("add")}
        </Button>
      </DropdownMenu.Trigger>
      <DropdownMenu.Portal>
        <DropdownMenu.Content align="end" sideOffset={4} className="z-50 min-w-56 rounded-lg border border-border bg-surface p-1 text-sm shadow-lg">
          {lists === null && <div className="px-3 py-2 text-muted">…</div>}
          {lists?.map((l) => (
            <DropdownMenu.Item
              key={l.id}
              onSelect={() => add(l)}
              className="flex cursor-pointer items-center gap-2 rounded px-3 py-2 outline-none data-[highlighted]:bg-surface-2"
            >
              {l.name}
            </DropdownMenu.Item>
          ))}
          <DropdownMenu.Separator className="my-1 h-px bg-border" />
          <form
            className="flex gap-1 p-1"
            onSubmit={(e) => {
              e.preventDefault();
              if (newName.trim()) void create();
            }}
          >
            <input
              aria-label={t("new_name")}
              placeholder={t("new")}
              value={newName}
              onChange={(e) => setNewName(e.target.value)}
              onKeyDown={(e) => e.stopPropagation()}
              className="h-8 min-w-0 flex-1 rounded border border-border bg-surface px-2"
            />
            <Button type="submit" size="icon" variant="primary" aria-label={t("create")}>
              <Plus aria-hidden className="h-4 w-4" />
            </Button>
          </form>
        </DropdownMenu.Content>
      </DropdownMenu.Portal>
    </DropdownMenu.Root>
  );
}
