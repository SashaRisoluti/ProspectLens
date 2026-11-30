import AxeBuilder from "@axe-core/playwright";
import { expect, type Page } from "@playwright/test";

export const EMAIL = process.env.E2E_EMAIL ?? "e2e@example.com";
export const PASSWORD = process.env.E2E_PASSWORD ?? "";

export async function login(page: Page): Promise<void> {
  await page.goto("/login");
  await page.getByLabel("Email").fill(EMAIL);
  await page.getByLabel("Password").fill(PASSWORD);
  await page.getByRole("button", { name: "Accedi" }).click();
  await expect(page.getByRole("heading", { name: "Che cosa cerchi?" })).toBeVisible();
  // il tour parte da solo al primo accesso: si salta con Esc
  const tour = page.locator(".driver-popover");
  if (await tour.waitFor({ timeout: 2_000 }).then(() => true, () => false)) {
    await page.keyboard.press("Escape");
    await expect(tour).toBeHidden();
  }
}

/** Nessuna violazione grave o critica di accessibilità (WCAG 2.1 AA). */
export async function expectAccessible(page: Page): Promise<void> {
  const result = await new AxeBuilder({ page }).withTags(["wcag2a", "wcag2aa", "wcag21a", "wcag21aa"]).analyze();
  const serious = result.violations.filter((v) => v.impact === "serious" || v.impact === "critical");
  expect(serious.map((v) => `${v.id}: ${v.nodes.map((n) => n.target.join(" ")).join(", ")}`)).toEqual([]);
}
