"use client";

import { useSyncExternalStore } from "react";

/** Preferenze del singolo browser (tema, densità): solo comodità, mai dati importanti. */
export function readPref(key: string): string | null {
  try {
    return window.localStorage.getItem(key);
  } catch {
    return null;
  }
}

const listeners = new Set<() => void>();

export function writePref(key: string, value: string): void {
  try {
    window.localStorage.setItem(key, value);
  } catch {
    // archivio non disponibile (es. navigazione privata): la preferenza vale solo ora
  }
  applyPrefs();
  listeners.forEach((l) => l());
}

export function applyPrefs(): void {
  const root = document.documentElement;
  root.classList.toggle("dark", readPref("pl-theme") === "dark");
  root.dataset.density = readPref("pl-density") === "compact" ? "compact" : "comfortable";
}

export function usePref(key: string): string | null {
  return useSyncExternalStore(
    (cb) => {
      listeners.add(cb);
      return () => listeners.delete(cb);
    },
    () => readPref(key),
    () => null,
  );
}
