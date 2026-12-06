"use client";

import { useTranslations } from "next-intl";
import { useState } from "react";

import { useSession } from "@/components/session";
import { useToast } from "@/components/toast";
import { Button } from "@/components/ui/button";
import { Field, Input, Select } from "@/components/ui/field";
import { Skeleton } from "@/components/ui/skeleton";
import { api, errorText } from "@/lib/api";
import { useApi } from "@/lib/use-api";

function Users() {
  const t = useTranslations("admin");
  const toast = useToast();
  const { me } = useSession();
  const users = useApi(async () => (await api.GET("/api/org/users")).data ?? [], []);
  const [resetId, setResetId] = useState<number | null>(null);
  const [password, setPassword] = useState("");

  return (
    <section aria-labelledby="adm-users" className="space-y-3">
      <h2 id="adm-users" className="text-lg font-semibold">
        {t("users")}
      </h2>
      <p className="text-sm text-muted">{t("users_help")}</p>
      <form
        className="grid gap-3 rounded-lg border border-border bg-surface p-4 sm:grid-cols-5"
        onSubmit={async (e) => {
          e.preventDefault();
          const f = new FormData(e.currentTarget);
          const r = await api.POST("/api/org/users", {
            body: {
              email: String(f.get("email")),
              full_name: String(f.get("full_name")),
              password: String(f.get("password")),
              role: f.get("role") === "org_admin" ? "org_admin" : "scout",
            },
          });
          if (r.data) {
            e.currentTarget.reset();
            users.reload();
          } else toast(errorText(r.error, t("error")));
        }}
      >
        <Field label={t("name")} htmlFor="nu-name">
          <Input id="nu-name" name="full_name" required />
        </Field>
        <Field label="Email" htmlFor="nu-email">
          <Input id="nu-email" name="email" type="email" required />
        </Field>
        <Field label={t("password")} htmlFor="nu-pw">
          <Input id="nu-pw" name="password" type="password" minLength={12} required autoComplete="new-password" />
        </Field>
        <Field label={t("role")} htmlFor="nu-role">
          <Select id="nu-role" name="role" defaultValue="scout">
            <option value="scout">{t("scout")}</option>
            <option value="org_admin">{t("org_admin")}</option>
          </Select>
        </Field>
        <div className="flex items-end">
          <Button type="submit" variant="primary">
            {t("create")}
          </Button>
        </div>
      </form>
      {users.loading && !users.data ? (
        <Skeleton className="h-24 w-full" />
      ) : (
        <div className="overflow-x-auto rounded-lg border border-border bg-surface">
          <table className="w-full text-sm">
            <caption className="sr-only">{t("users")}</caption>
            <thead className="border-b border-border bg-surface-2 text-xs text-muted">
              <tr>
                <th scope="col" className="px-3 py-2 text-left font-medium">{t("name")}</th>
                <th scope="col" className="px-3 py-2 text-left font-medium">Email</th>
                <th scope="col" className="px-3 py-2 text-left font-medium">{t("role")}</th>
                <th scope="col" className="px-3 py-2 text-left font-medium">{t("status")}</th>
                <th scope="col" className="px-3 py-2"><span className="sr-only">{t("actions")}</span></th>
              </tr>
            </thead>
            <tbody>
              {users.data?.map((u) => (
                <tr key={u.id} className="border-b border-border last:border-0">
                  <td className="px-3 py-2">{u.full_name}</td>
                  <td className="px-3 py-2">{u.email}</td>
                  <td className="px-3 py-2">{u.role === "org_admin" ? t("org_admin") : u.role === "scout" ? t("scout") : u.role}</td>
                  <td className="px-3 py-2">{u.is_active ? t("active") : t("inactive")}</td>
                  <td className="px-3 py-2">
                    {u.id !== me.id && (
                      <div className="flex flex-wrap items-center justify-end gap-2">
                        {resetId === u.id ? (
                          <form
                            className="flex items-center gap-1"
                            onSubmit={async (e) => {
                              e.preventDefault();
                              const r = await api.POST("/api/org/users/{user_id}/password", {
                                params: { path: { user_id: u.id } },
                                body: { password },
                              });
                              if (r.response.ok) {
                                toast(t("password_done", { name: u.full_name }));
                                setResetId(null);
                                setPassword("");
                              } else toast(errorText(r.error, t("error")));
                            }}
                          >
                            <label htmlFor={`rp-${u.id}`} className="sr-only">{t("new_password", { name: u.full_name })}</label>
                            <Input id={`rp-${u.id}`} type="password" minLength={12} required autoComplete="new-password" value={password} onChange={(e) => setPassword(e.target.value)} className="h-8 w-44" />
                            <Button type="submit" size="sm" variant="primary">{t("save")}</Button>
                          </form>
                        ) : (
                          <Button size="sm" onClick={() => setResetId(u.id)}>{t("reset_password")}</Button>
                        )}
                        <Button
                          size="sm"
                          variant={u.is_active ? "danger" : "secondary"}
                          onClick={async () => {
                            await api.PATCH("/api/org/users/{user_id}", { params: { path: { user_id: u.id } }, body: { is_active: !u.is_active } });
                            users.reload();
                          }}
                        >
                          {u.is_active ? t("deactivate") : t("activate")}
                        </Button>
                      </div>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </section>
  );
}

function LeagueStrength() {
  const t = useTranslations("admin");
  const toast = useToast();
  const rows = useApi(async () => (await api.GET("/api/admin/league-strength")).data ?? [], []);
  const [draft, setDraft] = useState<Record<number, string>>({});

  return (
    <section aria-labelledby="adm-ls" className="space-y-3">
      <h2 id="adm-ls" className="text-lg font-semibold">
        {t("league_strength")}
      </h2>
      <p className="text-sm text-muted">{t("league_strength_help")}</p>
      {rows.loading && !rows.data ? (
        <Skeleton className="h-24 w-full" />
      ) : (
        <div className="overflow-x-auto rounded-lg border border-border bg-surface">
          <table className="w-full text-sm">
            <caption className="sr-only">{t("league_strength")}</caption>
            <thead className="border-b border-border bg-surface-2 text-xs text-muted">
              <tr>
                <th scope="col" className="px-3 py-2 text-left font-medium">{t("competition")}</th>
                <th scope="col" className="px-3 py-2 text-left font-medium">{t("default")}</th>
                <th scope="col" className="px-3 py-2 text-left font-medium">{t("movers")}</th>
                <th scope="col" className="px-3 py-2 text-left font-medium">{t("coefficient")}</th>
                <th scope="col" className="px-3 py-2 text-left font-medium">{t("source")}</th>
                <th scope="col" className="px-3 py-2"><span className="sr-only">{t("actions")}</span></th>
              </tr>
            </thead>
            <tbody>
              {rows.data?.map((r) => {
                const label = `${r.name}${r.group_code ? ` ${r.group_code}` : ""}`;
                return (
                  <tr key={r.competition_id} className="border-b border-border last:border-0">
                    <td className="px-3 py-2">{label}</td>
                    <td className="px-3 py-2 tabular-nums">{r.default_coefficient.toFixed(2)}</td>
                    <td className="px-3 py-2 tabular-nums">{r.n_movers}</td>
                    <td className="px-3 py-2">
                      <label htmlFor={`ls-${r.competition_id}`} className="sr-only">{t("coefficient")}: {label}</label>
                      <Input
                        id={`ls-${r.competition_id}`}
                        type="number"
                        step={0.05}
                        min={-5}
                        max={5}
                        className="h-8 w-24"
                        value={draft[r.competition_id] ?? r.coefficient.toFixed(2)}
                        onChange={(e) => setDraft({ ...draft, [r.competition_id]: e.target.value })}
                      />
                    </td>
                    <td className="px-3 py-2">{r.source === "admin" ? t("fixed") : t("estimated")}</td>
                    <td className="px-3 py-2">
                      <div className="flex justify-end gap-2">
                        <Button
                          size="sm"
                          variant="primary"
                          disabled={draft[r.competition_id] === undefined}
                          onClick={async () => {
                            const res = await api.PUT("/api/admin/league-strength/{competition_id}", {
                              params: { path: { competition_id: r.competition_id } },
                              body: { coefficient: Number(draft[r.competition_id]) },
                            });
                            if (res.data) {
                              setDraft((d) => Object.fromEntries(Object.entries(d).filter(([k]) => Number(k) !== r.competition_id)));
                              toast(t("effective_next"));
                              rows.reload();
                            } else toast(errorText(res.error, t("error")));
                          }}
                        >
                          {t("fix")}
                        </Button>
                        {r.source === "admin" && (
                          <Button
                            size="sm"
                            onClick={async () => {
                              await api.DELETE("/api/admin/league-strength/{competition_id}", { params: { path: { competition_id: r.competition_id } } });
                              toast(t("effective_next"));
                              rows.reload();
                            }}
                          >
                            {t("release")}
                          </Button>
                        )}
                      </div>
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      )}
    </section>
  );
}

function DataStatus() {
  const t = useTranslations("admin");
  const rows = useApi(async () => (await api.GET("/api/admin/data-status")).data ?? [], []);
  return (
    <section aria-labelledby="adm-ds" className="space-y-3">
      <h2 id="adm-ds" className="text-lg font-semibold">
        {t("data_status")}
      </h2>
      <p className="text-sm text-muted">{t("data_status_help")}</p>
      {rows.loading && !rows.data ? (
        <Skeleton className="h-24 w-full" />
      ) : (
        <div tabIndex={0} role="region" aria-labelledby="adm-ds" className="max-h-[28rem] overflow-auto rounded-lg border border-border bg-surface">
          <table className="w-full text-sm">
            <caption className="sr-only">{t("data_status")}</caption>
            <thead className="sticky top-0 border-b border-border bg-surface-2 text-xs text-muted">
              <tr>
                {["competition", "season", "source", "imported", "matches", "stat_rows", "appearances"].map((k) => (
                  <th key={k} scope="col" className="px-3 py-2 text-left font-medium">{t(k)}</th>
                ))}
              </tr>
            </thead>
            <tbody>
              {rows.data?.map((r, i) => (
                <tr key={i} className="border-b border-border last:border-0">
                  <td className="px-3 py-2">{r.competition}{r.group_code ? ` ${r.group_code}` : ""}</td>
                  <td className="px-3 py-2">{r.season}</td>
                  <td className="px-3 py-2">{r.source}</td>
                  <td className="px-3 py-2">{new Date(r.fetched_at).toLocaleDateString("it-IT")}</td>
                  <td className="px-3 py-2 tabular-nums">{r.matches}</td>
                  <td className="px-3 py-2 tabular-nums">{r.stat_rows}</td>
                  <td className="px-3 py-2 tabular-nums">{r.appearances === 0 ? <span className="text-muted">{t("none")}</span> : r.appearances}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </section>
  );
}

export default function AdminPage() {
  const t = useTranslations("admin");
  const { me } = useSession();
  if (me.role === "scout") return <p role="alert">{t("forbidden")}</p>;
  return (
    <div className="space-y-8">
      <h1 className="text-2xl font-bold">{t("title")}</h1>
      <Users />
      <LeagueStrength />
      <DataStatus />
    </div>
  );
}
