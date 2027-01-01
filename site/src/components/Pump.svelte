<script lang="ts">
  import type { Snippet } from 'svelte';
  import type { Language } from '../lib/address';
  import { cents } from '../lib/format';
  import { quantityOf, type Fuel } from '../lib/fuels';
  import type { Texts } from '../lib/texts';
  import Drums from './Drums.svelte';
  import Hose from './Hose.svelte';

  interface Props {
    lead: string;
    saving: number | null;
    bill?: { typical: number; lowest: number } | undefined;
    fuel: Fuel;
    amount: number;
    turns: number;
    quick: boolean;
    language: Language;
    texts: Texts;
    onamount: (amount: number) => void;
    message?: Snippet | undefined;
    details: Snippet;
  }
  let {
    lead,
    saving,
    bill,
    fuel,
    amount,
    turns,
    quick,
    language,
    texts,
    onamount,
    message,
    details,
  }: Props = $props();

  let on = $derived(
    texts.onAmount(texts.quantity(amount, quantityOf(fuel).unit), texts.fuelInText[fuel]),
  );
</script>

<section class="pump" id="answer" tabindex="-1" aria-label={lead}>
  <svg class="globe" viewBox="0 0 120 92" aria-hidden="true">
    <path d="M34 92V80H86V92Z" class="collar" />
    <circle cx="60" cy="44" r="42" class="glass" />
    <circle cx="60" cy="44" r="33" class="ring" />
    <path d="M60 20C71 36 77 43 77 52A17 17 0 0 1 43 52C43 43 49 36 60 20Z" class="drop" />
    <path d="M52 53A9 9 0 0 0 60 61" class="shine" />
  </svg>

  <div class="cabinet">
    <h2>{lead}</h2>
    <div class="window">
      {#if message}
        <div class="message">{@render message()}</div>
      {:else}
        <Drums cents={saving ?? 0} {turns} {quick} />
        <p class="sr-only" aria-live="polite">{cents(saving ?? 0, language)} {on}</p>
      {/if}
    </div>
    {#if !message}<p class="on">{on}</p>{/if}
    {#if saving !== null || bill}
      <Hose {fuel} {amount} {texts} onchange={onamount} />
    {/if}
    {#if bill}
      <dl>
        <div>
          <dt>{texts.typicalTotal}</dt>
          <dd>{cents(bill.typical, language)}</dd>
        </div>
        <div>
          <dt>{texts.lowestTotal}</dt>
          <dd>{cents(bill.lowest, language)}</dd>
        </div>
      </dl>
    {/if}
    <div class="plate">{@render details()}</div>
  </div>
  <span class="base"></span>
</section>

<style>
  .pump {
    --drum-size: clamp(24px, 17.4cqw, 7rem);
    position: relative;
    display: grid;
    grid-template-columns: minmax(0, 1fr);
    justify-items: center;
    container-type: inline-size;
    outline: none;
  }
  .globe {
    width: 7.2rem;
    margin-bottom: -2px;
  }
  .collar {
    fill: var(--metal);
  }
  .glass {
    fill: var(--globe);
    stroke: var(--metal);
    stroke-width: 3;
  }
  .ring {
    fill: none;
    stroke: var(--canopy);
    stroke-width: 3;
  }
  .drop {
    fill: var(--canopy);
  }
  .shine {
    fill: none;
    stroke: var(--globe);
    stroke-width: 3.6;
    stroke-linecap: round;
  }
  .cabinet {
    width: 100%;
    display: grid;
    grid-template-columns: minmax(0, 1fr);
    gap: 0.9rem;
    padding: clamp(1.1rem, 5cqw, 1.9rem);
    border-radius: 2.6rem 2.6rem 0.6rem 0.6rem;
    color: var(--on-pump);
    background:
      linear-gradient(100deg, rgb(255 255 255 / 0.2), transparent 16% 80%, rgb(0 0 0 / 0.25)),
      var(--pump);
    box-shadow:
      inset 0 0 0 3px rgb(255 255 255 / 0.14),
      0 30px 60px -20px rgb(0 0 0 / 0.55);
  }
  h2 {
    font: 600 clamp(1.45rem, 7cqw, 2.1rem) / 1.08 var(--display);
    text-align: center;
    text-wrap: balance;
  }
  .window {
    padding: clamp(0.7rem, 3cqw, 1.1rem) 0.4rem;
    border-radius: 0.8rem;
    background: #090d0f;
    box-shadow:
      0 0 0 5px var(--metal),
      0 0 0 6px rgb(0 0 0 / 0.5),
      inset 0 8px 18px #000;
  }
  .message {
    padding: 0.7rem clamp(0.8rem, 4cqw, 1.6rem);
    color: #edf3f2;
    font-size: 1.08rem;
    animation: arrive 0.3s both;
  }
  .on {
    text-align: center;
    font: 600 1.4rem/1.2 var(--display);
  }
  dl {
    display: grid;
    grid-template-columns: repeat(auto-fit, minmax(min(7.5rem, 100%), 1fr));
    gap: 1px;
    border-radius: 0.6rem;
    overflow: hidden;
    background: rgb(255 255 255 / 0.25);
  }
  dl div {
    padding: 0.65rem 0.9rem;
    background: rgb(0 0 0 / 0.42);
  }
  dt {
    font-size: 0.92rem;
  }
  dd {
    font: 700 1.6rem/1.15 var(--display);
    font-variant-numeric: tabular-nums;
  }
  .plate {
    display: grid;
    gap: 0.35rem;
    font-size: 0.98rem;
    line-height: 1.4;
  }
  .base {
    width: 100%;
    height: 1.1rem;
    border-radius: 0.3rem;
    background: var(--metal);
  }
  @keyframes arrive {
    from {
      opacity: 0;
      translate: 0 0.4rem;
    }
  }
</style>
