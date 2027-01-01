// A slice of the front wing over a rolling road, with the air round it. Every line and every packet of air comes from the sums in air.js.
// One unit is one metre and the wing is 1 m from front to back. The air goes towards +x, the road is y = 0 and the slice runs along z.
import { BoxGeometry, BufferAttribute, BufferGeometry, Color, DynamicDrawUsage, Group, InstancedMesh, Matrix4, Mesh, MeshBasicMaterial, MeshLambertMaterial, SphereGeometry } from '../assets/three/three.min.js';
import { air, streamlines } from './air.js';

const SPAN = 1.3, MIDDLE = 0.5, FROM = -1.6, END = 3, LINES = 17;
// Where each line starts: close together near the road, further apart up high, and the same for every set-up so that they can be compared.
const STARTS = Array.from({ length: LINES }, (_, i) => [FROM, 0.025 + 0.042 * i + 0.0012 * i * i]);
const SLICES = [SPAN / 2 + 0.012, -SPAN / 6], KEPT = 84, SIDES = 4, THIN = 0.0036;
const TICK = 0.02, TABLE = 400, EVERY = 0.4, PACKETS = Math.ceil(TICK * TABLE / EVERY), PACE = 0.9, FAT = 0.0095;  // PACE: wing lengths of road a second, so slow motion
const SLAB = 0.23, WIDE = 2, DEEP = 0.07, ROLLER = 0.16, LEFT = -2.1, RIGHT = 2.5;

// The colour of a speed, as a share of the car's own speed.
export const speedScale = [[0.5, '#596064'], [1, '#e2e4de'], [1.8, '#3d4dff']];
const stops = speedScale.map(([at, colour]) => [at, new Color(colour)]), grey = new Color('#8d9493');
function shade(speed, out, k) {
  const i = speed < 1 ? 0 : 1, from = stops[i][1], to = stops[i + 1][1], t = Math.min(1, Math.max(0, (speed - stops[i][0]) / (stops[i + 1][0] - stops[i][0])));
  out[k] = from.r + (to.r - from.r) * t; out[k + 1] = from.g + (to.g - from.g) * t; out[k + 2] = from.b + (to.b - from.b) * t;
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
  geometry.setAttribute('position', changing(LINES * KEPT * SIDES)); geometry.setAttribute('color', changing(LINES * KEPT * SIDES));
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
  const wingMaterial = new MeshLambertMaterial({ color: '#3d4dff' });
  const lines = new InstancedMesh(makeLines(), new MeshBasicMaterial({ vertexColors: true }), SLICES.length);
  const packets = new InstancedMesh(new SphereGeometry(1, 7, 5), new MeshBasicMaterial(), LINES * PACKETS * SLICES.length);
  packets.setColorAt(0, grey); packets.instanceColor.setUsage(DynamicDrawUsage); packets.instanceMatrix.setUsage(DynamicDrawUsage);
  SLICES.forEach((z, i) => lines.setMatrixAt(i, new Matrix4().makeTranslation(0, 0, z)));
  lines.frustumCulled = packets.frustumCulled = false;
  let solid = null, gone = 0;
  // Where the air of each line is at each tick of time, so that a frame only has to look it up.
  const way = new Float32Array(LINES * TABLE * 2), lasts = new Float32Array(LINES);
  const bed = new Mesh(new BoxGeometry(RIGHT - LEFT, 2 * ROLLER - 2 * DEEP - 0.02, WIDE - 0.1), new MeshLambertMaterial({ color: '#25292b' }));
  bed.position.set((LEFT + RIGHT) / 2, -ROLLER, 0);
  group.add(road, bed, lines, packets);

  function place() {
    const at = packets.instanceMatrix.array, colour = packets.instanceColor.array, first = gone % EVERY;
    let count = 0;
    for (let line = 0; line < LINES; line++) for (let time = first; time < lasts[line]; time += EVERY) {
      const t = time / TICK, i = Math.floor(t), part = t - i, k = 2 * (line * TABLE + i);
      const dx = way[k + 2] - way[k], dy = way[k + 3] - way[k + 1], step = Math.hypot(dx, dy), speed = step / TICK, long = 0.012 + 0.016 * speed, c = dx / step, s = dy / step;
      for (let z = 0; z < SLICES.length; z++, count++) {
        const m = 16 * count;
        at[m] = c * long; at[m + 1] = s * long; at[m + 4] = -s * FAT; at[m + 5] = c * FAT; at[m + 10] = FAT; at[m + 15] = 1;
        at[m + 12] = way[k] + dx * part; at[m + 13] = way[k + 1] + dy * part; at[m + 14] = SLICES[z];
        shade(speed, colour, 3 * count);
      }
    }
    packets.count = count; packets.instanceMatrix.needsUpdate = packets.instanceColor.needsUpdate = true;
  }

  // Draws the wing and the air for what wing() in docs/aero-setup/engine.js returned. The set-up is already in that answer.
  function set(setup, answer) {
    if (!solid) { solid = new Mesh(makeWing(answer.points), wingMaterial); solid.castShadow = solid.receiveShadow = true; solid.frustumCulled = false; group.add(solid); }
    shapeWing(solid.geometry, answer);
    const drawn = streamlines(air(answer), STARTS, { end: END });
    const spot = lines.geometry.attributes.position, tint = lines.geometry.attributes.color;
    drawn.forEach(({ points, speed, time }, line) => {
      const last = speed.length - 1, mix = (list, i, part, per = 1, k = 0) => list[per * i + k] + (list[per * Math.min(i + 1, last) + k] - list[per * i + k]) * part;
      for (let j = 0; j < KEPT; j++) {
        const t = j / (KEPT - 1) * last, i = Math.min(Math.floor(t), last - 1), part = t - i, x = mix(points, i, part, 2) - MIDDLE, y = mix(points, i, part, 2, 1);
        const dx = points[2 * i + 2] - points[2 * i], dy = points[2 * i + 3] - points[2 * i + 1], long = Math.hypot(dx, dy);
        for (let s = 0; s < SIDES; s++) {
          const k = (line * KEPT + j) * SIDES + s, a = (s + 0.5) / SIDES * 2 * Math.PI, up = THIN * Math.sin(a);
          spot.setXYZ(k, x - dy / long * up, y + dx / long * up, THIN * Math.cos(a));
          if (answer.settles) shade(mix(speed, i, part), tint.array, 3 * k); else tint.setXYZ(k, grey.r, grey.g, grey.b);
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
    spot.needsUpdate = tint.needsUpdate = true;
    packets.visible = answer.settles;
    place();
  }

  function step(seconds) {
    gone = (gone + Math.min(seconds, 0.1) * PACE) % 1e4;
    move(gone);
    if (packets.visible) place();
  }

  // A wide canvas sees the air come and go. A narrow one moves in on the wing.
  function camera(aspect) {
    const fov = 30, wide = aspect > 1, far = Math.max((wide ? 2.5 : 1.5) / aspect, wide ? 1.1 : 1.35) / (2 * Math.tan(fov * Math.PI / 360)) + SPAN / 2, target = [wide ? 0.12 : 0.04, wide ? 0.32 : 0.3, 0];
    return { fov, target, position: [target[0] - far * 0.3, target[1] + far * 0.13, far * 0.945] };
  }
  move(0);
  return { group, set, step, camera };
}
