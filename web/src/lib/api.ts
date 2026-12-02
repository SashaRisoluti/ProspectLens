import createClient from "openapi-fetch";

import type { components, paths } from "./api-types";

type S = components["schemas"];
export type PlayerRow = S["PlayerRow"];
export type LensScore = S["LensScore"];
export type SearchOut = S["SearchOut"];
export type Profile = S["Profile"];
export type SeasonDetail = S["SeasonDetail"];
export type Config = S["ConfigOut"];
export type Goal = S["Goal"];
export type Metric = S["Metric"];
export type Me = S["Me"];
export type ShortlistOut = S["ShortlistOut"];
export type ShortlistDetail = S["ShortlistDetail"];
export type NoteOut = S["NoteOut"];
export type Reliability = "high" | "medium" | "low";
export type LensCode = "growth" | "impact" | "longevity" | "jump";
export const LENSES: LensCode[] = ["growth", "impact", "longevity", "jump"];

// Stesso dominio del frontend: Next inoltra /api/* al backend (vedi next.config.ts).
export const api = createClient<paths>({ baseUrl: "" });

api.use({
  onResponse({ response }) {
    if (response.status === 401 && typeof window !== "undefined") {
      const here = window.location.pathname + window.location.search;
      if (!window.location.pathname.startsWith("/login")) {
        // fuori da React: ricarica completa verso il login
        // eslint-disable-next-line @next/next/no-location-assign-relative-destination
        window.location.assign(`/login?next=${encodeURIComponent(here)}`);
      }
    }
    return response;
  },
});

/** Messaggio d'errore leggibile dalla risposta FastAPI ({detail: ...}). */
export function errorText(error: unknown, fallback: string): string {
  if (error && typeof error === "object" && "detail" in error) {
    const detail = (error as { detail: unknown }).detail;
    if (typeof detail === "string") return detail;
  }
  return fallback;
}
