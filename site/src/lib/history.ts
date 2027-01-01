import type { History } from './types';

export type Money = 'real' | 'nominal';

export interface Point {
  position: number;
  value: number;
}

export function pointsOf(history: History, money: Money): Point[] {
  return history[money].flatMap((value, position) => (value === null ? [] : [{ position, value }]));
}

export function hillsOf(points: Point[]): Point[][] {
  const hills: Point[][] = [];
  for (const point of points) {
    const last = hills.at(-1);
    if (last && last.at(-1)!.position === point.position - 1) last.push(point);
    else hills.push([point]);
  }
  return hills;
}

export function nearestPoint(points: Point[], position: number): Point | undefined {
  return points.reduce<Point | undefined>(
    (best, point) =>
      best && Math.abs(best.position - position) <= Math.abs(point.position - position)
        ? best
        : point,
    undefined,
  );
}

export function highestPoint(points: Point[]): Point | undefined {
  return points.reduce<Point | undefined>(
    (best, point) => (best && best.value >= point.value ? best : point),
    undefined,
  );
}

export function changeInPercent(points: Point[]): number | null {
  const first = points[0];
  const last = points.at(-1);
  if (!first || !last || first === last) return null;
  return Math.round((last.value * 100) / first.value) - 100;
}
