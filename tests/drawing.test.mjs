import assert from 'node:assert/strict';
import test from 'node:test';
import { along } from '../docs/aero-setup/air-view.js';
import { pressed, spacing } from '../docs/assets/scope.js';

test('a pedal trace is cut into the stretches where it is pressed', () => {
  assert.deepEqual(pressed([0, 1, 1, 0, 1]), [[1, 2], [4, 4]]);
  assert.deepEqual(pressed([0, 0]), []);
});

test('distance labels keep their room', () => {
  for (const metres of [300, 900, 5400]) assert.ok(spacing(metres, 800) / metres * 800 >= 90);
});

test('a dot in the air moves evenly with time', () => {
  const line = { points: [0, 0, 10, 0, 10, 20], time: [0, 1, 3] };
  assert.deepEqual(along(line, 0.5), [5, 0]);
  assert.deepEqual(along(line, 2), [10, 10]);
  assert.equal(along(line, 3), null);
});
