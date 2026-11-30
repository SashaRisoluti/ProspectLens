"use client";

import { driver } from "driver.js";
import { useRouter } from "next/navigation";
import { useTranslations } from "next-intl";
import { useCallback } from "react";

import { api } from "@/lib/api";

import { useSession } from "./session";

const STEPS = [
  ["#tour-lenses", "lenses"],
  ["#tour-quick", "quick"],
  ["#tour-nav", "nav"],
  ["[data-tour=help]", "help"],
  ["#tour-nav a[href='/glossario']", "glossary"],
] as const;

/** Tour guidato di 5 passi sulla pagina iniziale. Saltabile; alla fine o alla chiusura
 * si segna come visto sull'utente, e si può rivedere dal menu. */
export function useTour(): () => void {
  const t = useTranslations("tour");
  const { reloadMe } = useSession();
  const router = useRouter();
  return useCallback(() => {
    if (window.location.pathname !== "/") {
      router.push("/?tour=1");
      return;
    }
    const d = driver({
      showProgress: true,
      nextBtnText: t("next"),
      prevBtnText: t("prev"),
      doneBtnText: t("done"),
      steps: STEPS.filter(([sel]) => document.querySelector(sel)).map(([element, key]) => ({
        element,
        popover: { title: t(`${key}_title`), description: t(`${key}_text`) },
      })),
      onDestroyed: async () => {
        await api.PATCH("/api/auth/me", { body: { tour_completed: true } });
        reloadMe();
      },
    });
    d.drive();
  }, [t, reloadMe, router]);
}
