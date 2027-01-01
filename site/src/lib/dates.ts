import type { Language } from './address';

const DAY = 86_400_000;
const OLD_AFTER_DAYS = 14;
const LOCALES = { pt: 'pt-BR', en: 'en-US' };

export function dayOf(text: string): Date {
  return new Date(`${text}T00:00:00Z`);
}

export function ageInDays(lastDay: string, today: Date): number {
  return Math.floor((today.getTime() - dayOf(lastDay).getTime()) / DAY);
}

export function lastDayOf(monday: string): string {
  return new Date(dayOf(monday).getTime() + 6 * DAY).toISOString().slice(0, 10);
}

export function isOld(lastDay: string, today: Date): boolean {
  return ageInDays(lastDay, today) > OLD_AFTER_DAYS;
}

export function weekText(monday: string, language: Language): string {
  const start = dayOf(monday);
  const end = new Date(start.getTime() + 6 * DAY);
  const format = new Intl.DateTimeFormat(LOCALES[language], {
    day: 'numeric',
    month: 'long',
    year: 'numeric',
    timeZone: 'UTC',
  });
  return format.formatRange(start, end).replace(/\s*–\s*/, language === 'pt' ? ' a ' : ' to ');
}

export function monthAt(first: string, position: number): string {
  const [year = 0, month = 1] = first.split('-').map(Number);
  const total = year * 12 + month - 1 + position;
  return `${Math.floor(total / 12)}-${String((total % 12) + 1).padStart(2, '0')}`;
}

export function monthsBetween(first: string, last: string): number {
  const [firstYear = 0, firstMonth = 1] = first.split('-').map(Number);
  const [lastYear = 0, lastMonth = 1] = last.split('-').map(Number);
  return (lastYear - firstYear) * 12 + lastMonth - firstMonth;
}

export function monthText(month: string, language: Language, style: 'long' | 'short' = 'long') {
  return new Intl.DateTimeFormat(LOCALES[language], {
    month: style,
    year: 'numeric',
    timeZone: 'UTC',
  }).format(dayOf(`${month}-01`));
}
