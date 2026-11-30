"use client";

import { useTranslations } from "next-intl";
import { useState } from "react";

import { Button } from "@/components/ui/button";
import { Field, Input } from "@/components/ui/field";
import { api, errorText } from "@/lib/api";

export default function LoginPage() {
  const t = useTranslations("login");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function submit(form: FormData) {
    setBusy(true);
    setError(null);
    const { data, error } = await api.POST("/api/auth/login", {
      body: { email: String(form.get("email")), password: String(form.get("password")) },
    });
    setBusy(false);
    if (!data) {
      setError(errorText(error, t("error")));
      return;
    }
    const next = new URLSearchParams(window.location.search).get("next");
    // solo percorsi interni: niente redirect verso altri siti
    window.location.assign(next && next.startsWith("/") && !next.startsWith("//") ? next : "/");
  }

  return (
    <main className="flex min-h-screen items-center justify-center px-4">
      <form action={submit} className="w-full max-w-sm space-y-4 rounded-lg border border-border bg-surface p-6 shadow-sm">
        <div>
          <p className="text-lg font-bold">ProspectLens</p>
          <h1 className="mt-2 text-xl font-semibold">{t("title")}</h1>
          <p className="mt-1 text-sm text-muted">{t("intro")}</p>
        </div>
        <Field label={t("email")} htmlFor="email">
          <Input id="email" name="email" type="email" autoComplete="username" required />
        </Field>
        <Field label={t("password")} htmlFor="password">
          <Input id="password" name="password" type="password" autoComplete="current-password" required />
        </Field>
        {error && (
          <p role="alert" className="text-sm text-danger">
            {error}
          </p>
        )}
        <Button type="submit" variant="primary" className="w-full" disabled={busy}>
          {t("submit")}
        </Button>
      </form>
    </main>
  );
}
