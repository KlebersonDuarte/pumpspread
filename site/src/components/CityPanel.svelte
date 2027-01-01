<script lang="ts">
  import type { Texts } from '../lib/texts';

  interface Props {
    name: string;
    state: string | null;
    chosen: boolean;
    texts: Texts;
    onsearch: () => void;
  }
  let { name, state, chosen, texts, onsearch }: Props = $props();
</script>

<section class="frame">
  <div class="brand">
    {#key name}
      <h1 class={{ long: name.length > 14, longer: name.length > 20 }}>
        {name}
        {#if state}<span class="state">{state}</span>{/if}
      </h1>
    {/key}
    <button type="button" class={['search', { main: !chosen }]} onclick={onsearch}>
      <svg viewBox="0 0 20 20" aria-hidden="true">
        <circle cx="8.5" cy="8.5" r="5.5" /><path d="M13 13L18 18" />
      </svg>
      {chosen ? texts.changeCity : texts.chooseCity}
    </button>
  </div>
</section>

<style>
  .frame {
    padding: 0.55rem;
    border-radius: 1.1rem;
    background: var(--metal);
  }
  @container hero (min-width: 45rem) {
    .frame {
      border-radius: 1.1rem 1.1rem 0 0;
    }
  }
  .brand {
    display: grid;
    grid-template-columns: minmax(0, 1fr);
    gap: 0.9rem;
    padding: 1.3rem 1.2rem 1.2rem;
    border-radius: 0.7rem;
    color: var(--on-pump);
    background:
      radial-gradient(120% 90% at 50% 0, rgb(255 255 255 / 0.2), transparent 70%), var(--canopy);
  }
  h1 {
    font: 700 3.5rem/0.92 var(--display);
    text-wrap: balance;
    overflow-wrap: anywhere;
    hyphens: manual;
  }
  h1.long {
    font-size: 2.75rem;
  }
  h1.longer {
    font-size: 2.35rem;
  }
  .state {
    display: inline-block;
    font-size: 0.5em;
    font-weight: 600;
    vertical-align: 0.34em;
    padding: 0.12em 0.3em;
    border: 0.07em solid currentColor;
    border-radius: 0.18em;
  }
  .search {
    display: inline-flex;
    align-items: center;
    justify-content: center;
    gap: 0.6rem;
    min-height: 2.9rem;
    padding: 0.4rem 1rem;
    border-radius: 0.55rem;
    border: 2px solid rgb(255 255 255 / 0.6);
    font: 600 1.25rem/1.1 var(--display);
    transition:
      background-color 0.16s,
      color 0.16s,
      transform 0.16s;
  }
  .search.main {
    min-height: 3.5rem;
    background: #fff;
    border-color: #fff;
    color: #0b3f56;
    font-size: 1.5rem;
  }
  .search:hover {
    background: #fff;
    color: #0b3f56;
  }
  .search:active {
    transform: scale(0.97);
  }
  .search svg {
    width: 1.1em;
    fill: none;
    stroke: currentColor;
    stroke-width: 2.6;
    stroke-linecap: round;
  }
  @media (prefers-reduced-motion: no-preference) {
    h1 {
      animation: put-up 0.45s cubic-bezier(0.2, 0.9, 0.3, 1.2);
    }
  }
  @keyframes put-up {
    from {
      opacity: 0;
      translate: 0 1.2rem;
    }
  }
</style>
