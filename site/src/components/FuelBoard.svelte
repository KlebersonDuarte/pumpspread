<script lang="ts">
  import type { Language } from '../lib/address';
  import { digits } from '../lib/format';
  import { FUELS, quantityOf, type Fuel } from '../lib/fuels';
  import type { Texts } from '../lib/texts';
  import type { ByFuel } from '../lib/types';

  interface Props {
    prices: ByFuel<{ mid: number }>;
    fuel: Fuel;
    language: Language;
    texts: Texts;
    onfuel: (fuel: Fuel) => void;
  }
  let { prices, fuel, language, texts, onfuel }: Props = $props();
</script>

<fieldset>
  <legend>{texts.fuelsLegend}</legend>
  {#each FUELS as option (option)}
    {const price = $derived(prices[option])}
    <label class={{ chosen: option === fuel, absent: !price }}>
      <input
        type="radio"
        name="fuel"
        value={option}
        checked={option === fuel}
        disabled={!price && option !== fuel}
        onchange={() => onfuel(option)}
      />
      <span class="fuel">{texts.fuels[option]}</span>
      {#if price}
        <span class="price">{digits(price.mid, language)}</span>
        <span class="sr-only">{texts.unitPrice[quantityOf(option).unit]}</span>
      {:else}
        <span class="none">{texts.notSurveyed}</span>
      {/if}
    </label>
  {/each}
</fieldset>

<style>
  fieldset {
    margin: 0;
    min-width: 0;
    padding: 0.2rem 0.55rem 0.55rem;
    border-radius: 1.1rem;
    border: 0;
    background: var(--metal);
  }
  @container hero (min-width: 45rem) {
    fieldset {
      padding-top: 0;
      border-radius: 0 0 1.1rem 1.1rem;
    }
  }
  legend {
    float: left;
    width: 100%;
    padding: 0.35rem 0.6rem 0.45rem;
    font-size: 0.92rem;
    color: var(--metal-ink);
  }
  label {
    clear: both;
    margin-bottom: 0.25rem;
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: 0 0.6rem;
    min-height: 3rem;
    padding: 0.15rem 0.9rem;
    border-radius: 0.45rem;
    background: var(--board);
    color: #edf3f2;
    cursor: pointer;
    transition:
      background-color 0.2s,
      color 0.2s,
      translate 0.2s;
  }
  label:last-of-type {
    margin-bottom: 0;
  }
  label:hover:not(.absent, .chosen) {
    background: var(--board-hover);
  }
  label.chosen {
    background: #fff;
    color: #14191c;
  }
  @media (forced-colors: active) {
    label.chosen,
    label.chosen .none {
      forced-color-adjust: none;
      background: Highlight;
      color: HighlightText;
    }
  }
  label.absent {
    cursor: default;
  }
  label:has(:focus-visible) {
    outline: 3px solid var(--focus);
    outline-offset: 2px;
  }
  input {
    position: absolute;
    opacity: 0;
    pointer-events: none;
  }
  .fuel {
    font: 600 1.3rem/1.05 var(--display);
    margin-right: auto;
  }
  .price {
    font: 700 2.1rem/1 var(--display);
    font-variant-numeric: tabular-nums;
  }
  .none {
    font-size: 0.9rem;
    color: #b4c1c2;
  }
  .chosen .none {
    color: #48575b;
  }
</style>
