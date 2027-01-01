import type { Fuel } from './fuels';

export interface Price {
  week: string;
  stations: number;
  low: number;
  mid: number;
  high: number;
  spread: number | null;
  newestStations?: number;
}

export interface TypicalPrice {
  week: string;
  cities: number;
  mid: number;
  spread: number;
}

export interface Ratio {
  week: string;
  ethanol: number;
  gasoline: number;
  ratio: number;
  enough: boolean;
}

export interface History {
  from: string;
  nominal: (number | null)[];
  real: (number | null)[];
}

export type ByFuel<T> = Partial<Record<Fuel, T>>;
export type Region = 'N' | 'NE' | 'CO' | 'SE' | 'S';

export interface City {
  slug: string;
  name: string;
  state: string;
  region: Region;
  lastWeek: string;
  now: ByFuel<Price>;
  ethanol: Ratio | null;
  history: ByFuel<History>;
}

export interface Brazil {
  week?: string;
  now: ByFuel<TypicalPrice>;
  history: ByFuel<History>;
}

export interface ListedCity {
  slug: string;
  name: string;
  state: string;
  spread: ByFuel<number>;
  ratio: number | null;
}

export type OtherCity = [slug: string, name: string, state: string, lastWeek: string | null];

export interface Status {
  version: string;
  lastSurveyDay: string;
  lastWeek: string;
  lastMonth: string;
  moneyOf: string;
}
