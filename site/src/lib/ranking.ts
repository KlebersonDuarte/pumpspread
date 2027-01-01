import type { Fuel } from './fuels';
import type { ListedCity } from './types';

export interface Ranked {
  city: ListedCity;
  spread: number;
}

export function bestCities(cities: ListedCity[], fuel: Fuel, state?: string): Ranked[] {
  return cities
    .flatMap((city) => {
      const spread = city.spread[fuel];
      return spread && (!state || city.state === state) ? [{ city, spread }] : [];
    })
    .sort((a, b) => b.spread - a.spread || a.city.name.localeCompare(b.city.name, 'pt-BR'));
}

export function placeOf(cities: ListedCity[], fuel: Fuel, slug: string) {
  const spreads = cities.flatMap((city) => city.spread[fuel] ?? []);
  const own = cities.find((city) => city.slug === slug)?.spread[fuel];
  if (!own) return null;
  return { place: 1 + spreads.filter((spread) => spread > own).length, of: spreads.length };
}
