import { expect, test } from "@playwright/test";

import { expectAccessible, login } from "./helpers";

test("trova un terzino in crescita in Serie D e aggiungilo alla shortlist", async ({ page }, info) => {
  const start = Date.now();
  const listName = `Terzini E2E ${info.project.name} ${start}`;
  await login(page);

  await page.getByRole("link", { name: "Terzini under 21 in crescita in Serie D" }).click();
  await expect(page.getByRole("heading", { name: /Risultati · Crescita rapida/ })).toBeVisible();
  const firstRow = page.locator("tbody tr").first();
  await expect(firstRow).toContainText("Terzino");
  await expect(firstRow).toContainText("Serie D");
  const player = (await firstRow.getByRole("link").first().innerText()).trim();

  await firstRow.getByRole("button", { name: `Aggiungi ${player} alla shortlist` }).click();
  await page.getByLabel("Nome della shortlist").fill(listName);
  await page.getByRole("button", { name: "Crea" }).click();
  await expect(page.getByRole("status").filter({ hasText: `${player} aggiunto a «${listName}»` })).toBeVisible();

  await page.getByRole("navigation", { name: "Navigazione principale" }).getByRole("link", { name: "Shortlist" }).click();
  await page.getByRole("link", { name: new RegExp(listName) }).click();
  await expect(page.getByRole("link", { name: player })).toBeVisible();
  expect(Date.now() - start).toBeLessThan(120_000);

  // pulizia: la shortlist di prova non resta nel database demo
  page.once("dialog", (d) => d.accept());
  await page.getByRole("button", { name: "Elimina shortlist" }).click();
  await expect(page.getByRole("heading", { name: "Shortlist" })).toBeVisible();
});

test("rimuovere dalla shortlist si può annullare", async ({ page }, info) => {
  await login(page);
  await page.goto("/cerca?goal=longevity&macro=DF");
  const firstRow = page.locator("tbody tr").first();
  const player = (await firstRow.getByRole("link").first().innerText()).trim();
  await firstRow.getByRole("button", { name: `Aggiungi ${player} alla shortlist` }).click();
  const listName = `Annulla E2E ${info.project.name} ${Date.now()}`;
  await page.getByLabel("Nome della shortlist").fill(listName);
  await page.getByRole("button", { name: "Crea" }).click();
  await expect(page.getByRole("status").filter({ hasText: player })).toBeVisible();

  await page.goto("/shortlist");
  await page.getByRole("link", { name: new RegExp(listName) }).click();
  await page.getByRole("button", { name: `Togli ${player}` }).click();
  await expect(page.getByRole("link", { name: player })).toHaveCount(0);
  await page.getByRole("status").filter({ hasText: "tolto" }).getByRole("button", { name: "Annulla" }).click();
  await expect(page.getByRole("link", { name: player })).toBeVisible();

  page.once("dialog", (d) => d.accept());
  await page.getByRole("button", { name: "Elimina shortlist" }).click();
});

test("profilo, confronto e glossario mostrano legende e aiuti", async ({ page }) => {
  await login(page);
  await page.goto("/cerca?goal=growth");
  await page.locator("tbody tr").first().getByRole("link").first().click();
  await expect(page.getByRole("heading", { name: "Le tre lenti" })).toBeVisible();
  await expect(page.getByRole("region", { name: "Legenda" })).toBeVisible();
  await expect(page.getByText("Come leggere", { exact: false }).or(page.getByText("Percentili per metrica"))).toBeVisible();
  await page.getByRole("button", { name: /^Aiuto: / }).first().click();
  await expect(page.getByRole("dialog")).toBeVisible();

  await page.goto("/glossario");
  await page.getByPlaceholder("Cerca un termine").fill("shrinkage");
  await expect(page.getByText("Shrinkage", { exact: true })).toBeVisible();
});

test("accessibilità delle pagine principali", async ({ page }) => {
  await page.goto("/login");
  await expectAccessible(page);
  await login(page);
  await expectAccessible(page);
  for (const url of ["/cerca?goal=growth", "/shortlist", "/glossario", "/confronto"]) {
    await page.goto(url);
    await page.waitForLoadState("networkidle");
    await expectAccessible(page);
  }
  await page.goto("/cerca?goal=growth");
  await page.locator("tbody tr").first().getByRole("link").first().click();
  await expect(page.getByRole("heading", { name: "Le tre lenti" })).toBeVisible();
  await expectAccessible(page);
});

test("accessibilità nel tema scuro", async ({ page }) => {
  await login(page);
  await page.getByLabel("Tema scuro").check();
  await expect(page.locator("html")).toHaveClass(/dark/);
  for (const url of ["/", "/cerca?goal=growth", "/glossario"]) {
    await page.goto(url);
    await page.waitForLoadState("networkidle");
    await expectAccessible(page);
  }
  await page.goto("/cerca?goal=growth");
  await page.locator("tbody tr").first().getByRole("link").first().click();
  await expect(page.getByRole("heading", { name: "Le tre lenti" })).toBeVisible();
  await expectAccessible(page);
});
