import type { Brazil, City, ListedCity, OtherCity, Status } from './types';

const FOLDER = `${import.meta.env.BASE_URL}data/`;
const PATIENCE = 15_000;

export class NotPublished extends Error {}

export interface Freshness {
  status: Status;
  today: Date;
}

async function load(name: string, signal?: AbortSignal): Promise<Response> {
  const limit = AbortSignal.timeout(PATIENCE);
  const response = await fetch(`${FOLDER}${name}.json`, {
    cache: 'no-cache',
    signal: signal ? AbortSignal.any([signal, limit]) : limit,
  });
  const isJson = response.headers.get('content-type')?.includes('json');
  if (response.status === 404 || (response.ok && !isJson)) throw new NotPublished(name);
  if (!response.ok) throw new Error(`${name}: ${response.status}`);
  return response;
}

export async function loadStatus(): Promise<Freshness> {
  const response = await load('status');
  const sent = Date.parse(response.headers.get('date') ?? '');
  return { status: await response.json(), today: new Date(Number.isNaN(sent) ? Date.now() : sent) };
}

export async function loadCity(slug: string, signal: AbortSignal): Promise<City> {
  return (await load(`cities/${slug}`, signal)).json();
}

export async function loadBrazil(signal: AbortSignal): Promise<Brazil> {
  return (await load('brazil', signal)).json();
}

export async function loadListedCities(): Promise<ListedCity[]> {
  return (await load('cities')).json();
}

export async function loadOtherCities(): Promise<OtherCity[]> {
  return (await load('other-cities')).json();
}
