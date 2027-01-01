import type { Price } from './types';

const UNITS_PER_CENT = 100;

export interface Bill {
  typical: number;
  lowest: number;
  saving: number;
}

export function centsOf(units: number, amount = 1): number {
  return Math.round((units * amount) / UNITS_PER_CENT);
}

export function billOf(price: Price, amount: number): Bill {
  const typical = centsOf(price.mid, amount);
  const lowest = centsOf(price.low, amount);
  return { typical, lowest, saving: typical - lowest };
}

export function drumsOf(cents: number, wholeDrums = 3): number[] {
  const digits = String(Math.max(0, cents)).padStart(wholeDrums + 2, '0');
  return Array.from(digits, Number);
}
