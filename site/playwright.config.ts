import { defineConfig, devices } from '@playwright/test';

const everywhere = /journey\.spec\.ts/;

export default defineConfig({
  testDir: 'tests',
  fullyParallel: true,
  forbidOnly: !!process.env.CI,
  workers: process.env.CI ? 2 : 4,
  reporter: process.env.CI ? 'list' : 'line',
  use: { baseURL: 'http://localhost:4311/PumpSpread/', locale: 'pt-BR' },
  webServer: {
    command: 'npm run preview',
    url: 'http://localhost:4311/PumpSpread/',
    reuseExistingServer: !process.env.CI,
  },
  projects: [
    { name: 'chromium', use: { ...devices['Desktop Chrome'] } },
    { name: 'firefox', use: { ...devices['Desktop Firefox'] }, testMatch: everywhere },
    { name: 'webkit', use: { ...devices['iPhone 15'] }, testMatch: everywhere },
  ],
});
