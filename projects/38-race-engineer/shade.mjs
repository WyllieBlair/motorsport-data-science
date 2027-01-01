// Works out, once and in advance, how much of the sky each point of the car can see (ambient occlusion), and how much the floor under it can.
// The car is looked at from 220 directions spread evenly round it. A point that is hidden from a direction gets no light from it.
// Writes docs/race-engineer/shade.bin: one byte for every vertex of buildCar(), then of buildPieces(), then the floor, FLOOR.cells wide and deep. Takes about 20 seconds.
// Usage: node shade.mjs   (run it again after any change to car.js)
import { writeFileSync } from 'node:fs';
import { MeshBasicMaterial, Vector3 } from '../../docs/assets/three/three.min.js';
import { FLOOR, buildCar, buildPieces, shaded } from '../../docs/race-engineer/car.js';

const LOOKS = 220, SIZE = 720, REACH = 3.3, LIFT = 0.018, BOUNCE = 0.35; // directions, dots and metres across half a picture, metres a point is lifted off its own skin, light that comes back off the ground

function gather(group) {
  group.updateMatrixWorld(true);
  const p = [], n = [], faces = [], spins = [], v = new Vector3();
  for (const mesh of shaded(group)) {
    const { position, normal } = mesh.geometry.attributes, index = mesh.geometry.index, from = p.length / 3;
    if (mesh.userData.way) spins.push([from, position, mesh]);
    for (let i = 0; i < position.count; i++) { p.push(...v.fromBufferAttribute(position, i).applyMatrix4(mesh.matrixWorld)); n.push(...v.fromBufferAttribute(normal, i).transformDirection(mesh.matrixWorld)); }
    for (let i = 0; i < index.count; i++) faces.push(from + index.getX(i));
  }
  return { p: Float32Array.from(p), n: Float32Array.from(n), faces, spins };
}

const ways = Array.from({ length: LOOKS }, (_, i) => { const y = 1 - 2 * (i + 0.5) / LOOKS, r = Math.sqrt(1 - y * y), a = i * Math.PI * (3 - Math.sqrt(5)); return [r * Math.cos(a), y, r * Math.sin(a)]; });

function bake({ p, n, faces, spins }, extra) { // `extra` are points on the floor, looking straight up
  const count = p.length / 3, lit = new Float64Array(count), all = new Float64Array(count), floor = new Float64Array(extra.length), sky = new Float64Array(extra.length), depth = new Float32Array(SIZE * SIZE), q = new Float32Array(count * 3);
  for (const d of ways) {
    const a = Math.abs(d[1]) > 0.9 ? [1, 0, 0] : [0, 1, 0], u = norm(cross(a, d)), w = cross(d, u), dot = (k, x, y, z) => k[0] * x + k[1] * y + k[2] * z, at = v => (v / REACH + 1) * SIZE / 2;
    for (let i = 0; i < count; i++) { const [x, y, z] = [p[3 * i], p[3 * i + 1], p[3 * i + 2]]; q[3 * i] = at(dot(u, x, y, z)); q[3 * i + 1] = at(dot(w, x, y, z)); q[3 * i + 2] = dot(d, x, y, z); }
    depth.fill(-1e9);
    for (let f = 0; f < faces.length; f += 3) {
      const [i, j, k] = [3 * faces[f], 3 * faces[f + 1], 3 * faces[f + 2]], ax = q[i], ay = q[i + 1], bx = q[j], by = q[j + 1], cx = q[k], cy = q[k + 1], area = (bx - ax) * (cy - ay) - (by - ay) * (cx - ax);
      if (Math.abs(area) < 1e-6) continue;
      const x1 = Math.min(SIZE - 1, Math.floor(Math.max(ax, bx, cx))), y1 = Math.min(SIZE - 1, Math.floor(Math.max(ay, by, cy)));
      for (let y = Math.max(0, Math.floor(Math.min(ay, by, cy))); y <= y1; y++) for (let x = Math.max(0, Math.floor(Math.min(ax, bx, cx))); x <= x1; x++) {
        const px = x + 0.5, py = y + 0.5, s = ((bx - px) * (cy - py) - (by - py) * (cx - px)) / area, t = ((cx - px) * (ay - py) - (cy - py) * (ax - px)) / area, r = 1 - s - t;
        if (s < 0 || t < 0 || r < 0) continue;
        const z = s * q[i + 2] + t * q[j + 2] + r * q[k + 2], o = y * SIZE + x;
        if (z > depth[o]) depth[o] = z;
      }
    }
    const open = (x, y, z) => { const a = Math.floor(at(dot(u, x, y, z))), b = Math.floor(at(dot(w, x, y, z))); return a < 0 || b < 0 || a >= SIZE || b >= SIZE || depth[b * SIZE + a] <= dot(d, x, y, z) + 0.008; };
    for (let i = 0; i < count; i++) {
      const face = dot(d, n[3 * i], n[3 * i + 1], n[3 * i + 2]);
      if (face <= 0) continue;
      all[i] += face;
      if (open(p[3 * i] + n[3 * i] * LIFT, p[3 * i + 1] + n[3 * i + 1] * LIFT, p[3 * i + 2] + n[3 * i + 2] * LIFT)) lit[i] += face * (d[1] > 0 ? 1 : BOUNCE);
    }
    if (d[1] > 0) extra.forEach(([x, z], i) => { sky[i] += d[1]; if (open(x, 0.001, z)) floor[i] += d[1]; });
  }
  const share = i => { const up = n[3 * i + 1], free = (1 + up) / 2 + BOUNCE * (1 - up) / 2; return all[i] ? Math.min(1, lit[i] / all[i] / free) : 1; };
  for (const [from, position] of spins) { // a wheel turns, so each ring of it takes the same shade all the way round
    const rings = new Map();
    for (let i = 0; i < position.count; i++) { const key = `${Math.round(Math.hypot(position.getX(i), position.getY(i)) * 300)},${Math.round(position.getZ(i) * 300)}`; if (!rings.has(key)) rings.set(key, []); rings.get(key).push(from + i); }
    for (const ring of rings.values()) { const sum = ring.reduce((a, i) => [a[0] + share(i), a[1] + 1], [0, 0]), even = sum[0] / sum[1]; for (const i of ring) { lit[i] = even; all[i] = -1; } }
  }
  // A point facing straight down can only ever see the ground, so each is compared with a clear point facing the same way.
  return { car: Uint8Array.from(lit, (v, i) => Math.round(255 * (all[i] < 0 ? v : share(i)))), floor: Uint8Array.from(floor, (v, i) => Math.round(255 * v / sky[i])) };
}
const cross = (a, b) => [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]], norm = a => { const l = Math.hypot(...a); return a.map(v => v / l); };

const look = new MeshBasicMaterial(), car = gather(buildCar().group), parts = gather(buildPieces([look, look, look, look]).group), { cells, long, wide } = FLOOR;
const spots = Array.from({ length: cells * cells }, (_, i) => [((i % cells + 0.5) / cells - 0.5) * long, ((Math.floor(i / cells) + 0.5) / cells - 0.5) * wide]);
const one = bake(car, spots), two = bake(parts, []);
writeFileSync(new URL('../../docs/race-engineer/shade.bin', import.meta.url), Buffer.concat([one.car, two.car, one.floor]));
const middling = list => [...list].sort((a, b) => a - b)[list.length >> 1];
console.log({ car: one.car.length, pieces: two.car.length, faces: car.faces.length / 3, typical: [middling(one.car), middling(two.car)], floorDarkest: Math.min(...one.floor) });
