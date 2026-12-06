"use client";

import { Bell, Bookmark, Database, GitCompareArrows, HelpCircle, List, LogOut, Search, Settings } from "lucide-react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { useTranslations } from "next-intl";
import { useEffect, useState, type ReactNode } from "react";

import { api } from "@/lib/api";
import { cn } from "@/lib/utils";

import { applyPrefs, usePref, writePref } from "./prefs";
import { SessionProvider, useSession } from "./session";
import { ToastProvider } from "./toast";
import { useTour } from "./tour";

const NAV = [
  { href: "/", key: "search", icon: Search },
  { href: "/shortlist", key: "shortlists", icon: List },
  { href: "/ricerche", key: "saved", icon: Bookmark },
  { href: "/avvisi", key: "alerts", icon: Bell },
  { href: "/confronto", key: "compare", icon: GitCompareArrows },
  { href: "/glossario", key: "glossary", icon: HelpCircle },
  { href: "/admin", key: "admin", icon: Settings, admin: true },
] as const;

function Header() {
  const t = useTranslations("nav");
  const path = usePathname();
  const { me, config } = useSession();
  const real = config.data_mode === "real";
  const dark = usePref("pl-theme") === "dark";
  const compact = usePref("pl-density") === "compact";
  const tour = useTour();
  const [unread, setUnread] = useState(0);
  useEffect(() => {
    void api.GET("/api/alerts/unread-count").then((r) => setUnread(r.data?.unread ?? 0));
  }, [path]);
  return (
    <header className="border-b border-border bg-surface">
      <div className="mx-auto flex max-w-7xl flex-wrap items-center gap-x-6 gap-y-2 px-4 py-3">
        <Link href="/" className="text-lg font-bold tracking-tight">
          ProspectLens
        </Link>
        <nav aria-label={t("main")} id="tour-nav" className="flex flex-wrap gap-1">
          {NAV.filter((n) => !("admin" in n) || me.role !== "scout").map(({ href, key, icon: Icon }) => {
            const active = href === "/" ? path === "/" || path.startsWith("/cerca") : path.startsWith(href);
            return (
              <Link
                key={href}
                href={href}
                aria-current={active ? "page" : undefined}
                className={cn(
                  "inline-flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-sm",
                  active ? "bg-accent-soft font-semibold" : "text-muted hover:bg-surface-2 hover:text-fg",
                )}
              >
                <Icon aria-hidden className="h-4 w-4" />
                {t(key)}
                {key === "alerts" && unread > 0 && (
                  <span className="rounded-full bg-accent px-1.5 text-xs font-semibold text-accent-fg">
                    {unread}
                    <span className="sr-only"> {t("unread")}</span>
                  </span>
                )}
              </Link>
            );
          })}
        </nav>
        <div className="ml-auto flex flex-wrap items-center gap-3 text-sm">
          <span
            title={t(real ? "data_real_hint" : "data_demo_hint")}
            className={cn(
              "inline-flex items-center gap-1 rounded-full border px-2.5 py-0.5 text-xs font-medium",
              real ? "border-accent text-accent" : "border-border text-muted",
            )}
          >
            <Database aria-hidden className="h-3.5 w-3.5" />
            {real ? t("data_real", { sources: config.data_sources.filter((s) => s !== "mock").join(", ") }) : t("data_demo")}
          </span>
          <label className="inline-flex items-center gap-1.5 text-muted">
            <input type="checkbox" checked={dark} onChange={(e) => writePref("pl-theme", e.target.checked ? "dark" : "")} />
            {t("theme")}
          </label>
          <label className="inline-flex items-center gap-1.5 text-muted">
            <input type="checkbox" checked={compact} onChange={(e) => writePref("pl-density", e.target.checked ? "compact" : "")} />
            {t("density")}
          </label>
          <button type="button" className="text-muted underline-offset-2 hover:underline" onClick={tour}>
            {t("tour")}
          </button>
          <span className="text-muted" title={me.organization_name}>
            {me.full_name}
          </span>
          <button
            type="button"
            className="inline-flex items-center gap-1 text-muted hover:text-fg"
            onClick={async () => {
              await api.POST("/api/auth/logout");
              // ricarica completa: nessuno stato dell'utente resta in memoria
              // eslint-disable-next-line @next/next/no-location-assign-relative-destination
              window.location.assign("/login");
            }}
          >
            <LogOut aria-hidden className="h-4 w-4" />
            {t("logout")}
          </button>
        </div>
      </div>
    </header>
  );
}

/** Pagine con sessione: intestazione, avvisi, contenuto. */
export function AppShell({ children }: { children: ReactNode }) {
  const t = useTranslations("app");
  useEffect(applyPrefs, []);
  return (
    <SessionProvider>
      <ToastProvider>
        <a href="#main" className="sr-only focus:not-sr-only focus:absolute focus:p-2">
          {t("skip")}
        </a>
        <Header />
        <main id="main" className="mx-auto max-w-7xl px-4 py-6">
          {children}
        </main>
      </ToastProvider>
    </SessionProvider>
  );
}
