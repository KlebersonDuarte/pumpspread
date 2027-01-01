import type { Language } from './address';
import { centsOf } from './money';

const LOCALES = { pt: 'pt-BR', en: 'en-US' };

export function cents(value: number, language: Language): string {
  return new Intl.NumberFormat(LOCALES[language], { style: 'currency', currency: 'BRL' }).format(
    value / 100,
  );
}

export function price(units: number, language: Language): string {
  return cents(centsOf(units), language);
}

export function digits(units: number, language: Language): string {
  return new Intl.NumberFormat(LOCALES[language], {
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  }).format(centsOf(units) / 100);
}

export function percent(ratio: number, language: Language): string {
  return new Intl.NumberFormat(LOCALES[language], {
    style: 'percent',
    maximumFractionDigits: 1,
  }).format(ratio / 10_000);
}

export function times(value: number, language: Language): string {
  return new Intl.NumberFormat(LOCALES[language], { maximumFractionDigits: 1 }).format(value);
}
