import AxeBuilder from '@axe-core/playwright';
import type { Page } from '@playwright/test';
import { answer, expect, expectSaving, test, visit } from './sample';

const CITIES = ['', '#/santa-cruz-do-capibaribe-pe', '#/sao-jose-do-vale-do-rio-preto-rj'];
const WIDTHS = [320, 360, 390, 719, 720, 768, 1024, 1440, 1920];

async function cutTexts(page: Page) {
  return page.evaluate(() => {
    const wide = document.documentElement.scrollWidth - innerWidth;
    const cut = [...document.querySelectorAll<HTMLElement>('h1, h2, h3, a, button, dd, p, label')]
      .filter((one) => !one.closest('dialog, .sr-only, .skip') && !one.matches('.sr-only, .skip'))
      .filter((one) => {
        const box = one.getBoundingClientRect();
        return box.width > 0 && (box.left < -1 || box.right > innerWidth + 1);
      })
      .map((one) => one.textContent?.trim().slice(0, 40));
    const spilled = [...document.querySelectorAll<HTMLElement>('main button, main h1, main a')]
      .filter((one) => one.scrollWidth > one.clientWidth + 1 && one.clientWidth > 0)
      .map((one) => one.textContent?.trim().slice(0, 40));
    return { wide, cut: [...cut, ...spilled] };
  });
}

async function overlappingSigns(page: Page) {
  return page.evaluate(() => {
    const signs = [...document.querySelectorAll('.road .post')].map((one) => ({
      text: one.textContent,
      box: one.getBoundingClientRect(),
    }));
    return signs.flatMap((one, index) =>
      signs
        .slice(index + 1)
        .filter(
          ({ box }) =>
            box.left < one.box.right &&
            one.box.left < box.right &&
            box.top < one.box.bottom &&
            one.box.top < box.bottom,
        )
        .map(({ text }) => `${one.text} / ${text}`),
    );
  });
}

for (const width of WIDTHS) {
  test(`nothing is cut at ${width} px`, async ({ page }) => {
    await page.setViewportSize({ width, height: 800 });
    for (const hash of CITIES) {
      await visit(page, hash);
      await expect(
        page.getByRole('heading', { name: 'Onde escolher bem vale mais' }),
      ).toBeVisible();
      expect(await cutTexts(page), hash).toEqual({ wide: 0, cut: [] });
      expect(await overlappingSigns(page), hash).toEqual([]);
    }
  });
}

for (const width of [320, 390, 768, 1024, 1440]) {
  test(`text at twice the size fits at ${width} px`, async ({ page }) => {
    await page.setViewportSize({ width, height: 800 });
    await visit(page, '#/santa-cruz-do-capibaribe-pe');
    await page.addStyleTag({ content: 'html { font-size: 200% !important }' });
    await expectSaving(page, /12,00/);
    await expect.poll(() => cutTexts(page)).toEqual({ wide: 0, cut: [] });
    await expect.poll(() => overlappingSigns(page)).toEqual([]);
  });
}

test('an unknown city with large text fits beside the pump', async ({ page }) => {
  await page.setViewportSize({ width: 768, height: 900 });
  await visit(page, '#/nao-existe-zz');
  await page.addStyleTag({ content: 'html { font-size: 200% !important }' });
  await expect(page.getByText('Não encontramos essa cidade')).toBeVisible();
  await expect.poll(() => cutTexts(page)).toEqual({ wide: 0, cut: [] });
});

for (const [width, height] of [
  [320, 480],
  [844, 390],
] as const) {
  test(`the search works with large text at ${width} by ${height} px`, async ({ page }) => {
    await page.setViewportSize({ width, height });
    await visit(page);
    await page.addStyleTag({ content: 'html { font-size: 200% !important }' });
    await page.getByRole('button', { name: 'Escolher minha cidade' }).click();
    await page.getByRole('combobox').fill('sao jose do hortencio');
    const name = page.getByRole('option').locator('.name');
    await expect(name).toHaveText('São José do Hortêncio');
    expect(await name.evaluate((one) => one.clientWidth)).toBeGreaterThan(140);
    await expect(page.getByRole('button', { name: 'Fechar' })).toBeInViewport();
    await page.getByRole('combobox').fill('maringa');
    await page.getByRole('option', { name: /Maringá/ }).click();
    await expect(page.getByRole('heading', { level: 1 })).toHaveText(/Maringá/);
    await page.getByRole('button', { name: 'Trocar de cidade' }).click();
    await page.getByRole('button', { name: 'Ver o Brasil inteiro' }).click();
    await expect(page.getByRole('heading', { level: 1 })).toHaveText(/Brasil/);
  });
}

test('high contrast colors keep every choice visible', async ({ page }) => {
  await page.emulateMedia({ forcedColors: 'active' });
  await visit(page, '#/curitiba-pr');
  await expectSaving(page, /22,00/);
  const background = (selector: string) =>
    page
      .locator(selector)
      .first()
      .evaluate((one) => getComputedStyle(one).backgroundColor);
  expect(await background('label.chosen')).not.toBe(await background('label:not(.chosen)'));
  expect(await background('.money [aria-pressed=true]')).not.toBe(
    await background('.money [aria-pressed=false]'),
  );
  await page.getByRole('button', { name: 'Trocar de cidade' }).click();
  expect(await background('[role=option][aria-selected=true]')).not.toBe(
    await background('[role=option][aria-selected=false]'),
  );
});

for (const colorScheme of ['light', 'dark'] as const) {
  test(`no accessibility violation, ${colorScheme}`, async ({ page }) => {
    await page.emulateMedia({ colorScheme, reducedMotion: 'reduce' });
    for (const hash of ['', '#/curitiba-pr', '#/acrelandia-ac']) {
      await visit(page, hash);
      await expect(
        page.getByRole('heading', { name: 'Onde escolher bem vale mais' }),
      ).toBeVisible();
      const { violations } = await new AxeBuilder({ page }).analyze();
      expect(violations.map(({ id, nodes }) => [id, nodes.map((n) => n.html)])).toEqual([]);
    }
    await page.getByRole('button', { name: 'Trocar de cidade' }).click();
    await page.getByRole('combobox').fill('sao');
    const { violations } = await new AxeBuilder({ page }).include('dialog').analyze();
    expect(violations.map(({ id, nodes }) => [id, nodes.map((n) => n.html)])).toEqual([]);
  });
}

test('everything works with the keyboard', async ({ page }) => {
  await visit(page);
  await expectSaving(page, /10,00/);
  await page.keyboard.press('Tab');
  await expect(page.locator('.skip')).toBeFocused();
  await page.keyboard.press('Enter');
  await expect(answer(page)).toBeFocused();
  await expect(page).not.toHaveURL(/#answer/);

  const choose = page.getByRole('button', { name: 'Escolher minha cidade' });
  await choose.focus();
  await page.keyboard.press('Enter');
  await expect(page.getByRole('combobox')).toBeFocused();
  await page.keyboard.press('Escape');
  await expect(page.getByRole('dialog')).toBeHidden();
  await expect(choose).toBeFocused();

  await page.keyboard.press('Enter');
  await page.keyboard.type('MARINGA');
  await page.keyboard.press('Enter');
  await expect(page.getByRole('heading', { level: 1 })).toHaveText(/Maringá/);
  await expect(page.getByRole('dialog')).toBeHidden();

  await page.getByLabel('Litros no tanque').focus();
  await page.keyboard.press('End');
  await expectSaving(page, /em 200 litros/);

  const month = page.getByLabel('Mês mostrado no gráfico');
  await month.focus();
  const before = await month.getAttribute('aria-valuetext');
  await page.keyboard.press('PageDown');
  await expect(month).not.toHaveAttribute('aria-valuetext', before!);
});

test('double taps and quick choices do not break the search', async ({ page }) => {
  await visit(page);
  await page.getByRole('button', { name: 'Escolher minha cidade' }).dblclick();
  await expect(page.getByRole('dialog')).toBeVisible();
  await page.getByRole('combobox').fill('   ');
  await expect(page.getByText('Capitais')).toBeVisible();
  await page.getByRole('combobox').fill("pau d'arco");
  await page.getByRole('option').dblclick();
  await expect(page.getByRole('heading', { level: 1 })).toHaveText(/Pau D'Arco/);
  await expect(page.getByRole('dialog')).toBeHidden();
});

test('reduced motion stops the car and the drums', async ({ page }) => {
  await page.emulateMedia({ reducedMotion: 'reduce' });
  await visit(page, '#/curitiba-pr');
  await expectSaving(page, /22,00/);
  const moving = await page.evaluate(
    () =>
      document
        .getAnimations()
        .filter((one) => Number(one.effect?.getComputedTiming().duration) > 100).length,
  );
  expect(moving).toBe(0);
});
