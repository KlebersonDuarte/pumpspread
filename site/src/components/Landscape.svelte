<script lang="ts">
  import { araucaria, canopyOfTrees, coconutPalm, crown, hills, mesas } from '../lib/landscape';
  import type { Region } from '../lib/types';

  let { region }: { region: Region } = $props();
</script>

{#snippet pine(x: number, ground: number, height: number)}
  {const tree = $derived(araucaria(x, ground, height))}
  <g class="near">
    <path d={tree.trunk} />
    <path d={tree.branches} class="branch" stroke-width={height * 0.016} />
    {#each tree.tufts as tuft, i (i)}
      <ellipse cx={tuft.x} cy={tuft.y} rx={tuft.rx} ry={tuft.ry} />
    {/each}
  </g>
{/snippet}

{#snippet palm(x: number, ground: number, height: number, lean: number)}
  {const tree = $derived(coconutPalm(x, ground, height, lean))}
  <path d={tree.trunk} class="palm-trunk" stroke-width={tree.width} />
  <path d={tree.fronds} class="near" />
{/snippet}

{#snippet ipe(x: number, ground: number, height: number)}
  <path
    class="ipe-trunk"
    stroke-width={height * 0.05}
    d="M{x} {ground}C{x - 3} {ground - height * 0.25} {x + 4} {ground - height * 0.3} {x} {ground -
      height * 0.5}M{x} {ground - height * 0.38}L{x - height * 0.17} {ground -
      height * 0.62}M{x} {ground - height * 0.42}L{x + height * 0.18} {ground - height * 0.66}"
  />
  {#each crown(x + 3, ground - height * 0.69, height * 0.62) as leaf, i (i)}
    <circle cx={leaf.x} cy={leaf.y} r={leaf.r} class="ipe-shade" />
  {/each}
  {#each crown(x - 2, ground - height * 0.74, height * 0.52) as leaf, i (i)}
    <circle cx={leaf.x} cy={leaf.y} r={leaf.r} class="ipe" />
  {/each}
{/snippet}

{#if region === 'S'}
  <path
    class="far"
    d={hills([
      [-100, 560],
      [120, 505],
      [330, 545],
      [560, 500],
      [800, 548],
      [1050, 492],
      [1330, 540],
      [1700, 500],
    ])}
  />
  <path
    class="mid"
    d={hills([
      [-100, 580],
      [180, 562],
      [420, 598],
      [640, 612],
      [860, 584],
      [1140, 566],
      [1420, 594],
      [1700, 560],
    ])}
  />
  {@render pine(305, 612, 172)}
  {@render pine(415, 622, 232)}
  {@render pine(500, 618, 138)}
  {@render pine(820, 618, 154)}
  {@render pine(905, 626, 212)}
  {@render pine(1130, 612, 128)}
{:else if region === 'NE'}
  <rect x="-100" y="566" width="1800" height="70" class="sea" />
  <path class="glint" d="M560 578H720M590 588H690M540 600H650M640 611H760" />
  <g class="raft">
    <path d="M452 588Q498 600 546 586L538 599H462Z" class="near" />
    <path d="M500 588V492Q548 540 552 582Z" class="sail" />
    <path d="M500 590V488" class="mast" />
  </g>
  <path
    class="dune"
    d={hills([
      [-100, 592],
      [90, 566],
      [240, 584],
      [380, 610],
      [560, 628],
      [760, 630],
      [900, 604],
      [1090, 572],
      [1300, 598],
      [1700, 560],
    ])}
  />
  <path
    class="dune-shade"
    d="M90 566Q200 588 250 640H380Q300 590 90 566ZM1090 572Q1190 594 1230 640H1380Q1300 592 1090 572Z"
  />
  {@render palm(330, 628, 236, 58)}
  {@render palm(272, 624, 176, -34)}
  {@render palm(836, 630, 208, -44)}
  {@render palm(902, 626, 262, 46)}
  {@render palm(1150, 604, 150, 30)}
{:else if region === 'CO'}
  <path
    class="far"
    d={mesas([
      [130, 486, 440],
      [1010, 500, 330],
      [1400, 462, 470],
    ])}
  />
  <path
    class="mid"
    d={mesas([
      [640, 574, 520],
      [1150, 556, 260],
    ])}
  />
  <path class="mid" d="M-100 606Q400 588 800 612T1700 598V640H-100Z" />
  {@render ipe(330, 628, 168)}
  {@render ipe(470, 632, 214)}
  {@render ipe(838, 630, 190)}
  {@render ipe(1010, 622, 130)}
  {@render ipe(1230, 616, 104)}
{:else if region === 'SE'}
  <path
    class="far"
    d="M-100 640V560Q0 500 90 540Q150 440 205 452Q262 470 300 556Q360 520 420 552Q500 470 560 540Q640 500 720 552Q800 380 846 384Q900 396 935 536Q1010 470 1080 540Q1190 440 1280 530Q1420 470 1700 540V640Z"
  />
  <path
    class="mid"
    d="M-100 640V600Q20 520 150 590Q250 530 350 596Q430 552 520 606Q600 580 680 612Q770 560 860 604Q960 530 1080 594Q1200 540 1320 596Q1460 540 1700 590V640Z"
  />
  <path class="near" d={canopyOfTrees(-100, 470, 622, 34)} />
  <path class="near" d={canopyOfTrees(790, 1700, 622, 36)} />
  {@render palm(388, 630, 190, 8)}
  {@render palm(436, 632, 158, -6)}
  {@render palm(862, 630, 176, 6)}
{:else}
  <path class="far" d={canopyOfTrees(-100, 1700, 556, 74)} />
  <path class="mid" d={canopyOfTrees(-100, 1700, 588, 52)} />
  <path
    class="near"
    d="M402 640Q414 560 408 470L426 470Q424 560 440 640ZM418 500L330 452M420 500L512 446M416 486L372 430M422 486L470 424"
  />
  <path class="limb" d="M416 512L326 446M420 512L520 442M416 490L380 428M422 490L462 424" />
  <path
    class="near"
    d="M262 446Q300 398 350 414Q392 368 440 392Q496 372 524 414Q572 410 590 448Q520 470 424 462Q330 472 262 446Z"
  />
  <path class="sea" d="M-100 616H1700V644H-100Z" />
  <path class="glint" d="M560 622H730M600 630H700M520 636H640" />
  <g class="boat">
    <path d="M770 616H902L884 632H784Z" class="near" />
    <path d="M790 594H880V616H790ZM796 574H872V592H796Z" class="sail" />
    <path d="M788 592H882M792 573H878" class="mast" />
  </g>
{/if}

<style>
  .far {
    fill: var(--land-far);
  }
  .mid {
    fill: var(--land-mid);
  }
  .near {
    fill: var(--land-near);
  }
  .branch,
  .limb {
    fill: none;
    stroke: var(--land-near);
    stroke-linecap: round;
  }
  .limb {
    stroke-width: 7;
  }
  .palm-trunk,
  .ipe-trunk {
    fill: none;
    stroke: var(--bark);
    stroke-linecap: round;
  }
  .ipe {
    fill: var(--ipe);
  }
  .ipe-shade {
    fill: var(--ipe-shade);
  }
  .sea {
    fill: var(--water);
  }
  .glint {
    stroke: var(--sun);
    stroke-width: 3;
    stroke-linecap: round;
    opacity: 0.75;
  }
  .dune {
    fill: var(--sand);
  }
  .dune-shade {
    fill: var(--sand-shade);
  }
  .sail {
    fill: var(--sail);
  }
  .mast {
    fill: none;
    stroke: var(--land-near);
    stroke-width: 3;
  }
  @media (prefers-reduced-motion: no-preference) {
    .raft,
    .boat {
      animation: float 5s ease-in-out infinite alternate;
    }
  }
  @keyframes float {
    from {
      transform: translate(-5px, 0) rotate(0);
    }
    to {
      transform: translate(7px, 2px) rotate(0.4deg);
    }
  }
</style>
