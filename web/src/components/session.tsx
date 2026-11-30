"use client";

import { createContext, useContext, type ReactNode } from "react";

import { api, type Config, type Me, type Metric } from "@/lib/api";
import { useApi } from "@/lib/use-api";

import { Skeleton } from "./ui/skeleton";

interface Session {
  me: Me;
  config: Config;
  metric: (code: string) => Metric | undefined;
  reloadMe: () => void;
}

const Ctx = createContext<Session | null>(null);

/** Utente collegato e configurazione (lenti, metriche, testi d'aiuto). Senza sessione il
 * client API rimanda al login. */
export function SessionProvider({ children }: { children: ReactNode }) {
  const me = useApi(async () => (await api.GET("/api/auth/me")).data, []);
  const config = useApi(async () => (await api.GET("/api/config")).data, []);
  if (!me.data || !config.data) {
    return (
      <div className="mx-auto max-w-6xl space-y-4 p-4">
        <Skeleton className="h-10 w-48" />
        <Skeleton className="h-64 w-full" />
      </div>
    );
  }
  const metrics = new Map(config.data.metrics.map((m) => [m.code, m]));
  return (
    <Ctx.Provider value={{ me: me.data, config: config.data, metric: (c) => metrics.get(c), reloadMe: me.reload }}>
      {children}
    </Ctx.Provider>
  );
}

export function useSession(): Session {
  const s = useContext(Ctx);
  if (!s) throw new Error("useSession fuori da SessionProvider");
  return s;
}
