import type { Region } from './types';

const STATES: Record<Region, string> = {
  N: 'AC AM AP PA RO RR TO',
  NE: 'AL BA CE MA PB PE PI RN SE',
  CO: 'DF GO MS MT',
  SE: 'ES MG RJ SP',
  S: 'PR RS SC',
};

const REGION_OF = new Map(
  Object.entries(STATES).flatMap(([region, states]) =>
    states.split(' ').map((state) => [state, region as Region] as const),
  ),
);

export function regionOf(state: string | null): Region {
  return (state && REGION_OF.get(state)) || 'CO';
}
