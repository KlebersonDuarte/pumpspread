export const FUELS = [
  'gasoline',
  'gasoline_additive',
  'ethanol',
  'diesel_s10',
  'diesel',
  'cng',
  'lpg',
] as const;

export type Fuel = (typeof FUELS)[number];
export type Unit = 'liter' | 'cubic_meter' | 'cylinder';

export interface Quantity {
  unit: Unit;
  usual: number;
  highest: number;
}

const LITERS: Quantity = { unit: 'liter', usual: 50, highest: 200 };
const CUBIC_METERS: Quantity = { unit: 'cubic_meter', usual: 15, highest: 60 };
const CYLINDERS: Quantity = { unit: 'cylinder', usual: 1, highest: 10 };

export function quantityOf(fuel: Fuel): Quantity {
  if (fuel === 'cng') return CUBIC_METERS;
  return fuel === 'lpg' ? CYLINDERS : LITERS;
}

export function isFuel(value: string | null): value is Fuel {
  return FUELS.some((fuel) => fuel === value);
}
