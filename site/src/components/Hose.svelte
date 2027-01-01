<script lang="ts">
  import { clampAmount } from '../lib/address';
  import { quantityOf, type Fuel } from '../lib/fuels';
  import type { Texts } from '../lib/texts';

  interface Props {
    fuel: Fuel;
    amount: number;
    texts: Texts;
    onchange: (amount: number) => void;
  }
  let { fuel, amount, texts, onchange }: Props = $props();

  let quantity = $derived(quantityOf(fuel));
  let step = $derived(quantity.unit === 'liter' ? 5 : 1);
  let share = $derived((amount - 1) / (quantity.highest - 1));

  function move(direction: 1 | -1) {
    const next = direction > 0 ? Math.floor(amount / step) + 1 : Math.ceil(amount / step) - 1;
    onchange(clampAmount(next * step, fuel));
  }
</script>

<div class="hose">
  <label for="amount">{texts.amountLabel[quantity.unit]}</label>
  <output for="amount">{amount}</output>
  <div class="line">
    <button type="button" aria-label={texts.less} disabled={amount <= 1} onclick={() => move(-1)}>
      <svg viewBox="0 0 20 20" aria-hidden="true"><path d="M4 10H16" /></svg>
    </button>
    <input
      id="amount"
      type="range"
      min="1"
      max={quantity.highest}
      value={amount}
      style:--share={share}
      aria-valuetext={texts.quantity(amount, quantity.unit)}
      oninput={(event) => onchange(clampAmount(event.currentTarget.valueAsNumber, fuel))}
    />
    <button
      type="button"
      aria-label={texts.more}
      disabled={amount >= quantity.highest}
      onclick={() => move(1)}
    >
      <svg viewBox="0 0 20 20" aria-hidden="true"><path d="M4 10H16M10 4V16" /></svg>
    </button>
  </div>
</div>

<style>
  .hose {
    display: grid;
    grid-template-columns: minmax(0, 1fr) auto;
    align-items: baseline;
    color: var(--on-pump);
  }
  output {
    font: 700 1.75rem/1 var(--display);
    font-variant-numeric: tabular-nums;
  }
  .line {
    grid-column: 1 / -1;
    display: grid;
    grid-template-columns: auto 1fr auto;
    align-items: center;
    gap: 0.6rem;
    margin-top: 0.35rem;
  }
  button {
    width: 2.75rem;
    height: 2.75rem;
    border-radius: 50%;
    border: 2px solid color-mix(in srgb, var(--on-pump) 55%, transparent);
    color: var(--on-pump);
    display: grid;
    place-items: center;
    transition:
      background-color 0.16s,
      transform 0.16s;
  }
  button:hover:not(:disabled) {
    background: rgb(255 255 255 / 0.16);
  }
  button:active:not(:disabled) {
    transform: scale(0.9);
  }
  button:disabled {
    opacity: 0.35;
    cursor: default;
  }
  button svg {
    width: 1.1rem;
    stroke: currentColor;
    stroke-width: 2.6;
    stroke-linecap: round;
  }
  input {
    --thumb: 4.1rem;
    appearance: none;
    width: 100%;
    min-width: 0;
    height: 4.1rem;
    margin: 0;
    background: transparent;
    cursor: grab;
  }
  input:active {
    cursor: grabbing;
  }
  input::-webkit-slider-runnable-track {
    height: 0.8rem;
    border-radius: 1rem;
    background:
      linear-gradient(rgb(255 255 255 / 0.28), transparent 45%),
      linear-gradient(
        90deg,
        #0a0f11 calc(var(--share) * 100%),
        rgb(0 0 0 / 0.32) calc(var(--share) * 100%)
      );
  }
  input::-moz-range-track {
    height: 0.8rem;
    border-radius: 1rem;
    background:
      linear-gradient(rgb(255 255 255 / 0.28), transparent 45%),
      linear-gradient(
        90deg,
        #0a0f11 calc(var(--share) * 100%),
        rgb(0 0 0 / 0.32) calc(var(--share) * 100%)
      );
  }
  input::-webkit-slider-thumb {
    appearance: none;
    width: var(--thumb);
    height: var(--thumb);
    margin-top: -1.7rem;
    border: 0;
    background: url('../assets/nozzle.svg') center / contain no-repeat;
    transition: transform 0.18s;
  }
  input::-moz-range-thumb {
    width: var(--thumb);
    height: var(--thumb);
    border: 0;
    border-radius: 0;
    background: url('../assets/nozzle.svg') center / contain no-repeat;
  }
  input:active::-webkit-slider-thumb {
    transform: rotate(-8deg) scale(1.08);
  }
</style>
