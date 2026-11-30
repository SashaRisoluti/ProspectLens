"use client";

import { useEffect, useEffectEvent, useState } from "react";

/** Carica dati da una funzione asincrona; ricarica quando cambiano le dipendenze. Durante
 * il caricamento resta visibile il dato precedente (loading = true). */
export function useApi<T>(load: () => Promise<T>, deps: unknown[]) {
  const [tick, setTick] = useState(0);
  const key = JSON.stringify([deps, tick]);
  const [state, setState] = useState<{ key: string; data?: T; error?: unknown }>({ key: "" });
  const run = useEffectEvent(load);

  useEffect(() => {
    let alive = true;
    run().then(
      (data) => alive && setState({ key, data }),
      (error: unknown) => alive && setState((s) => ({ key, data: s.data, error })),
    );
    return () => {
      alive = false;
    };
  }, [key]);

  const done = state.key === key;
  return { data: state.data, error: done ? state.error : undefined, loading: !done, reload: () => setTick((t) => t + 1) };
}
