<script lang="ts">
  import { writeAddress, type Address } from '../lib/address';
  import { cents } from '../lib/format';
  import { quantityOf } from '../lib/fuels';
  import { centsOf } from '../lib/money';
  import { bestCities } from '../lib/ranking';
  import type { Texts } from '../lib/texts';
  import type { ListedCity } from '../lib/types';

  interface Props {
    cities: ListedCity[];
    state: string | null;
    address: Address;
    texts: Texts;
  }
  let { cities, state, address, texts }: Props = $props();

  let boards = $derived([
    ...(state
      ? [
          {
            title: texts.signState(state),
            rows: bestCities(cities, address.fuel, state).slice(0, 5),
          },
        ]
      : []),
    {
      title: texts.signBrazil,
      rows: bestCities(cities, address.fuel).slice(0, state ? 5 : 8),
    },
  ]);
  let on = $derived(
    texts.onAmount(
      texts.quantity(address.amount, quantityOf(address.fuel).unit),
      texts.fuelInText[address.fuel],
    ),
  );
</script>

<section class="places">
  <div class="wrap">
    <h2>{texts.signTitle}</h2>
    <p>{on.charAt(0).toUpperCase() + on.slice(1)}</p>
    <div class="gantry">
      {#each boards as board (board.title)}
        <div class="board">
          <h3>{board.title}</h3>
          {#if board.rows.length === 0}
            <p>{texts.signNone}</p>
          {:else}
            <ol class={{ pair: boards.length === 1 }}>
              {#each board.rows as { city, spread } (city.slug)}
                <li>
                  <a
                    href={writeAddress({ ...address, city: city.slug })}
                    aria-current={city.slug === address.city ? 'page' : undefined}
                  >
                    <span class="name">{city.name} <small>{city.state}</small></span>
                    <span class="value">
                      {cents(centsOf(spread, address.amount), address.language)}
                    </span>
                  </a>
                </li>
              {/each}
            </ol>
          {/if}
        </div>
      {/each}
    </div>
  </div>
</section>

<style>
  .places {
    padding-block: clamp(3rem, 7vw, 6rem) 0;
    background: var(--paper);
    overflow: hidden;
  }
  .gantry {
    position: relative;
    display: flex;
    flex-wrap: wrap;
    gap: 1.2rem;
    margin-top: 1.8rem;
    padding-bottom: clamp(3.5rem, 8vw, 6.5rem);
  }
  .gantry::before {
    content: '';
    position: absolute;
    inset: 1.4rem 9% 0;
    border-inline: 0.8rem solid var(--metal-dark);
  }
  .board {
    position: relative;
    flex: 1 1 min(22rem, 100%);
    min-width: 0;
    padding: 1.3rem clamp(0.8rem, 3vw, 1.7rem) 1.1rem;
    border-radius: 1.1rem;
    color: #fff;
    background: var(--highway);
    box-shadow:
      inset 0 0 0 0.3rem var(--highway),
      inset 0 0 0 0.5rem #fff,
      0 24px 40px -22px rgb(0 0 0 / 0.55);
  }
  h3 {
    font: 700 1.55rem/1.1 var(--display);
    padding: 0 0.7rem 0.5rem;
  }
  .board p {
    padding: 0 0.7rem 0.7rem;
  }
  ol {
    list-style: none;
    margin: 0;
    padding: 0;
  }
  @media (min-width: 52rem) {
    .pair {
      columns: 2;
      column-gap: 2.4rem;
    }
  }
  li {
    break-inside: avoid;
  }
  a {
    display: flex;
    justify-content: space-between;
    align-items: baseline;
    flex-wrap: wrap;
    gap: 0 1rem;
    padding: 0.42rem 0.7rem;
    border-radius: 0.5rem;
    color: inherit;
    text-decoration: none;
    transition: background-color 0.16s;
  }
  a:hover,
  a[aria-current] {
    background: rgb(0 0 0 / 0.24);
  }
  .name {
    font: 600 clamp(1.4rem, 5vw, 1.85rem) / 1.08 var(--display);
    min-width: 0;
  }
  small {
    font-size: 0.62em;
    font-weight: 600;
  }
  .value {
    font: 700 clamp(1.4rem, 5vw, 1.85rem) / 1.08 var(--display);
    font-variant-numeric: tabular-nums;
    white-space: nowrap;
    margin-left: auto;
  }
</style>
