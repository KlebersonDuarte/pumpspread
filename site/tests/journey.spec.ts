import { answer, expect, expectSaving, test, visit } from './sample';

test('a driver finds the saving of a city and changes the tank', async ({ page }) => {
  await visit(page);
  await expect(page.getByText('Quanto vale escolher o posto?')).toBeVisible();
  await expectSaving(page, /R\$\s10,00 em 50 litros de gasolina/);

  await page.getByRole('button', { name: 'Escolher minha cidade' }).click();
  await page.getByRole('combobox').fill('curi');
  await page.getByRole('option', { name: /Curitiba/ }).click();

  await expect(page.getByRole('heading', { level: 1 })).toHaveText(/Curitiba\s+PR/);
  await expectSaving(page, /R\$\s22,00 em 50 litros de gasolina/);
  await expect(page).toHaveURL(/#\/curitiba-pr$/);
  await expect(page).toHaveTitle(/^Curitiba PR/);

  await page.getByLabel('Litros no tanque').fill('40');
  await expectSaving(page, /R\$\s17,60 em 40 litros/);
  await expect(page).toHaveURL(/amount=40/);

  await page.getByText('Etanol', { exact: true }).click();
  await expectSaving(page, /R\$\s11,60 em 40 litros de etanol/);
  await expect(page).toHaveURL(/fuel=ethanol/);
});

test('the drums stop on the number that is read aloud', async ({ page }) => {
  await visit(page, '#/curitiba-pr');
  await expectSaving(page, /22,00/);
  await expect
    .poll(() =>
      page.evaluate(() =>
        [...document.querySelectorAll('.drum')].map((drum) => {
          const box = drum.getBoundingClientRect();
          const middle = box.top + box.height / 2;
          const digit = [...drum.querySelectorAll('.strip > *')].find((one) => {
            const place = one.getBoundingClientRect();
            return place.top <= middle && place.bottom > middle;
          });
          return digit?.textContent?.trim();
        }),
      ),
    )
    .toEqual(['0', '2', '2', '0', '0']);
});

test('going back returns to the city before', async ({ page }) => {
  await visit(page, '#/curitiba-pr');
  await page
    .getByRole('link', { name: /Maringá/ })
    .first()
    .click();
  await expect(page.getByRole('heading', { level: 1 })).toHaveText(/Maringá/);
  await page.goBack();
  await expect(page.getByRole('heading', { level: 1 })).toHaveText(/Curitiba/);
  await expectSaving(page, /22,00/);
});

test('English keeps the city and the choices', async ({ page }) => {
  await visit(page, '#/curitiba-pr?amount=40');
  await page.getByRole('button', { name: 'English' }).click();
  await expect(page.locator('html')).toHaveAttribute('lang', 'en');
  await expectSaving(page, /R\$\s?17\.60 on 40 liters of gasoline/);
  await expect(page).toHaveURL(/lang=en/);
  await page.reload();
  await expect(answer(page)).toContainText('Choosing the right station is worth');
});

test('turning the phone keeps the page inside the screen', async ({ page }) => {
  await page.setViewportSize({ width: 693, height: 390 });
  await visit(page, '#/curitiba-pr');
  await expectSaving(page, /22,00/);
  for (const [width, height] of [
    [375, 667],
    [320, 568],
    [844, 390],
    [360, 740],
  ] as const) {
    await page.setViewportSize({ width, height });
    await expect
      .poll(() => page.evaluate(() => document.documentElement.scrollWidth - innerWidth))
      .toBeLessThanOrEqual(0);
  }
});
