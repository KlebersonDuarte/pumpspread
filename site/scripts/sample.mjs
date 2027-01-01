import { mkdir, rm, writeFile } from 'node:fs/promises';
import { dirname, resolve } from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';

const DAY = 86_400_000;
const FIRST_MONTH = '2004-05';

export function sampleFiles(today = new Date()) {
  const midnight = Date.UTC(today.getUTCFullYear(), today.getUTCMonth(), today.getUTCDate());
  const monday = midnight - ((new Date(midnight).getUTCDay() + 6) % 7) * DAY - 7 * DAY;
  const week = isoDay(monday);
  const olderWeek = isoDay(monday - 14 * DAY);
  const start = new Date(monday);
  const lastMonth = isoMonth(start.getUTCFullYear(), start.getUTCMonth() - 1);
  const months = monthsBetween(FIRST_MONTH, lastMonth) + 1;

  const price = (low, mid, high, stations = 20) => ({
    week,
    stations,
    low,
    mid,
    high,
    spread: stations < 5 ? null : mid - low,
  });
  const history = (now, holes = []) => {
    const real = Array.from({ length: months }, (_, index) =>
      holes.some(([from, to]) => index >= from && index < to)
        ? null
        : Math.round(now * (1 + 0.12 * Math.sin(index / 9) + 0.05 * Math.sin(index / 2.3))),
    );
    const nominal = real.map((value, index) =>
      value === null ? null : Math.round(value * (0.3 + (0.7 * (index + 1)) / months)),
    );
    return { from: FIRST_MONTH, nominal, real };
  };
  const usual = (gasoline, saving) => ({
    gasoline: price(gasoline - saving, gasoline, gasoline + 3000, 48),
    gasoline_additive: price(gasoline - saving + 2000, gasoline + 2000, gasoline + 6000),
    ethanol: price(47000, 49900, 52900, 44),
    diesel_s10: price(64900, 69900, 76900),
    diesel: price(63900, 64900, 65900, 2),
    cng: { ...price(47900, 47900, 47900, 1), week: olderWeek, newestStations: 0 },
    lpg: price(1000000, 1100000, 1200000, 65),
  });
  const pandemic = [[195, 197]];
  const surveyed = (slug, name, state, region, now) => ({
    slug,
    name,
    state,
    region,
    lastWeek: week,
    now,
    ethanol:
      now.gasoline && now.ethanol
        ? {
            week: now.gasoline.week,
            ethanol: now.ethanol.mid,
            gasoline: now.gasoline.mid,
            ratio: Math.round((now.ethanol.mid * 10_000) / now.gasoline.mid),
            enough: now.gasoline.stations >= 5,
          }
        : null,
    history: Object.fromEntries(
      Object.entries(now).map(([fuel, { mid }]) => [fuel, history(mid, pandemic)]),
    ),
  });
  const { gasoline: _, ...withoutGasoline } = usual(69900, 4400);

  const cities = [
    surveyed('curitiba-pr', 'Curitiba', 'PR', 'S', usual(69900, 4400)),
    surveyed('maringa-pr', 'Maringá', 'PR', 'S', usual(66900, 10900)),
    surveyed('sao-paulo-sp', 'São Paulo', 'SP', 'SE', usual(62900, 7000)),
    surveyed('rio-de-janeiro-rj', 'Rio de Janeiro', 'RJ', 'SE', usual(65900, 5000)),
    surveyed('recife-pe', 'Recife', 'PE', 'NE', usual(66900, 1000)),
    surveyed('manaus-am', 'Manaus', 'AM', 'N', usual(71900, 1400)),
    surveyed('goiania-go', 'Goiânia', 'GO', 'CO', usual(64900, 3500)),
    surveyed(
      'santa-cruz-do-capibaribe-pe',
      'Santa Cruz do Capibaribe',
      'PE',
      'NE',
      usual(64900, 2400),
    ),
    surveyed('aracaju-se', 'Aracaju', 'SE', 'NE', {
      ...usual(68200, 0),
      gasoline: price(68200, 68200, 68900, 16),
    }),
    surveyed('natal-rn', 'Natal', 'RN', 'NE', {
      ...usual(58800, 3000),
      gasoline: { ...price(55800, 58800, 59900, 17), week: olderWeek, newestStations: 2 },
    }),
    surveyed('alegrete-rs', 'Alegrete', 'RS', 'S', { gasoline: price(65900, 66900, 67900, 3) }),
    surveyed('santarem-pa', 'Santarém', 'PA', 'N', withoutGasoline),
    {
      slug: 'sao-jose-do-vale-do-rio-preto-rj',
      name: 'São José do Vale do Rio Preto',
      state: 'RJ',
      region: 'SE',
      lastWeek: '2010-07-19',
      now: {},
      ethanol: null,
      history: { gasoline: history(65000, [[74, months]]) },
    },
    {
      slug: 'acrelandia-ac',
      name: 'Acrelândia',
      state: 'AC',
      region: 'N',
      lastWeek: '2007-03-19',
      now: {},
      ethanol: null,
      history: {},
    },
  ];
  const current = cities.filter(({ now }) => Object.keys(now).length > 0);
  const past = cities.filter(({ now }) => Object.keys(now).length === 0);
  const country = usual(64400, 2000);

  return new Map([
    [
      'status.json',
      {
        version: today.toISOString(),
        lastSurveyDay: isoDay(monday + 5 * DAY),
        lastWeek: week,
        lastMonth,
        moneyOf: lastMonth,
      },
    ],
    [
      'brazil.json',
      {
        now: Object.fromEntries(
          Object.entries(country).map(([fuel, { mid, low }]) => [
            fuel,
            { week, cities: 353, mid, spread: mid - low },
          ]),
        ),
        history: Object.fromEntries(
          Object.entries(country).map(([fuel, { mid }]) => [fuel, history(mid, pandemic)]),
        ),
      },
    ],
    [
      'cities.json',
      current.map(({ slug, name, state, now, ethanol }) => ({
        slug,
        name,
        state,
        spread: Object.fromEntries(
          Object.entries(now)
            .filter(([, one]) => one.spread !== null && one.week === week)
            .map(([fuel, one]) => [fuel, one.spread]),
        ),
        ratio: ethanol?.enough && ethanol.week === week ? ethanol.ratio : null,
      })),
    ],
    [
      'other-cities.json',
      [
        ...past.map(({ slug, name, state, lastWeek }) => [slug, name, state, lastWeek]),
        ['cabixi-ro', 'Cabixi', 'RO', null],
        ['sao-jose-do-hortencio-rs', 'São José do Hortêncio', 'RS', null],
        ['pau-d-arco-pa', "Pau D'Arco", 'PA', null],
      ],
    ],
    ...cities.map((city) => [`cities/${city.slug}.json`, city]),
  ]);
}

function isoDay(time) {
  return new Date(time).toISOString().slice(0, 10);
}

function isoMonth(year, month) {
  return isoDay(Date.UTC(year, month, 1)).slice(0, 7);
}

function monthsBetween(from, to) {
  const [firstYear, firstMonth] = from.split('-').map(Number);
  const [lastYear, lastMonth] = to.split('-').map(Number);
  return (lastYear - firstYear) * 12 + lastMonth - firstMonth;
}

if (process.argv[1] && import.meta.url === pathToFileURL(process.argv[1]).href) {
  const target = resolve(dirname(fileURLToPath(import.meta.url)), '../public/data');
  await rm(target, { recursive: true, force: true });
  for (const [name, content] of sampleFiles()) {
    const file = resolve(target, name);
    await mkdir(dirname(file), { recursive: true });
    await writeFile(file, JSON.stringify(content));
  }
  console.log(`sample data written to ${target}`);
}
