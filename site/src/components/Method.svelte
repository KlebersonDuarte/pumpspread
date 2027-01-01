<script lang="ts">
  import type { Texts } from '../lib/texts';

  let { texts }: { texts: Texts } = $props();

  const REPOSITORY = 'https://github.com/KlebersonDuarte/pumpspread';
</script>

<footer>
  <div class="wrap">
    <h2>{texts.methodTitle}</h2>
    <div class="answers">
      {#each texts.method as [question, answer], index (index)}
        <details name="method" open={index === 0}>
          <summary>
            {question}
            <svg viewBox="0 0 20 20" aria-hidden="true"><path d="M4 7L10 13L16 7" /></svg>
          </summary>
          <p>{answer}</p>
        </details>
      {/each}
    </div>
    <div class="end">
      <p>{texts.credits}</p>
      <p class="links">
        <a href="{REPOSITORY}/releases/latest">{texts.download}</a>
        <a href={REPOSITORY}>{texts.code}</a>
        <a href="{import.meta.env.BASE_URL}licenses.txt">{texts.licenses}</a>
      </p>
    </div>
  </div>
</footer>

<style>
  footer {
    padding-block: clamp(3rem, 7vw, 5.5rem) 3rem;
    color: #e4ecec;
    background:
      linear-gradient(var(--road-paint) 0 0) 0 0.7rem / 100% 3px no-repeat,
      var(--ground);
  }
  .wrap {
    display: grid;
    grid-template-columns: minmax(0, 1fr) minmax(0, 2fr);
    gap: 2rem clamp(1.5rem, 5vw, 5rem);
  }
  details {
    interpolate-size: allow-keywords;
    border-bottom: 2px solid rgb(255 255 255 / 0.18);
  }
  details::details-content {
    height: 0;
    overflow: clip;
    transition:
      height 0.25s,
      content-visibility 0.25s allow-discrete;
  }
  details[open]::details-content {
    height: auto;
  }
  summary {
    display: flex;
    justify-content: space-between;
    align-items: center;
    gap: 1rem;
    min-height: 3.4rem;
    cursor: pointer;
    list-style: none;
    font: 600 1.45rem/1.15 var(--display);
  }
  summary::-webkit-details-marker {
    display: none;
  }
  summary svg {
    flex: none;
    width: 1.2rem;
    fill: none;
    stroke: currentColor;
    stroke-width: 2.6;
    stroke-linecap: round;
    transition: rotate 0.25s;
  }
  [open] summary svg {
    rotate: 180deg;
  }
  details p {
    max-width: 62ch;
    padding-bottom: 1.3rem;
  }
  .end {
    grid-column: 1 / -1;
    display: flex;
    flex-wrap: wrap;
    justify-content: space-between;
    gap: 1rem 2.5rem;
    padding-top: 1.5rem;
  }
  .end p {
    max-width: 58ch;
  }
  .links {
    display: flex;
    flex-wrap: wrap;
    gap: 0.4rem 1.6rem;
  }
  a {
    display: inline-flex;
    align-items: center;
    min-height: 2.75rem;
    color: inherit;
    text-underline-offset: 0.2em;
  }
  @media (max-width: 52rem) {
    .wrap {
      grid-template-columns: minmax(0, 1fr);
    }
  }
</style>
