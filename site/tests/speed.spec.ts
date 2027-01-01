import { devices, expect, test } from '@playwright/test';

const { defaultBrowserType: _, ...phone } = devices['Pixel 7'];
test.use(phone);

test('the answer arrives within 2 seconds on a 4G phone', async ({ page }) => {
  const session = await page.context().newCDPSession(page);
  await session.send('Network.emulateNetworkConditions', {
    offline: false,
    latency: 170,
    downloadThroughput: (9_000_000 / 8) | 0,
    uploadThroughput: (9_000_000 / 8) | 0,
  });
  await session.send('Emulation.setCPUThrottlingRate', { rate: 4 });
  await page.addInitScript(() => {
    new MutationObserver((_, observer) => {
      if (!document.querySelector('#answer .drums')) return;
      observer.disconnect();
      requestAnimationFrame(() => performance.mark('answer'));
    }).observe(document, { childList: true, subtree: true });
  });
  await page.goto('#/curitiba-pr');
  await expect(page.locator('#answer .drums')).toBeVisible();
  const time = await page.evaluate(() => performance.getEntriesByName('answer')[0]!.startTime);
  console.log(`answer after ${Math.round(time)} ms`);
  expect(time).toBeLessThan(2000);
});
