import { describe, expect, it } from 'vitest';
import { clampAmount, readAddress, writeAddress } from './address';
import { isOld, monthAt, monthsBetween, weekText } from './dates';
import { changeInPercent, hillsOf, highestPoint, nearestPoint, pointsOf } from './history';
import { billOf, centsOf, drumsOf } from './money';
import { bestCities, placeOf } from './ranking';
import { searchPlaces, type Place } from './search';
import type { ListedCity } from './types';

describe('address', () => {
  const usual = { city: null, fuel: 'gasoline', amount: 50, limit: 70, language: 'pt' };

  it.each(['', '#', '#/', '#/?', '#///', '#/%', '#/...'])('opens the country for %j', (hash) =>
    expect(readAddress(hash)).toEqual(usual),
  );

  it.each([
    ['#/São-Paulo-SP', 'sao-paulo-sp'],
    ['#/s%C3%A3o-paulo-sp', 'sao-paulo-sp'],
    ['#/sao%20paulo%20sp', 'sao-paulo-sp'],
    ['#/curitiba-pr/', 'curitiba-pr'],
    ['#/curitiba-pr.', 'curitiba-pr'],
    ['#/curitiba', 'curitiba'],
    ['#/../../etc', 'etc'],
    ['#/<script>', 'script'],
  ])('reads the city typed as %j', (hash, city) => expect(readAddress(hash).city).toBe(city));

  it('cuts an endless name', () => {
    expect(readAddress(`#/a${'-a'.repeat(400)}`).city!.length).toBeLessThanOrEqual(60);
  });

  it('reads every option', () => {
    expect(readAddress('#/curitiba-pr?fuel=ethanol&amount=40&limit=72&lang=en')).toEqual({
      city: 'curitiba-pr',
      fuel: 'ethanol',
      amount: 40,
      limit: 72,
      language: 'en',
    });
  });

  it.each([
    ['0', 1],
    ['-8', 1],
    ['1e9', 200],
    ['49.6', 50],
    ['abc', 50],
    ['', 50],
    ['Infinity', 50],
  ])('keeps the amount %j inside the limits', (text, amount) => {
    expect(readAddress(`#/?amount=${text}`).amount).toBe(amount);
  });

  it('uses the amount of each fuel', () => {
    expect(readAddress('#/?fuel=lpg').amount).toBe(1);
    expect(readAddress('#/?fuel=cng&amount=200').amount).toBe(60);
    expect(readAddress('#/?fuel=water').fuel).toBe('gasoline');
    expect(clampAmount(NaN, 'cng')).toBe(15);
  });

  it('writes only what is different from the usual', () => {
    expect(writeAddress(readAddress('#/curitiba-pr?amount=50&limit=70'))).toBe('#/curitiba-pr');
    const full = '#/curitiba-pr?fuel=lpg&amount=3&limit=75&lang=en';
    expect(writeAddress(readAddress(full))).toBe(full);
  });
});

describe('money', () => {
  const price = { week: '', stations: 9, low: 65_500, mid: 69_900, high: 69_900, spread: 4_400 };

  it('has a saving equal to the difference on the screen', () => {
    expect(billOf(price, 50)).toEqual({ typical: 34_950, lowest: 32_750, saving: 2_200 });
    for (let amount = 1; amount <= 200; amount += 1) {
      const bill = billOf({ ...price, low: 65_433, mid: 69_967 }, amount);
      expect(bill.typical - bill.lowest).toBe(bill.saving);
    }
  });

  it('rounds half a cent up', () => expect(centsOf(64_350)).toBe(644));

  it('fills the drums', () => {
    expect(drumsOf(2_200)).toEqual([0, 2, 2, 0, 0]);
    expect(drumsOf(0)).toEqual([0, 0, 0, 0, 0]);
    expect(drumsOf(-5)).toEqual([0, 0, 0, 0, 0]);
    expect(drumsOf(1_234_567)).toHaveLength(7);
  });
});

describe('search', () => {
  const place = (name: string, state: string, surveyed = true): Place => ({
    slug: `${name}-${state}`,
    name,
    state,
    surveyed,
  });
  const places = [
    place('São Paulo', 'SP'),
    place('São Paulo de Olivença', 'AM', false),
    place('Santo Antônio de Jesus', 'BA'),
    place('Bom Jesus', 'PI', false),
    place('Bom Jesus', 'RS'),
    place("Alta Floresta D'Oeste", 'RO', false),
    place("Santa Bárbara d'Oeste", 'SP'),
  ];
  const names = (query: string) =>
    searchPlaces(places, query).places.map((p) => `${p.name} ${p.state}`);

  it('ignores accents, case and extra spaces', () => {
    expect(names('  SAO   paulo ')).toEqual(['São Paulo SP', 'São Paulo de Olivença AM']);
  });
  it('accepts the state', () => expect(names('bom jesus pi')).toEqual(['Bom Jesus PI']));
  it('puts surveyed cities first', () => {
    expect(names('bom jesus')).toEqual(['Bom Jesus RS', 'Bom Jesus PI']);
  });
  it('finds a word in the middle and an apostrophe', () => {
    expect(names('jesus')).toHaveLength(3);
    expect(names("floresta d'oeste")).toEqual(["Alta Floresta D'Oeste RO"]);
  });
  it.each(['santa barbara doeste', "santa bárbara d'oeste", 'santa barbara d oeste'])(
    'finds %j, with or without the apostrophe',
    (query) => expect(names(query)).toEqual(["Santa Bárbara d'Oeste SP"]),
  );
  it('tells how many it left out', () => {
    const found = searchPlaces(places, 'sa', 1);
    expect([found.places.length, found.total]).toEqual([1, 4]);
  });
  it.each(['', '   ', '???', '(', '\\'])('finds nothing for %j', (query) => {
    expect(names(query)).toEqual([]);
  });
});

describe('dates', () => {
  it('warns only after 14 days', () => {
    expect(isOld('2026-12-26', new Date('2027-01-09T23:00:00Z'))).toBe(false);
    expect(isOld('2026-12-26', new Date('2027-01-10T01:00:00Z'))).toBe(true);
    expect(isOld('2026-12-26', new Date('2020-01-01T00:00:00Z'))).toBe(false);
  });
  it('counts months across years', () => {
    expect(monthAt('2004-11', 2)).toBe('2005-01');
    expect(monthsBetween('2004-06', '2026-11')).toBe(269);
  });
  it('writes a week that crosses the year', () => {
    expect(weekText('2026-12-28', 'pt')).toBe('28 de dezembro de 2026 a 3 de janeiro de 2027');
    expect(weekText('2026-12-21', 'pt')).toBe('21 a 27 de dezembro de 2026');
    expect(weekText('2026-12-21', 'en')).toBe('December 21 to 27, 2026');
  });
});

describe('history', () => {
  const history = {
    from: '2020-06',
    nominal: [40_000, null, 42_000, 43_000],
    real: [60_000, null, 61_000, null],
  };
  it('breaks the hills where there was no survey', () => {
    expect(hillsOf(pointsOf(history, 'nominal')).map((hill) => hill.length)).toEqual([1, 2]);
  });
  it('leaves a month without index pending', () => {
    expect(pointsOf(history, 'real')).toHaveLength(2);
  });
  it('finds the nearest month with data', () => {
    const points = pointsOf(history, 'nominal');
    expect(nearestPoint(points, 1)?.position).toBe(0);
    expect(nearestPoint(points, 99)?.position).toBe(3);
    expect(nearestPoint([], 1)).toBeUndefined();
  });
  it('compares the ends', () => {
    expect(changeInPercent(pointsOf(history, 'nominal'))).toBe(8);
    expect(changeInPercent([{ position: 0, value: 1 }])).toBeNull();
    expect(highestPoint(pointsOf(history, 'nominal'))?.value).toBe(43_000);
  });
});

describe('ranking', () => {
  const city = (slug: string, state: string, gasoline?: number): ListedCity => ({
    slug,
    name: slug,
    state,
    spread: gasoline === undefined ? {} : { gasoline },
    ratio: null,
  });
  const cities = [
    city('a', 'PR', 100),
    city('b', 'SP', 300),
    city('c', 'PR', 300),
    city('d', 'PR', 0),
    city('e', 'PR'),
  ];
  it('orders by saving and leaves out the ones without any', () => {
    expect(bestCities(cities, 'gasoline').map((r) => r.city.slug)).toEqual(['b', 'c', 'a']);
    expect(bestCities(cities, 'gasoline', 'PR').map((r) => r.city.slug)).toEqual(['c', 'a']);
  });
  it('gives the same place to equal cities', () => {
    expect(placeOf(cities, 'gasoline', 'c')).toEqual({ place: 1, of: 4 });
    expect(placeOf(cities, 'gasoline', 'a')).toEqual({ place: 3, of: 4 });
    expect(placeOf(cities, 'gasoline', 'd')).toBeNull();
    expect(placeOf(cities, 'ethanol', 'a')).toBeNull();
  });
});
