import { defineConfig, devices } from "@playwright/test"

// La API sirve la interfaz exportada en el mismo origen (ADR-004): basta con levantar uvicorn.
export default defineConfig({
  testDir: "./tests",
  // Las pruebas comparten la base y el límite de peticiones por IP: en serie para que sean repetibles.
  workers: 1,
  fullyParallel: false,
  retries: process.env.CI ? 1 : 0,
  timeout: 60_000,
  expect: { timeout: 10_000 },
  reporter: [["list"], ["html", { open: "never", outputFolder: "informe" }]],
  outputDir: "resultados",
  use: {
    baseURL: process.env.BASE_URL ?? "http://127.0.0.1:8000",
    locale: "es-CO",
    trace: "retain-on-failure",
    screenshot: "only-on-failure",
  },
  projects: [
    { name: "escritorio", use: { ...devices["Desktop Chrome"] } },
    { name: "celular", use: { ...devices["Pixel 7"] }, testMatch: /publico\.spec\.ts/ },
  ],
})
