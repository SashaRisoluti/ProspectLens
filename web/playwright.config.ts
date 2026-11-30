import { defineConfig, devices } from "@playwright/test";

// Richiede l'API avviata con dati mock (make up && make seed) e un utente di prova:
// `make e2e` crea l'utente e lancia questi test.
export default defineConfig({
  testDir: "./e2e",
  timeout: 120_000, // il flusso principale deve stare sotto i 2 minuti
  retries: process.env.CI ? 1 : 0,
  reporter: process.env.CI ? "github" : "list",
  use: {
    baseURL: process.env.E2E_BASE_URL ?? "http://localhost:3000",
    locale: "it-IT",
    trace: "retain-on-failure",
  },
  projects: [
    { name: "desktop", use: { ...devices["Desktop Chrome"] } },
    { name: "tablet", use: { ...devices["Desktop Chrome"], viewport: { width: 820, height: 1180 } } },
  ],
  webServer: {
    command: "npm run start -- --port 3000",
    url: "http://localhost:3000/login",
    reuseExistingServer: !process.env.CI,
    timeout: 120_000,
  },
});
