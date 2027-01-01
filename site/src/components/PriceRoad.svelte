<script lang="ts">
  import type { Language } from '../lib/address';
  import { cents, price as asPrice } from '../lib/format';
  import { quantityOf, type Fuel } from '../lib/fuels';
  import { centsOf } from '../lib/money';
  import type { Texts } from '../lib/texts';
  import type { Price } from '../lib/types';

  interface Props {
    price: Price;
    fuel: Fuel;
    amount: number;
    language: Language;
    texts: Texts;
  }
  let { price, fuel, amount, language, texts }: Props = $props();

  let same = $derived(price.low === price.high);
  let middle = $derived(same ? 0 : (price.mid - price.low) / (price.high - price.low));
  let quantity = $derived(texts.quantity(amount, quantityOf(fuel).unit));
  let difference = $derived(
    cents(centsOf(price.high, amount) - centsOf(price.low, amount), language),
  );
</script>

<section class="stretch">
  <div class="wrap">
    <h2>{texts.roadTitle}</h2>
    <p>
      {same ? texts.roadSame(asPrice(price.low, language)) : texts.roadText(difference, quantity)}
    </p>
  </div>
  {#if !same}
    <div class="road" style:--middle={middle}>
      <div class="lane">
        <span class="painted"></span>
        <div class="post low">
          <span class="value">{asPrice(price.low, language)}</span>
          <span class="name">{texts.cheapest}</span>
        </div>
        <div class="post high">
          <span class="value">{asPrice(price.high, language)}</span>
          <span class="name">{texts.dearest}</span>
        </div>
        <div class="post mid">
          <span class="value">{asPrice(price.mid, language)}</span>
          <span class="name">{texts.typical}</span>
        </div>
        <svg class="car" viewBox="0 0 90 44" aria-hidden="true">
          <rect x="2" y="3" width="86" height="38" rx="13" class="body" />
          <path d="M56 8H66Q72 22 66 36H56Q60 22 56 8ZM30 8H22Q18 22 22 36H30Q27 22 30 8Z" />
          <path d="M33 6H53L55 10H31ZM33 38H53L55 34H31Z" />
          <path d="M83 9h4v7h-4zM83 28h4v7h-4z" class="light" />
        </svg>
      </div>
    </div>
    <p class="wrap help">{texts.typical}: {texts.typicalHelp.toLowerCase()}</p>
  {/if}
</section>

<style>
  .stretch {
    padding-block: clamp(3.5rem, 8vw, 6.5rem) clamp(2.5rem, 6vw, 4.5rem);
    background: var(--paper);
    container-type: inline-size;
  }
  .road {
    --post: 4.6rem;
    margin-top: calc(var(--post) + 4.4rem);
    height: 7rem;
    background:
      linear-gradient(var(--road-paint) 0 0) 0 0.5rem / 100% 3px no-repeat,
      linear-gradient(var(--road-paint) 0 0) 0 calc(100% - 0.5rem) / 100% 3px no-repeat,
      var(--road);
  }
  .lane {
    position: relative;
    width: min(100% - 2 * var(--gutter), var(--wide));
    height: 100%;
    margin-inline: auto;
    background: repeating-linear-gradient(90deg, var(--road-paint) 0 2.4rem, transparent 0 4.8rem)
      center / 100% 5px no-repeat;
  }
  .painted {
    position: absolute;
    left: 0;
    top: calc(50% - 0.55rem);
    height: 1.1rem;
    width: calc(var(--middle) * 100%);
    border-radius: 0.2rem;
    background: var(--saving);
    transition: width 0.7s cubic-bezier(0.2, 0.8, 0.2, 1);
  }
  .post {
    position: absolute;
    display: grid;
    gap: 0.1rem;
    padding: 0.55rem 0.95rem 0.6rem;
    border-radius: 0.55rem;
    background: var(--canopy);
    color: #fff;
    box-shadow: inset 0 0 0 2px rgb(255 255 255 / 0.55);
    white-space: nowrap;
    transition:
      left 0.7s cubic-bezier(0.2, 0.8, 0.2, 1),
      translate 0.7s cubic-bezier(0.2, 0.8, 0.2, 1);
  }
  .post::after {
    content: '';
    position: absolute;
    top: 100%;
    width: 0.4rem;
    height: 1.9rem;
    background: var(--metal-dark);
  }
  .low,
  .high {
    bottom: calc(100% + 1.1rem);
  }
  .low {
    left: 0;
  }
  .low::after {
    left: 1rem;
  }
  .high {
    right: 0;
    text-align: right;
  }
  .high::after {
    right: 1rem;
  }
  .mid {
    top: calc(100% + 1.1rem);
    left: calc(var(--middle) * 100%);
    translate: calc(var(--middle) * -100%) 0;
    background: var(--board);
  }
  .mid::after {
    top: auto;
    bottom: 100%;
    left: calc(var(--middle) * (100% - 2.4rem) + 1rem);
  }
  .value {
    font: 700 1.9rem/1 var(--display);
    font-variant-numeric: tabular-nums;
  }
  .name {
    font-size: 0.95rem;
  }
  .car {
    position: absolute;
    top: calc(50% - 1.35rem);
    left: calc(var(--middle) * (100% - 5.4rem));
    width: 5.4rem;
    fill: var(--car-glass);
    transition: left 0.9s cubic-bezier(0.3, 0.7, 0.2, 1);
  }
  .body {
    fill: var(--car);
  }
  .light {
    fill: #fff3c4;
  }
  .help {
    margin-top: 7.2rem;
    color: var(--ink-soft);
  }
  @container (max-width: 19.5rem) {
    .road {
      margin-top: calc(2 * var(--post) + 4.6rem);
    }
    .low {
      bottom: calc(100% + var(--post) + 1.3rem);
    }
    .low::after {
      height: calc(var(--post) + 2.1rem);
    }
  }
  @media (max-width: 30rem) {
    .value {
      font-size: 1.55rem;
    }
    .post {
      padding-inline: 0.7rem;
    }
  }
  @media (prefers-reduced-motion: reduce) {
    .painted,
    .post,
    .car {
      transition: none;
    }
  }
</style>
