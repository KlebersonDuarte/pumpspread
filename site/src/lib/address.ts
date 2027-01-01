import { isFuel, quantityOf, type Fuel } from './fuels';
import { plain } from './search';

export type Language = 'pt' | 'en';

export interface Address {
  city: string | null;
  fuel: Fuel;
  amount: number;
  limit: number;
  language: Language;
}

export const USUAL_LIMIT = 70;
export const LIMITS = { lowest: 60, highest: 85 };

const LONGEST_CITY = 60;

export function clampAmount(value: number, fuel: Fuel): number {
  const { usual, highest } = quantityOf(fuel);
  return Number.isFinite(value) ? clamp(value, 1, highest) : usual;
}

export function readAddress(hash: string): Address {
  const [written = '', query = ''] = hash.replace(/^#?\/?/, '').split('?', 2);
  const options = new URLSearchParams(query);
  const wanted = options.get('fuel');
  const fuel = isFuel(wanted) ? wanted : 'gasoline';
  return {
    city: cityIn(written),
    fuel,
    amount: clampAmount(number(options.get('amount')), fuel),
    limit: clampLimit(number(options.get('limit'))),
    language: options.get('lang') === 'en' ? 'en' : 'pt',
  };
}

function cityIn(path: string): string | null {
  const slug = plain(decoded(path)).replaceAll(' ', '-').slice(0, LONGEST_CITY);
  return slug || null;
}

function decoded(text: string): string {
  try {
    return decodeURIComponent(text);
  } catch {
    return text;
  }
}

export function writeAddress(address: Address): string {
  const options = new URLSearchParams();
  if (address.fuel !== 'gasoline') options.set('fuel', address.fuel);
  if (address.amount !== quantityOf(address.fuel).usual) {
    options.set('amount', String(address.amount));
  }
  if (address.limit !== USUAL_LIMIT) options.set('limit', String(address.limit));
  if (address.language === 'en') options.set('lang', 'en');
  const query = options.toString();
  return `#/${address.city ?? ''}${query && `?${query}`}`;
}

function clampLimit(value: number): number {
  return Number.isFinite(value) ? clamp(value, LIMITS.lowest, LIMITS.highest) : USUAL_LIMIT;
}

function clamp(value: number, lowest: number, highest: number): number {
  return Math.min(highest, Math.max(lowest, Math.round(value)));
}

function number(text: string | null): number {
  return text === null || text.trim() === '' ? NaN : Number(text);
}
