import { area, curveCatmullRom, line } from 'd3-shape';

type Spot = [x: number, y: number];

const GROUND = 640;

const round = (value: number) => Math.round(value * 10) / 10;

export function hills(spots: Spot[], ground = GROUND): string {
  return area<Spot>()
    .x(([x]) => x)
    .y0(ground)
    .y1(([, y]) => y)
    .curve(curveCatmullRom)
    .digits(1)(spots)!;
}

export function mesas(tops: [x: number, y: number, width: number][], ground = GROUND): string {
  return tops
    .map(([x, y, width]) => {
      const cliff = (ground - y) * 0.45;
      return `M${x - width * 0.72} ${ground}L${x - width * 0.52} ${y + cliff}L${x - width * 0.47} ${y + 4}L${x - width * 0.3} ${y}L${x + width * 0.34} ${y + 3}L${x + width * 0.46} ${y + 9}L${x + width * 0.53} ${y + cliff}L${x + width * 0.76} ${ground}Z`;
    })
    .join('');
}

export function canopyOfTrees(from: number, to: number, top: number, size: number): string {
  let path = `M${from} ${GROUND}L${from} ${top}`;
  let x = from;
  for (let tree = 0; x < to; tree += 1) {
    const width = size * (0.7 + 0.6 * wave(tree));
    const lift = size * (0.5 * wave(tree * 1.7) - 0.25);
    path += `Q${round(x + width / 2)} ${round(top - width * 0.75 + lift)} ${round(x + width)} ${round(top + lift * 0.4)}`;
    x += width;
  }
  return `${path}L${round(x)} ${GROUND}Z`;
}

export interface Araucaria {
  trunk: string;
  branches: string;
  tufts: { x: number; y: number; rx: number; ry: number }[];
}

export function araucaria(x: number, ground: number, height: number): Araucaria {
  const at = (share: number) => ground - height * share;
  const tiers = [
    [0.6, 0.3],
    [0.71, 0.37],
    [0.82, 0.38],
    [0.92, 0.3],
    [0.98, 0.17],
  ] as const;
  const branches: string[] = [];
  const tufts: Araucaria['tufts'] = [];
  for (const [share, reach] of tiers) {
    for (const side of [-1, 1]) {
      const end = x + side * reach * height;
      const y = at(share + 0.07);
      branches.push(
        `M${x} ${round(at(share))}Q${round(x + side * reach * height * 0.7)} ${round(at(share - 0.03))} ${round(end)} ${round(y)}`,
      );
      tufts.push({ x: round(end), y: round(y), rx: height * 0.105, ry: height * 0.04 });
      tufts.push({
        x: round(x + side * reach * height * 0.52),
        y: round(at(share + 0.035)),
        rx: height * 0.085,
        ry: height * 0.032,
      });
    }
  }
  tufts.push({ x, y: round(at(1.05)), rx: height * 0.12, ry: height * 0.045 });
  const half = height * 0.022;
  return {
    trunk: `M${x - half * 1.5} ${ground}L${x - half * 0.6} ${at(1)}L${x + half * 0.6} ${at(1)}L${x + half * 1.5} ${ground}Z`,
    branches: branches.join(''),
    tufts,
  };
}

export function coconutPalm(x: number, ground: number, height: number, lean: number) {
  const top: Spot = [x + lean, ground - height];
  const trunk = line<Spot>().curve(curveCatmullRom).digits(1)([
    [x, ground],
    [x + lean * 0.22, ground - height * 0.4],
    [x + lean * 0.62, ground - height * 0.75],
    top,
  ])!;
  const fronds = [-165, -140, -112, -80, -52, -26, 2, 24, -188]
    .map((angle) => {
      const radians = (angle * Math.PI) / 180;
      const reach = height * 0.42;
      const end: Spot = [
        top[0] + Math.cos(radians) * reach,
        top[1] + Math.sin(radians) * reach * 0.62 + reach * 0.42,
      ];
      const middle = [
        top[0] + Math.cos(radians) * reach * 0.62,
        top[1] + Math.sin(radians) * reach * 0.8,
      ] as const;
      return `M${round(top[0])} ${round(top[1])}Q${round(middle[0])} ${round(middle[1] - reach * 0.1)} ${round(end[0])} ${round(end[1])}Q${round(middle[0])} ${round(middle[1] + reach * 0.12)} ${round(top[0])} ${round(top[1])}Z`;
    })
    .join('');
  return { trunk, fronds, width: height * 0.035 };
}

export function crown(x: number, y: number, size: number) {
  return [
    [0, 0, 0.42],
    [-0.42, 0.1, 0.3],
    [0.43, 0.08, 0.31],
    [-0.22, -0.24, 0.33],
    [0.22, -0.27, 0.34],
    [0.02, 0.2, 0.34],
  ].map(([dx = 0, dy = 0, r = 0]) => ({ x: x + dx * size, y: y + dy * size, r: r * size }));
}

function wave(seed: number): number {
  const value = Math.sin(seed * 12.9898) * 43_758.5453;
  return value - Math.floor(value);
}
