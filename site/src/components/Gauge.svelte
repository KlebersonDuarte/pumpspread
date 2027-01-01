<script lang="ts">
  import { LIMITS, type Language } from '../lib/address';
  import { weekText } from '../lib/dates';
  import { percent, price } from '../lib/format';
  import type { Texts } from '../lib/texts';
  import type { ListedCity, Ratio } from '../lib/types';

  interface Props {
    ratio: Ratio | null;
    newest: string | undefined;
    cities: ListedCity[] | null;
    limit: number;
    language: Language;
    texts: Texts;
    onlimit: (limit: number) => void;
  }
  let { ratio, newest, cities, limit, language, texts, onlimit }: Props = $props();

  const CENTER = 210;
  const RADIUS = 158;
  const SHOWN = { lowest: 5_000, highest: 10_000 };

  let ratios = $derived(
    (cities ?? []).flatMap((city) => city.ratio ?? []).sort((first, second) => first - second),
  );
  let middle = $derived(ratios[Math.floor(ratios.length / 2)]);
  let value = $derived(ratio ? ratio.ratio : cities ? middle : undefined);
  let wins = $derived(ratios.filter((one) => one <= limit * 100).length);
  let ethanol = $derived(value !== undefined && value <= limit * 100);

  let verdict = $derived(
    ratio
      ? ethanol
        ? texts.ethanolWins
        : texts.gasolineWins
      : ratios.length > 0
        ? texts.gaugeCount(wins, ratios.length)
        : texts.gaugeTitle,
  );

  function angleOf(units: number): number {
    const inside = Math.min(SHOWN.highest, Math.max(SHOWN.lowest, units));
    return ((inside - SHOWN.lowest) / (SHOWN.highest - SHOWN.lowest)) * 180;
  }

  function spot(units: number, radius: number): string {
    const angle = ((180 - angleOf(units)) * Math.PI) / 180;
    return `${(CENTER + Math.cos(angle) * radius).toFixed(1)} ${(CENTER - Math.sin(angle) * radius).toFixed(1)}`;
  }

  function arc(from: number, to: number): string {
    return `M${spot(from, RADIUS)}A${RADIUS} ${RADIUS} 0 0 1 ${spot(to, RADIUS)}`;
  }
</script>

<section class="dash">
  <div class="wrap">
    <div class="dial">
      <svg viewBox="0 0 420 250" role="img" aria-label={verdict}>
        <path d="M14 250V210A196 196 0 0 1 406 210V250Z" class="face" />
        <path d={arc(SHOWN.lowest, limit * 100)} class="zone ethanol" />
        <path d={arc(limit * 100, SHOWN.highest)} class="zone gasoline" />
        {#each [5_000, 5_500, 6_000, 6_500, 7_000, 7_500, 8_000, 8_500, 9_000, 9_500, 10_000] as mark (mark)}
          <path d="M{spot(mark, 134)}L{spot(mark, mark % 1_000 ? 126 : 118)}" class="tick" />
        {/each}
        <path d="M{spot(limit * 100, 178)}L{spot(limit * 100, 126)}" class="limit" />
        <text x="116" y="208" class="letter">E</text>
        <text x="304" y="208" class="letter">G</text>
        {#if value !== undefined}
          <g class="needle" style:--turn="{angleOf(value) - 90}deg">
            <path
              d="M{CENTER - 7} {CENTER}L{CENTER - 1.5} 66H{CENTER + 1.5}L{CENTER + 7} {CENTER}Z"
            />
          </g>
        {/if}
        <circle cx={CENTER} cy={CENTER} r="17" class="hub" />
      </svg>
    </div>
    <div class="reading">
      <h2>{verdict}</h2>
      {#if ratio}
        <p>
          {texts.gaugeText(
            percent(ratio.ratio, language),
            price(ratio.ethanol, language),
            price(ratio.gasoline, language),
          )}
        </p>
        {#if newest && ratio.week !== newest}
          <p>{texts.gaugeWeek(weekText(ratio.week, language))}</p>
        {/if}
        {#if !ratio.enough}<p>{texts.gaugeFew}</p>{/if}
      {:else if cities && value !== undefined}
        <p>{texts.gaugeTypical(percent(value, language))}</p>
      {:else}
        <p>{texts.gaugeMissing}</p>
      {/if}
      <div class="limit-control">
        <label for="limit">{texts.limitLabel}</label>
        <output for="limit">{texts.limitValue(limit)}</output>
        <input
          id="limit"
          type="range"
          min={LIMITS.lowest}
          max={LIMITS.highest}
          value={limit}
          aria-valuetext={texts.limitValue(limit)}
          oninput={(event) => onlimit(event.currentTarget.valueAsNumber)}
        />
        <p>{texts.limitHelp}</p>
      </div>
    </div>
  </div>
</section>

<style>
  .dash {
    padding-block: clamp(3rem, 7vw, 6rem);
    color: #edf3f2;
    background:
      radial-gradient(80% 120% at 22% 100%, rgb(255 255 255 / 0.1), transparent 70%), var(--dash);
  }
  .wrap {
    display: grid;
    grid-template-columns: repeat(auto-fit, minmax(min(100%, 24rem), 1fr));
    gap: clamp(1.5rem, 5vw, 5rem);
    align-items: center;
  }
  svg {
    display: block;
    width: 100%;
    max-width: 36rem;
    margin-inline: auto;
  }
  .face {
    fill: #0b1114;
    stroke: var(--metal);
    stroke-width: 7;
  }
  .zone {
    fill: none;
    stroke-width: 17;
  }
  .ethanol {
    stroke: #6bb33f;
  }
  .gasoline {
    stroke: #e8743b;
  }
  .tick {
    stroke: #c9d6d6;
    stroke-width: 3;
  }
  .limit {
    stroke: #fff;
    stroke-width: 5;
  }
  .letter {
    font: 700 46px var(--display);
    text-anchor: middle;
    fill: #edf3f2;
  }
  .needle {
    fill: #fff;
    transform-origin: 210px 210px;
    transform: rotate(var(--turn));
  }
  .hub {
    fill: var(--metal);
    stroke: #0b1114;
    stroke-width: 5;
  }
  .reading {
    display: grid;
    gap: 0.8rem;
    max-width: 34rem;
  }
  .limit-control {
    margin-top: 1rem;
    padding-top: 1.2rem;
    border-top: 2px solid rgb(255 255 255 / 0.22);
  }
  output {
    display: block;
    font: 700 1.7rem/1.15 var(--display);
  }
  input {
    width: 100%;
    height: 2.75rem;
    accent-color: #fff;
  }
  .limit-control p {
    font-size: 0.98rem;
    color: #cfdcdc;
  }
  @media (prefers-reduced-motion: no-preference) {
    .needle {
      transition: transform 0.9s cubic-bezier(0.3, 1.5, 0.45, 1);
      animation: start 1.1s cubic-bezier(0.3, 1.3, 0.45, 1);
    }
  }
  @keyframes start {
    from {
      transform: rotate(-90deg);
    }
  }
</style>
