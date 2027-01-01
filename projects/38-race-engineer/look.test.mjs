// Checks what was worked out in advance for the picture. Run: node --test projects/38-race-engineer/*.test.mjs
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { test } from 'node:test';
import { MeshBasicMaterial } from '../../docs/assets/three/three.min.js';
import { FLOOR, buildCar, buildPieces, shaded } from '../../docs/race-engineer/car.js';
import { surveyed } from '../../docs/race-engineer/world.js';

const file = name => readFileSync(new URL(`../../docs/race-engineer/${name}`, import.meta.url)), read = name => JSON.parse(file(name));

test('the stored shade fits the car as it is drawn', () => { // if this fails, run shade.mjs again
  const look = new MeshBasicMaterial(), count = group => shaded(group).reduce((sum, mesh) => sum + mesh.geometry.attributes.position.count, 0);
  assert.equal(file('shade.bin').length, count(buildCar().group) + count(buildPieces([look, look, look, look]).group) + FLOOR.cells ** 2);
});
test('no barrier stands on the road', () => {
  const road = surveyed(read('circuit.json'), read('survey.json')), n = road.middle.length;
  for (const list of read('barriers.json').barriers) for (let i = 0; i < list.length; i += 3) {
    const [x, y, tall] = [list[i] / 10, list[i + 1] / 10, list[i + 2] / 10], far = road.middle.map(([a, b]) => Math.hypot(a - x, b - y)), k = far.indexOf(Math.min(...far)), a = road.middle[(k + n - 1) % n], b = road.middle[(k + 1) % n], long = Math.hypot(b[0] - a[0], b[1] - a[1]);
    const left = (-(x - road.middle[k][0]) * (b[1] - a[1]) + (y - road.middle[k][1]) * (b[0] - a[0])) / long;
    assert.ok(left < road.low[k] - 0.5 || left > road.high[k] + 0.5, `${x}, ${y}`);
    assert.ok(tall >= 0.3 && tall < 2.7, `${tall} m`);
  }
});
