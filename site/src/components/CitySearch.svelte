<script lang="ts">
  import { tick } from 'svelte';
  import { CAPITALS, searchPlaces, type Place } from '../lib/search';
  import type { Texts } from '../lib/texts';

  interface Props {
    places: Place[];
    partial: boolean;
    loading: boolean;
    texts: Texts;
    onchoose: (slug: string | null) => void;
  }
  let { places, partial, loading, texts, onchoose }: Props = $props();

  let dialog: HTMLDialogElement;
  let list: HTMLUListElement | undefined = $state();
  let query = $state('');
  let active = $state(0);
  let closing = $state(false);

  let found = $derived(searchPlaces(places, query));
  let capitals = $derived(
    CAPITALS.flatMap((slug) => places.find((place) => place.slug === slug) ?? []),
  );
  let typed = $derived(query.trim() !== '');
  let options = $derived(typed ? found.places : capitals);
  let count = $derived.by(() => {
    if (!typed)
      return loading && capitals.length === 0 ? texts.searchLoading : texts.searchCapitals;
    if (found.total > found.places.length) {
      return texts.searchFirst(found.places.length, found.total);
    }
    if (found.total > 0) return texts.searchResults(found.total);
    if (partial) return texts.searchPartial;
    return loading ? texts.searchLoading : texts.searchNothing;
  });
  let current = $derived(options[active]);

  export function open() {
    query = '';
    active = 0;
    closing = false;
    dialog.showModal();
  }

  function close() {
    if (!dialog.open || closing) return;
    closing = true;
    const calm = matchMedia('(prefers-reduced-motion: reduce)').matches;
    setTimeout(
      () => {
        dialog.close();
        closing = false;
      },
      calm ? 0 : 170,
    );
  }

  function choose(slug: string | null) {
    close();
    onchoose(slug);
  }

  async function onkeydown(event: KeyboardEvent) {
    if (event.isComposing) return;
    const moves: Record<string, number> = { ArrowDown: 1, ArrowUp: -1 };
    const move = moves[event.key];
    if (move && options.length > 0) {
      event.preventDefault();
      active = (active + move + options.length) % options.length;
      await tick();
      list?.querySelector('[aria-selected="true"]')?.scrollIntoView({ block: 'nearest' });
    } else if (event.key === 'Enter') {
      event.preventDefault();
      if (current) choose(current.slug);
    }
  }
</script>

<dialog
  bind:this={dialog}
  class={{ closing }}
  aria-labelledby="search-title"
  oncancel={(event) => {
    event.preventDefault();
    close();
  }}
  onclick={(event) => event.target === dialog && event.detail < 2 && close()}
>
  <div class="box">
    <header>
      <h2 id="search-title">{texts.searchTitle}</h2>
      <button type="button" class="close" aria-label={texts.close} onclick={close}>
        <svg viewBox="0 0 20 20" aria-hidden="true"><path d="M4 4L16 16M16 4L4 16" /></svg>
      </button>
    </header>
    <label for="city">{texts.searchLabel}</label>
    <!-- svelte-ignore a11y_autofocus -->
    <input
      id="city"
      type="text"
      role="combobox"
      autofocus
      autocomplete="off"
      autocapitalize="words"
      spellcheck="false"
      maxlength="60"
      enterkeyhint="search"
      placeholder={texts.searchHint}
      aria-expanded="true"
      aria-controls="cities"
      aria-activedescendant={current && `city-${current.slug}`}
      bind:value={query}
      oninput={() => (active = 0)}
      {onkeydown}
    />
    <p class="count" role="status">{count}</p>
    <ul id="cities" role="listbox" aria-label={texts.searchTitle} bind:this={list}>
      {#each options as place, index (place.slug)}
        <!-- svelte-ignore a11y_click_events_have_key_events -->
        <li
          id="city-{place.slug}"
          role="option"
          aria-selected={index === active}
          onclick={() => choose(place.slug)}
          onpointermove={() => (active = index)}
        >
          <span class="name">{place.name}</span>
          {#if !place.surveyed}<span class="outside">{texts.searchOutside}</span>{/if}
          <span class="state">{place.state}</span>
        </li>
      {/each}
    </ul>
    {#if partial && count !== texts.searchPartial}<p class="partial">{texts.searchPartial}</p>{/if}
    <button type="button" class="country" onclick={() => choose(null)}>{texts.wholeCountry}</button>
  </div>
</dialog>

<style>
  dialog {
    width: min(34rem, calc(100vw - 2rem));
    max-height: min(44rem, calc(100dvh - 3rem));
    padding: 0;
    border: 0;
    border-radius: 1.2rem;
    overflow: hidden;
    color: var(--ink);
    background: var(--paper);
    box-shadow:
      0 0 0 0.45rem var(--metal),
      0 40px 80px rgb(0 0 0 / 0.5);
  }
  dialog::backdrop {
    background: rgb(6 20 28 / 0.66);
  }
  .box {
    display: flex;
    flex-direction: column;
    max-height: inherit;
    padding: 1.4rem;
    overflow-y: auto;
  }
  .box > :not(ul) {
    flex: none;
  }
  header {
    display: flex;
    justify-content: space-between;
    align-items: start;
    gap: 1rem;
    margin-bottom: 0.4rem;
    padding-block: 0.4rem;
    position: sticky;
    top: 0;
    z-index: 1;
    background: var(--paper);
  }
  h2 {
    min-width: 0;
    font: 700 min(2.3rem, 9vw) / 1 var(--display);
  }
  .close {
    flex: none;
    width: clamp(44px, 2.75rem, 16vw);
    aspect-ratio: 1;
    margin: -0.4rem -0.4rem 0 0;
    border-radius: 50%;
    display: grid;
    place-items: center;
  }
  .close:hover {
    background: var(--hover);
  }
  .close svg {
    width: 1.2rem;
    stroke: currentColor;
    stroke-width: 2.4;
    stroke-linecap: round;
  }
  input {
    width: 100%;
    min-height: 3.4rem;
    margin-top: 0.3rem;
    padding: 0 1rem;
    border: 2px solid var(--line-strong);
    border-radius: 0.6rem;
    background: var(--field-paper);
    color: inherit;
    font: 600 1.5rem/1 var(--display);
  }
  input::placeholder {
    color: var(--ink-soft);
    font-weight: 500;
  }
  .count {
    margin: 0.9rem 0 0.4rem;
    color: var(--ink-soft);
  }
  ul {
    list-style: none;
    margin: 0 -0.6rem;
    padding: 0;
    min-height: 6.5rem;
    overflow-y: auto;
    overscroll-behavior: contain;
  }
  li {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: 0.1rem 0.7rem;
    min-height: 2.9rem;
    padding: 0.35rem 0.6rem;
    border-radius: 0.5rem;
    cursor: pointer;
  }
  li[aria-selected='true'] {
    background: var(--canopy);
    color: #fff;
  }
  @media (forced-colors: active) {
    li[aria-selected='true'] {
      forced-color-adjust: none;
      background: Highlight;
      color: HighlightText;
    }
  }
  .name {
    flex: 1 1 min(9rem, 100%);
    min-width: 0;
    font: 600 1.35rem/1.1 var(--display);
  }
  .outside {
    font-size: 0.88rem;
    opacity: 0.85;
  }
  .state {
    margin-left: auto;
    font: 600 1.05rem/1 var(--display);
    min-width: 1.6rem;
    text-align: right;
  }
  .partial {
    margin-top: 0.6rem;
    font-size: 0.92rem;
    color: var(--warn-ink);
  }
  .country {
    align-self: start;
    min-height: 2.75rem;
    margin-top: 0.7rem;
    text-decoration: underline;
    text-underline-offset: 0.2em;
  }
  @media (max-width: 40rem) {
    dialog {
      width: 100vw;
      max-width: none;
      height: 100dvh;
      max-height: none;
      margin: 0;
      border-radius: 0;
    }
    .box {
      height: 100%;
    }
    ul {
      flex: 1;
    }
  }
  @media (prefers-reduced-motion: no-preference) {
    dialog[open] {
      animation: rise 0.24s cubic-bezier(0.2, 0.9, 0.3, 1.1);
    }
    dialog[open]::backdrop {
      animation: dim 0.24s;
    }
    dialog.closing {
      animation: sink 0.17s forwards;
    }
    dialog.closing::backdrop {
      animation: dim 0.17s reverse forwards;
    }
  }
  @keyframes rise {
    from {
      opacity: 0;
      translate: 0 2rem;
    }
  }
  @keyframes sink {
    to {
      opacity: 0;
      translate: 0 1rem;
    }
  }
  @keyframes dim {
    from {
      opacity: 0;
    }
  }
</style>
