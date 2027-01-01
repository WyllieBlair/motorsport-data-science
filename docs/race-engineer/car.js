// A generic 2022 to 2025 era Formula 1 car, made by code. Axes: +x forward, +y up, +z to the car's right, origin on the ground midway between the axles.
// Every part is a closed shell drawn as rings along its length; shells are then welded, given normals and merged by material.
import {
  BufferGeometry, Color, Float32BufferAttribute, Group, InstancedMesh, Matrix4, Mesh, MeshBasicMaterial, MeshStandardMaterial,
} from '../assets/three/three.min.js';

const AXLE = 1.8, RADIUS = 0.36, FRONT = { z: 0.8475, wide: 0.305 }, REAR = { z: 0.7975, wide: 0.405 };
const CHORD = 0.24, HEIGHT = 0.3; // chord of the front wing's main plane, and the height (share of it) that the wing is drawn at
const TINT = { carbon: 0x1d2022, edge: 0x2b2f31, tyre: 0x2c2e2f, side: 0x343738, cover: 0x202325, trim: 0x53585a, duct: 0x0c0d0e, glass: 0x6c7376, helmet: 0xe4e6e1, visor: 0x141617, lamp: 0x8f2a26, pad: 0x25282a, band: 0xd8362f, inside: 0x191b1c, disc: 0x3a3c3d, metal: 0x9a9fa1 };
// The colours that mark the tyres in real races: red, yellow and white for dry tyres, green and blue for rain.
export const TYRES = { SOFT: 0xd8362f, MEDIUM: 0xe3b72b, HARD: 0xe6e8e3, INTERMEDIATE: 0x3d9a4f, WET: 0x2b6fc4 };
const { PI, sin, cos, sqrt, abs, sign, hypot, round } = Math;
// How rough each tint is, from 0 for a mirror to 1 for chalk. Rubber scatters light and lacquered carbon throws it back.
const ROUGH = { carbon: 0.36, edge: 0.42, tyre: 0.95, side: 0.8, cover: 0.4, trim: 0.4, duct: 0.9, glass: 0.2, helmet: 0.22, visor: 0.12, lamp: 0.3, pad: 0.9, band: 0.75, inside: 0.9, disc: 0.6, metal: 0.35 };
export const FLOOR = { cells: 64, long: 6.8, wide: 3.2 }; // metres of ground under the car whose shade is worked out in advance, and dots each way
// Every mesh of a car in a fixed order, so that the shade worked out by shade.mjs finds its way back to the right points.
export const shaded = (group) => { const list = []; group.traverse((o) => { if (o.isMesh && o.geometry.userData.kind) list.push(o); }); return list; };
const clamp = (v, a = 0, b = 1) => v < a ? a : v > b ? b : v, mix = (a, b, t) => a + (b - a) * t;
const ease = (a, b, v) => { const t = clamp((v - a) / (b - a)); return t * t * (3 - 2 * t); };
const steps = (n, f) => Array.from({ length: n + 1 }, (_, i) => f(i / n, i));

// A smooth curve through [x, value, value, ...] rows that never overshoots them.
function curve(rows) {
  const keys = [...rows].sort((a, b) => a[0] - b[0]), n = keys.length, wide = keys[0].length - 1;
  const slope = (i, k) => (keys[i + 1][k] - keys[i][k]) / (keys[i + 1][0] - keys[i][0]);
  const turn = keys.map((_, i) => steps(wide - 1, (_, c) => {
    const k = c + 1;
    if (i === 0) return slope(0, k);
    if (i === n - 1) return slope(n - 2, k);
    const a = slope(i - 1, k), b = slope(i, k), ha = keys[i][0] - keys[i - 1][0], hb = keys[i + 1][0] - keys[i][0];
    return a * b <= 0 ? 0 : 3 * (ha + hb) / ((2 * hb + ha) / a + (hb + 2 * ha) / b);
  }));
  return (x) => {
    let i = 0;
    while (i < n - 2 && x > keys[i + 1][0]) i++;
    const h = keys[i + 1][0] - keys[i][0], t = clamp((x - keys[i][0]) / h), t2 = t * t, t3 = t2 * t;
    return turn[i].map((_, k) => (2 * t3 - 3 * t2 + 1) * keys[i][k + 1] + (t3 - 2 * t2 + t) * h * turn[i][k] + (3 * t2 - 2 * t3) * keys[i + 1][k + 1] + (t3 - t2) * h * turn[i + 1][k]);
  };
}
const line = (rows) => { const f = curve(rows); return (x) => f(x)[0]; };

// Cross-sections: each row is x then [z, y] control points. Returns the control points at any x.
const sections = (rows) => { const f = curve(rows.map(([x, ...points]) => [x, ...points.flat()])); return (x) => { const v = f(x); return steps(v.length / 2 - 1, (_, i) => [v[2 * i], v[2 * i + 1]]); }; };
const mirrored = (half) => [...half, ...half.slice(1, -1).reverse().map(([z, y]) => [-z, y])];
// A point on the closed, very smooth curve (cubic B-spline) that the control points pull into shape.
function loop(points, t) {
  const n = points.length, i = Math.floor(t), f = t - i, g = 1 - f, w = [g * g * g / 6, (3 * f * f * f - 6 * f * f + 4) / 6, (-3 * f * f * f + 3 * f * f + 3 * f + 1) / 6, f * f * f / 6];
  let z = 0, y = 0;
  for (let k = 0; k < 4; k++) { const p = points[(i + k - 1 + n) % n]; z += w[k] * p[0]; y += w[k] * p[1]; }
  return [z, y];
}
const ringOf = (points, n) => steps(n - 1, (_, i) => loop(points, i * points.length / n));
const box = (w, low, high, n, sharp = 2.6, mid = 0.5) => steps(n - 1, (_, i) => {
  const a = 2 * PI * i / n, c = cos(a), s = sin(a), y = mix(low, high, mid), p = 2 / sharp;
  return [w * sign(c) * abs(c) ** p, y + (s > 0 ? high - y : y - low) * sign(s) * abs(s) ** p];
});

// A closed shell through rings of [x, y, z] points, ends capped. `tint` is a name or a function of (ring, point along it), and `caps` can name one for each end.
function shell(rings, tint, more = {}) {
  const at = typeof tint === 'function' ? tint : () => tint, p = [], tints = [], n = rings[0].length;
  const face = (a, b, c, t) => { p.push(...a, ...b, ...c); tints.push(t); };
  for (let i = 0; i < rings.length - 1; i++) for (let j = 0; j < n; j++) {
    const k = (j + 1) % n, a = rings[i][j], b = rings[i][k], c = rings[i + 1][k], d = rings[i + 1][j], t = at(i, j);
    if (hypot(a[0] - c[0], a[1] - c[1], a[2] - c[2]) < hypot(b[0] - d[0], b[1] - d[1], b[2] - d[2])) { face(a, b, c, t); face(a, c, d, t); } else { face(a, b, d, t); face(b, c, d, t); }
  }
  for (const [ring, i] of [[rings[0], 0], [rings.at(-1), rings.length - 2]]) {
    const mid = [0, 1, 2].map((k) => ring.reduce((s, q) => s + q[k], 0) / n);
    for (let j = 0; j < n; j++) i ? face(ring[j], ring[(j + 1) % n], mid, more.caps?.[1] ?? at(i, j)) : face(ring[(j + 1) % n], ring[j], mid, more.caps?.[0] ?? at(i, j));
  }
  let volume = 0;
  for (let i = 0; i < p.length; i += 9) volume += p[i] * (p[i + 4] * p[i + 8] - p[i + 5] * p[i + 7]) - p[i + 1] * (p[i + 3] * p[i + 8] - p[i + 5] * p[i + 6]) + p[i + 2] * (p[i + 3] * p[i + 7] - p[i + 4] * p[i + 6]);
  if (volume < 0) turnOver(p);
  return { p, tints, crease: 42, kind: 0, ...more };
}
function turnOver(p) { for (let i = 0; i < p.length; i += 9) for (let k = 0; k < 3; k++) [p[i + 3 + k], p[i + 6 + k]] = [p[i + 6 + k], p[i + 3 + k]]; }
function flip(part) { const p = part.p.map((v, i) => i % 3 === 2 ? -v : v); turnOver(p); return { ...part, p }; }
const both = (part) => [part, flip(part)];

// Body along x: control points at each station, with the ends rounded off over `nose` and `tail` metres.
function body(at, xs, n, tint, { nose = 0, tail = 0, ...more } = {}) {
  const a = xs[0], b = xs.at(-1);
  return shell(xs.map((x) => {
    const ring = at(x), d = abs(x - a), e = abs(x - b);
    const s = (nose && d < nose ? sqrt(1 - (1 - d / nose) ** 2) : 1) * (tail && e < tail ? sqrt(1 - (1 - e / tail) ** 2) : 1);
    const z = ring.reduce((t, q) => t + q[0], 0) / ring.length, y = ring.reduce((t, q) => t + q[1], 0) / ring.length;
    return ring.map((q) => [x, y + (q[1] - y) * s, z + (q[0] - z) * s]);
  }), tint, more);
}
const span = (a, b, n) => steps(n, (t) => mix(a, b, t));
const ends = (a, b, n) => steps(n, (t) => mix(a, b, (1 - cos(PI * t)) / 2));

const less = (a, b) => [a[0] - b[0], a[1] - b[1], a[2] - b[2]], cross = (a, b) => [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]];
const unit = (a) => { const l = hypot(...a) || 1; return [a[0] / l, a[1] / l, a[2] / l]; };

// A wing between its front and back edges (two lists of points across the span), belly down.
function wing(front, back, thick, camber, n, tint, { thin = () => 1, ...more } = {}) {
  const last = front.length - 1;
  return shell(front.map((a, i) => {
    const b = back[i], c = less(b, a), chord = hypot(...c), k0 = thin(abs(a[2]), i), up = unit(cross(less(front[Math.min(last, i + 1)], front[Math.max(0, i - 1)]), c)), ring = [];
    const put = (t, side) => {
      const half = 5 * thick * (0.2969 * sqrt(t) - 0.126 * t - 0.3516 * t * t + 0.2843 * t ** 3 - 0.0986 * t ** 4), h = chord * k0 * (side * half - 4 * camber * t * (1 - t));
      ring.push([a[0] + c[0] * t + up[0] * h, a[1] + c[1] * t + up[1] * h, a[2] + c[2] * t + up[2] * h]);
    };
    for (let k = 0; k <= n; k++) put((1 + cos(PI * k / n)) / 2, 1);
    for (let k = 1; k <= n; k++) put((1 - cos(PI * k / n)) / 2, -1);
    return ring;
  }), tint, { crease: 50, ...more });
}
const whole = (half) => [...half.slice(1).reverse().map(([x, y, z]) => [x, y, -z]), ...half];
// A thin plate between two edges, given as points; `thick` is measured across it.
function plate(low, high, thick, rows, tint, more) {
  const last = low.length - 1;
  return shell(low.map((a, i) => {
    const b = high[i], up = unit(cross(less(low[Math.min(last, i + 1)], low[Math.max(0, i - 1)]), less(b, a))).map((v) => v * thick / 2), ring = [];
    for (let k = 0; k <= rows; k++) ring.push([0, 1, 2].map((c) => mix(a[c], b[c], k / rows) + up[c]));
    for (let k = rows; k >= 0; k--) ring.push([0, 1, 2].map((c) => mix(a[c], b[c], k / rows) - up[c]));
    return ring;
  }), tint, { crease: 35, ...more });
}
// A bar along a path. `size(t)` gives its half width along `wide` and half thickness across it.
function bar(path, size, n, tint, wide = [1, 0, 0], more) {
  const last = path.length - 1;
  return shell(path.map((q, i) => {
    const along = unit(less(path[Math.min(last, i + 1)], path[Math.max(0, i - 1)])), v = unit(cross(along, wide)), u = cross(v, along), [a, b] = size(i / last);
    return steps(n - 1, (_, k) => { const t = 2 * PI * k / n, c = cos(t) * a, s = sin(t) * b; return [0, 1, 2].map((m) => q[m] + u[m] * c + v[m] * s); });
  }), tint, more);
}
const through = (points, n) => { const f = curve(points.map((q, i) => [i / (points.length - 1), ...q])); return steps(n, (t) => f(t)); };
const arm = (a, b, wide, thick, n, tint = 'carbon') => bar([a, b], () => [wide / 2, thick / 2], n, tint);

/* The parts */

const tub = sections([
  // x, top middle, top edge, shoulder, side, lower side, bottom edge, bottom middle
  [2.95, [0, 0.198], [0.075, 0.197], [0.118, 0.182], [0.122, 0.158], [0.112, 0.128], [0.07, 0.118], [0, 0.116]],
  [2.70, [0, 0.274], [0.082, 0.272], [0.128, 0.252], [0.134, 0.205], [0.122, 0.146], [0.075, 0.130], [0, 0.128]],
  [2.35, [0, 0.372], [0.092, 0.370], [0.140, 0.346], [0.148, 0.275], [0.134, 0.196], [0.080, 0.176], [0, 0.174]],
  [1.90, [0, 0.492], [0.115, 0.490], [0.168, 0.462], [0.178, 0.370], [0.158, 0.268], [0.090, 0.242], [0, 0.240]],
  [1.40, [0, 0.592], [0.145, 0.590], [0.208, 0.558], [0.222, 0.440], [0.196, 0.300], [0.105, 0.262], [0, 0.258]],
  [0.95, [0, 0.638], [0.180, 0.640], [0.260, 0.608], [0.282, 0.460], [0.250, 0.240], [0.130, 0.160], [0, 0.150]],
  [0.50, [0, 0.652], [0.230, 0.658], [0.335, 0.632], [0.368, 0.470], [0.340, 0.190], [0.180, 0.060], [0, 0.050]],
  [0.00, [0, 0.662], [0.250, 0.672], [0.362, 0.652], [0.392, 0.480], [0.380, 0.180], [0.200, 0.050], [0, 0.050]],
  [-0.35, [0, 0.690], [0.235, 0.694], [0.340, 0.660], [0.370, 0.480], [0.360, 0.180], [0.200, 0.050], [0, 0.050]],
  [-0.90, [0, 0.620], [0.140, 0.610], [0.210, 0.560], [0.240, 0.420], [0.220, 0.180], [0.150, 0.060], [0, 0.060]],
]);
const HOLE = { from: 0.62, to: -0.30 };
const hole = (x) => { const u = (x - (HOLE.from + HOLE.to) / 2) / ((HOLE.from - HOLE.to) / 2); return abs(u) >= 1 ? 0 : 0.262 * (1 - abs(u) ** 2.3) ** 0.5 * mix(1, 0.9, (u + 1) / 2); };

// `part` cuts the shell at the back of the nose cone: 'nose' or 'tub'. Without it the two are one piece.
const BULKHEAD = 2.08;
function chassis(q, part) {
  const outer = round(23 * q), deep = 6, every = [...steps(round(7 * q), (t) => 2.965 - 0.09 * t * t), ...span(2.84, HOLE.from, round(20 * q)), ...ends(HOLE.from, HOLE.to, round(22 * q)).slice(1), ...span(HOLE.to, -0.88, 7).slice(1)], nose = part === 'nose';
  const xs = !part ? every : nose ? [...every.filter((x) => x > BULKHEAD + 0.01), BULKHEAD] : [BULKHEAD, ...every.filter((x) => x < BULKHEAD - 0.01)];
  const rim = [], rings = xs.map((x) => {
    const c = mirrored(tub(x)), a = hole(x), half = c.length / 2, d = 2.965 - x, s = d < 0.07 ? sqrt(1 - (1 - d / 0.07) ** 2) : 1;
    let t = 0;
    while (a && loop(c, t)[0] < a) t += 0.01;
    const side = steps(outer, (u) => loop(c, mix(t, half, u))), y = side[0][1], open = x <= HOLE.from && x >= HOLE.to;
    if (a) rim.push([x, y, a]);
    const inner = steps(deep - 1, (u) => open ? [u === 1 ? 0 : a * (1 - u * u * 0.4), y - 0.3 * sqrt(u)] : [0, y]).slice(1); // the rim itself is the first point of the side
    const right = [...inner.reverse(), ...side], left = right.slice(1, -1).reverse().map(([z, v]) => [-z, v]), mid = 0.157;
    return [...right, ...left].map(([z, v]) => [x, mid + (v - mid) * s, z * s]);
  });
  const n = rings[0].length;
  return [shell(rings, (i, j) => xs[i] <= HOLE.from + 1e-6 && xs[i + 1] >= HOLE.to - 1e-6 && (j < deep - 1 || j >= n - deep + 1) ? 'duct' : 'body', { caps: part && (nose ? [, 'inside'] : ['inside', 'inside']) }), rim];
}

const cover = sections([
  // x, spine, top edge, upper flank, flank, lower flank, foot, bottom
  [-0.30, [0, 0.968], [0.085, 0.966], [0.112, 0.880], [0.150, 0.760], [0.270, 0.655], [0.300, 0.400], [0, 0.300]],
  [-0.50, [0, 0.984], [0.096, 0.978], [0.136, 0.865], [0.178, 0.745], [0.272, 0.635], [0.300, 0.400], [0, 0.300]],
  [-0.80, [0, 0.968], [0.078, 0.945], [0.118, 0.830], [0.158, 0.700], [0.236, 0.570], [0.280, 0.360], [0, 0.260]],
  [-1.15, [0, 0.900], [0.046, 0.866], [0.080, 0.745], [0.116, 0.610], [0.178, 0.470], [0.225, 0.290], [0, 0.200]],
  [-1.50, [0, 0.778], [0.030, 0.742], [0.056, 0.630], [0.084, 0.510], [0.126, 0.385], [0.160, 0.240], [0, 0.160]],
  [-1.85, [0, 0.620], [0.032, 0.594], [0.054, 0.520], [0.074, 0.440], [0.094, 0.350], [0.105, 0.250], [0, 0.190]],
  [-2.14, [0, 0.500], [0.036, 0.494], [0.058, 0.462], [0.066, 0.420], [0.066, 0.375], [0.050, 0.340], [0, 0.330]],
]);

const pod = sections([
  // x, inner top, top, shoulder, outer top, outer, lower lip, under, wall, foot, inner foot, inner
  [0.30, [0.340, 0.632], [0.470, 0.640], [0.640, 0.638], [0.745, 0.620], [0.765, 0.530], [0.735, 0.440], [0.620, 0.418], [0.480, 0.414], [0.350, 0.416], [0.325, 0.440], [0.318, 0.540]],
  [0.08, [0.320, 0.640], [0.470, 0.648], [0.650, 0.642], [0.772, 0.612], [0.800, 0.500], [0.770, 0.390], [0.640, 0.340], [0.500, 0.315], [0.380, 0.300], [0.320, 0.310], [0.315, 0.500]],
  [-0.20, [0.300, 0.640], [0.450, 0.636], [0.640, 0.620], [0.780, 0.570], [0.812, 0.450], [0.780, 0.330], [0.660, 0.240], [0.565, 0.150], [0.530, 0.050], [0.320, 0.050], [0.310, 0.400]],
  [-0.60, [0.260, 0.640], [0.390, 0.590], [0.590, 0.556], [0.745, 0.490], [0.785, 0.370], [0.755, 0.260], [0.680, 0.180], [0.625, 0.110], [0.600, 0.045], [0.200, 0.045], [0.120, 0.400]],
  [-1.00, [0.170, 0.610], [0.270, 0.500], [0.440, 0.430], [0.590, 0.360], [0.635, 0.270], [0.620, 0.190], [0.575, 0.140], [0.545, 0.095], [0.530, 0.045], [0.150, 0.045], [0.060, 0.350]],
  [-1.40, [0.105, 0.520], [0.170, 0.400], [0.270, 0.325], [0.370, 0.265], [0.405, 0.205], [0.400, 0.155], [0.380, 0.120], [0.365, 0.090], [0.360, 0.050], [0.100, 0.050], [0.030, 0.300]],
  [-1.78, [0.070, 0.440], [0.105, 0.355], [0.150, 0.300], [0.190, 0.255], [0.205, 0.210], [0.203, 0.175], [0.195, 0.145], [0.185, 0.122], [0.170, 0.100], [0.050, 0.100], [0.020, 0.260]],
  [-2.10, [0.020, 0.400], [0.035, 0.370], [0.050, 0.345], [0.060, 0.325], [0.064, 0.305], [0.063, 0.290], [0.058, 0.280], [0.050, 0.272], [0.040, 0.268], [0.015, 0.268], [0.010, 0.320]],
]);

function sidepod(q, apart) {
  const n = round(40 * q), xs = span(0.27, -2.08, round(38 * q)), c = [0.53, 0.528];
  const sweep = (x, z) => x - 0.30 * clamp(z - 0.34, 0, 0.5) * ease(-0.9, 0.3, x);
  const ring = (x, s, back = 0) => ringOf(pod(x), n).map(([z, y]) => { const w = c[0] + (z - c[0]) * s, v = c[1] + (y - c[1]) * (1 - (1 - s) * 1.7); return [sweep(x, w) + back, v, w]; });
  const lip = [[0.27, 0.62, -0.30], [0.27, 0.80, -0.14], [0.27, 0.875, -0.02], [0.27, 0.90, 0.012], [0.27, 0.93, 0.026], [0.27, 0.965, 0.022]];
  const rings = [...lip.map(([x, s, back]) => ring(x, s, back)), ...xs.map((x) => ring(x, 1))];
  return shell(rings, (i, j) => i < 2 ? 'duct' : apart && i > 6 && j > 8.1 / 11 * n && j < 10.4 / 11 * n ? 'inside' : 'body');
}

const BACK = -2.3;
const floorEdge = line([[1.0, 0.50], [0.94, 0.60], [0.80, 0.69], [0.45, 0.762], [0, 0.79], [-0.8, 0.80], [-1.15, 0.775], [-1.36, 0.63], [-1.5, 0.545], [-1.8, 0.515], [BACK, 0.508]]);
// Height of the floor's top: raised at the mouth of the tunnels, flat, then the roof of the diffuser. `s` is the share of the way to the edge.
function floorTop(x, s) {
  const mouth = ease(0.2, 0.95, x) * ease(0.45, 0.68, s) * (1 - 0.2 * ease(0.8, 1, s)) * 0.17, tail = clamp((-1.42 - x) / (-1.42 - BACK)) ** 1.6 * 0.24;
  return 0.062 + mouth + tail + ease(0.93, 1, s) * ease(0.5, 0.1, x) * ease(-1.35, -1.1, x) * 0.028;
}
function floor(q) {
  const n = round(24 * q), xs = [...steps(round(28 * q), (t) => 1 - 2.3 * t ** 1.6), ...span(-1.36, BACK, round(12 * q))];
  return shell(xs.map((x) => {
    const wide = floorEdge(x), up = steps(n, (t) => { const s = -1 + 2 * t; return [x + 0.1 * (1 - ease(0.3, 0.75, abs(s))) * ease(0.5, 1, x), floorTop(x, abs(s)), s * wide]; });
    return [...up, ...[...up].reverse().map(([a, y, z]) => [a, y - 0.016, z])];
  }), 'carbon', { crease: 30 });
}
function floorParts(q) {
  const parts = [], n = round(10 * q);
  // fences that hang from the mouth of each tunnel and turn the air outwards
  [0.40, 0.475, 0.55].forEach((z, i) => {
    const from = 0.975 - 0.03 * i, path = steps(n, (t) => [mix(from, from - 0.55, t), z + 0.13 * (1 - (1 - t) ** 2)]);
    parts.push(...both(plate(path.map(([x, w]) => [x, 0.045, w]), path.map(([x, w]) => [x - 0.015, Math.max(0.056, floorTop(Math.min(x, 0.99), clamp(w / floorEdge(Math.min(x, 0.99)))) - 0.008), w + 0.006]), 0.009, 2, 'edge')));
  });
  // side walls and strakes of the diffuser
  for (const [z, from, end, rise] of [[0.502, -1.5, BACK, 0.05], [0.335, -1.7, BACK + 0.04, 0.09]]) {
    const xs = span(from, end, n);
    parts.push(...both(plate(xs.map((x, i) => [x, 0.046 + rise * (i / n) ** 2, z]), xs.map((x) => [x, floorTop(x, 0) - 0.006, z]), 0.01, 1, 'edge')));
  }
  // the keel between the two tunnels
  parts.push(body(curveBox([[-1.1, 0.20, 0.045, 0.14], [-1.5, 0.19, 0.050, 0.20], [-1.9, 0.15, 0.090, 0.27], [BACK, 0.085, 0.200, 0.31]], round(20 * q), 4), span(-1.1, BACK, 10), 0, 'carbon'));
  return parts;
}

/* Front wing: a main plane and three flaps, each given by its front and back edge, all curving up into the endplate */
const TIP = 0.975, BEND = 0.075, even = (rows) => line([[-rows[1][0], ...rows[1].slice(1)], ...rows]);
const lead = even([[0, 2.985], [0.2, 2.965], [0.6, 2.845], [TIP, 2.69]]), chord = even([[0, 0.565], [0.5, 0.56], [TIP, 0.42]]), base = even([[0, 0.118], [0.2, 0.112], [0.48, 0.090], [0.75, 0.094], [TIP, 0.108]]);
const climb = even([[0, 0.62], [0.2, 0.84], [0.45, 1.02], [0.7, 1], [TIP, 0.72]]);
const SLATS = [[0, 0.41, 0, 0.034], [0.392, 0.620, 0.054, 0.096], [0.602, 0.815, 0.114, 0.158], [0.798, 1, 0.176, 0.222]];
function slat([from, to, low, high], start, q) {
  const flat = round(18 * q), turn = round(7 * q), front = [], back = [];
  for (let i = 0; i <= flat + turn; i++) {
    const a = clamp((i - flat) / turn) * PI / 2, z = i <= flat ? mix(start, TIP - BEND, i / flat) : TIP - BEND + BEND * sin(a), up = BEND * (1 - cos(a));
    const x = lead(z), c = chord(z), rise = climb(z);
    front.push([x - from * c, base(z) + low * rise + up, z]); back.push([x - to * c, base(z) + high * rise + up, z]);
  }
  return [front, back];
}
const hinge = (z) => { const a = Math.min(abs(z), TIP), c = chord(a); return [lead(a) - 0.392 * c, base(a) + 0.054 * climb(a)]; };
function frontWing(q) {
  const n = round(7 * q), parts = [];
  const thin = (z) => mix(1, 0.22, ease(TIP - BEND, TIP, z));
  SLATS.forEach((s, i) => {
    if (!i) { const [a, b] = slat(s, 0, q); parts.push(wing(whole(a), whole(b), 0.11, 0.055, n, 'body', { thin })); } else parts.push(...both(wing(...slat(s, 0.07, q), 0.085, 0.06, n, i === 3 ? 'body' : 'carbon', { kind: 1, thin })));
  });
  const low = line([[2.735, 0.13], [2.715, 0.078], [2.66, 0.060], [2.5, 0.056], [2.27, 0.060], [2.245, 0.068], [2.235, 0.090]]), high = line([[2.735, 0.15], [2.715, 0.200], [2.64, 0.255], [2.52, 0.318], [2.38, 0.350], [2.275, 0.354], [2.245, 0.342], [2.235, 0.312]]);
  const xs = ends(2.73, 2.235, round(16 * q)), out = (x, y) => TIP + 0.004 + 0.014 * ease(2.7, 2.24, x) - 0.012 * ease(0.2, 0.34, y);
  parts.push(...both(plate(xs.map((x) => [x, low(x), out(x, low(x)) ]), xs.map((x) => [x, high(x), out(x, high(x))]), 0.011, 6, (i, j) => j > 1 && j < 11 ? 'body' : 'carbon')));
  return parts;
}

/* Rear wing: main plane and flap roll over into the endplates, with a beam wing low down */
const SIDE = 0.5, CURL = 0.11, PIVOT = [-2.475, 0.982], FOOT = [-2.18, 0.848], SPLIT = 0.385;
const dip = (z) => -0.045 * (1 - ease(0.05, 0.36, abs(z)));
const WINGS = [[[-2.055, 0.868], [-2.352, 0.898]], [[-2.335, 0.916], PIVOT]];
function span2([a, b], from, to, q) {
  const front = [], back = [];
  for (const s of from ? span(from, to, round(8 * q)) : span(0, to, round(14 * q))) {
    const over = clamp((s - (SIDE - CURL)) / (CURL * PI / 2)), t = over * PI / 2, z = over ? SIDE - CURL + (CURL - 0.002) * sin(t) : s, drop = CURL * (1 - cos(t)) + Math.max(0, s - (SIDE - CURL) - CURL * PI / 2);
    front.push([a[0], a[1] + dip(z) - drop, z]); back.push([b[0], b[1] + dip(z) * 0.25 - drop, z]);
  }
  return [front, back];
}
function rearWing(q) {
  const n = round(8 * q), full = SIDE - CURL + CURL * PI / 2 + 0.035, parts = [];
  const thin = (z) => mix(1, 0.06, ease(SIDE - CURL * 0.7, SIDE - 0.006, z)), [a, b] = span2(WINGS[0], 0, full, q);
  parts.push(wing(whole(a), whole(b), 0.1, 0.07, n, 'carbon', { kind: 2, thin }), ...both(wing(...span2(WINGS[1], SPLIT + 0.003, full, q), 0.1, 0.06, n, 'body', { kind: 2, thin })));
  const edge = curve([[0.875, -2.05, -2.478, 0], [0.80, -2.04, -2.486, 0], [0.66, -2.045, -2.478, 0.002], [0.54, -2.075, -2.445, 0.012], [0.42, -2.10, -2.40, 0.02], [0.32, -2.10, -2.365, 0.012], [0.25, -2.09, -2.345, 0]]);
  const ys = span(0.875, 0.25, round(18 * q)), side = (k) => ys.map((y) => { const e = edge(y); return [e[k], y - (k ? 0 : 0.10 * ease(0.6, 0.875, y)), SIDE - e[2]]; });
  parts.push(...both(plate(side(0), side(1), 0.012, 4, (i) => ys[i] > 0.56 ? 'body' : 'carbon')));
  // beam wing
  for (const [x, y, c, h] of [[-2.10, 0.395, 0.17, 0.035], [-2.235, 0.452, 0.13, 0.055]]) {
    const row = (dx, dy) => whole(span(0, SIDE - 0.014, round(9 * q)).map((z) => [x - dx, y + dy + 0.035 * ease(0.1, 0.45, z), z]));
    parts.push(wing(row(0, 0), row(c, h), 0.1, 0.07, n, 'carbon'));
  }
  // swan necks: up from the gearbox, over the front edge, down on to the top of the main plane
  const path = through([[-2.03, 0.30], [-1.972, 0.56], [-1.968, 0.76], [-2.004, 0.850], [-2.075, 0.879], [-2.145, 0.862], FOOT].map(([x, y]) => [x, y, 0.06]), round(26 * q));
  parts.push(...both(bar(path, (t) => [0.0065, mix(0.045, 0.02, ease(0, 0.6, t))], 10, 'carbon', [0, 0, 1], { kind: 3 })));
  return parts;
}
const drsFlap = (q) => { const [a, b] = span2(WINGS[1], 0, SPLIT, q); return [wing(whole(a), whole(b), 0.1, 0.06, round(8 * q), 'body')]; };

/* Wheels */
function wheel({ wide }, q, apart) {
  const n = round(50 * q), h = wide / 2, bulge = 0.006, points = [], put = (r, z, tint) => points.push([r, z, tint]);
  put(0.0005, h - 0.022, 'trim'); put(0.022, h - 0.022, 'trim'); put(0.026, h - 0.03, 'cover'); put(0.05, h - 0.034, 'cover'); put(0.12, h - 0.022, 'cover'); put(0.19, h - 0.014, 'cover'); put(0.222, h - 0.014, 'trim'); put(0.229, h - 0.014, 'duct');
  put(0.231, h - 0.022, 'side'); put(0.238, h - 0.01, 'side'); put(0.262, h - 0.002 + bulge * 0.3, 'side'); put(0.281, h - 0.002 + bulge * 0.3, 'band'); put(0.301, h - 0.0045 + bulge * 0.3, 'side'); put(0.315, h - 0.008, 'tyre');
  steps(6, (t) => { const a = t * PI / 2; put(RADIUS - 0.036 + 0.035 * sin(a) ** 0.9, h - 0.012 - 0.042 * (1 - cos(a)), 'tyre'); });
  put(RADIUS, 0.03, 'tyre');
  const inner = [...points].reverse().filter(([r]) => r > 0.23).map(([r, z, t]) => [r, -z, t]);
  points.push(...inner); put(0.225, -h + 0.03, apart ? 'metal' : 'duct');
  if (apart) { put(0.219, h - 0.08, 'inside'); put(0.0005, h - 0.08, 'inside'); } else { put(0.20, -h + 0.06, 'duct'); put(0.0005, -h + 0.06, 'duct'); }
  const rings = points.map(([r, z]) => steps(n - 1, (_, k) => [r * cos(2 * PI * k / n), r * sin(2 * PI * k / n), z])), bands = (k) => (2 * k / n + 0.14) % 1 < 0.72; // two arcs, as on real tyres, so a turning wheel shows it
  const parts = [shell(rings, (i, k) => points[i][2] === 'band' && (i > 20 || !bands(k)) ? 'side' : points[i][2], { crease: 38 })];
  // shallow ribs on the cover, so that a turning wheel can be seen to turn
  for (let k = 0; k < 7; k++) {
    const a = 2 * PI * k / 7, at = (r, s, z) => { const b = a + s; return [r * cos(b), r * sin(b), z]; };
    parts.push(shell([[0.062, 0.10, h - 0.034], [0.12, 0.06, h - 0.0245], [0.185, 0.045, h - 0.0175]].map(([r, s, z]) => [at(r, -s, z), at(r, -s * 0.7, z + 0.006), at(r, s * 0.7, z + 0.006), at(r, s, z)]), 'edge'));
  }
  return parts;
}
// What turns with a front wheel but does not spin: the brake drum and the small wing over the tyre. Right side, centred on the wheel.
function hub(q, side) {
  const inner = -side.wide / 2, n = round(28 * q), parts = [];
  parts.push(shell([[0.06, -0.05], [0.15, -0.045], [0.205, -0.02], [0.212, 0.02], [0.212, 0.06]].map(([r, z]) => steps(n - 1, (_, k) => [r * cos(2 * PI * k / n), r * sin(2 * PI * k / n), inner + z])), 'carbon'));
  if (side === FRONT) {
    const arc = (r, z) => steps(round(16 * q), (t) => { const a = mix(0.85, 2.25, t), s = clamp(5 * Math.min(t, 1 - t)) ** 0.5; return [r * cos(a), r * sin(a), inner + 0.03 + (z - 0.03) * mix(0.35, 1, s)]; });
    parts.push(plate(arc(0.372, -0.02), arc(0.380, 0.08), 0.006, 3, 'carbon'));
    parts.push(plate(steps(6, (t) => [mix(0.018, -0.022, t), 0.19, inner - 0.03]), steps(6, (t) => [mix(0.012, -0.03, t), 0.374, inner - 0.017]), 0.008, 2, 'carbon'));
  }
  return parts;
}

function suspension(q) {
  const n = Math.max(6, round(12 * q)), out = [], put = (...a) => out.push(...both(arm(...a, n)));
  const up = [1.80, 0.525, 0.675], low = [1.80, 0.215, 0.675];
  put([2.02, 0.405, 0.05], up, 0.055, 0.016); put([1.50, 0.495, 0.08], up, 0.055, 0.016);
  put([2.00, 0.300, 0.05], low, 0.06, 0.016); put([1.42, 0.330, 0.06], low, 0.06, 0.016);
  put([1.71, 0.490, 0.05], [1.79, 0.235, 0.64], 0.042, 0.018); put([2.03, 0.350, 0.04], [1.95, 0.33, 0.68], 0.036, 0.014);
  const high = [-1.79, 0.500, 0.66], deep = [-1.82, 0.215, 0.66];
  put([-1.36, 0.43, 0.10], high, 0.05, 0.016); put([-1.98, 0.43, 0.05], high, 0.05, 0.016);
  put([-1.28, 0.24, 0.20], deep, 0.055, 0.016); put([-2.00, 0.22, 0.08], deep, 0.055, 0.016);
  put([-1.52, 0.47, 0.06], [-1.78, 0.23, 0.62], 0.036, 0.018); put([-1.8, 0.345, 0.05], [-1.8, 0.36, 0.67], 0.05, 0.05); put([-2.04, 0.27, 0.06], [-1.98, 0.29, 0.66], 0.034, 0.014);
  return out;
}

function cockpit(q, rim) {
  const parts = [], n = round(14 * q);
  // halo: hoop, front pillar
  const half = [[-0.45, 0.630, 0.262], [-0.37, 0.705, 0.296], [-0.26, 0.775, 0.312], [-0.08, 0.842, 0.306], [0.16, 0.876, 0.272], [0.40, 0.880, 0.200], [0.57, 0.868, 0.105], [0.625, 0.862, 0]];
  const hoop = through([...half, ...half.slice(0, -1).reverse().map(([x, y, z]) => [x, y, -z])], round(56 * q));
  parts.push(bar(hoop, () => [0.019, 0.027], n, 'carbon', [0, 1, 0]));
  parts.push(bar(through([[0.94, 0.575, 0], [0.80, 0.700, 0], [0.70, 0.790, 0], [0.625, 0.856, 0]], 12), (t) => [mix(0.055, 0.022, t), mix(0.011, 0.017, t ** 3)], n, 'carbon', [1, 0, 0]));
  // padded collar round the driver's head
  const back = rim.filter(([x]) => x < 0.3), path = back.map(([x, y, z]) => [x + 0.012, y + 0.008 - 0.05 * ease(0.1, 0.3, x), z - 0.004]), full = [...path, ...[...path].reverse().map(([x, y, z]) => [x, y, -z])];
  parts.push(bar(full, (t) => { const s = ease(0, 0.2, Math.min(t, 1 - t)); return [0.016 + 0.012 * s, 0.006 + 0.03 * s]; }, 12, 'pad', [0, 1, 0]));
  // helmet, with a visor band set into it
  const c = [-0.05, 0.706], rows = round(20 * q), m = round(28 * q);
  parts.push(shell(ends(-1, 1, rows).map((h) => steps(m - 1, (_, k) => {
    const a = 2 * PI * k / m, r = sqrt(Math.max(0.0001, 1 - abs(h) ** 2.3)), ahead = cos(a) * r, chin = h < 0 ? 0.018 * -h * (cos(a) > 0 ? cos(a) : 0) : 0;
    return [c[0] + 0.142 * ahead + chin, c[1] + 0.136 * h, 0.122 * sin(a) * r];
  })), (i, k) => { const a = 2 * PI * (k + 0.5) / m, h = -cos(PI * (i + 0.5) / rows); return cos(a) > 0.1 && h > -0.04 && h < 0.40 ? 'visor' : 'helmet'; }));
  // steering wheel
  parts.push(bar([[0.40, 0.60, -0.13], [0.40, 0.60, 0.13]], () => [0.016, 0.05], 8, 'pad', [1, 0.3, 0]));
  return parts;
}

function details(q) {
  const parts = [], n = round(16 * q);
  // mirrors
  const mirror = body((x) => { const s = ease(0.50, 0.40, x); return box(mix(0.07, 0.094, s), 0.708 - 0.041 * mix(0.75, 1, s), 0.708 + 0.041 * mix(0.75, 1, s), n, 3.4).map(([z, y]) => [z + 0.515, y]); }, [0.50, 0.499, 0.495, 0.487, 0.475, 0.455, 0.425, 0.395], n, 'body', { nose: 0.03 });
  const glass = body(() => box(0.084, 0.675, 0.741, n, 3.4).map(([z, y]) => [z + 0.515, y]), [0.396, 0.392], n, 'glass');
  parts.push(...both(mirror), ...both(glass), ...both(arm([0.44, 0.685, 0.45], [0.47, 0.60, 0.30], 0.036, 0.01, 8)), ...both(arm([0.42, 0.675, 0.56], [0.26, 0.60, 0.54], 0.036, 0.01, 8)));
  // fin along the spine
  const top = line([[-0.62, 0.945], [-0.9, 0.944], [-1.4, 0.895], [-1.96, 0.835]]), xs = span(-0.62, -1.96, round(20 * q));
  parts.push(plate(xs.map((x) => [x - 0.09 * ease(-1.5, -1.96, x), cover(x)[0][1] - 0.06, 0]), xs.map((x) => [x, top(x), 0]), 0.011, 4, 'body'));
  // gearbox tail, exhaust, rain light
  parts.push(body(curveBox([[-1.8, 0.10, 0.20, 0.40], [-2.1, 0.075, 0.25, 0.385], [-2.38, 0.052, 0.275, 0.365]], n, 3), span(-1.8, -2.38, 8), n, 'carbon'));
  parts.push(body(() => box(0.04, 0.278, 0.362, n, 5), [-2.375, -2.40], n, 'lamp'));
  const pipe = (r, x) => steps(n - 1, (_, k) => [x, 0.44 + r * sin(2 * PI * k / n) - (x + 2.1) * -0.1, r * cos(2 * PI * k / n)]);
  parts.push(shell([pipe(0.05, -2.0), pipe(0.05, -2.215), pipe(0.042, -2.215), pipe(0.04, -2.1)], (i) => i > 1 ? 'duct' : 'trim'));
  return parts;
}
const curveBox = (rows, n, sharp) => { const f = curve(rows); return (x) => { const [w, a, b] = f(x); return box(w, a, b, n, sharp); }; };

function hood(q, apart) {
  const n = round(44 * q), m = round(32 * q), xs = span(-0.31, -2.14, round(36 * q));
  // the front face leans back, from behind the helmet up to the air intake
  const lean = (x, y) => x + (0.86 - Math.max(0.74, y)) * 0.30 * ease(-0.75, -0.31, x);
  const main = shell(xs.map((x) => ringOf(mirrored(cover(x)), n).map(([z, y]) => [lean(x, y), y, z])), (i, j) => apart && abs(j / n * 12 - 6) < 1.1 ? 'inside' : 'body');
  const at = curveBox([[-0.30, 0.088, 0.806, 0.950], [-0.34, 0.098, 0.790, 0.962], [-0.45, 0.104, 0.780, 0.966], [-0.66, 0.080, 0.780, 0.940]], m, 2.5), c = 0.878;
  const ring = (x, s, back) => at(x).map(([z, y]) => [x + 0.055 + back - (y - c) * 0.2, c + (y - c) * s, z * s]);
  return [main, shell([...[[0.5, -0.045], [0.80, -0.04], [0.83, -0.015], [0.87, 0.007], [0.91, 0.013], [0.96, 0.008]].map(([s, back]) => ring(-0.3, s, back)), ...span(-0.30, -0.66, round(12 * q)).map((x) => ring(x, 1, 0))], (i) => i < 2 ? 'duct' : 'body')];
}

/* Welding, normals, merging */

// One geometry from many parts: equal points share a normal unless the faces meet at a sharper angle than the part's crease.
function weld(parts, colours) {
  const position = [], normal = [], colour = [], index = [], rough = [], kind = [], band = [];
  for (const { p, tints, crease, kind: k } of parts) {
    const faces = p.length / 9, ids = new Int32Array(faces * 3), seen = new Map(), flat = new Float64Array(faces * 3), size = new Float64Array(faces), limit = cos(crease * PI / 180);
    for (let i = 0; i < faces * 3; i++) {
      const key = (round(p[3 * i] * 2e4) + 1e5) * 4e10 + (round(p[3 * i + 1] * 2e4) + 1e5) * 2e5 + round(p[3 * i + 2] * 2e4) + 1e5;
      if (!seen.has(key)) seen.set(key, seen.size);
      ids[i] = seen.get(key);
    }
    const near = Array.from({ length: seen.size }, () => []), made = Array.from({ length: seen.size }, () => []);
    for (let f = 0; f < faces; f++) {
      const [a, b, c] = [ids[3 * f], ids[3 * f + 1], ids[3 * f + 2]];
      if (a === b || b === c || a === c) continue;
      const q = 9 * f, v = cross([p[q + 3] - p[q], p[q + 4] - p[q + 1], p[q + 5] - p[q + 2]], [p[q + 6] - p[q], p[q + 7] - p[q + 1], p[q + 8] - p[q + 2]]), l = hypot(...v);
      if (l < 1e-10) continue;
      size[f] = l; for (let m = 0; m < 3; m++) { flat[3 * f + m] = v[m] / l; near[ids[3 * f + m]].push(f); }
    }
    for (let f = 0; f < faces; f++) if (size[f]) for (let m = 0; m < 3; m++) {
      const id = ids[3 * f + m], [nx, ny, nz] = [flat[3 * f], flat[3 * f + 1], flat[3 * f + 2]];
      let x = 0, y = 0, z = 0;
      for (const g of near[id]) if (flat[3 * g] * nx + flat[3 * g + 1] * ny + flat[3 * g + 2] * nz > limit) { x += flat[3 * g] * size[g]; y += flat[3 * g + 1] * size[g]; z += flat[3 * g + 2] * size[g]; }
      const l = hypot(x, y, z) || 1; x /= l; y /= l; z /= l;
      let found = made[id].find((e) => e.tint === tints[f] && e.x * x + e.y * y + e.z * z > 0.9999);
      if (!found) {
        const at = 3 * (3 * f + m);
        made[id].push(found = { x, y, z, tint: tints[f], i: position.length / 3 });
        position.push(p[at], p[at + 1], p[at + 2]); normal.push(x, y, z); kind.push(k); if (tints[f] === 'band') band.push(found.i);
        if (colours) { const c = colours[tints[f]]; colour.push(c.r, c.g, c.b); rough.push(ROUGH[tints[f]] ?? 0.7); }
      }
      index.push(found.i);
    }
  }
  const made = new BufferGeometry();
  made.setAttribute('position', new Float32BufferAttribute(position, 3)); made.setAttribute('normal', new Float32BufferAttribute(normal, 3));
  if (colours) { made.setAttribute('color', new Float32BufferAttribute(colour, 3)); made.setAttribute('rough', new Float32BufferAttribute(rough, 1)); }
  made.setIndex(index);
  made.userData = { kind, band, position: Float32Array.from(position), normal: Float32Array.from(normal) };
  return made;
}
// The face of a wheel as flat rings of colour.
function haze({ wide }) {
  const n = 40, h = wide / 2, rows = [[0.03, -0.02, 'cover'], [0.12, -0.014, 'edge'], [0.215, -0.006, 'cover'], [0.23, -0.004, 'duct'], [0.262, 0.001, 'side'], [0.274, 0.001, 'band'], [0.3, 0.001, 'band'], [0.312, -0.002, 'side']], p = [], c = [], normal = [], index = [], band = [];
  rows.forEach(([r, z, tint], i) => { const tone = new Color(TINT[tint]); for (let k = 0; k <= n; k++) { const a = 2 * PI * k / n; if (tint === 'band') band.push(p.length / 3); p.push(r * cos(a), r * sin(a), h + z); normal.push(0, 0, 1); c.push(tone.r, tone.g, tone.b); if (i && k) { const v = i * (n + 1) + k; index.push(v - n - 2, v - 1, v, v - n - 2, v, v - n - 1); } } });
  const g = new BufferGeometry();
  g.setAttribute('position', new Float32BufferAttribute(p, 3)); g.setAttribute('normal', new Float32BufferAttribute(normal, 3)); g.setAttribute('color', new Float32BufferAttribute(c, 3)); g.setIndex(index); g.userData = { band };
  return g;
}
function paintTyres(geometries, name, share = 1) {
  const c = new Color(TINT.side).lerp(new Color(TYRES[name] ?? TYRES.SOFT), share);
  for (const g of geometries) { for (const i of g.userData.band) g.attributes.color.setXYZ(i, c.r, c.g, c.b); g.attributes.color.needsUpdate = true; }
}
// Sorts faces into `n` piles by their tint, after each part was shaped as one.
function sort(parts, n, pile) {
  const piles = steps(n - 1, () => []);
  for (const part of parts) {
    const where = part.tints.map(pile);
    for (const k of new Set(where)) {
      if (where.every((w) => w === k)) { piles[k].push(part); continue; }
      const p = [], tints = [];
      part.tints.forEach((t, f) => { if (where[f] === k) { p.push(...part.p.slice(9 * f, 9 * f + 9)); tints.push(t); } });
      piles[k].push({ ...part, p, tints });
    }
  }
  return piles;
}
const split = (parts) => sort(parts, 2, (t) => t === 'body' ? 0 : 1);

/* Moving parts: the wings and the nose tip are bent in place, only when a setting changes */
const drop = (height) => (height - HEIGHT) * CHORD;
// kinds: 0 fixed, 1 front flap, 2 rear wing, 3 swan neck, 4 whole front wing (ghost), 5 front flap (ghost), 6 nose
function bend(geometry, { front, rear, height }) {
  const { kind, position: p, normal: n } = geometry.userData, at = geometry.attributes.position, to = geometry.attributes.normal, lift = drop(height);
  for (let i = 0; i < kind.length; i++) {
    const k = kind[i];
    if (!k) continue;
    const x = p[3 * i], y = p[3 * i + 1], z = abs(p[3 * i + 2]);
    let turn = 0, hx = PIVOT[0], hy = PIVOT[1], up = 0, along = 0;
    if (k === 1 || k === 5) { [hx, hy] = hinge(z); turn = -front * ease(TIP, TIP - 0.14, z) * ease(0.06, 0.2, z); }
    else if (k === 2) turn = -rear * ease(SIDE - 0.02, SPLIT, z);
    else if (k === 3) { const share = ease(0.4, 0.88, y), fx = FOOT[0] - hx, fy = FOOT[1] - hy; along = share * (fx * (cos(rear) - 1) + fy * sin(rear)); up = share * (fy * (cos(rear) - 1) - fx * sin(rear)); } // follows the spot where it holds the wing
    if (k === 4 || k === 5) up = lift;
    if (k === 6) up = lift * ease(1.9, 2.4, x);
    const c = cos(turn), s = sin(turn), dx = x - hx, dy = y - hy;
    at.setXYZ(i, hx + dx * c - dy * s + along, hy + dx * s + dy * c + up, p[3 * i + 2]);
    to.setXYZ(i, n[3 * i] * c - n[3 * i + 1] * s, n[3 * i] * s + n[3 * i + 1] * c, n[3 * i + 2]);
  }
  at.needsUpdate = to.needsUpdate = true;
  geometry.computeBoundingSphere();
}

const moved = (parts, x, y, z) => parts.map((part) => ({ ...part, p: part.p.map((v, i) => v + [x, y, z][i % 3]) }));

export function buildCar({ body: paintColour = 0x3d4dff, ghost = false, materials } = {}) {
  const q = ghost ? 0.6 : 1, group = new Group(), [shellParts, rim] = chassis(q);
  shellParts.kind = 6;
  const still = [shellParts, ...hood(q), ...both(sidepod(q)), floor(q), ...floorParts(q), ...suspension(q), ...cockpit(q, rim), ...details(q)];
  const wings = frontWing(q), tail = rearWing(q), flap = drsFlap(q), DEG = PI / 180;
  const flapPivot = new Group(); flapPivot.position.set(PIVOT[0], PIVOT[1], 0);
  const set = { front: 0, rear: 0, height: HEIGHT };
  let open = 0, goal = 0, ticking = false;

  if (ghost) return ghostCar();

  const colours = Object.fromEntries(Object.entries(TINT).map(([k, v]) => [k, new Color(v)]));
  const [paint, dark] = materials ?? [new MeshStandardMaterial({ color: paintColour, roughness: 0.4 }), new MeshStandardMaterial({ vertexColors: true, roughness: 0.72 })];
  const add = (parts, to = group) => split(parts).map((list, i) => {
    if (!list.length) return null;
    const mesh = new Mesh(weld(list, i ? colours : null), i ? dark : paint);
    mesh.castShadow = mesh.receiveShadow = true; to.add(mesh);
    return mesh;
  });
  const nose = new Group(); group.add(nose);
  const [shellMesh] = add(still), fronts = add(wings, nose), rears = add(tail), bent = [shellMesh, ...fronts, ...rears].filter(Boolean);
  add(moved(flap, -PIVOT[0], -PIVOT[1], 0), flapPivot); group.add(flapPivot);

  // At speed the ribs and markings on a wheel run together, so a plain disc in their average colours fades in over them.
  const spinners = [], turners = [], tyres = [], smears = [], blurred = [], smear = new MeshStandardMaterial({ vertexColors: true, roughness: 0.7, transparent: true, opacity: 0, depthWrite: false, polygonOffset: true, polygonOffsetFactor: -1, polygonOffsetUnits: -1 });
  for (const [side, x] of [[FRONT, AXLE], [REAR, -AXLE]]) {
    const tyre = weld(wheel(side, q), colours); tyres.push(tyre);
    for (const s of [1, -1]) {
      const upright = new Group(), mesh = new Mesh(tyre, dark);
      upright.position.set(x, RADIUS, s * side.z); mesh.castShadow = mesh.receiveShadow = true;
      if (s < 0) mesh.rotation.y = PI;
      const disc = new Mesh(smears[spinners.length >> 1] ??= haze(side), smear); disc.visible = false; disc.rotation.y = s < 0 ? PI : 0; upright.add(disc); blurred.push(disc);
      mesh.userData.way = -s; upright.add(mesh); group.add(upright); spinners.push(mesh);
      if (side === FRONT) { const fixed = hub(q, side); add(s > 0 ? fixed : fixed.map(flip), upright); turners.push(upright); }
    }
  }
  let turned = [0, 0];
  const blur = (share, rear = share) => { smear.opacity = 0.9 * clamp(Math.max(share, rear)); blurred.forEach((disc, i) => { disc.visible = (i < 2 ? share : rear) > 0.02; }); };
  function setWings(next) {
    Object.assign(set, next);
    const use = { front: set.front * DEG, rear: set.rear * DEG, height: set.height };
    for (const mesh of bent) bend(mesh.geometry, use);
    nose.position.y = drop(set.height); place();
  }
  function place() { flapPivot.rotation.z = (open * (18 + set.rear) - set.rear) * DEG; }
  // Opens over a fifth of a second while the page is drawing; pass true as well to jump straight there.
  function setFlap(to, now = false) {
    goal = to ? 1 : 0;
    if (now || typeof requestAnimationFrame !== 'function') { open = goal; place(); return; }
    if (ticking || open === goal) return;
    ticking = true;
    let last = 0;
    const tick = (t) => {
      const step = last ? (t - last) / 200 : 0; last = t;
      open = goal > open ? Math.min(goal, open + step) : Math.max(goal, open - step); place();
      ticking = open !== goal;
      if (ticking) requestAnimationFrame(tick);
    };
    requestAnimationFrame(tick);
  }
  const roll = (front, rear = front) => spinners.forEach((mesh, i) => { const k = i >> 1; if (i % 2 === 0) turned[k] = (turned[k] + [front, rear][k] / RADIUS) % (2 * PI); mesh.rotation.z = turned[k] * mesh.userData.way; }); // metres. The two axles can turn at different speeds
  const steer = (radians) => { for (const upright of turners) upright.rotation.y = radians; };
  setWings({});
  return { group, setWings, setFlap, roll, steer, blur, setTyre: (name) => { paintTyres(tyres, name); paintTyres(smears, name, 0.65); } };

  // The same shape in one pale see-through material. A first pass writes depth only, so nothing inside or behind its own skin shows.
  function ghostCar() {
    const lift = (parts) => parts.map((part) => ({ ...part, kind: part.kind ? 5 : 4 }));
    const all = weld([...still, ...lift(wings), ...tail, ...flap.map((part) => ({ ...part, kind: 2 })), ...[1, -1].flatMap((s) => moved(s > 0 ? wheel(REAR, q) : wheel(REAR, q).map(flip), -AXLE, RADIUS, s * REAR.z))]);
    const front = weld([...wheel(FRONT, q), ...hub(q, FRONT)]), place = new Matrix4(), spin = new Matrix4();
    const depth = new MeshBasicMaterial({ colorWrite: false, transparent: true, polygonOffset: true, polygonOffsetFactor: 1, polygonOffsetUnits: 2 }), pale = new MeshStandardMaterial({ color: 0xeef0ec, roughness: 1, transparent: true, opacity: 0.8, depthWrite: false });
    const fronts = [];
    [depth, pale].forEach((material, i) => {
      const wheels = new InstancedMesh(front, material, 2), mesh = new Mesh(all, material);
      mesh.renderOrder = wheels.renderOrder = 10 + i; wheels.frustumCulled = false; fronts.push(wheels); group.add(mesh, wheels);
    });
    const steer = (radians) => { for (const wheels of fronts) { [1, -1].forEach((s, i) => { place.makeRotationY(radians + (s < 0 ? PI : 0)); place.setPosition(AXLE, RADIUS, s * FRONT.z); wheels.setMatrixAt(i, place); }); wheels.instanceMatrix.needsUpdate = true; } };
    const setWings = (next) => { Object.assign(set, next); bend(all, { front: set.front * DEG, rear: set.rear * DEG, height: set.height }); };
    steer(0); setWings({});
    const fade = (share) => { group.visible = share > 0.01; pale.opacity = 0.8 * share; };
    return { group, setWings, setFlap() {}, roll() {}, blur() {}, steer, setTyre() {}, fade };
  }
}

/* The same car as separate pieces, for the garage */

// Bare carbon on the side of the cockpit, where a sidepod covers it.
function bare(q) {
  const rows = round(12 * q);
  return shell(span(-0.12, -0.875, round(14 * q)).map((x) => {
    const c = mirrored(tub(x)), at = (y) => { let t = c.length / 2, low = 0.5; for (let k = 0; k < 24; k++) { const m = (t + low) / 2; if (loop(c, m)[1] > y) low = m; else t = m; } return loop(c, t); }, side = steps(rows, (t) => at(mix(0.6, 0.075, t)));
    return [...side.map(([z, y]) => [x, y, z + 0.0035]), ...side.reverse().map(([z, y]) => [x, y, z - 0.01])];
  }), 'inside');
}

// One carbon disc and one caliper for each wheel, and the drum round them. Right side, centred on the wheel.
function brake(q, side) {
  const inner = -side.wide / 2, n = round(44 * q), r = side === FRONT ? 0.164 : 0.139, a = inner + 0.072, b = a + 0.032;
  const turn = (rows, tint) => shell(rows.map(([w, z]) => steps(n - 1, (_, k) => [w * cos(2 * PI * k / n), w * sin(2 * PI * k / n), z])), tint);
  const arc = (w, z) => steps(12, (t) => { const u = PI + mix(-0.42, 0.42, t); return [w * cos(u), w * sin(u), z]; }), out = r + 0.02;
  const caliper = [[a - 0.026, 0], [b + 0.026, 1]].map(([z]) => [arc(r - 0.05, z), arc(out, z)]);
  const block = shell(steps(12, (_, i) => [caliper[0][0][i], caliper[0][1][i], caliper[1][1][i], caliper[1][0][i]]), 'metal', { crease: 30 });
  return [...hub(q, side), turn([[0.075, a], [r - 0.002, a], [r, a + 0.002], [r, b - 0.002], [r - 0.002, b], [0.075, b]], 'disc'), turn([[0.085, a - 0.02], [0.085, b + 0.006], [0.06, b + 0.012], [0.05, b + 0.05], [0.02, b + 0.055]], 'metal'), block];
}

// Returns { group, pieces, setWings, setFlap, setTyre }. Each piece is { id, halves, meshes }: `halves` are the groups to move, two where the car has
// a left and a right one (the left is the right one mirrored, so moving it outwards is the same number), and `meshes` are all that can be picked.
// `materials` are [paint, carbon, rubber and plain insides, metal].
export function buildPieces(materials, q = 1) {
  const group = new Group(), pieces = {}, colours = Object.fromEntries(Object.entries(TINT).map(([k, v]) => [k, new Color(v)])), DEG = PI / 180, set = { front: 0, rear: 0, height: HEIGHT };
  const PILE = { body: 0, carbon: 1, edge: 1, cover: 1, visor: 1, helmet: 1, glass: 3, trim: 3, metal: 3 };
  const fill = (to, parts) => sort(parts, 4, (t) => PILE[t] ?? 2).flatMap((list, i) => {
    if (!list.length) return [];
    const mesh = new Mesh(weld(list, i ? colours : null), materials[i]);
    mesh.castShadow = mesh.receiveShadow = true; mesh.userData.usual = materials[i]; to.add(mesh);
    return [mesh];
  });
  const piece = (id, parts, hang) => {
    const half = new Group(), to = hang ?? half, meshes = fill(to, parts);
    if (hang) half.add(hang);
    group.add(half); pieces[id] = { id, halves: [half], meshes };
  };
  const pair = (id, parts) => { // the right half is built and the left one shares its shape
    piece(id, parts);
    const { halves, meshes } = pieces[id], left = new Group(), flipped = new Group();
    flipped.scale.z = -1; group.add(flipped); flipped.add(left); halves.push(left);
    for (const m of [...meshes]) { const twin = new Mesh(m.geometry, m.material); twin.castShadow = twin.receiveShadow = true; twin.userData.usual = m.material; left.add(twin); meshes.push(twin); }
  };
  const [tip] = chassis(q, 'nose'), [cell, rim] = chassis(q, 'tub'), seat = cockpit(q, rim), bits = details(q), cowl = hood(q, true), wheelAt = (parts, side, x) => moved(parts, x, RADIUS, side.z);
  tip.kind = cell.kind = 6;
  const nose = new Group(), flapPivot = new Group(); flapPivot.position.set(PIVOT[0], PIVOT[1], 0);
  piece('front-wing', frontWing(q), nose);
  piece('nose', [tip]);
  piece('chassis', [cell, ...both(bare(q)), ...seat.slice(2), ...bits.slice(0, 8)]);
  piece('halo', seat.slice(0, 2));
  pair('sidepods', [sidepod(q, true)]);
  piece('engine-cover', [...cowl, bits[8]]);
  piece('floor', [floor(q), ...floorParts(q)]);
  piece('rear-wing', [...rearWing(q), ...bits.slice(9)]);
  piece('flap', moved(drsFlap(q), -PIVOT[0], -PIVOT[1], 0), flapPivot);
  pair('suspension', suspension(q).filter((_, i) => i % 2 === 0));
  pair('brakes', [...wheelAt(brake(q, FRONT), FRONT, AXLE), ...wheelAt(brake(q, REAR), REAR, -AXLE)]);
  pair('wheels', [...wheelAt(wheel(FRONT, q, true), FRONT, AXLE), ...wheelAt(wheel(REAR, q, true), REAR, -AXLE)]);
  const bent = ['front-wing', 'nose', 'chassis', 'rear-wing'].flatMap((id) => pieces[id].meshes).filter((m) => m.geometry.userData.kind.some(Boolean));
  const tyres = pieces.wheels.meshes.slice(0, pieces.wheels.meshes.length / 2).map((m) => m.geometry).filter((g) => g.userData.band.length);
  let open = 0;
  const turnFlap = () => { flapPivot.rotation.z = (open * (18 + set.rear) - set.rear) * DEG; };
  const setWings = ({ front = set.front, rear = set.rear, height = set.height }) => {
    Object.assign(set, { front, rear, height });
    for (const m of bent) bend(m.geometry, { front: front * DEG, rear: rear * DEG, height });
    nose.position.y = drop(height); turnFlap();
  };
  setWings({});
  return { group, pieces, setWings, setFlap(to) { open = clamp(+to); turnFlap(); }, setTyre: (name) => paintTyres(tyres, name) };
}
