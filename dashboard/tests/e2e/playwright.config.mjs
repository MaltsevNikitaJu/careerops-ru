// playwright.config.mjs — e2e-смоук витрины на мок-API.
//
// Два webServer: мок (порт из E2E_API_PORT, node stdlib) и vite dev на
// 5199; порт мока прокидывается в vite через env E2E_API_PORT (правка
// vite.config.js: target прокси = process.env.E2E_API_PORT ?? 8765), так
// что боевой API на 8765 не нужен и конфликт с ним невозможен.
// Запуск: npx playwright test --config tests/e2e/playwright.config.mjs
// (из dashboard/; npm run test:e2e).
import { defineConfig } from '@playwright/test'
import { fileURLToPath } from 'node:url'

const DASH = fileURLToPath(new URL('../..', import.meta.url))  // dashboard/
const API_PORT = process.env.E2E_API_PORT || '8799'
const APP_PORT = 5199

export default defineConfig({
  testDir: '.',
  timeout: 30_000,
  retries: 0,
  reporter: [['line']],
  outputDir: fileURLToPath(new URL('../../test-results', import.meta.url)),
  use: { baseURL: `http://localhost:${APP_PORT}` },
  webServer: [
    {
      command: 'node tests/e2e/mock-api.mjs',
      url: `http://127.0.0.1:${API_PORT}/api/overview`,
      cwd: DASH,
      env: { ...process.env, E2E_API_PORT: API_PORT },
      reuseExistingServer: !process.env.CI,
      stdout: 'ignore',
    },
    {
      command: 'npx vite --port 5199 --strictPort',
      url: `http://localhost:${APP_PORT}/`,
      cwd: DASH,
      env: { ...process.env, E2E_API_PORT: API_PORT },
      reuseExistingServer: !process.env.CI,
      stdout: 'ignore',
    },
  ],
})
