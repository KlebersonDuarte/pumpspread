import { test as base, expect, type Page, type Route } from '@playwright/test';
import { sampleFiles } from '../scripts/sample.mjs';

export { expect };

const NAME = /\/data\/(.+)$/;

export async function serve(route: Route, files = sampleFiles(), headers = {}) {
  const name = NAME.exec(new URL(route.request().url()).pathname)?.[1] ?? '';
  const content = files.get(name);
  await (content === undefined
    ? route.fulfill({ status: 404, contentType: 'text/html', body: 'not here' })
    : route.fulfill({
        contentType: 'application/json',
        headers: { date: new Date().toUTCString(), ...headers },
        body: JSON.stringify(content),
      }));
}

export const test = base.extend({
  page: async ({ page }, use) => {
    const problems: string[] = [];
    page.on('pageerror', (error) => problems.push(String(error)));
    await page.route('**/data/**', (route) => serve(route));
    await use(page);
    expect(problems).toEqual([]);
  },
});

export async function visit(page: Page, hash = '') {
  await page.goto(hash);
  await expect(page.getByRole('heading', { level: 1 })).toBeVisible();
}

export function answer(page: Page) {
  return page.locator('#answer');
}

export async function expectSaving(page: Page, text: string | RegExp) {
  await expect(answer(page).locator('.sr-only[aria-live]')).toHaveText(text);
}
