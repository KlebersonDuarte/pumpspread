import { sampleFiles } from '../scripts/sample.mjs';
import { answer, expect, expectSaving, serve, test, visit } from './sample';

const heading = { level: 1 } as const;

test('few stations show the prices without a saving', async ({ page }) => {
  await visit(page, '#/alegrete-rs');
  await expect(answer(page)).toContainText('só encontrou 3 postos');
  await expect(answer(page).locator('.drums')).toHaveCount(0);
});

test('a city where most charge the lowest price does not promise a saving', async ({ page }) => {
  await visit(page, '#/aracaju-se');
  await expect(answer(page)).toContainText('pelo menos metade dos postos já cobra o menor preço');
});

test('a fuel not found offers the others', async ({ page }) => {
  await visit(page, '#/santarem-pa');
  await expect(answer(page)).toContainText('não encontrou gasolina em Santarém');
  await page.getByText('Etanol', { exact: true }).click();
  await expectSaving(page, /de etanol/);
});

test('a city that left the survey shows its past and its neighbors', async ({ page }) => {
  await visit(page, '#/sao-jose-do-vale-do-rio-preto-rj');
  await expect(answer(page)).toContainText('19 a 25 de julho de 2010');
  await expect(page.getByText('Gasolina: os preços enquanto')).toBeVisible();
  await answer(page).getByRole('link', { name: 'Rio de Janeiro' }).click();
  await expect(page.getByRole('heading', heading)).toHaveText(/Rio de Janeiro/);
});

test('a city that left without a complete month promises no chart', async ({ page }) => {
  await visit(page, '#/acrelandia-ac');
  await expect(answer(page)).toContainText('A última pesquisa ali foi');
  await expect(answer(page)).not.toContainText('mais abaixo');
  await expect(answer(page)).toContainText('Nenhuma cidade deste estado');
  await expect(page.locator('.years')).toHaveCount(0);
});

test('a city never surveyed is known by name', async ({ page }) => {
  await visit(page, '#/cabixi-ro');
  await expect(page.getByRole('heading', heading)).toHaveText(/Cabixi\s+RO/);
  await expect(answer(page)).toContainText('não é uma delas');
});

for (const hash of ['#/nao-existe-zz', '#/toString-x', '#/curitiba']) {
  test(`the wrong address ${hash} still answers`, async ({ page }) => {
    await visit(page, hash);
    await expect(page.getByText('Não encontramos essa cidade')).toBeVisible();
    await expectSaving(page, /R\$\s10,00/);
    await expect(page.getByRole('button', { name: 'Escolher minha cidade' })).toBeVisible();
  });
}

test('absurd options fall back to usable ones', async ({ page }) => {
  await visit(page, '#/curitiba-pr?fuel=water&amount=-7&limit=9999&lang=xx');
  await expectSaving(page, /R\$\s0,44 em 1 litro de gasolina/);
  await visit(page, '#/../../etc/passwd?amount=1e999');
  await expectSaving(page, /R\$\s10,00/);
});

test('cooking gas is counted in cylinders and resets the amount', async ({ page }) => {
  await visit(page, '#/curitiba-pr?amount=80');
  await page.getByText('Gás de cozinha', { exact: true }).click();
  await expectSaving(page, /R\$\s10,00 em 1 botijão/);
  await expect(answer(page)).toContainText('65 revendas');
});

test('an older week is told', async ({ page }) => {
  await visit(page, '#/curitiba-pr?fuel=cng');
  await expect(answer(page)).toContainText('não apareceu na semana mais nova');
});

test('a weak newest week gives way to the last good one', async ({ page }) => {
  await visit(page, '#/natal-rn');
  await expectSaving(page, /15,00/);
  await expect(answer(page)).toContainText('A semana mais nova só teve 2 postos');
  await expect(answer(page)).not.toContainText('maior economia entre');
  await expect(page.getByText(/^Pesquisa de \d/)).toBeVisible();
});

test('old data is told, by the clock of the server', async ({ page }) => {
  await page.unroute('**/data/**');
  const late = new Date(Date.now() + 40 * 86_400_000).toUTCString();
  await page.route('**/data/**', (route) => serve(route, sampleFiles(), { date: late }));
  await visit(page, '#/curitiba-pr');
  await expect(page.getByText(/Estes preços têm \d+ dias/)).toBeVisible();
});

test('a wrong clock on the device does not invent old data', async ({ page }) => {
  await page.clock.setFixedTime(new Date('2031-01-01'));
  await visit(page, '#/curitiba-pr');
  await expectSaving(page, /22,00/);
  await expect(page.getByText(/Estes preços têm/)).toHaveCount(0);
});

test('without connection the first visit offers to try again', async ({ page }) => {
  await page.unroute('**/data/**');
  await page.route('**/data/**', (route) => route.abort());
  await visit(page, '#/curitiba-pr');
  await expect(answer(page)).toContainText('Os preços não carregaram');
  await page.unroute('**/data/**');
  await page.route('**/data/**', (route) => serve(route));
  await page.getByRole('button', { name: 'Tentar de novo' }).click();
  await expectSaving(page, /22,00/);
  await expect(page.getByRole('heading', { name: 'Onde escolher bem vale mais' })).toBeVisible();
});

test('losing the connection keeps the city on the screen', async ({ page }) => {
  await visit(page, '#/curitiba-pr');
  await expectSaving(page, /22,00/);
  await page.unroute('**/data/**');
  await page.route('**/data/**', (route) => route.fulfill({ status: 503 }));
  await page
    .getByRole('link', { name: /Maringá/ })
    .first()
    .click();
  await expect(page.getByRole('alert')).toContainText('Os preços não carregaram');
  await expect(page.getByRole('heading', heading)).toHaveText(/Curitiba/);
  await expectSaving(page, /22,00/);
});

test('only the last city chosen appears, whatever arrives first', async ({ page }) => {
  await visit(page);
  await page.route('**/cities/curitiba-pr.json', async (route) => {
    await new Promise((done) => setTimeout(done, 900));
    await serve(route).catch(() => {});
  });
  await page.evaluate(() => (location.hash = '#/curitiba-pr'));
  await page.evaluate(() => (location.hash = '#/recife-pe'));
  await expect(page.getByRole('heading', heading)).toHaveText(/Recife/);
  await page.waitForTimeout(1200);
  await expect(page.getByRole('heading', heading)).toHaveText(/Recife/);
});

test('a page left open takes the new prices when the person returns', async ({ page }) => {
  await page.clock.install();
  await visit(page, '#/curitiba-pr');
  await expectSaving(page, /22,00/);
  const newer = sampleFiles(new Date(Date.now() + 1000));
  newer.get('cities/curitiba-pr.json').now.gasoline.spread = 6000;
  newer.get('cities/curitiba-pr.json').now.gasoline.low -= 1600;
  await page.unroute('**/data/**');
  await page.route('**/data/**', (route) => serve(route, newer));
  await page.clock.fastForward('45:00');
  await page.evaluate(() => document.dispatchEvent(new Event('visibilitychange')));
  await expectSaving(page, /30,00/);
});

test('a name with markup is only text', async ({ page }) => {
  const files = sampleFiles();
  files.get('cities/curitiba-pr.json').name = '<img src=x onerror=alert(1)>';
  await page.unroute('**/data/**');
  await page.route('**/data/**', (route) => serve(route, files));
  await visit(page, '#/curitiba-pr');
  await expect(page.getByRole('heading', heading)).toContainText('<img');
  await expect(page.locator('h1 img')).toHaveCount(0);
});

test('changing the choices asks the server for nothing', async ({ page }) => {
  await visit(page, '#/curitiba-pr');
  await expectSaving(page, /22,00/);
  await expect(page.getByRole('heading', { name: 'Onde escolher bem vale mais' })).toBeVisible();
  const asked: string[] = [];
  await page.unroute('**/data/**');
  await page.route('**/data/**', (route) => {
    asked.push(route.request().url());
    return route.abort();
  });
  await page.getByLabel('Litros no tanque').fill('40');
  await expectSaving(page, /17,60/);
  await page.getByText('Etanol', { exact: true }).click();
  await expectSaving(page, /de etanol/);
  await page.getByLabel('Com etanol, seu carro anda').fill('75');
  await expect(page).toHaveURL(/limit=75/);
  await page.getByRole('button', { name: 'English' }).click();
  await expectSaving(page, /of ethanol/);
  await expect(page.getByRole('alert')).toHaveCount(0);
  expect(asked).toEqual([]);
});

test('a list of cities that failed comes back when the search opens', async ({ page }) => {
  await page.route('**/data/cities.json', (route) => route.abort());
  await visit(page, '#/curitiba-pr');
  await expectSaving(page, /22,00/);
  await page.getByRole('button', { name: 'Trocar de cidade' }).click();
  await page.getByRole('combobox').fill('maringa');
  await expect(page.getByText('A lista de cidades não carregou inteira')).toHaveCount(1);
  await expect(page.getByText('Nenhuma cidade com esse nome')).toHaveCount(0);
  await page.keyboard.press('Escape');
  await expect(page.getByRole('dialog')).toBeHidden();
  await page.unroute('**/data/cities.json');
  await page.getByRole('button', { name: 'Trocar de cidade' }).click();
  await page.getByRole('combobox').fill('maringa');
  await expect(page.getByRole('option', { name: /Maringá/ })).toBeVisible();
  await expect(page.getByText('A lista de cidades não carregou inteira')).toHaveCount(0);
});

test('a slow list does not say that the city does not exist', async ({ page }) => {
  let release = () => {};
  const held = new Promise<void>((done) => (release = done));
  await page.route(/\/data\/(other-)?cities\.json/, async (route) => {
    await held;
    await serve(route);
  });
  await visit(page);
  await page.getByRole('button', { name: 'Escolher minha cidade' }).click();
  await page.getByRole('combobox').fill('maringa');
  await expect(page.getByText('Buscando a lista de cidades')).toBeVisible();
  release();
  await expect(page.getByRole('option', { name: /Maringá/ })).toBeVisible();
});

test('new data published with the page open does not mix weeks', async ({ page }) => {
  await visit(page, '#/curitiba-pr');
  await expectSaving(page, /22,00/);
  await page.unroute('**/data/**');
  const newer = sampleFiles(new Date(Date.now() + 7 * 86_400_000));
  await page.route('**/data/**', (route) => serve(route, newer));
  const status = page.waitForRequest('**/data/status.json');
  await page
    .getByRole('link', { name: /Maringá/ })
    .first()
    .click();
  await status;
  await expect(page.getByRole('heading', heading)).toHaveText(/Maringá/);
  await expect(answer(page)).not.toContainText('não apareceu na semana mais nova');
  await expect(answer(page)).toContainText('maior economia entre');
});

test('a fuel with old prices is told even when the survey is recent', async ({ page }) => {
  await visit(page, '#/natal-rn');
  await expect(page.getByText(/Estes preços têm \d+ dias, e o valor/)).toBeVisible();
  await page.getByText('Etanol', { exact: true }).click();
  await expect(page.getByText(/Estes preços têm/)).toHaveCount(0);
});

test('a fuel without any good city has no typical saving', async ({ page }) => {
  const files = sampleFiles();
  delete files.get('brazil.json').now.lpg;
  for (const one of files.get('cities.json')) delete one.spread.lpg;
  await page.unroute('**/data/**');
  await page.route('**/data/**', (route) => serve(route, files));
  await visit(page, '#/?fuel=lpg');
  await expect(answer(page)).toContainText('nenhuma cidade teve 5 revendas');
  await expect(answer(page).locator('.drums')).toHaveCount(0);
  await expect(page.getByText('Nenhuma cidade com economia para mostrar')).toBeVisible();
});

test('what is read aloud includes the reason for no saving', async ({ page }) => {
  await visit(page, '#/alegrete-rs');
  await expectSaving(page, /^Alegrete\. .*só encontrou 3 postos/);
});

test('one cylinder reads well', async ({ page }) => {
  await visit(page, '#/curitiba-pr?fuel=lpg');
  await expect(page.getByText(/extremos da cidade é de R\$\s20,00 em 1 botijão/)).toBeVisible();
});

test('a series that ended tells its last year', async ({ page }) => {
  const files = sampleFiles();
  const city = files.get('cities/curitiba-pr.json');
  delete city.now.cng;
  for (const money of ['nominal', 'real']) city.history.cng[money].fill(null, 152);
  files.get('brazil.json').history.diesel_s10.from = '2013-01';
  await page.unroute('**/data/**');
  await page.route('**/data/**', (route) => serve(route, files));
  await visit(page, '#/curitiba-pr?fuel=cng');
  await expect(page.locator('.years h2')).toHaveText(/de 2004 a 2016$/);
  await expect(page.locator('.years')).toContainText('Onde o chão some, não houve pesquisa');
  await visit(page, '#/?fuel=diesel_s10');
  await expect(page.locator('.years')).toContainText('quase todos os meses desde 2013');
});

test('data in the previous format still opens', async ({ page }) => {
  const files = sampleFiles();
  const brazil = files.get('brazil.json');
  for (const one of Object.values<{ week?: string }>(brazil.now)) {
    brazil.week = one.week;
    delete one.week;
  }
  await page.unroute('**/data/**');
  await page.route('**/data/**', (route) => serve(route, files));
  await visit(page);
  await expectSaving(page, /10,00/);
  await expect(answer(page)).toContainText('353 cidades com 5 postos ou mais, de ');
});

test('new data keeps the cities outside the survey in an open search', async ({ page }) => {
  await page.clock.install();
  await visit(page, '#/curitiba-pr');
  await expectSaving(page, /22,00/);
  await page.getByRole('button', { name: 'Trocar de cidade' }).click();
  await page.getByRole('combobox').fill('cabixi');
  await expect(page.getByRole('option', { name: /Cabixi/ })).toBeVisible();
  const newer = sampleFiles(new Date(Date.now() + 1000));
  newer.get('cities/curitiba-pr.json').name = 'Curitiba nova';
  await page.unroute('**/data/**');
  await page.route('**/data/**', (route) => serve(route, newer));
  await page.clock.fastForward('45:00');
  await page.evaluate(() => document.dispatchEvent(new Event('visibilitychange')));
  await expect(page.locator('h1')).toContainText('Curitiba nova');
  await expect(page.getByRole('option', { name: /Cabixi/ })).toBeVisible();
  await page.getByRole('combobox').fill('zzzz');
  await expect(page.getByText('Nenhuma cidade com esse nome')).toBeVisible();
});

test('the warning of an incomplete list leaves when the list arrives', async ({ page }) => {
  await page.route('**/data/other-cities.json', (route) => route.abort());
  await visit(page, '#/curitiba-pr');
  await page.getByRole('button', { name: 'Trocar de cidade' }).click();
  await expect(page.getByText('A lista de cidades não carregou inteira')).toBeVisible();
  await page.keyboard.press('Escape');
  await page.unroute('**/data/other-cities.json');
  await page.evaluate(() => (location.hash = '#/cabixi-ro'));
  await expect(page.getByRole('heading', heading)).toHaveText(/Cabixi/);
  await page.getByRole('button', { name: 'Trocar de cidade' }).click();
  await expect(page.getByRole('combobox')).toBeVisible();
  await expect(page.getByText('A lista de cidades não carregou inteira')).toHaveCount(0);
});

test('old data is told even when the chosen fuel is missing', async ({ page }) => {
  await page.unroute('**/data/**');
  const late = new Date(Date.now() + 40 * 86_400_000).toUTCString();
  await page.route('**/data/**', (route) => serve(route, sampleFiles(), { date: late }));
  await visit(page, '#/santarem-pa');
  await expect(page.getByText(/Estes preços têm \d+ dias/)).toBeVisible();
});

test('a series inside one year tells only that year', async ({ page }) => {
  const files = sampleFiles();
  const city = files.get('cities/curitiba-pr.json');
  delete city.now.cng;
  for (const money of ['nominal', 'real']) {
    city.history.cng[money] = [40_000, 44_000, 60_000];
  }
  city.history.cng.from = '2020-02';
  await page.unroute('**/data/**');
  await page.route('**/data/**', (route) => serve(route, files));
  await visit(page, '#/curitiba-pr?fuel=cng');
  await expect(page.locator('.years h2')).toHaveText(/subiu 50% em 2020$/);
  await page.getByRole('button', { name: 'Como foi cobrado' }).click();
  await expect(page.locator('.years h2')).toHaveText('GNV: o preço cobrado em 2020');
});

test('a single city with a saving has no ranking', async ({ page }) => {
  const files = sampleFiles();
  for (const one of files.get('cities.json')) {
    if (one.slug !== 'curitiba-pr') delete one.spread.gasoline;
  }
  await page.unroute('**/data/**');
  await page.route('**/data/**', (route) => serve(route, files));
  await visit(page, '#/curitiba-pr');
  await expectSaving(page, /22,00/);
  await expect(page.getByRole('heading', { name: 'Onde escolher bem vale mais' })).toBeVisible();
  await expect(answer(page)).not.toContainText('economia entre');
});
