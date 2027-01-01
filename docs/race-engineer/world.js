// Interlagos as a concrete contour model: land, road, pit lane, lake and buildings, all from measured data (see land.py and survey.py in projects/38-race-engineer).
// Sums are done in the circuit file's own axes (x, y on the map, h up). In three.js that is (x, h, -y).
import { BoxGeometry, BufferAttribute, BufferGeometry, DataTexture, Group, InstancedMesh, Matrix4, Mesh, MeshLambertMaterial, MeshStandardMaterial, SphereGeometry } from '../assets/three/three.min.js';
import { fromAbove, grit } from './surface.js';

export const TONES = { land: '#8b9192', road: '#41474a', building: '#b9bebc', line: '#eef0ec', tree: '#5e6c55', trunk: '#5b5348', wall: '#a9aeac' };
// The kerbs' three colours, from photos of the 2025 and 2026 races, and the metres before they repeat, from the 2017 survey (results/ground.json).
const PAINT = [[0.91, 0.78, 0.3], [0.24, 0.65, 0.52], [0.24, 0.35, 0.69]], REPEAT = 2.5;

const STEP = 5;
const RIBS = 5; // slices of road for each place
const PIT = 4; // metres, half the pit lane. Assumed: no source gives its width
const SEAM = 15; // metres over which the land leaves the road's height for its own
const ROWS = [[-1, 1], [0.06, 0.5], [4, 2], [10, 2], [20, 3]]; // metres outside the road's edge, and the places between points
const SUNK = [0.35, 1.5]; // metres the land lies under the road, at its edge and in the middle
const FINE = 14; // metres between points of the land
const THICK = 22; // metres of block under the lowest land
const WHITE = 0.15; // metres, edge lines
const PIECES = 12, SHIFT = 27; // trackside cameras, and the place where the first one starts. Shifted so that all of them see most of their piece
const FLOAT = 1015, RGBA = 1023; // three.js names for the texture's numbers

const wrap = (i, n) => ((i % n) + n) % n;
const ease = f => { const t = Math.min(Math.max(f, 0), 1); return t * t * (3 - 2 * t); };

// A closed curve through evenly spaced values, smooth up to its bend. `at` fills `value` and `slope` (per place).
function curve(columns) {
  const n = columns[0].length, k = columns.length, points = new Float64Array(n * k), value = new Float64Array(k), slope = new Float64Array(k);
  columns.forEach((column, c) => {
    const own = Float64Array.from(column);
    for (let pass = 0; pass < 4; pass++) {
      const left = column.map((v, i) => v - (own[wrap(i - 1, n)] + 4 * own[i] + own[wrap(i + 1, n)]) / 6);
      left.forEach((v, i) => { own[i] += v; });
    }
    own.forEach((v, i) => { points[i * k + c] = v; });
  });
  return { value, slope, at(place) {
    const i = Math.floor(place), t = place - i, u = 1 - t, a = wrap(i - 1, n) * k, b = wrap(i, n) * k, c = wrap(i + 1, n) * k, d = wrap(i + 2, n) * k;
    const wa = u * u * u / 6, wd = t * t * t / 6, wb = (4 - 6 * t * t + 3 * t * t * t) / 6, wc = 1 - wa - wb - wd;
    const sa = -u * u / 2, sd = t * t / 2, sb = 1.5 * t * t - 2 * t, sc = -sa - sb - sd;
    for (let j = 0; j < k; j++) {
      const p = points[a + j], q = points[b + j], r = points[c + j], s = points[d + j];
      value[j] = wa * p + wb * q + wc * r + wd * s;
      slope[j] = sa * p + sb * q + sc * r + sd * s;
    }
  } };
}

// The OpenStreetMap pit lane as points 5 m apart with the corners rounded off.
function evenly(points) {
  const out = [];
  let rest = 0;
  points.slice(1).forEach(([x, y], i) => {
    const [a, b] = points[i], far = Math.hypot(x - a, y - b);
    for (; rest < far; rest += STEP) out.push([a + (x - a) * rest / far, b + (y - b) * rest / far]);
    rest -= far;
  });
  for (let pass = 0; pass < 8; pass++) out.forEach((p, i) => { if (out[i - 1] && out[i + 1]) for (const c of [0, 1]) p[c] = (out[i - 1][c] + 2 * p[c] + out[i + 1][c]) / 4; });
  return out;
}

// Delaunay triangles: each point splits the triangle it falls in, then edges are flipped until all are good.
function triangles(x, y) {
  const n = x.length, corner = new Int32Array(6 * n + 9), twin = new Int32Array(6 * n + 9).fill(-1), BIG = 1e5;
  const X = Float64Array.from([...x, -BIG, BIG, 0]), Y = Float64Array.from([...y, -BIG, -BIG, BIG]);
  const side = (a, b, p) => (X[b] - X[a]) * (Y[p] - Y[a]) - (Y[b] - Y[a]) * (X[p] - X[a]);
  const round = (a, b, c, p) => {
    const ax = X[a] - X[p], ay = Y[a] - Y[p], bx = X[b] - X[p], by = Y[b] - Y[p], cx = X[c] - X[p], cy = Y[c] - Y[p];
    return (ax * ax + ay * ay) * (bx * cy - cx * by) - (bx * bx + by * by) * (ax * cy - cx * ay) + (cx * cx + cy * cy) * (ax * by - bx * ay);
  };
  const join = (e, f) => { twin[e] = f; if (f >= 0) twin[f] = e; };
  const put = (e, a, b, p) => { corner[e] = a; corner[e + 1] = b; corner[e + 2] = p; };
  put(0, n, n + 1, n + 2);
  let count = 3, at = 0;
  const check = [];
  for (let p = 0; p < n; p++) {
    for (let moved = true; moved;) {
      moved = false;
      for (let i = 0; i < 3; i++) if (side(corner[at + i], corner[at + (i + 1) % 3], p) < 0) { at = twin[at + i] - twin[at + i] % 3; moved = true; break; }
    }
    const [a, b, c] = [corner[at], corner[at + 1], corner[at + 2]], [ab, bc, ca] = [twin[at], twin[at + 1], twin[at + 2]], s = count, t = count + 3;
    count += 6;
    put(at, a, b, p); put(s, b, c, p); put(t, c, a, p);
    join(at, ab); join(s, bc); join(t, ca);
    join(at + 1, s + 2); join(s + 1, t + 2); join(t + 1, at + 2);
    check.push(at, s, t);
    while (check.length) {
      const e = check.pop(), f = twin[e];
      if (f < 0) continue;
      const E = e - e % 3, F = f - f % 3, d = corner[F + (f + 2) % 3], [u, v] = [corner[e], corner[E + (e + 1) % 3]];
      if (round(u, v, p, d) <= 1e-7) continue;
      const [ud, dv, vp, pu] = [twin[F + (f + 1) % 3], twin[F + (f + 2) % 3], twin[E + (e + 1) % 3], twin[E + (e + 2) % 3]];
      put(E, u, d, p); put(F, d, v, p);
      join(E, ud); join(E + 2, pu); join(F, dv); join(F + 1, vp); join(E + 1, F + 2);
      check.push(E, F);
    }
  }
  const out = [];
  for (let e = 0; e < count; e += 3) if (corner[e] < n && corner[e + 1] < n && corner[e + 2] < n) out.push(corner[e], corner[e + 1], corner[e + 2]);
  return out;
}

// Ends of one building's walls, in metres and anticlockwise.
function corners(b) {
  const out = [];
  if (b.length === 6) {
    const a = b[5] * Math.PI / 180, c = Math.cos(a), s = Math.sin(a);
    for (const [i, j] of [[-1, -1], [1, -1], [1, 1], [-1, 1]]) out.push([(b[1] + i * b[3] * c - j * b[4] * s) / 10, (b[2] + i * b[3] * s + j * b[4] * c) / 10]);
  } else for (let i = 1, x = 0, y = 0; i < b.length; i += 2) out.push([(x += b[i]) / 10, (y += b[i + 1]) / 10]);
  return out;
}
const within = (ring, x, y) => {
  let inside = false;
  for (let i = 0, j = ring.length - 1; i < ring.length; j = i++) {
    const [a, b] = ring[i], [c, d] = ring[j];
    if (b > y !== d > y && x < (c - a) * (y - b) / (d - b) + a) inside = !inside;
  }
  return inside;
};
// A roof as triangles: cut off one ear of the outline at a time.
function roof(ring) {
  const left = ring.map((_, i) => i), out = [], area = (a, b, c) => (ring[b][0] - ring[a][0]) * (ring[c][1] - ring[a][1]) - (ring[b][1] - ring[a][1]) * (ring[c][0] - ring[a][0]);
  while (left.length > 3) {
    const m = left.length, ear = left.findIndex((b, i) => {
      const a = left[wrap(i - 1, m)], c = left[(i + 1) % m];
      return area(a, b, c) > 0 && !left.some(p => p !== a && p !== b && p !== c && area(a, b, p) >= 0 && area(b, c, p) >= 0 && area(c, a, p) >= 0);
    }), i = Math.max(ear, 0);
    out.push(left[wrap(i - 1, m)], left[i], left[(i + 1) % m]);
    left.splice(i, 1);
  }
  return [...out, ...left];
}

const GRAIN = `
float speck(vec2 p) { p = fract(p * vec2(0.1031, 0.1137)); p += dot(p, p.yx + 33.33); return fract((p.x + p.y) * p.x * 91.7); }
float grain(vec2 p) {
  vec2 i = floor(p), f = p - i;
  f = f * f * (3.0 - 2.0 * f);
  return mix(mix(speck(i), speck(i + vec2(1, 0)), f.x), mix(speck(i + vec2(0, 1)), speck(i + 1.0), f.x), f.y) - 0.5;
}
// Fades out before the grain gets smaller than a dot on the screen.
float rough(vec2 p, float scale) { vec2 q = p * scale, w = fwidth(q); float f = 1.0 - smoothstep(0.25, 0.9, max(w.x, w.y)); return f > 0.0 ? f * grain(q) : 0.0; }
`;
function concrete(tone, { solid = false, bump = '', wear = '', more = {}, attributes = '', varyings = '', vertex = '', uniforms = {}, head = '', colour }) {
  const material = solid ? new MeshStandardMaterial({ color: tone, ...more }) : new MeshLambertMaterial({ color: tone });
  material.onBeforeCompile = shader => {
    Object.assign(shader.uniforms, uniforms);
    shader.vertexShader = `${attributes}\n${varyings}\nvarying vec3 vAt;\n${shader.vertexShader.replace('#include <begin_vertex>', `#include <begin_vertex>\nvAt = position;\n${vertex}`)}`;
    shader.fragmentShader = `${varyings}\nvarying vec3 vAt;\n${head}\n${GRAIN}\n${shader.fragmentShader.replace('#include <color_fragment>', `#include <color_fragment>\n${colour}`).replace('#include <normal_fragment_maps>', `#include <normal_fragment_maps>\n${bump}`).replace('#include <roughnessmap_fragment>', `#include <roughnessmap_fragment>\n${wear}`)}`;
  };
  material.customProgramCacheKey = () => colour;
  return material;
}
const geometry = (parts, index) => {
  const g = new BufferGeometry();
  for (const [name, [list, size]] of Object.entries(parts)) g.setAttribute(name, new BufferAttribute(Float32Array.from(list), size));
  if (index) g.setIndex(new BufferAttribute(parts.position[0].length / 3 > 65535 ? Uint32Array.from(index) : Uint16Array.from(index), 1));
  return g;
};

export async function buildWorld(circuit, { base = './', sky = null } = {}) {
  const get = async name => { const answer = await fetch(new URL(name, new URL(base, document.baseURI))); if (!answer.ok) throw new Error(`${name}: ${answer.status}`); return answer; };
  const [land, survey, walls, photo] = await Promise.all([...['land.json', 'survey.json', 'barriers.json'].map(async name => (await get(name)).json()), get('ground.webp').then(a => a.blob()).then(dots).catch(() => null)]);
  return await assemble(surveyed(circuit, survey), measured(land, survey), planted(circuit, survey), { walls, photo, sky });
}
// The ground's colours, as dots on a square. Without them, or if the browser hands back an empty picture, the land stays grey.
async function dots(blob) {
  const WIDE = 2048, image = await createImageBitmap(blob), sheet = document.createElement('canvas'), pen = sheet.getContext('2d', { willReadFrequently: true });
  sheet.width = sheet.height = WIDE; pen.imageSmoothingQuality = 'high'; pen.drawImage(image, 0, 0, WIDE, WIDE);
  const data = new Uint8Array(pen.getImageData(0, 0, WIDE, WIDE).data.buffer), middle = 4 * (WIDE / 2 * WIDE + WIDE / 2);
  return data[middle] + data[middle + 1] + data[middle + 2] ? { wide: WIDE, data } : null;
}
// survey.json gives each tree's distance from the old outline of the road. Here the road is where the survey saw it, so the trees go back to where it saw them too.
function planted(circuit, survey) {
  const trees = survey.trees.map(([x, y, ...rest]) => {
    let best = Infinity, k = 0;
    circuit.middle.forEach(([a, b], i) => { const far = (a - x / 10) ** 2 + (b - y / 10) ** 2; if (far < best) { best = far; k = i; } });
    return [x + survey.shift[2 * k] / 10, y + survey.shift[2 * k + 1] / 10, ...rest];
  });
  return { ...survey, trees };
}

// An average round the lap with a bell-shaped weight, `wide` places across.
function bell(values, wide) {
  const n = values.length, reach = Math.ceil(4 * wide), w = Array.from({ length: 2 * reach + 1 }, (_, k) => Math.exp(-0.5 * ((k - reach) / wide) ** 2)), sum = w.reduce((a, b) => a + b);
  return Array.from(values, (_, i) => w.reduce((s, v, k) => s + v * values[wrap(i + k - reach, n)], 0) / sum);
}
// The way to the left of the road at each of its points.
const leftOf = middle => middle.map((_, i) => { const a = middle[wrap(i - 1, middle.length)], b = middle[wrap(i + 1, middle.length)], long = Math.hypot(b[0] - a[0], b[1] - a[1]); return [-(b[1] - a[1]) / long, (b[0] - a[0]) / long]; });
const beyond = (middle, left, offset) => middle.map((p, i) => [p[0] + left[i][0] * offset[i], p[1] + left[i][1] * offset[i]]);

// The circuit outline and the laser survey put together. The outline knows the shape of the road but sits up to 6 m to one side. The survey knows where the road is,
// but its edges are 5 m apart and can jump by half a metre from one to the next. So the road keeps the outline's smooth shape and is moved and widened, slowly, to lie
// where the survey saw it. The racing line goes with it, a metre or more from either edge. Only the picture uses this. The lap model stays on the outline it was fitted
// and tested with.
const SLOW = 2; // places, of 5 m, over which the difference between the two is averaged
export function surveyed(circuit, { shift, left, right, bank, height }) {
  const seen = circuit.middle.map(([x, y], i) => [x + shift[2 * i] / 100, y + shift[2 * i + 1] / 100]), across = leftOf(seen), edges = [right, left].map(e => beyond(seen, across, e.map(v => v / 10)));
  const move = [0, 1].map(k => bell(circuit.middle.map((p, i) => (edges[0][i][k] + edges[1][i][k]) / 2 - p[k]), SLOW)), centre = circuit.low.map((v, i) => (v + circuit.high[i]) / 2);
  const was = leftOf(circuit.middle), middle = circuit.middle.map((p, i) => [p[0] + move[0][i] - was[i][0] * centre[i], p[1] + move[1][i] - was[i][1] * centre[i]]), side = leftOf(middle);
  const from = (points, i) => (points[i][0] - middle[i][0]) * side[i][0] + (points[i][1] - middle[i][1]) * side[i][1];
  const [low, high] = [circuit.low, circuit.high].map((own, k) => { const gap = bell(own.map((v, i) => from(edges[k], i) - v), SLOW); return own.map((v, i) => v + gap[i]); });
  // The racing line keeps its own shape too, and is moved to take the same share of the road as before.
  const share = circuit.line.map((v, i) => (v - circuit.low[i]) / (circuit.high[i] - circuit.low[i])), own = beyond(circuit.middle, was, circuit.line), aim = beyond(middle, side, share.map((v, i) => low[i] + v * (high[i] - low[i])));
  const gap = [0, 1].map(k => bell(own.map((p, i) => aim[i][k] - p[k]), 2 * SLOW)), path = own.map((p, i) => [p[0] + gap[0][i], p[1] + gap[1][i]]);
  for (let pass = 0; pass < 12; pass++) { // gently away from an edge that is too near
    const push = bell(path.map((_, i) => Math.max(low[i] + 1.1 - from(path, i), 0) - Math.max(from(path, i) - high[i] + 1.1, 0)), 4);
    path.forEach((p, i) => { p[0] += side[i][0] * push[i]; p[1] += side[i][1] * push[i]; });
  }
  // Heights were measured where the line crossed the surveyed road.
  const measuredAt = beyond(seen, across, share.map((v, i) => (right[i] + v * (left[i] - right[i])) / 10)), raw = bank.map(v => v / 1000), tilt = bell(raw, 1.5), level = bell(height.map((v, i) => v / 100 - raw[i] * from(measuredAt, i)), 1.5);
  const mean = list => list.reduce((a, b) => a + b, 0) / list.length, lift = mean(circuit.height) - mean(level);
  return { ...circuit, middle, low, high, line: path.map((_, i) => from(path, i)), path, bank: tilt, height: level.map(v => v + lift) };
}
// Roof heights from the survey where the map gave none. Two buildings by the road were not there when it flew over, and the ground was bare, so they stay out.
function measured(land, { roofs, gone }) {
  const fix = key => land[key].map((b, i) => roofs[key][i] ? [roofs[key][i], ...b.slice(1)] : b);
  return { ...land, close: fix('close').filter((_, i) => !gone.close.includes(i)), far: fix('far') };
}

export const breathe = () => new Promise(done => setTimeout(done)); // lets the page answer between the big jobs

async function assemble(circuit, land, survey, { walls, photo, sky }) {
  const n = circuit.middle.length, pit = evenly(land.pit);
  const track = curve([circuit.middle.map(p => p[0]), circuit.middle.map(p => p[1]), circuit.height, circuit.low, circuit.high, circuit.line, circuit.bank, circuit.path.map(p => p[0]), circuit.path.map(p => p[1])]);
  const { value: V, slope: S } = track;

  // Land height from the stored grid, smoothly between its points.
  const { cols, rows, cell } = land, grid = new Float32Array(cols * rows);
  for (let r = 0, first = 0; r < rows; r++) {
    let h = first += land.heights[r * cols];
    grid[r * cols] = h / 50;
    for (let c = 1; c < cols; c++) grid[r * cols + c] = (h += land.heights[r * cols + c]) / 50;
  }
  const inside = (i, n) => Math.min(Math.max(i, 0), n - 1);
  const blend = (a, b, c, d, t) => b + t / 2 * (c - a + t * (2 * a - 5 * b + 4 * c - d + t * (3 * (b - c) + d - a)));
  const row = (r, c, t) => { r = inside(r, rows) * cols; return blend(grid[r + inside(c - 1, cols)], grid[r + inside(c, cols)], grid[r + inside(c + 1, cols)], grid[r + inside(c + 2, cols)], t); };
  const raw = (x, y) => {
    const u = (x - land.x) / cell, v = (y - land.y) / cell, c = Math.floor(u), r = Math.floor(v), t = u - c;
    return blend(row(r - 1, c, t), row(r, c, t), row(r + 1, c, t), row(r + 2, c, t), v - r);
  };

  // Nearest piece of a road, found through a coarse map of squares. Distance is from the road's edge, negative on it.
  const SQUARE = 65, found = { away: 0, place: 0 };
  function finder(points, closed, edges) {
    const squares = new Map(), m = points.length, key = (x, y) => Math.floor(x / SQUARE) * 1000 + Math.floor(y / SQUARE);
    points.forEach(([x, y], i) => { const k = key(x, y); if (!squares.has(k)) squares.set(k, []); squares.get(k).push(i); });
    return (x, y, reach = 1) => {
      let best = Infinity;
      for (let a = -reach; a <= reach; a++) for (let b = -reach; b <= reach; b++) for (const i of squares.get(key(x + a * SQUARE, y + b * SQUARE)) ?? []) {
        const j = i + 1 < m ? i + 1 : closed ? 0 : i, [px, py] = points[i], dx = points[j][0] - px, dy = points[j][1] - py, long = dx * dx + dy * dy || 1;
        const f = Math.min(Math.max(((x - px) * dx + (y - py) * dy) / long, 0), 1), ex = x - px - f * dx, ey = y - py - f * dy, far = ex * ex + ey * ey;
        if (far < best) { best = far; found.place = i + f; found.left = dx * ey - dy * ex > 0; }
      }
      found.away = best === Infinity ? 1e3 : Math.sqrt(best) - edges(found);
      return found;
    };
  }
  const fine = Array.from({ length: 2 * n }, (_, i) => { track.at(i / 2); return [V[0], V[1]]; });
  const width = (list, place) => { const i = Math.floor(place), t = place - i; return list[i % n] * (1 - t) + list[(i + 1) % n] * t; };
  const findRoad = finder(fine, true, f => { f.place /= 2; return f.left ? width(circuit.high, f.place) : -width(circuit.low, f.place); });
  // OpenStreetMap runs the pit lane to the middle of the road: stop once it is fully on it.
  const depth = pit.map(p => findRoad(...p).away), cut = way => {
    let i = depth.length >> 1;
    while (depth[i] > -PIT && depth[i + way] !== undefined && (depth[i] > 0 || depth[i + way] < depth[i])) i += way;
    return i;
  };
  const ends = [cut(-1), cut(1)];
  pit.splice(ends[1] + 1);
  pit.splice(0, ends[0]);
  const findPit = finder(pit, false, () => PIT);
  // Height of whatever is there: the road where there is road, and close to it land that meets the road's edge.
  const ground = (x, y) => {
    const { away, place } = findRoad(x, y);
    if (away > SEAM) return raw(x, y);
    track.at(place);
    const dx = x - V[0], dy = y - V[1], far = Math.hypot(dx, dy), left = (S[0] * dy - S[1] * dx > 0 ? 1 : -1);
    if (away <= 0) return V[2] + V[6] * left * far;
    const f = away / far;
    return raw(x, y) + (V[2] + V[6] * left * (far - away) - raw(x - dx * f, y - dy * f)) * (1 - ease(away / SEAM));
  };
  // The point `left` metres from the middle of the road, on the map.
  const beside = (place, left) => { track.at(place); const f = left / Math.hypot(S[0], S[1]); return [V[0] - S[1] * f, V[1] + S[0] * f]; };

  const pitHeight = pit.map(([x, y]) => ground(x, y));
  for (let pass = 0; pass < 6; pass++) pitHeight.forEach((h, i) => { if (i && i < pit.length - 1) pitHeight[i] = (pitHeight[i - 1] + 2 * h + pitHeight[i + 1]) / 4; });
  const pitBeside = (i, left) => {
    const a = pit[Math.max(i - 1, 0)], b = pit[Math.min(i + 1, pit.length - 1)], dx = b[0] - a[0], dy = b[1] - a[1], f = left / Math.hypot(dx, dy);
    return [pit[i][0] - dy * f, pit[i][1] + dx * f];
  };

  // Square to the road, which leans by the slope along it and the banking across it.
  const upright = (fx, fy, fh, tilt) => {
    const long = Math.hypot(fx, fy), x = -fh * fx / long ** 2 + tilt * fy / long, y = -fh * fy / long ** 2 - tilt * fx / long, all = Math.hypot(x, y, 1);
    return [x / all, 1 / all, -y / all];
  };

  // Road and pit lane: one mesh. Edge lines, start line and painted strip are drawn by the material, so nothing lies on top of anything.
  function buildRoad() {
    const position = [], normal = [], across = [], edges = [], index = [];
    const rib = (spot, h, low, high, place, line, dips, [fx, fy, fh], first, tilt = 0) => {
      const up = upright(fx, fy, fh, tilt);
      [[low, 0.5, 0], [low, 0, 0], [high, 0, 1], [high, 0.5, 1]].forEach(([left, drop, end], j) => {
        const [x, y] = spot[end];
        position.push(x, (h[end] ?? h) - drop - dips[end], -y); normal.push(...up);
        across.push(place, left + (drop ? Math.sign(left) * 0.6 : 0)); edges.push(low, high, line);
        const v = position.length / 3 - 1;
        if (!first && j) index.push(v - 5, v - 1, v - 4, v - 1, v, v - 4);
      });
    };
    for (let i = 0; i <= RIBS * n; i++) {
      const place = i / RIBS;
      track.at(place);
      const [, , h, low, high, line, tilt] = V, along = [S[0], S[1], S[2]];
      rib([beside(place, low), beside(place, high)], [h + tilt * low, h + tilt * high], low, high, place, line, [0, 0], along, !i, tilt);
    }
    pit.forEach((_, i) => {
      const spot = [pitBeside(i, -PIT), pitBeside(i, PIT)], a = Math.max(i - 1, 0), b = Math.min(i + 1, pit.length - 1);
      const dips = spot.map(([x, y]) => { const { away } = findRoad(x, y); if (away > 0) return 0; return pitHeight[i] - ground(x, y) + 0.06 + Math.min(-away * 0.12, 0.6); });
      rib(spot, pitHeight[i], -PIT, PIT, -99, 0, dips, [pit[b][0] - pit[a][0], pit[b][1] - pit[a][1], pitHeight[b] - pitHeight[a]], !i);
    });
    return geometry({ position: [position, 3], normal: [normal, 3], across: [across, 2], edges: [edges, 3] }, index);
  }

  // Kerbs where the survey's colours show them, striped yellow, green and blue as recent photos show them. They lie level with the road, which is also what it measured.
  function buildKerbs() {
    const position = [], normal = [], tint = [], index = [], linear = c => c.map(v => ((v + 0.055) / 1.055) ** 2.4), tones = PAINT.map(linear), SPLIT = [0, 0.5, 1];
    for (const [side, from, to, wide] of survey.kerbs) {
      const stripes = PAINT.length * Math.round((to - from) * STEP / REPEAT), edge = side === 'left' ? 4 : 3, s = edge === 4 ? 1 : -1;
      for (let i = 0; i < stripes; i++) {
        const v = position.length / 3;
        for (const p of [from + (to - from) * i / stripes, from + (to - from) * (i + 1) / stripes]) for (const share of SPLIT) {
          track.at(wrap(p, n));
          const out = share * wide / 10, tilt = V[6], up = upright(S[0], S[1], S[2], tilt), h = V[2] + V[6] * V[edge], [x, y] = beside(wrap(p, n), V[edge] + s * out);
          position.push(x, out ? Math.max(ground(x, y), h + tilt * s * out) + 0.03 : h + 0.01, -y); normal.push(...up); tint.push(...tones[i % PAINT.length]);
        }
        for (const k of [v, v + 1]) index.push(...(s > 0 ? [k, k + 3, k + 1, k + 1, k + 3, k + 4] : [k, k + 1, k + 3, k + 1, k + 4, k + 3]));
      }
    }
    return geometry({ position: [position, 3], normal: [normal, 3], tint: [tint, 3] }, index);
  }

  // Walls and guard rails where the survey found them, with their measured height. It cannot tell a rail from a wall, so all are drawn as plain concrete.
  function buildWalls() {
    const position = [], normal = [], shade = [], index = [], HALF = 0.14;
    const face = (a, b, c, d, n, low, top) => { const v = position.length / 3; position.push(...a, ...b, ...c, ...d); for (let k = 0; k < 4; k++) { normal.push(...n); shade.push(k < 2 ? low : top); } index.push(v, v + 1, v + 2, v, v + 2, v + 3); };
    for (const list of walls.barriers) {
      const path = [];
      for (let i = 0; i < list.length; i += 3) path.push([list[i] / 10, list[i + 1] / 10, list[i + 2] / 10]);
      const side = path.map((_, i) => { const a = path[Math.max(i - 1, 0)], b = path[Math.min(i + 1, path.length - 1)], long = Math.hypot(b[0] - a[0], b[1] - a[1]) || 1; return [-(b[1] - a[1]) / long, (b[0] - a[0]) / long]; });
      const ends = path.map(([x, y, tall], i) => { const level = ground(x, y); return [-1, 1].map(s => { const p = x + s * side[i][0] * HALF, q = y + s * side[i][1] * HALF; return [[p, level - 0.5, -q], [p, level + tall, -q]]; }); });
      for (let i = 0; i + 1 < path.length; i++) {
        const [r0, l0] = ends[i], [r1, l1] = ends[i + 1], [nx, ny] = side[i];
        face(r0[0], r1[0], r1[1], r0[1], [-nx, 0, ny], 0.5, 0.95); face(l1[0], l0[0], l0[1], l1[1], [nx, 0, -ny], 0.5, 0.95); face(r0[1], r1[1], l1[1], l0[1], [0, 1, 0], 1, 1);
      }
      for (const [[r, l], s] of [[ends[0], 1], [ends.at(-1), -1]]) s > 0 ? face(l[0], r[0], r[1], l[1], [0, 0, 1], 0.5, 0.95) : face(r[0], l[0], l[1], r[1], [0, 0, 1], 0.5, 0.95);
    }
    return geometry({ position: [position, 3], normal: [normal, 3], shade: [shade, 1] }, index);
  }

  // Trees near the road, each at its measured place, height and width. Their shape is only a plain model maker's ball.
  function crownShape() { // lumpy like a crown of leaves, and darker underneath where less of the sky is seen
    const shape = new SphereGeometry(0.5, 12, 9), at = shape.attributes.position, tone = new Float32Array(3 * at.count);
    for (let i = 0; i < at.count; i++) {
      const [x, y, z] = [at.getX(i), at.getY(i), at.getZ(i)], lump = 1 + 0.13 * Math.sin(11 * x + 2) * Math.sin(9 * y + 1) * Math.cos(12 * z) + 0.07 * Math.sin(19 * z + 23 * y) * Math.cos(21 * x);
      at.setXYZ(i, x * lump, y * lump, z * lump); tone.fill(0.85 + 0.55 * ease((y + 0.5) * 1.2) + 1.6 * (lump - 1), 3 * i, 3 * i + 3);
    }
    shape.setAttribute('color', new BufferAttribute(tone, 3)); shape.computeVertexNormals();
    return shape;
  }
  function buildTrees() {
    const trees = new InstancedMesh(crownShape(), new MeshLambertMaterial({ color: TONES.tree, vertexColors: true }), survey.trees.length), place = new Matrix4();
    survey.trees.forEach(([x, y, tall, wide], i) => {
      const crown = Math.min(tall * 0.8, wide * 1.15) / 10;
      place.makeScale(wide / 10, crown, wide / 10).setPosition(x / 10, ground(x / 10, y / 10) + tall / 10 - crown / 2, -y / 10); trees.setMatrixAt(i, place);
    });
    return trees;
  }
  function buildTrunks() {
    const trunks = new InstancedMesh(new BoxGeometry(0.3, 1, 0.3).translate(0, 0.5, 0), new MeshLambertMaterial({ color: TONES.trunk }), survey.trees.length), place = new Matrix4();
    survey.trees.forEach(([x, y, tall, wide], i) => { place.makeScale(1, Math.max(0.3, tall / 10 - Math.min(tall * 0.8, wide * 1.15) / 20), 1).setPosition(x / 10, ground(x / 10, y / 10), -y / 10); trunks.setMatrixAt(i, place); });
    return trunks;
  }

  const lakes = land.lakes.map(l => ({ ...l, shore: l.shore.map(([x, y]) => [x, y]) }));

  async function buildLand() {
    const x = [], y = [], h = [], wet = [], sunk = [], taken = new Map(), key = (a, b) => Math.floor(a / 7) * 1000 + Math.floor(b / 7);
    const crowded = (a, b, gap) => {
      for (let i = -1; i <= 1; i++) for (let j = -1; j <= 1; j++) for (const p of taken.get(key(a + 7 * i, b + 7 * j)) ?? []) if ((x[p] - a) ** 2 + (y[p] - b) ** 2 < gap * gap) return true;
      return false;
    };
    const add = (a, b, height, { water = 0, low = 0 } = {}) => {
      const k = key(a, b);
      if (!taken.has(k)) taken.set(k, []);
      taken.get(k).push(x.length);
      x.push(a); y.push(b); h.push(height); wet.push(water); sunk.push(low);
    };
    const size = [(cols - 1) * cell, (rows - 1) * cell], count = size.map(s => Math.round(s / FINE)), gap = size.map((s, i) => s / count[i]);
    const rim = [];
    for (const [c, r, dc, dr] of [[0, 0, 1, 0], [count[0], 0, 0, 1], [count[0], count[1], -1, 0], [0, count[1], 0, -1]]) {
      const m = count[dc ? 0 : 1];
      for (let i = 0; i < m; i++) { const a = land.x + (c + dc * i) * gap[0], b = land.y + (r + dr * i) * gap[1]; rim.push(x.length); add(a, b, raw(a, b)); }
    }
    const rim0 = rim.length;
    for (let i = 0; i < n; i++) add(...beside(i, (V[3] + V[4]) / 2), V[2] - SUNK[1], { low: 1 });
    for (let i = 0; i < pit.length; i++) if (findRoad(...pit[i]).away > 1) add(...pit[i], pitHeight[i] - SUNK[1], { low: 1 });
    for (const [out, every] of ROWS) for (let i = 0; i < n; i += every) for (const s of [3, 4]) {
      track.at(i);
      const [a, b] = beside(i, V[s] + Math.sign(V[s]) * out), level = V[2] + V[6] * V[s];
      if (out < 0) { add(a, b, level - SUNK[0], { low: 1 }); continue; }
      if (findRoad(a, b).away < (out < 1 ? -0.2 : out * 0.85) || findPit(a, b).away < Math.min(out, 2) || crowded(a, b, Math.min(out * 0.8 + 0.6, 6))) continue;
      add(a, b, out < 1 ? level - 0.025 : ground(a, b));
    }
    for (const [out] of ROWS.slice(0, 3)) for (let i = 0; i < pit.length; i++) for (const s of [-1, 1]) {
      const [a, b] = pitBeside(i, s * (PIT + out)), road = findRoad(a, b).away;
      if (road < (out < 0 ? 0.3 : Math.min(out, 1)) || findPit(a, b).away < out - 0.3 || (out > 0 && crowded(a, b, out * 0.8 + 0.6))) continue;
      add(a, b, out < 0 ? pitHeight[i] - SUNK[0] : out < 1 ? pitHeight[i] - 0.025 : ground(a, b), { low: +(out < 0) });
    }
    for (const { shore, level } of lakes) shore.forEach(([a, b], i) => {
      const [c, d] = shore[(i + 1) % shore.length], far = Math.hypot(c - a, d - b), parts = Math.ceil(far / 7);
      // The file goes round clockwise or not: find which way is in.
      const s = within(shore, (a + c) / 2 - (d - b) / far * 0.3, (b + d) / 2 + (c - a) / far * 0.3) ? 1 : -1;
      for (let p = 0; p < parts; p++) {
        const u = a + (c - a) * p / parts, v = b + (d - b) * p / parts, ix = -(d - b) / far * s * 0.7, iy = (c - a) / far * s * 0.7;
        if (!crowded(u - ix, v - iy, 0.5)) add(u - ix, v - iy, level + 0.5);
        if (!crowded(u, v, 0.5)) add(u, v, level, { water: 1 });
      }
    });
    await breathe();
    const wetAt = (a, b) => lakes.find(l => within(l.shore, a, b));
    for (let r = 1; r < count[1]; r++) for (let i = 1; i < count[0]; i++) {
      const c = r % 4 < 2 ? i : count[0] - i, a = land.x + c * gap[0], b = land.y + r * gap[1], { away } = findRoad(a, b);
      if (away < ROWS.at(-1)[0] + 5 || findPit(a, b).away < 8 || crowded(a, b, 5)) continue;
      const lake = wetAt(a, b);
      add(a, b, lake ? lake.level : raw(a, b), { water: +!!lake });
    }

    await breathe();
    // Visit points square by square so that the next triangle is always close by.
    const m = x.length, order = Array.from(x, (_, i) => i), rank = i => { const c = Math.floor((x[i] - land.x) / 50), r = Math.floor((y[i] - land.y) / 50); return r * 100 + (r % 2 ? 99 - c : c); };
    const ranks = order.map(rank);
    order.sort((a, b) => ranks[a] - ranks[b]);
    // A hair of disorder avoids points in perfect rows, and a slightly round outline keeps the rim whole.
    const middle = [land.x + size[0] / 2, land.y + size[1] / 2], nudge = (v, i, c) => i < rim0 ? v + (v - middle[c]) * 1e-3 * (1 - (((c ? x : y)[i] - middle[1 - c]) / size[1 - c]) ** 2) : v + ((i * 7919 + c * 31) % 101 - 50) * 2e-4;
    const index = triangles(order.map(i => nudge(x[i], i, 0)), order.map(i => nudge(y[i], i, 1))).map(i => order[i]);

    await breathe();
    const normal = new Float32Array(3 * m);
    for (let t = 0; t < index.length; t += 3) {
      const [a, b, c] = [index[t], index[t + 1], index[t + 2]];
      if (sunk[a] || sunk[b] || sunk[c]) continue; // the land dives under the road: that must not tilt the light on the verge
      const ux = x[b] - x[a], uy = y[b] - y[a], uh = h[b] - h[a], vx = x[c] - x[a], vy = y[c] - y[a], vh = h[c] - h[a];
      for (const i of [a, b, c]) { normal[3 * i] += uy * vh - uh * vy; normal[3 * i + 1] += ux * vy - uy * vx; normal[3 * i + 2] -= uh * vx - ux * vh; }
    }
    const position = [], list = [];
    for (let i = 0; i < m; i++) {
      position.push(x[i], h[i], -y[i]);
      const long = Math.hypot(normal[3 * i], normal[3 * i + 1], normal[3 * i + 2]);
      list.push(...long ? [normal[3 * i] / long, normal[3 * i + 1] / long, normal[3 * i + 2] / long] : [0, 1, 0]);
    }
    const bottom = Math.min(...h) - THICK;
    rim.forEach((a, i) => {
      const b = rim[(i + 1) % rim.length], dx = x[b] - x[a], dy = y[b] - y[a], far = Math.hypot(dx, dy), v = position.length / 3;
      for (const p of [a, b]) for (const level of [h[p], bottom]) { position.push(x[p], level, -y[p]); list.push(dy / far, 0, dx / far); wet.push(0); }
      index.push(v, v + 1, v + 2, v + 2, v + 1, v + 3);
    });
    return [geometry({ position: [position, 3], normal: [list, 3], lake: [wet, 1] }, index), bottom, Math.max(...h)];
  }

  function buildHouses(list) {
    const position = [], normal = [], shade = [], index = [];
    for (const b of list) {
      const ring = corners(b), heights = ring.map(([x, y]) => ground(x, y)), base = Math.min(...heights) - 0.4, tall = b[0] / 10, level = heights.reduce((s, v) => s + v, 0) / ring.length;
      // A flat roof, unless the building is so long that the slope would bury one end: then the roof follows the ground.
      const long = Math.max(...heights) - Math.min(...heights) > tall / 2, tops = heights.map(h => (long ? h : level) + tall);
      ring.forEach(([x, y], i) => {
        const [c, d] = ring[(i + 1) % ring.length], far = Math.hypot(c - x, d - y) || 1, v = position.length / 3;
        position.push(x, base, -y, c, base, -d, c, tops[(i + 1) % ring.length], -d, x, tops[i], -y);
        for (let j = 0; j < 4; j++) { normal.push((d - y) / far, 0, (c - x) / far); shade.push(j < 2 ? 0.62 : 0.95); }
        index.push(v, v + 1, v + 2, v, v + 2, v + 3);
      });
      const v = position.length / 3;
      for (const [i, [x, y]] of ring.entries()) { position.push(x, tops[i], -y); normal.push(0, 1, 0); shade.push(1); }
      for (const i of roof(ring)) index.push(v + i);
    }
    return geometry({ position: [position, 3], normal: [normal, 3], shade: [shade, 1] }, index);
  }

  const paints = new Float32Array(4 * n), picture = new DataTexture(paints, n, 1, RGBA, FLOAT), uniforms = { paints: { value: picture }, painted: { value: 0 }, grit: { value: grit() }, wet: { value: 0 }, photo: { value: null }, frame: { value: walls.picture } };
  if (photo) uniforms.photo.value = fromAbove(photo.data, photo.wide);
  picture.needsUpdate = true;
  // The same stones at two sizes, so the repeat never shows.
  const STONES = `uniform sampler2D grit; uniform float wet;
vec3 stones(vec2 p) {
  return (0.6 * texture2D(grit, p / 0.9).rgb + 0.4 * texture2D(grit, p.yx / 5.3).rgb) * 2.0 - 1.0;
}`;
  const roadLook = concrete(TONES.road, { solid: true, more: { envMap: sky, envMapIntensity: 0.55, roughness: 0.9, metalness: 0 },
    bump: 'normal = normalize(normal + mat3(viewMatrix) * vec3(stone.x, 0.0, stone.y) * mix(0.55, 0.05, wet));', // water fills the gaps between the stones
    wear: 'roughnessFactor = mix(0.9 - 0.12 * stone.z, clamp(0.36 + 0.24 * rough(vAt.xz, 0.21) + 0.2 * rough(vAt.xz, 0.9) + 0.08 * stone.z, 0.12, 0.6), wet) + 0.05 * white;',
    uniforms, attributes: 'attribute vec2 across; attribute vec3 edges;', varyings: 'varying vec2 vAcross; varying vec3 vEdges;', vertex: 'vAcross = across; vEdges = edges;',
    head: STONES + 'uniform highp sampler2D paints; uniform float painted;\nvec3 paintAt(int i) { return texelFetch(paints, ivec2(i, 0), 0).rgb; }',
    colour: `
float dot1 = fwidth(vAcross.y), dot2 = fwidth(vAcross.x) * ${STEP}.0, edge = min(vEdges.y - vAcross.y, vAcross.y - vEdges.x);
vec3 stone = stones(vAt.xz);
diffuseColor.rgb *= (1.0 + mix(0.6, 0.25, wet) * stone.z + 0.16 * rough(vAt.xz, 0.3) + 0.08 * rough(vAt.xz, 1.3)) * mix(1.0, 0.42, wet);
if (painted > 0.0 && vAcross.x >= 0.0) {
  float half1 = max(0.6, dot1 * 1.3), on = clamp((half1 - abs(vAcross.y - vEdges.z)) / max(dot1, 0.02) + 0.5, 0.0, 1.0);
  int i = int(vAcross.x);
  diffuseColor.rgb = mix(diffuseColor.rgb, mix(paintAt(i % ${n}), paintAt((i + 1) % ${n}), fract(vAcross.x)), on * painted);
}
float white = edge < 0.0 ? 0.0 : clamp((${WHITE} - edge) / max(dot1, 0.01) + 0.5, 0.0, 1.0) * clamp(1.6 * ${WHITE} / dot1, 0.25, 1.0);
float line = abs(vAcross.x - ${circuit.start.toFixed(2)}) * ${STEP}.0;
white = max(white, edge < 0.0 ? 0.0 : clamp((max(0.3, dot2 * 0.8) - line) / max(dot2, 0.01) + 0.5, 0.0, 1.0));
diffuseColor.rgb = mix(diffuseColor.rgb, vec3(0.82, 0.85, 0.8), white);`,
  });
  const landLook = concrete(TONES.land, {
    uniforms, attributes: 'attribute float lake;', varyings: 'varying float vWet;', vertex: 'vWet = lake;',
    // Lines one or two dots wide at any distance, gone where they would run together.
    head: 'uniform sampler2D photo; uniform sampler2D grit; uniform vec4 frame; uniform float wet;\nfloat contour(float h, float every, float wide) { float w = max(fwidth(h) / every, 1e-5), f = abs(fract(h / every - 0.5) - 0.5) / w; return clamp(wide - f, 0.0, 1.0) * (1.0 - smoothstep(0.1, 0.32, w)); }',
    colour: `
vec2 spot = vec2((vAt.x - frame.x) / frame.z, 1.0 - (-vAt.z - frame.y) / frame.w);
float real = ${photo ? '1.0' : '0.0'} * step(0.0, spot.x) * step(spot.x, 1.0) * step(0.0, spot.y) * step(spot.y, 1.0);
vec3 seen = texture2D(photo, spot).rgb;
real *= step(0.02, seen.g); // nothing on the ground is pure black, so black means the picture is missing
seen *= seen * (seen * 0.3053 + 0.6822) + 0.0125; // from the file's colours to light
float own = clamp(distance(seen, diffuseColor.rgb) * 14.0, 0.0, 1.0);
diffuseColor.rgb = mix(diffuseColor.rgb, seen, real);
float lines = (1.0 - own) * max(0.34 * contour(vAt.y, 2.0, 1.0), 0.55 * contour(vAt.y, 10.0, 1.35)) * (1.0 - vWet);
float blades = texture2D(grit, vAt.xz / 2.3).b + 0.7 * texture2D(grit, vAt.zx / 11.0).b - 0.72;
diffuseColor.rgb *= (1.0 + 1.1 * blades + 0.35 * rough(vAt.xz, 9.0) + 0.16 * rough(vAt.xz, 0.9)) * (1.0 - lines) * mix(1.0, 0.72, wet);
diffuseColor.rgb = mix(diffuseColor.rgb, vec3(0.055, 0.07, 0.078), smoothstep(0.3, 0.7, vWet));`,
  });
  landLook.polygonOffset = true;
  landLook.polygonOffsetFactor = landLook.polygonOffsetUnits = 1;
  const houseLook = concrete(TONES.building, { attributes: 'attribute float shade;', varyings: 'varying float vShade;', vertex: 'vShade = shade;', colour: 'diffuseColor.rgb *= vShade;' });

  const kerbLook = concrete('#ffffff', { solid: true, uniforms, more: { envMap: sky, envMapIntensity: 0.5, roughness: 0.6, metalness: 0 }, attributes: 'attribute vec3 tint;', varyings: 'varying vec3 vTint;', vertex: 'vTint = tint;', head: STONES,
    colour: 'vec3 stone = stones(vAt.xz);\ndiffuseColor.rgb = vTint * (1.0 + 0.3 * stone.z + 0.3 * rough(vAt.xz, 1.1)) * mix(1.0, 0.7, wet);', bump: 'normal = normalize(normal + mat3(viewMatrix) * vec3(stone.x, 0.0, stone.y) * 0.3);', wear: 'roughnessFactor = mix(0.62, 0.2, wet);' });
  const group = new Group(), road = buildRoad();
  await breathe();
  const [landShape, bottom, top] = await buildLand();
  await breathe();
  const close = buildHouses(land.close);
  await breathe();
  const parts = { land: new Mesh(landShape, landLook), road: new Mesh(road, roadLook), close: new Mesh(close, houseLook), far: new Mesh(buildHouses(land.far), houseLook) };
  for (const [name, mesh] of Object.entries(parts)) { mesh.name = name; mesh.receiveShadow = true; mesh.matrixAutoUpdate = false; group.add(mesh); }
  const kerbs = new Mesh(buildKerbs(), kerbLook), rails = new Mesh(buildWalls(), houseLook), trees = buildTrees(), trunks = buildTrunks();
  kerbs.name = 'kerbs'; kerbs.receiveShadow = true; trees.name = 'trees'; trunks.name = 'trunks';
  rails.name = 'walls'; rails.receiveShadow = true;
  for (const mesh of [kerbs, rails, trees, trunks]) { mesh.matrixAutoUpdate = false; group.add(mesh); }
  // Only cars throw shadows here. The shadow picture covers a few metres round the car, so a building's shadow would be cut off in a straight line that moves along with it.

  // Where a car sits: on the road, `left` of its middle, facing along (ax, ay).
  const write = (x, y, left, ax, ay, drift, out) => {
    const rise = S[2] + S[6] * left + V[6] * drift;
    out.position.set(x, V[2] + V[6] * left, -y);
    out.forward.set(ax, rise, -ay).normalize();
    out.up.set(...upright(ax, ay, rise, V[6]));
    out.forward.addScaledVector(out.up, -out.forward.dot(out.up)).normalize();
    return out;
  };
  const world = {
    group, land: parts.land, credit: land.credit,
    size: { width: (cols - 1) * cell, depth: (rows - 1) * cell, low: bottom, high: top, middle: [land.x + (cols - 1) * cell / 2, 0, -(land.y + (rows - 1) * cell / 2)] },
    road(place, left, out) { track.at(wrap(place, n)); const long = Math.hypot(S[0], S[1]); return write(V[0] - S[1] / long * left, V[1] + S[0] / long * left, left, S[0], S[1], 0, out); },
    // The same anywhere on the map, for a car that has left the road: it lies on whatever ground its wheels are on.
    stand(x, y, yaw, out) {
      const c = Math.cos(yaw), s = Math.sin(yaw), h = [[1.8, 0], [-1.8, 0], [0, 0.8], [0, -0.8]].map(([a, b]) => ground(x + a * c - b * s, y + a * s + b * c));
      out.position.set(x, (h[0] + h[1]) / 2, -y); out.forward.set(c, (h[0] - h[1]) / 3.6, -s).normalize();
      const side = (h[2] - h[3]) / 1.6; out.up.set(s * side, 1, c * side); out.up.addScaledVector(out.forward, -out.up.dot(out.forward)).normalize();
      return out;
    },
    // The same on the racing line, facing the way the line goes.
    line(place, out) { track.at(wrap(place, n)); return write(V[7], V[8], V[5], S[7], S[8], S[5], out); },
    ground: (x, z) => ground(x, -z),
    paint(colours) {
      for (let i = 0; i < n; i++) { paints[4 * i] = colours[3 * i]; paints[4 * i + 1] = colours[3 * i + 1]; paints[4 * i + 2] = colours[3 * i + 2]; }
      picture.needsUpdate = true;
      uniforms.painted.value = 1;
    },
    setWet(on) { uniforms.wet.value = on ? 1 : 0; },
    clearPaint() { uniforms.painted.value = 0; },
  };
  let spots;
  Object.defineProperty(world, 'spots', { enumerable: true, get: () => spots ??= findSpots() }); // worked out when first asked for
  return world;

  // Trackside cameras: for each piece of the lap, the spot with the clearest view of the whole piece.
  function findSpots() {
    // How high the buildings stand, on a map of 5 m squares: quick to look up along thousands of sight lines.
    const wide = cols * 2, tops = new Float32Array(wide * rows * 2), spot = (x, y) => Math.floor((y - land.y) / 5) * wide + Math.floor((x - land.x) / 5);
    for (const b of [...land.close, ...land.far]) {
      const ring = corners(b), xs = ring.map(p => p[0]), ys = ring.map(p => p[1]);
      for (let y = Math.min(...ys); y < Math.max(...ys) + 5; y += 5) for (let x = Math.min(...xs); x < Math.max(...xs) + 5; x += 5) {
        const u = Math.min(x, Math.max(...xs)), v = Math.min(y, Math.max(...ys));
        if (ring.length < 5 || within(ring, u, v)) tops[spot(u, v)] = Math.max(tops[spot(u, v)], b[0] / 10 + 0.5);
      }
    }
    for (const [x, y, tall, across] of survey.trees) for (let a = -across / 2; a <= across / 2; a += 40) for (let b = -across / 2; b <= across / 2; b += 40) { const at = spot((x + a) / 10, (y + b) / 10); tops[at] = Math.max(tops[at], tall / 10); }
    const fences = new Float32Array(tops.length); // barriers hide the car too, but a camera may stand close behind one and look over it
    for (const list of walls.barriers) for (let i = 0; i + 5 < list.length; i += 3) {
      const parts = Math.ceil(Math.hypot(list[i + 3] - list[i], list[i + 4] - list[i + 1]) / 20);
      for (let p = 0; p <= parts; p++) { const t = p / parts || 0, at = spot((list[i] + (list[i + 3] - list[i]) * t) / 10, (list[i + 1] + (list[i + 4] - list[i + 1]) * t) / 10); fences[at] = Math.max(fences[at], list[i + 2] / 10, list[i + 5] / 10); }
    }
    const built = (x, y) => [-5, 0, 5].some(a => [-5, 0, 5].some(b => tops[spot(x + a, y + b)]));
    const clear = (a, b, h, c, d, g) => {
      const steps = Math.ceil(Math.hypot(c - a, d - b) / 3);
      for (let i = 1; i < steps; i++) {
        const t = i / steps, x = a + (c - a) * t, y = b + (d - b) * t;
        if (raw(x, y) + Math.max(tops[spot(x, y)], fences[spot(x, y)]) > h + (g - h) * t - 0.2) return false;
      }
      return true;
    };
    const bendAt = i => { const [a, b] = [-4, 4].map(s => { track.at(wrap(i + s, n)); return Math.atan2(S[1], S[0]); }); return Math.atan2(Math.sin(b - a), Math.cos(b - a)) / 40; };
    const marks = pieces();
    const spots = marks.map((from, p) => {
      const to = p + 1 < marks.length ? marks[p + 1] : marks[0] + n, seen = [];
      for (let i = from; i <= to; i += 6) { track.at(wrap(i, n)); seen.push([V[0], V[1], V[2] + 0.8]); }
      let best = { score: -Infinity };
      for (let i = from + 4; i < to + 8; i += 7) for (const side of [-1, 1]) for (const out of [9, 15, 24, 36]) for (const tall of [3, 5]) {
        track.at(wrap(i, n));
        const [x, y] = beside(wrap(i, n), side < 0 ? V[3] - out : V[4] + out), { away } = findRoad(x, y);
        if (away < 8 || findPit(x, y).away < 5 || built(x, y) || lakes.some(l => within(l.shore, x, y))) continue;
        const h = ground(x, y) + tall;
        let score = Math.sign(-bendAt(i)) === side && Math.abs(bendAt(i)) > 0.004 ? 2 : 0; // outside of a corner
        for (const [c, d, g] of seen) {
          const far = Math.hypot(c - x, d - y);
          const open = clear(x, y, h, c, d, g);
          score += (far < 170 ? 10 : far < 260 ? 8 : 5) / seen.length * (open ? 1 : -2);
        }
        score -= out / 40 + (tall - 3) / 6;
        if (score > best.score) best = { score, position: [x, h, -y] };
      }
      return { position: best.position, from, to };
    });
    // Hand over from one camera to the next where the two together see most.
    const sees = (spot, i) => { track.at(wrap(i, n)); return clear(spot.position[0], -spot.position[2], spot.position[1], V[0], V[1], V[2] + 0.8); };
    spots.forEach((a, p) => {
      const b = spots[(p + 1) % PIECES], lap = p + 1 < PIECES ? 0 : n, tries = Array.from({ length: 13 }, (_, i) => a.to + (i - 6) * 6);
      const open = tries.map(i => [sees(a, i), sees(b, i)]);
      let best = -Infinity, at = a.to;
      tries.forEach((place, i) => {
        const total = open.reduce((s, [x, y], j) => s + (j < i ? x : y), 0) - Math.abs(i - 6) / 100;
        if (total > best) { best = total; at = place; }
      });
      a.to = at;
      b.from = at - lap;
    });
    return spots;
  }
  function pieces() { return Array.from({ length: PIECES }, (_, i) => Math.round(SHIFT + i * n / PIECES)); }
}
