<script lang="ts">
  import { area, curveMonotoneX, line } from 'd3-shape';
  import type { Language } from '../lib/address';
  import { monthAt, monthsBetween, monthText } from '../lib/dates';
  import { price, times } from '../lib/format';
  import {
    changeInPercent,
    highestPoint,
    hillsOf,
    nearestPoint,
    pointsOf,
    type Money,
    type Point,
  } from '../lib/history';
  import type { Fuel } from '../lib/fuels';
  import type { Texts } from '../lib/texts';
  import type { History, Status } from '../lib/types';

  interface Props {
    history: History | undefined;
    status: Status;
    fuel: Fuel;
    past: boolean;
    current: boolean;
    country: boolean;
    language: Language;
    texts: Texts;
  }
  let { history, status, fuel, past, current, country, language, texts }: Props = $props();

  const TOP = 118;
  const FLOOR = 42;
  const AHEAD = 56;
  const STEEPEST = 0.38;

  let money = $state<Money>('real');
  let width = $state(0);
  let wanted = $state<number | null>(null);

  let height = $derived(width < 640 ? 360 : 500);
  let points = $derived(history ? pointsOf(history, money) : []);
  let lastMonth = $derived(
    history && past ? monthAt(history.from, points.at(-1)?.position ?? 0) : status.lastMonth,
  );
  let last = $derived(history ? Math.max(1, monthsBetween(history.from, lastMonth)) : 1);
  let highest = $derived(highestPoint(points));
  let selected = $derived(nearestPoint(points, wanted ?? last));
  let pending = $derived(
    history !== undefined && history.nominal.at(-1) !== null && history.real.at(-1) === null,
  );
  let lastPriced = $derived(
    history ? monthAt(history.from, pointsOf(history, 'nominal').at(-1)?.position ?? 0) : '',
  );
  let ended = $derived(!past && !current && lastPriced < status.lastMonth);
  let gaps = $derived(ended || hillsOf(points).length > 1);

  const x = (position: number) => ((position + 0.5) / (last + 1)) * (width - AHEAD);
  const y = (value: number) =>
    height - FLOOR - (value / (highest?.value ?? 1)) * (height - FLOOR - TOP);

  let hills = $derived(hillsOf(points).map(withEdges));
  const ground = (share: number) =>
    area<Point>()
      .x((point) => x(point.position))
      .y0(height - FLOOR)
      .y1((point) => y(point.value * share))
      .curve(curveMonotoneX)
      .digits(1);
  const ridge = $derived(
    line<Point>()
      .x((point) => x(point.position))
      .y((point) => y(point.value))
      .curve(curveMonotoneX)
      .digits(1),
  );

  let years = $derived.by(() => {
    if (!history) return [];
    const [firstYear = 0] = history.from.split('-').map(Number);
    const [lastYear = 0] = lastMonth.split('-').map(Number);
    const span = lastYear - firstYear;
    const step = span > 10 ? 5 : span > 4 ? 2 : 1;
    const from = history.from;
    return Array.from({ length: span + 1 }, (_, index) => firstYear + index)
      .filter((year) => year % step === 0)
      .map((year) => ({ year, position: monthsBetween(from, `${year}-01`) }))
      .filter(({ position }) => position >= 0 && x(position) > 14 && x(position) < width - 14);
  });

  let levels = $derived.by(() => {
    const top = (highest?.value ?? 0) / 10_000;
    const step = [0.5, 1, 2, 5, 10, 20, 50, 100].find((one) => top / one <= 5) ?? 200;
    return Array.from(
      { length: Math.floor(top / step) },
      (_, index) => (index + 1) * step * 10_000,
    );
  });

  let slope = $derived.by(() => {
    if (!selected) return 0;
    const near = points.filter((point) => Math.abs(point.position - selected.position) <= 3);
    const first = near[0]!;
    const end = near.at(-1)!;
    if (first === end) return 0;
    const angle = Math.atan2(y(end.value) - y(first.value), x(end.position) - x(first.position));
    return Math.max(-STEEPEST, Math.min(STEEPEST, angle));
  });

  let title = $derived.by(() => {
    const first = points[0];
    const latest = points.at(-1);
    if (!history || !first || !latest) return texts.hillsNone;
    const name = texts.fuels[fuel];
    if (past) return texts.hillsPast(name);
    const year = monthAt(history.from, first.position).slice(0, 4);
    const lastYear = monthAt(history.from, latest.position).slice(0, 4);
    const end = ended || lastYear === year ? lastYear : null;
    const change = changeInPercent(points);
    if (money === 'real' && change !== null) return texts.hillsTitle(name, change, year, end);
    const ratio = latest.value / first.value;
    return ratio >= 1.05 && end !== year
      ? texts.hillsTitleNominal(name, times(ratio, language), year, end)
      : texts.hillsSameNominal(name, year, end);
  });

  function withEdges(hill: Point[]): Point[] {
    const first = hill[0]!;
    const end = hill.at(-1)!;
    return [
      { ...first, position: first.position - 0.5 },
      ...hill,
      { ...end, position: end.position + 0.5 },
    ];
  }

  function point(event: PointerEvent & { currentTarget: HTMLElement }) {
    if (event.pointerType !== 'mouse' && event.type === 'pointermove' && !event.buttons) return;
    const box = event.currentTarget.getBoundingClientRect();
    wanted = ((event.clientX - box.left) / (box.width - AHEAD)) * (last + 1) - 0.5;
  }

  function step(event: KeyboardEvent) {
    const moves: Record<string, number> = {
      ArrowLeft: -1,
      ArrowDown: -1,
      ArrowRight: 1,
      ArrowUp: 1,
      PageDown: -12,
      PageUp: 12,
    };
    const index = points.findIndex((one) => one === selected);
    const move = moves[event.key];
    const target =
      event.key === 'Home' ? 0 : event.key === 'End' ? points.length - 1 : index + (move ?? NaN);
    if (Number.isNaN(target)) return;
    event.preventDefault();
    wanted = points[Math.min(points.length - 1, Math.max(0, target))]!.position;
  }
</script>

<section class={['years', { empty: points.length === 0 }]}>
  <div class="wrap">
    <h2>{title}</h2>
    {#if points.length > 0}
      <div class="money" role="group" aria-label={title}>
        <button type="button" aria-pressed={money === 'real'} onclick={() => (money = 'real')}>
          {texts.hillsReal(monthText(status.moneyOf, language))}
        </button>
        <button
          type="button"
          aria-pressed={money === 'nominal'}
          onclick={() => (money = 'nominal')}
        >
          {texts.hillsNominal}
        </button>
      </div>
    {/if}
  </div>
  {#if history && points.length > 0}
    <!-- svelte-ignore a11y_no_static_element_interactions -->
    <div
      class="land"
      style:height="{height}px"
      bind:clientWidth={width}
      onpointermove={point}
      onpointerdown={point}
    >
      {#if width > 0 && selected && highest}
        <svg {width} {height} aria-hidden="true">
          {#each levels as level (level)}
            <path d="M0 {y(level)}H{width}" class="level" />
          {/each}
          {#each years as { year, position } (year)}
            <path d="M{x(position)} {height - FLOOR}V{height - FLOOR + 8}" class="notch" />
            <text x={x(position)} y={height - 12} class="year">{year}</text>
          {/each}
          {#each hills as hill (hill[0]!.position)}
            <path d={ground(1)(hill)} class="top-soil" />
            <path d={ground(0.8)(hill)} class="soil" />
            <path d={ground(0.52)(hill)} class="deep-soil" />
            <path d={ridge(hill)} class="ridge" />
          {/each}
          {#each levels as level (level)}
            <text x="10" y={y(level) - 7} class="amount">{price(level, language)}</text>
          {/each}
          <path d="M{x(highest.position)} {y(highest.value)}v-30l20 7l-20 8" class="flag" />
          <g
            class="car"
            style:transform="translate({x(selected.position)}px, {y(selected.value)}px) rotate({slope}rad)"
          >
            <path
              d="M-25 -7V-15Q-24 -19 -18 -20L-10 -30Q-8 -32 -5 -32H7Q10 -32 12 -30L19 -20Q26 -19 26 -14V-7Q26 -5 24 -5H-23Q-25 -5 -25 -7Z"
              class="body"
            />
            <path d="M-12 -20L-6 -28H0V-20ZM3 -20V-28H7L14 -20Z" class="glass" />
            <circle cx="-14" cy="-5.5" r="5.5" class="wheel" />
            <circle cx="15" cy="-5.5" r="5.5" class="wheel" />
          </g>
        </svg>
        <div class="reading" style:--at={x(selected.position) / width}>
          <span class="value">{price(selected.value, language)}</span>
          <span>{monthText(monthAt(history.from, selected.position), language)}</span>
          {#if selected === highest}<span>{texts.hillsHighest}</span>{/if}
        </div>
      {/if}
      <input
        type="range"
        min="0"
        max={last}
        value={selected?.position ?? last}
        aria-label={texts.hillsLabel}
        aria-valuetext={selected &&
          `${monthText(monthAt(history.from, selected.position), language)}: ${price(selected.value, language)}`}
        onkeydown={step}
        oninput={(event) => (wanted = event.currentTarget.valueAsNumber)}
      />
    </div>
    <div class="wrap notes">
      {#if country}<p>{texts.hillsBrazil(history.from.slice(0, 4))}</p>{/if}
      {#if gaps}<p>{texts.hillsGap}</p>{/if}
      {#if pending && money === 'real'}<p>{texts.hillsPending}</p>{/if}
    </div>
  {/if}
</section>

<style>
  .years {
    padding-top: clamp(3rem, 7vw, 6rem);
    background: linear-gradient(var(--paper), var(--haze) 45%, var(--haze-low));
  }
  .empty {
    padding-bottom: clamp(3rem, 7vw, 6rem);
  }
  .money {
    display: inline-flex;
    flex-wrap: wrap;
    gap: 0.25rem;
    margin-top: 1.2rem;
    padding: 0.3rem;
    border-radius: 0.8rem;
    background: var(--metal);
  }
  .money button {
    flex: 1 1 auto;
    min-height: 2.75rem;
    padding: 0.3rem 1rem;
    border-radius: 0.55rem;
    color: var(--metal-ink);
    font: 600 1.15rem/1.1 var(--display);
    transition:
      background-color 0.2s,
      color 0.2s;
  }
  .money button[aria-pressed='true'] {
    background: var(--board);
    color: #fff;
  }
  .land {
    position: relative;
    margin-top: 1rem;
    touch-action: pan-y;
    cursor: ew-resize;
    overflow: hidden;
  }
  svg {
    display: block;
  }
  path {
    transition: d 0.5s cubic-bezier(0.3, 0.8, 0.3, 1);
  }
  .level {
    stroke: var(--level);
    stroke-width: 1.5;
    stroke-dasharray: 2 7;
  }
  .amount,
  .year {
    font: 600 16px var(--display);
    fill: var(--ink);
  }
  .amount {
    paint-order: stroke;
    stroke: var(--haze);
    stroke-width: 4px;
    stroke-linejoin: round;
  }
  .year {
    text-anchor: middle;
  }
  .notch {
    stroke: var(--ink);
    stroke-width: 2;
  }
  .top-soil {
    fill: var(--hill);
  }
  .soil {
    fill: var(--hill-mid);
  }
  .deep-soil {
    fill: var(--hill-low);
  }
  .ridge {
    fill: none;
    stroke: var(--road);
    stroke-width: 6;
    stroke-linejoin: round;
  }
  .flag {
    fill: var(--flag);
    stroke: var(--ink);
    stroke-width: 2.4;
    stroke-linejoin: round;
  }
  .body {
    fill: var(--car);
    stroke: var(--car-line);
    stroke-width: 1.5;
  }
  .glass {
    fill: var(--car-glass);
  }
  .wheel {
    fill: #14191c;
    stroke: #dfe8e8;
    stroke-width: 2;
  }
  .reading {
    position: absolute;
    top: 0;
    left: calc(0.5rem + var(--at) * (100% - 1rem));
    translate: calc(var(--at) * -100%) 0;
    display: grid;
    padding: 0.5rem 0.95rem 0.6rem;
    border-radius: 0.55rem;
    background: var(--board);
    color: #fff;
    box-shadow: inset 0 0 0 2px rgb(255 255 255 / 0.4);
    pointer-events: none;
    width: max-content;
    max-width: calc(100% - 1rem);
  }
  .value {
    font: 700 1.9rem/1 var(--display);
    font-variant-numeric: tabular-nums;
  }
  input {
    position: absolute;
    inset: auto 0 0;
    width: 100%;
    height: 2rem;
    margin: 0;
    opacity: 0;
    pointer-events: none;
  }
  .land:has(input:focus-visible) {
    outline: 3px solid var(--focus);
    outline-offset: -3px;
  }
  .notes {
    display: grid;
    gap: 0.2rem;
    padding-block: 1.2rem clamp(2.5rem, 6vw, 5rem);
  }
  @media (forced-colors: active) {
    .money button[aria-pressed='true'] {
      forced-color-adjust: none;
      background: Highlight;
      color: HighlightText;
    }
  }
  @media (prefers-reduced-motion: no-preference) {
    .car {
      transition: transform 0.16s ease-out;
    }
  }
  @media (prefers-reduced-motion: reduce) {
    path {
      transition: none;
    }
  }
</style>
