import { defineConfig } from '@playwright/test';

// E2E run against a production build (`vite preview`) with a live API behind it.
const port = Number(process.env.E2E_PORT ?? 4173);
const baseURL = process.env.E2E_BASE_URL ?? `http://127.0.0.1:${port}`;

export default defineConfig({
  testDir: './e2e',
  fullyParallel: false,
  workers: 1,
  retries: 0,
  timeout: 45_000,
  reporter: [['list'], ['html', { open: 'never', outputFolder: 'playwright-report' }]],
  use: {
    baseURL,
    trace: 'retain-on-failure',
    screenshot: 'only-on-failure',
    reducedMotion: 'reduce',
    viewport: { width: 1280, height: 800 },
  },
  projects: [
    { name: 'desktop-chromium', use: { browserName: 'chromium' } },
    {
      name: 'mobile-chromium',
      use: {
        browserName: 'chromium',
        viewport: { width: 390, height: 844 },
        isMobile: true,
        hasTouch: true,
      },
    },
  ],
  webServer: process.env.E2E_NO_WEBSERVER
    ? undefined
    : {
        command: 'npm run preview',
        url: baseURL,
        env: { VITE_API_PROXY: process.env.E2E_API_URL ?? 'http://127.0.0.1:8000' },
        reuseExistingServer: true,
        timeout: 60_000,
      },
});
