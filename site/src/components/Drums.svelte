<script lang="ts">
  import { drumsOf } from '../lib/money';

  let { cents, turns, quick = false }: { cents: number; turns: number; quick?: boolean } = $props();

  const STRIP = Array.from({ length: 20 }, (_, index) => index % 10);
  let digits = $derived(drumsOf(cents));
  let firstUsed = $derived(digits.findIndex((digit) => digit > 0));
</script>

<span class={['drums', { quick }]} aria-hidden="true">
  <span class="currency">R$</span>
  {#each digits as digit, place (digits.length - place)}
    {const decimal = $derived(place >= digits.length - 2)}
    {#if place === digits.length - 2}<span class="comma">,</span>{/if}
    <span
      class={[
        'drum',
        {
          decimal,
          idle: !decimal && place < digits.length - 3 && (firstUsed < 0 || place < firstUsed),
        },
      ]}
    >
      <span
        class="strip"
        style:--at={digit + (turns % 2) * 10}
        style:--delay="{(digits.length - place) * 45}ms"
        style:--time="{620 + (digits.length - place) * 130}ms"
      >
        {#each STRIP as number, index (index)}<span>{number}</span>{/each}
      </span>
    </span>
  {/each}
</span>

<style>
  .drums {
    --step: 1.16em;
    display: flex;
    align-items: center;
    justify-content: center;
    gap: 0.05em;
    font: 700 var(--drum-size) / 1 var(--display);
    font-variant-numeric: tabular-nums;
  }
  .currency {
    font-size: 0.42em;
    font-weight: 600;
    color: var(--on-pump);
    margin-right: 0.28em;
  }
  .comma {
    color: var(--drum-face);
    font-size: 0.7em;
    align-self: flex-end;
    margin: 0 0.02em;
  }
  .drum {
    position: relative;
    width: 0.72em;
    height: var(--step);
    overflow: hidden;
    border-radius: 0.07em;
    background: var(--drum);
    color: var(--saving);
    box-shadow: 0 0 0 0.025em #000;
  }
  .drum::after {
    content: '';
    position: absolute;
    inset: 0;
    background: linear-gradient(
      rgb(0 0 0 / 0.72),
      rgb(0 0 0 / 0) 30%,
      rgb(255 255 255 / 0.1) 46%,
      rgb(0 0 0 / 0) 66%,
      rgb(0 0 0 / 0.66)
    );
  }
  .drum.decimal {
    background: var(--drum-face);
    color: var(--drum);
  }
  .drum.decimal::after {
    background: linear-gradient(
      rgb(0 0 0 / 0.5),
      rgb(0 0 0 / 0) 34%,
      rgb(0 0 0 / 0) 66%,
      rgb(0 0 0 / 0.42)
    );
  }
  .idle .strip {
    opacity: 0.32;
  }
  .strip {
    display: block;
    transform: translateY(calc(var(--at) * var(--step) * -1));
  }
  .strip span {
    display: grid;
    place-items: center;
    height: var(--step);
  }
  @media (prefers-reduced-motion: no-preference) {
    .strip {
      transition:
        transform var(--time) cubic-bezier(0.2, 0.75, 0.25, 1.04) var(--delay),
        opacity 0.3s;
    }
    .quick .strip {
      transition-duration: 160ms;
      transition-delay: 0ms;
    }
  }
</style>
