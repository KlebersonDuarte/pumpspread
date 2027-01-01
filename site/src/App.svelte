<script lang="ts">
  import { onMount, untrack } from 'svelte';
  import CityPanel from './components/CityPanel.svelte';
  import CitySearch from './components/CitySearch.svelte';
  import DirectionSign from './components/DirectionSign.svelte';
  import FuelBoard from './components/FuelBoard.svelte';
  import Gauge from './components/Gauge.svelte';
  import Hills from './components/Hills.svelte';
  import Method from './components/Method.svelte';
  import PriceRoad from './components/PriceRoad.svelte';
  import Pump from './components/Pump.svelte';
  import Scene from './components/Scene.svelte';
  import { clampAmount, readAddress, writeAddress, type Address } from './lib/address';
  import {
    loadBrazil,
    loadCity,
    loadListedCities,
    loadOtherCities,
    loadStatus,
    NotPublished,
    type Freshness,
  } from './lib/data';
  import { ageInDays, isOld, lastDayOf, weekText } from './lib/dates';
  import { cents } from './lib/format';
  import { FUELS, quantityOf, type Fuel } from './lib/fuels';
  import { billOf, centsOf } from './lib/money';
  import { placeOf } from './lib/ranking';
  import { regionOf } from './lib/regions';
  import type { Place } from './lib/search';
  import { TEXTS } from './lib/texts';
  import type { Brazil, City, ListedCity, OtherCity } from './lib/types';

  type View =
    | { kind: 'country'; data: Brazil; lost: boolean }
    | { kind: 'city'; data: City }
    | { kind: 'never'; name: string; state: string };

  const RECHECK_AFTER = 30 * 60 * 1000;

  let address = $state<Address>(readAddress(location.hash));
  let view = $state<View | null>(null);
  let shown = $state<string | null>(null);
  let failed = $state(false);
  let freshness = $state<Freshness | null>(null);
  let listed = $state<ListedCity[] | null>(null);
  let others = $state<OtherCity[] | null>(null);
  let othersFailed = $state(false);
  let listFailed = $state(false);
  let turns = $state(0);
  let dragging = $state(false);
  let calm = $state(false);
  let search: CitySearch;
  let request: AbortController | undefined;
  let refreshing: Promise<void> | undefined;
  let checkedAt = 0;
  let settle: ReturnType<typeof setTimeout> | undefined;

  let texts = $derived(TEXTS[address.language]);
  let wantedCity = $derived(address.city);
  let city = $derived(view?.kind === 'city' ? view.data : null);
  let country = $derived(view?.kind === 'country' ? view.data : null);
  let price = $derived(city?.now[address.fuel]);
  let prices = $derived(city?.now ?? country?.now ?? {});
  let hasPrices = $derived(Object.keys(prices).length > 0);
  let typical = $derived(country?.now[address.fuel]);
  let typicalWeek = $derived(typical?.week ?? country?.week);
  let unit = $derived(quantityOf(address.fuel).unit);
  let lpg = $derived(address.fuel === 'lpg');
  let left = $derived(city !== null && Object.keys(city.now).length === 0);
  let pastFuel = $derived(
    city?.history[address.fuel]
      ? address.fuel
      : FUELS.find((fuel) => city?.history[fuel] !== undefined),
  );
  let historyFuel = $derived(left && pastFuel ? pastFuel : address.fuel);
  let bill = $derived(price ? billOf(price, address.amount) : undefined);
  let saving = $derived(
    typical ? centsOf(typical.spread, address.amount) : price?.spread != null ? bill!.saving : null,
  );
  let rank = $derived(
    city && listed && price?.spread ? placeOf(listed, address.fuel, city.slug) : null,
  );
  let old = $derived.by(() => {
    if (!freshness || !hasPrices) return null;
    const { status, today } = freshness;
    const week = price?.week ?? typicalWeek;
    const day = week ? [status.lastSurveyDay, lastDayOf(week)].sort()[0]! : status.lastSurveyDay;
    if (!isOld(day, today)) return null;
    const days = ageInDays(day, today);
    return isOld(status.lastSurveyDay, today) ? texts.oldData(days) : texts.oldPrice(days);
  });
  let stateShown = $derived(view?.kind === 'never' ? view.state : (city?.state ?? null));
  let name = $derived.by(() => {
    if (view?.kind === 'city') return view.data.name;
    if (view?.kind === 'never') return view.name;
    return !view && address.city ? texts.yourCity : texts.brazil;
  });
  let lead = $derived.by(() => {
    if (!view) return failed ? texts.failed : texts.loading;
    if (view.kind === 'never' || left) return texts.outOfSurvey(name);
    if (view.kind === 'country')
      return unit === 'cylinder' ? texts.worthTypicalLpg : texts.worthTypical;
    return unit === 'cylinder' ? texts.worthLpg : texts.worth;
  });
  let trouble = $derived.by(() => {
    if (!view) return failed ? texts.failedHelp : null;
    if (view.kind === 'never') return texts.neverSurveyed;
    if (left && city)
      return texts.leftSurvey(weekText(city.lastWeek, address.language), pastFuel !== undefined);
    if (view.kind === 'country') {
      return typical ? null : texts.noTypical(texts.fuelInText[address.fuel], texts.sellers(lpg));
    }
    if (!price) return texts.fuelMissing(texts.fuelInText[address.fuel], name);
    if (price.spread === null) return texts.fewStations(texts.stations(price.stations, lpg));
    return price.spread === 0 ? texts.samePrice(texts.sellers(lpg)) : null;
  });
  let on = $derived(
    texts.onAmount(texts.quantity(address.amount, unit), texts.fuelInText[address.fuel]),
  );
  let spoken = $derived(
    trouble
      ? `${view ? name : lead}. ${trouble}`
      : saving === null
        ? ''
        : `${name}. ${lead} ${cents(saving, address.language)} ${on}`,
  );
  let nearby = $derived(
    listed && stateShown && (left || view?.kind === 'never')
      ? listed.filter((one) => one.state === stateShown)
      : null,
  );
  let places = $derived<Place[]>([
    ...(listed ?? []).map((one) => ({ ...one, surveyed: true })),
    ...(others ?? []).map(([slug, name, state]) => ({ slug, name, state, surveyed: false })),
  ]);

  $effect(() => {
    document.documentElement.lang = address.language === 'pt' ? 'pt-BR' : 'en';
    const place = view?.kind === 'city' || view?.kind === 'never' ? `${name} ${stateShown} | ` : '';
    document.title = place + texts.title;
  });

  $effect(() => {
    const wanted = wantedCity;
    untrack(() => show(wanted));
  });

  onMount(() => {
    const motion = matchMedia('(prefers-reduced-motion: reduce)');
    calm = motion.matches;
    motion.addEventListener('change', () => (calm = motion.matches));
    void refresh();
  });

  async function show(slug: string | null) {
    request?.abort();
    const mine = (request = new AbortController());
    failed = false;
    try {
      const next = await read(slug, mine.signal);
      if (mine.signal.aborted) return;
      view = next;
      shown = slug;
      turns += 1;
      if (isNewer(next)) void refresh();
    } catch {
      if (!mine.signal.aborted) failed = true;
    }
  }

  async function read(slug: string | null, signal: AbortSignal): Promise<View> {
    if (!slug) return { kind: 'country', data: await loadBrazil(signal), lost: false };
    try {
      return { kind: 'city', data: await loadCity(slug, signal) };
    } catch (error) {
      if (!(error instanceof NotPublished)) throw error;
      others ??= await loadOtherCities();
      const found = others.find(([one]) => one === slug);
      return found
        ? { kind: 'never', name: found[1], state: found[2] }
        : { kind: 'country', data: await loadBrazil(signal), lost: true };
    }
  }

  function isNewer(next: View): boolean {
    if (!freshness || next.kind === 'never') return false;
    const { lastWeek } = freshness.status;
    return Object.values(next.data.now).some(({ week }) => week > lastWeek);
  }

  function refresh(): Promise<void> {
    refreshing ??= update().finally(() => (refreshing = undefined));
    return refreshing;
  }

  async function update() {
    checkedAt = Date.now();
    listFailed = false;
    try {
      const next = await loadStatus();
      const known = freshness?.status.version;
      if (!known || known === next.status.version) freshness = next;
      if (listed && known === next.status.version) return;
      listed = await loadListedCities();
      freshness = next;
      if (known && known !== next.status.version) {
        if (others) others = await loadOtherCities().catch(() => others);
        await show(address.city);
      }
    } catch {
      checkedAt = 0;
      listFailed = !listed;
    }
  }

  function online() {
    if (failed) void retry();
    else if (!listed) void refresh();
  }

  function returned() {
    if (document.visibilityState === 'visible' && Date.now() - checkedAt > RECHECK_AFTER) {
      void refresh();
    }
  }

  async function retry() {
    await show(address.city);
    if (!listed) await refresh();
  }

  async function openSearch() {
    search.open();
    if (!listed) void refresh();
    if (others) return;
    othersFailed = false;
    try {
      others = await loadOtherCities();
    } catch {
      othersFailed = true;
    }
  }

  function chooseCity(slug: string | null) {
    if (slug === address.city) {
      if (failed) void show(slug);
      return;
    }
    location.hash = writeAddress({ ...address, city: slug });
    scrollTo({ top: 0 });
  }

  function change(part: Partial<Address>) {
    address = { ...address, ...part };
    clearTimeout(settle);
    settle = setTimeout(() => {
      history.replaceState(null, '', writeAddress(address));
      dragging = false;
    }, 250);
  }

  function chooseFuel(fuel: Fuel) {
    const same = quantityOf(fuel).unit === unit;
    change({ fuel, amount: same ? address.amount : clampAmount(NaN, fuel) });
    turns += 1;
  }

  function chooseAmount(amount: number) {
    dragging = true;
    change({ amount });
  }

  function moved() {
    clearTimeout(settle);
    const next = readAddress(location.hash);
    if (next.city !== address.city) scrollTo({ top: 0 });
    address = next;
  }
</script>

<svelte:window onhashchange={moved} ononline={online} />
<svelte:document onvisibilitychange={returned} />

<a
  class="skip"
  href="#answer"
  onclick={(event) => {
    event.preventDefault();
    document.querySelector<HTMLElement>('#answer')?.focus();
  }}
>
  {texts.skip}
</a>

<main>
  <div class="hero">
    <Scene region={regionOf(stateShown)} trip={shown ?? 'BR'} {calm} />
    <div class="wrap">
      <div class="top">
        <a class="logo" href={writeAddress({ ...address, city: null })}>PumpSpread</a>
        <button
          type="button"
          class="language"
          lang={address.language === 'pt' ? 'en' : 'pt-BR'}
          onclick={() => change({ language: address.language === 'pt' ? 'en' : 'pt' })}
        >
          {texts.otherLanguage}
        </button>
      </div>
      <div class="station">
        {#if country}
          <div class="question">
            <p class="ask">
              {view?.kind === 'country' && view.lost ? texts.unknownCity : texts.question}
            </p>
            {#if view?.kind === 'country' && view.lost}<p>{texts.unknownCityHelp}</p>{/if}
          </div>
        {/if}
        <div class="city">
          <CityPanel
            {name}
            state={stateShown}
            chosen={address.city !== null && !country}
            {texts}
            onsearch={openSearch}
          />
        </div>
        {#snippet message()}
          <p>{trouble}</p>
          {#if failed && !view}
            <button type="button" class="retry" onclick={retry}>{texts.retry}</button>
          {/if}
          {#if nearby}
            {#if nearby.length === 0}
              <p>{texts.noneNearby}</p>
            {:else}
              <p>{texts.nearby(stateShown ?? '')}:</p>
              <ul class="nearby">
                {#each nearby as one (one.slug)}
                  <li><a href={writeAddress({ ...address, city: one.slug })}>{one.name}</a></li>
                {/each}
              </ul>
            {/if}
          {/if}
        {/snippet}
        {#snippet details()}
          {#if price}
            <p>
              {texts.stationsIn(
                texts.stations(price.stations, lpg),
                weekText(price.week, address.language),
              )}
            </p>
            {#if price.newestStations}
              <p>{texts.thinNewest(texts.stations(price.newestStations, lpg))}</p>
            {:else if price.newestStations === 0}
              <p>{texts.olderWeek}</p>
            {/if}
            {#if rank && rank.of > 1}<p>{texts.rank(rank.place, rank.of)}</p>{/if}
          {:else if typical && country}
            <p>
              {texts.citiesIn(
                typical.cities,
                texts.sellers(lpg),
                weekText(typicalWeek!, address.language),
              )}
            </p>
          {/if}
        {/snippet}
        <div class={['answer', { waiting: !failed && shown !== address.city }]}>
          <Pump
            {lead}
            {on}
            {spoken}
            {saving}
            {bill}
            fuel={address.fuel}
            amount={address.amount}
            {turns}
            quick={dragging}
            language={address.language}
            {texts}
            onamount={chooseAmount}
            message={trouble ? message : undefined}
            {details}
          />
          {#if old}<p class="notice">{old}</p>{/if}
          {#if failed && view}
            <p class="notice" role="alert">
              {texts.failed}. {texts.failedHelp}
              {texts.failedKept}
              <button type="button" class="retry" onclick={retry}>{texts.retry}</button>
            </p>
          {/if}
        </div>
        <div class={['fuels', { bare: !hasPrices }]}>
          {#if hasPrices}
            <FuelBoard
              {prices}
              fuel={address.fuel}
              language={address.language}
              {texts}
              onfuel={chooseFuel}
            />
          {/if}
          <span class="poles"></span>
        </div>
      </div>
    </div>
  </div>

  {#if price}
    <PriceRoad
      {price}
      fuel={address.fuel}
      amount={address.amount}
      language={address.language}
      {texts}
    />
  {/if}
  {#if (city && !left) || (country && listed)}
    <Gauge
      ratio={city?.ethanol ?? null}
      cities={country ? listed : null}
      limit={address.limit}
      language={address.language}
      {texts}
      onlimit={(limit) => change({ limit })}
    />
  {/if}
  {#if ((city && (!left || pastFuel)) || country) && freshness}
    <Hills
      history={(city ?? country)?.history[historyFuel]}
      fuel={historyFuel}
      status={freshness.status}
      past={left}
      current={prices[address.fuel] !== undefined}
      country={country !== null}
      language={address.language}
      {texts}
    />
  {/if}
  {#if listed}
    <DirectionSign cities={listed} state={stateShown} {address} {texts} />
  {/if}
</main>
<Method {texts} />
<CitySearch
  bind:this={search!}
  {places}
  partial={(!others && othersFailed) || (!listed && listFailed)}
  loading={(!listed && !listFailed) || (!others && !othersFailed)}
  {texts}
  onchoose={chooseCity}
/>

<style>
  .skip {
    position: absolute;
    z-index: 5;
    top: 0.5rem;
    left: 0.5rem;
    padding: 0.7rem 1rem;
    border-radius: 0.5rem;
    background: #fff;
    color: #0b3f56;
    translate: 0 -5rem;
  }
  .skip:focus {
    translate: 0;
  }
  .hero {
    position: relative;
    isolation: isolate;
    container: hero / inline-size;
  }
  .hero > .wrap {
    position: relative;
    display: flex;
    flex-direction: column;
    min-height: min(100svh, 62rem);
  }
  .top {
    display: flex;
    flex-wrap: wrap;
    justify-content: space-between;
    align-items: center;
    padding-block: 0.9rem;
    color: #fff;
  }
  .logo {
    font: 700 1.75rem/1 var(--display);
    color: inherit;
    text-decoration: none;
    padding-block: 0.5rem;
  }
  .language {
    min-height: 2.75rem;
    padding-inline: 0.9rem;
    border-radius: 0.5rem;
    font-weight: 700;
    background: rgb(4 30 42 / 0.5);
    transition: background-color 0.16s;
  }
  .language:hover {
    background: rgb(4 30 42 / 0.8);
  }
  .station {
    flex: 1;
    display: grid;
    grid-template-columns: minmax(0, 1fr);
    align-content: end;
  }
  .question {
    margin-bottom: 1.2rem;
    color: #fff;
    text-shadow: 0 2px 18px rgb(6 40 54 / 0.45);
  }
  .ask {
    margin-bottom: 0.7rem;
    font: 700 clamp(2.5rem, 6.4vw, 5.6rem) / 0.92 var(--display);
    max-width: 15ch;
    text-wrap: balance;
  }
  .city {
    margin-bottom: 5.5rem;
  }
  .fuels {
    display: grid;
    margin-top: 1.6rem;
  }
  .poles {
    justify-self: center;
    width: 62%;
    height: 2.6rem;
    border-inline: 1.1rem solid var(--metal-dark);
  }
  .answer {
    transition: opacity 0.2s 0.25s;
  }
  .answer.waiting {
    opacity: 0.72;
  }
  .notice {
    margin-block: 0.8rem;
    padding: 0.9rem 1.1rem;
    border-radius: 0.6rem;
    background: #fff4ef;
    color: #7c2413;
    border-left: 0.5rem solid var(--warn);
  }
  .retry {
    display: block;
    min-height: 2.75rem;
    margin-top: 0.6rem;
    padding-inline: 1.2rem;
    border-radius: 0.5rem;
    background: #fff;
    color: #0b3f56;
    box-shadow: inset 0 0 0 2px #0b3f56;
    font: 600 1.25rem/1 var(--display);
  }
  .nearby {
    list-style: none;
    display: flex;
    flex-wrap: wrap;
    gap: 0.1rem 1.1rem;
    max-height: 9.5rem;
    overflow-y: auto;
    margin: 0.2rem 0 0;
    padding: 0;
  }
  .nearby a {
    display: inline-flex;
    align-items: center;
    min-height: 2.4rem;
    color: #fff;
    font: 600 1.2rem/1.1 var(--display);
    text-underline-offset: 0.2em;
  }
  @container hero (max-width: 44.99rem) {
    .bare {
      display: none;
    }
  }
  @container hero (min-width: 45rem) {
    .station {
      grid-template:
        'question answer' auto
        '. answer' 1fr
        'city answer' auto
        'fuels answer' auto / minmax(min(15rem, 36%), 23rem) minmax(min(22rem, 56%), 32rem);
      justify-content: space-between;
      column-gap: 1.5rem;
    }
    .question {
      grid-area: question;
      width: max-content;
      max-width: calc(100vw - 2 * var(--gutter));
    }
    .city {
      grid-area: city;
      margin-bottom: 0;
    }
    .fuels {
      grid-area: fuels;
      margin-top: 0;
    }
    .answer {
      grid-area: answer;
      align-self: end;
    }
  }
</style>
