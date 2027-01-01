<script lang="ts">
  import { fade } from 'svelte/transition';
  import type { Region } from '../lib/types';
  import Landscape from './Landscape.svelte';

  let { region, trip, calm }: { region: Region; trip: string; calm: boolean } = $props();
</script>

<div class="scene" aria-hidden="true">
  <svg viewBox="0 0 1600 900" preserveAspectRatio="xMidYMax slice">
    <defs>
      <linearGradient id="under-light" x1="0" x2="1" y1="0" y2="0">
        <stop offset="0" stop-color="var(--canopy-under)" />
        <stop offset="1" stop-color="var(--canopy-lit)" />
      </linearGradient>
      <linearGradient id="light-fall" x1="0" x2="0" y1="0" y2="1">
        <stop offset="0" stop-color="var(--lamp)" stop-opacity="var(--lamp-strength)" />
        <stop offset="1" stop-color="var(--lamp)" stop-opacity="0" />
      </linearGradient>
    </defs>

    <circle cx="640" cy="548" r="118" class="sun" />
    <path class="cloud" d="M96 372H330M40 398H236" />
    <path class="cloud" d="M742 300H930M790 322H1010" stroke-width="10" />

    {#key region}
      <g in:fade={{ duration: calm ? 0 : 700 }} out:fade={{ duration: calm ? 0 : 400 }}>
        <Landscape {region} />
      </g>
    {/key}

    <path class="field" d="M-100 636H1700V900H-100Z" />
    <path class="field-light" d="M640 636L-100 700V760ZM640 636L1700 690V760Z" />
    <path class="road" d="M634 636H646L960 900H300Z" />
    <path class="road-edge" d="M634 636L318 900H336L636 636ZM646 636L942 900H924L644 636Z" />
    <path
      class="road-dash"
      d="M639.6 650h1l.9 12h-2.6zM638.6 672h3l1.4 18h-5.4zM636.6 706h6.6l2.4 30h-10.6zM633.6 758h12.6l4 46h-19.6zM628.6 832h22.6l6.4 68h-34.4z"
    />

    {#key trip}
      <g class={['car', { still: calm }]}>
        <path class="car-shadow" d="M-78 4H78L64 14H-64Z" />
        <path class="tire" d="M-66 -20H-42V6H-66ZM42 -20H66V6H42Z" />
        <path
          class="car-body"
          d="M-74 -14V-58Q-72 -70 -58 -74L-44 -112Q-40 -120 -30 -120H30Q40 -120 44 -112L58 -74Q72 -70 74 -58V-14Q74 -8 66 -8H-66Q-74 -8 -74 -14Z"
        />
        <path class="car-glass" d="M-46 -78L-36 -108H36L46 -78Z" />
        <path class="car-light" d="M-70 -62H-46V-46H-70ZM46 -62H70V-46H46Z" />
        <path class="car-plate" d="M-18 -40H18V-26H-18Z" />
      </g>
    {/key}

    <path class="yard" d="M1700 668H930L700 900H1700Z" />
    <path class="curb" d="M930 668L700 900H716L942 668Z" />

    <path
      class="column"
      d="M1052 392H1066V776H1052ZM1290 280H1312V862H1290ZM1584 128H1616V990H1584Z"
    />
    <path class="column-side" d="M1066 392H1071V776H1066ZM1312 280H1320V862H1312Z" />
    <path fill="url(#under-light)" d="M960 447L1700 70V270L1148 447Z" />
    <path
      class="lamp"
      d="M1096 422l34 -12h30l-32 12zM1240 372l52 -18h44l-50 18zM1452 298l74 -26h62l-70 26z"
    />
    <path fill="url(#light-fall)" d="M1240 372H1336L1500 860H1080Z" />
    <path class="fascia" d="M960 408L1700 -60V70L960 447Z" />
    <path class="fascia-stripe" d="M960 434L1700 26V44L960 439.5Z" />
  </svg>
  <span class="grain"></span>
</div>

<style>
  .scene {
    position: absolute;
    inset: 0;
    overflow: hidden;
    background: linear-gradient(
      var(--sky-top) 0%,
      var(--sky-high) 30%,
      var(--sky-low) 55%,
      var(--sky-horizon) 72%
    );
  }
  svg {
    position: absolute;
    inset: 0;
    width: 100%;
    height: 100%;
  }
  @container hero (max-width: 44.99rem) {
    .scene {
      --view: 31rem;
      background: linear-gradient(
        var(--sky-top) 0,
        var(--sky-high) calc(var(--view) * 0.3),
        var(--sky-low) calc(var(--view) * 0.55),
        var(--sky-horizon) calc(var(--view) * 0.72),
        var(--road) calc(var(--view) * 0.72)
      );
    }
    svg {
      height: var(--view);
      mask-image: linear-gradient(#000 calc(100% - 9rem), transparent);
    }
  }
  .grain {
    position: absolute;
    inset: 0;
    opacity: 0.16;
    mix-blend-mode: soft-light;
    background-image: url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' width='220' height='220'%3E%3Cfilter id='n'%3E%3CfeTurbulence type='fractalNoise' baseFrequency='.9' numOctaves='2' stitchTiles='stitch'/%3E%3CfeColorMatrix values='0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 1.4 -.3'/%3E%3C/filter%3E%3Crect width='220' height='220' filter='url(%23n)'/%3E%3C/svg%3E");
  }
  .sun {
    fill: var(--sun);
  }
  .cloud {
    fill: none;
    stroke: var(--cloud);
    stroke-width: 14;
    stroke-linecap: round;
  }
  .field {
    fill: var(--field);
  }
  .field-light {
    fill: var(--field-light);
  }
  .road {
    fill: var(--road);
  }
  .road-edge,
  .road-dash {
    fill: var(--road-paint);
  }
  .yard {
    fill: var(--yard);
  }
  .curb {
    fill: var(--road-paint);
  }
  .column {
    fill: var(--column);
  }
  .column-side {
    fill: var(--column-side);
  }
  .fascia {
    fill: var(--canopy);
  }
  .fascia-stripe {
    fill: var(--paint-white);
  }
  .lamp {
    fill: var(--lamp);
  }
  .car {
    transform: translate(636px, 712px) scale(0.24);
  }
  .car:not(.still) {
    animation: drive 1.9s cubic-bezier(0.2, 0.55, 0.3, 1);
  }
  .car-shadow {
    fill: rgb(0 0 0 / 0.35);
  }
  .car-body {
    fill: var(--car);
  }
  .car-glass {
    fill: var(--car-glass);
  }
  .car-light {
    fill: var(--car-light);
  }
  .car-plate {
    fill: var(--paint-white);
  }
  .tire {
    fill: #14191c;
  }
  @keyframes drive {
    from {
      transform: translate(560px, 1040px) scale(1.7);
    }
  }
</style>
