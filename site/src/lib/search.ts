export interface Place {
  slug: string;
  name: string;
  state: string;
  surveyed: boolean;
}

export const CAPITALS = [
  'sao-paulo-sp',
  'rio-de-janeiro-rj',
  'brasilia-df',
  'salvador-ba',
  'fortaleza-ce',
  'belo-horizonte-mg',
  'manaus-am',
  'curitiba-pr',
  'recife-pe',
  'goiania-go',
  'belem-pa',
  'porto-alegre-rs',
];

export function plain(text: string): string {
  return text
    .normalize('NFD')
    .replace(/\p{M}/gu, '')
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, ' ')
    .trim();
}

export interface Found {
  places: Place[];
  total: number;
}

export function searchPlaces(places: Place[], query: string, most = 40): Found {
  const words = plain(query).split(' ').filter(Boolean);
  if (words.length === 0) return { places: [], total: 0 };
  const wanted = words.join(' ');
  const found = places
    .map((place) => ({ place, score: score(place, words, wanted) }))
    .filter(({ score }) => score > 0)
    .sort(
      (a, b) =>
        b.score - a.score ||
        Number(b.place.surveyed) - Number(a.place.surveyed) ||
        a.place.name.localeCompare(b.place.name, 'pt-BR'),
    );
  return { places: found.slice(0, most).map(({ place }) => place), total: found.length };
}

function score(place: Place, words: string[], wanted: string): number {
  const joined = place.name.replace(/['’]/g, '');
  return Math.max(...[place.name, joined].map((name) => match(plain(name), place, words, wanted)));
}

function match(name: string, place: Place, words: string[], wanted: string): number {
  const state = place.state.toLowerCase();
  const parts = [...name.split(' '), state];
  if (!words.every((word) => parts.some((part) => part.startsWith(word)))) return 0;
  if (name === wanted || `${name} ${state}` === wanted) return 4;
  if (name.startsWith(wanted) || `${name} ${state}`.startsWith(wanted)) return 3;
  return state === wanted ? 2 : 1;
}
