// A slice of the front wing over a rolling road, with the air round it. Every line, every packet of air and the pressure behind them come from the sums in air.js.
// One unit is one metre and the wing is 1 m from front to back. The air goes towards +x, the road is y = 0 and the slice runs along z.
import { BoxGeometry, BufferAttribute, BufferGeometry, Color, DynamicDrawUsage, Group, InstancedMesh, Matrix4, Mesh, MeshBasicMaterial, MeshLambertMaterial, SphereGeometry } from '../assets/three/three.min.js';
import { air, streamlines } from './air.js';

const SPAN = 0.5, MIDDLE = 0.5, FROM = -1.6, END = 3, LINES = 20;
// Where each line starts: close together near the road, further apart up high, and the same for every set-up so that they can be compared.
const STARTS = Array.from({ length: LINES }, (_, i) => [FROM, 0.025 + 0.042 * i + 0.0012 * i * i]);
const SLICES = [SPAN / 2 + 0.012], KEPT = 84, SIDES = 4, THIN = 0.0028;
const TICK = 0.02, TABLE = 400, EVERY = 0.4, PACKETS = Math.ceil(TICK * TABLE / EVERY), PACE = 0.9, FAT = 0.0095;  // PACE: wing lengths of road a second, so slow motion
const SLAB = 0.23, WIDE = 0.9, DEEP = 0.07, ROLLER = 0.16, LEFT = -2.1, RIGHT = 2.5;

// The colour of a pressure coefficient: 0 is the pressure of still air far away, 1 is where the air is brought to a stop, and below 0 it sucks.
export const pressureScale = [[1, '#f2f3ef'], [0, '#3a4144'], [-3, '#3d4dff']];
const stops = pressureScale.map(([at, colour]) => [at, new Color(colour)]), pale = new Color('#dfe2dd'), grey = new Color('#8d9493');
function shade(cp, out, k) {
  const i = cp > 0 ? 0 : 1, from = stops[i][1], to = stops[i + 1][1], t = Math.min(1, Math.max(0, (cp - stops[i][0]) / (stops[i + 1][0] - stops[i][0])));
  out[k] = from.r + (to.r - from.r) * t; out[k + 1] = from.g + (to.g - from.g) * t; out[k + 2] = from.b + (to.b - from.b) * t;
}
// The sheet behind the wing that shows the pressure. Its squares are small by the wing, where the pressure changes fast, and larger further off.
const spaced = (from, to, count, close, at) => { const wide = v => Math.sinh(v) * close, back = v => Math.asinh(v / close), a = back(from - at), b = back(to - at); return Array.from({ length: count + 1 }, (_, i) => at + wide(a + (b - a) * i / count)); };
const SHEET = { x: spaced(LEFT + MIDDLE, RIGHT + MIDDLE, 120, 0.5, 0.35), y: spaced(0.002, 1.55, 64, 0.3, 0.2) };
function makeSheet() {
  const { x, y } = SHEET, g = new BufferGeometry(), place = [], index = [];
  for (const b of y) for (const a of x) place.push(a - MIDDLE, b, 0);
  for (let j = 0; j < y.length - 1; j++) for (let i = 0; i < x.length - 1; i++) { const a = j * x.length + i; index.push(a, a + 1, a + x.length, a + 1, a + x.length + 1, a + x.length); }
  g.setIndex(index); g.setAttribute('position', new BufferAttribute(new Float32Array(place), 3)); g.setAttribute('color', changing(x.length * y.length));
  const sheet = new Mesh(g, new MeshBasicMaterial({ vertexColors: true, toneMapped: false })); sheet.position.z = -SPAN / 2; sheet.frustumCulled = false;
  return sheet;
}

const changing = (size, per = 3) => { const a = new BufferAttribute(new Float32Array(size * per), per); a.setUsage(DynamicDrawUsage); return a; };

// The skin and the two cut ends. The section always has the same number of points, so only their places change.
function makeWing(points) {
  const n = points.length, half = (n - 1) / 2, geometry = new BufferGeometry(), index = [];
  for (let i = 0; i < n - 1; i++) index.push(i, i + 1, i + n, i + 1, i + n + 1, i + n);
  for (const [end, flip] of [[2 * n, false], [3 * n, true]]) for (let i = 0; i < half; i++) {
    const a = end + i, b = end + i + 1, c = end + n - 1 - i, d = end + n - 2 - i;
    index.push(...(flip ? [a, b, c, b, d, c] : [a, c, b, b, c, d]));
  }
  geometry.setIndex(index); geometry.setAttribute('position', changing(4 * n)); geometry.setAttribute('normal', changing(4 * n));
  return geometry;
}
function shapeWing(geometry, { points, surface }) {
  const n = points.length, place = geometry.attributes.position, normal = geometry.attributes.normal;
  points.forEach(([x, y], i) => {
    const a = surface[Math.max(i - 1, 0)], b = surface[Math.min(i, n - 2)], long = Math.hypot(a.nx + b.nx, a.ny + b.ny);
    for (let k = 0; k < 4; k++) {
      place.setXYZ(i + k * n, x - MIDDLE, y, k % 2 ? -SPAN / 2 : SPAN / 2);
      if (k < 2) normal.setXYZ(i + k * n, (a.nx + b.nx) / long, (a.ny + b.ny) / long, 0);
      else normal.setXYZ(i + k * n, 0, 0, k === 2 ? 1 : -1);
    }
  });
  place.needsUpdate = normal.needsUpdate = true;
}

function makeLines() {
  const geometry = new BufferGeometry(), index = [];
  for (let line = 0; line < LINES; line++) for (let i = 0; i < KEPT - 1; i++) for (let s = 0; s < SIDES; s++) {
    const a = (line * KEPT + i) * SIDES + s, b = (line * KEPT + i) * SIDES + (s + 1) % SIDES;
    index.push(a, b, a + SIDES, b, b + SIDES, a + SIDES);
  }
  geometry.setIndex(index);
  geometry.setAttribute('position', changing(LINES * KEPT * SIDES));
  return geometry;
}

// Slabs on a loop round two rollers.
function makeRoad() {
  const count = Math.round(2 * (RIGHT - LEFT + Math.PI * ROLLER) / SLAB), road = new InstancedMesh(new BoxGeometry(1, DEEP, WIDE), new MeshLambertMaterial(), count), tone = new Color();
  for (let i = 0; i < count; i++) road.setColorAt(i, tone.set('#666c6d').multiplyScalar(0.94 + 0.12 * (i * 0.618 % 1)));
  road.instanceMatrix.setUsage(DynamicDrawUsage); road.receiveShadow = true; road.frustumCulled = false;
  const straight = RIGHT - LEFT, bend = Math.PI * ROLLER, loop = 2 * (straight + bend), long = loop / count, out = road.instanceMatrix.array;
  out.fill(0);
  return { road, move(gone) {
    for (let i = 0; i < count; i++) {
      let s = (i * long + gone) % loop, x, y, turn;
      if (s < straight) { x = LEFT + s; y = 0; turn = 0; }
      else if ((s -= straight) < bend) { turn = s / ROLLER; x = RIGHT + ROLLER * Math.sin(turn); y = ROLLER * (Math.cos(turn) - 1); }
      else if ((s -= bend) < straight) { x = RIGHT - s; y = -2 * ROLLER; turn = Math.PI; }
      else { turn = Math.PI + (s - straight) / ROLLER; x = LEFT + ROLLER * Math.sin(turn); y = ROLLER * (Math.cos(turn) - 1); }
      const c = Math.cos(turn), d = -Math.sin(turn), k = 16 * i, wide = long - 0.012;
      out[k] = c * wide; out[k + 1] = d * wide; out[k + 4] = -d; out[k + 5] = c; out[k + 10] = 1; out[k + 15] = 1;
      out[k + 12] = x + d * DEEP / 2; out[k + 13] = y - c * DEEP / 2;  // the outer face, not the middle, runs along the loop
    }
    road.instanceMatrix.needsUpdate = true;
  } };
}

export function buildTunnel() {
  const group = new Group(), { road, move } = makeRoad();
  const wingMaterial = new MeshLambertMaterial({ color: '#c9cdc9' });
  const lines = new InstancedMesh(makeLines(), new MeshBasicMaterial({ color: pale }), SLICES.length);
  const packets = new InstancedMesh(new SphereGeometry(1, 7, 5), new MeshBasicMaterial(), LINES * PACKETS * SLICES.length);
  packets.instanceMatrix.setUsage(DynamicDrawUsage);
  SLICES.forEach((z, i) => lines.setMatrixAt(i, new Matrix4().makeTranslation(0, 0, z)));
  lines.frustumCulled = packets.frustumCulled = false;
  let solid = null, gone = 0;
  // Where the air of each line is at each tick of time, so that a frame only has to look it up.
  const way = new Float32Array(LINES * TABLE * 2), lasts = new Float32Array(LINES);
  const bed = new Mesh(new BoxGeometry(RIGHT - LEFT, 2 * ROLLER - 2 * DEEP - 0.02, WIDE - 0.1), new MeshLambertMaterial({ color: '#25292b' }));
  bed.position.set((LEFT + RIGHT) / 2, -ROLLER, 0);
  const sheet = makeSheet();
  group.add(sheet, road, bed, lines, packets);

  function place() {
    const at = packets.instanceMatrix.array, first = gone % EVERY;
    let count = 0;
    for (let line = 0; line < LINES; line++) for (let time = first; time < lasts[line]; time += EVERY) {
      const t = time / TICK, i = Math.floor(t), part = t - i, k = 2 * (line * TABLE + i);
      const dx = way[k + 2] - way[k], dy = way[k + 3] - way[k + 1], step = Math.hypot(dx, dy), speed = step / TICK, long = 0.012 + 0.016 * speed, c = dx / step, s = dy / step;
      for (let z = 0; z < SLICES.length; z++, count++) {
        const m = 16 * count;
        at[m] = c * long; at[m + 1] = s * long; at[m + 4] = -s * FAT; at[m + 5] = c * FAT; at[m + 10] = FAT; at[m + 15] = 1;
        at[m + 12] = way[k] + dx * part; at[m + 13] = way[k + 1] + dy * part; at[m + 14] = SLICES[z];
      }
    }
    packets.count = count; packets.instanceMatrix.needsUpdate = true;
  }

  // Draws the wing and the air for what wing() in docs/aero-setup/engine.js returned. The set-up is already in that answer.
  function set(setup, answer) {
    if (!solid) { solid = new Mesh(makeWing(answer.points), wingMaterial); solid.castShadow = solid.receiveShadow = true; solid.frustumCulled = false; group.add(solid); }
    shapeWing(solid.geometry, answer);
    const flow = air(answer), drawn = streamlines(flow, STARTS, { end: END }), spot = lines.geometry.attributes.position, tint = sheet.geometry.attributes.color, v = [0, 0, 0];
    sheet.visible = answer.settles; lines.material.color.copy(answer.settles ? pale : grey);
    if (answer.settles) { SHEET.y.forEach((y, j) => SHEET.x.forEach((x, i) => { flow(x, y, v); shade(1 - v[0] * v[0] - v[1] * v[1], tint.array, 3 * (j * SHEET.x.length + i)); })); tint.needsUpdate = true; }
    drawn.forEach(({ points, time }, line) => {
      const last = time.length - 1, mix = (list, i, part, per = 1, k = 0) => list[per * i + k] + (list[per * Math.min(i + 1, last) + k] - list[per * i + k]) * part;
      for (let j = 0; j < KEPT; j++) {
        const t = j / (KEPT - 1) * last, i = Math.min(Math.floor(t), last - 1), part = t - i, x = mix(points, i, part, 2) - MIDDLE, y = mix(points, i, part, 2, 1);
        const dx = points[2 * i + 2] - points[2 * i], dy = points[2 * i + 3] - points[2 * i + 1], long = Math.hypot(dx, dy);
        for (let s = 0; s < SIDES; s++) {
          const k = (line * KEPT + j) * SIDES + s, a = (s + 0.5) / SIDES * 2 * Math.PI, up = THIN * Math.sin(a);
          spot.setXYZ(k, x - dy / long * up, y + dx / long * up, THIN * Math.cos(a));
        }
      }
      const until = Math.min(time[last], (TABLE - 1) * TICK);
      for (let j = 0, i = 0; j < TABLE; j++) {
        const when = Math.min(j * TICK, time[last]);
        while (i < last - 1 && time[i + 1] < when) i++;
        const part = (when - time[i]) / (time[i + 1] - time[i]), k = 2 * (line * TABLE + j);
        way[k] = mix(points, i, part, 2) - MIDDLE; way[k + 1] = mix(points, i, part, 2, 1);
      }
      lasts[line] = until - TICK;
    });
    spot.needsUpdate = true;
    packets.visible = answer.settles;
    place();
  }

  function step(seconds) {
    gone = (gone + Math.min(seconds, 0.1) * PACE) % 1e4;
    move(gone);
    if (packets.visible) place();
  }

  // Nearly square on, as a slice is drawn on paper. A wide canvas sees the air come and go, and a narrow one moves in on the wing.
  function camera(aspect) {
    const fov = 20, wide = aspect > 1, tall = Math.min(1.45, (wide ? 3.9 : 1.75) / aspect), far = tall / (2 * Math.tan(fov * Math.PI / 360)) + SPAN / 2, target = [wide ? 0.12 : 0.02, tall / 2 - 0.14, 0];
    return { fov, target, position: [target[0], target[1] + far * 0.05, far] };
  }
  move(0);
  return { group, set, step, camera };
}
