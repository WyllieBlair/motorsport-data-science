// Checks the driver swap page's engine on a made-up season. Run with: node --test
import assert from 'node:assert/strict';
import { test } from 'node:test';
import { realLineup, swap, weekends } from '../../docs/driver-swap/engine.js';

const model = { weekend: 0.01, noise: 0.01, root: Array.from({ length: 6 }, () => [0]),
  teams: [{ id: 'quick', gap: -1 }, { id: 'slow', gap: 1 }],
  drivers: [{ id: 'a', name: 'A', team: 'quick', gap: -0.2 }, { id: 'b', name: 'B', team: 'quick', gap: 0.1 }, { id: 'c', name: 'C', team: 'slow', gap: -0.3 }, { id: 'd', name: 'D', team: 'slow', gap: 0.4 }] };
const order = lineup => weekends(model, lineup, { runs: 200 }).map(d => d.id).join('');

test('the real line-up has the quick car in front', () => assert.equal(order(realLineup(model)), 'abcd'));
test('a swap moves both drivers and nobody else', () => {
  const after = swap(realLineup(model), 'a', 'c');
  assert.deepEqual(after, { a: 'slow', b: 'quick', c: 'quick', d: 'slow' });
  assert.equal(order(after), 'cbad');
});
test('swapping teammates or a driver with themselves changes nothing', () => {
  assert.deepEqual(swap(realLineup(model), 'a', 'b'), realLineup(model));
  assert.deepEqual(swap(realLineup(model), 'a', 'a'), realLineup(model));
});
test('more doubt means wider ranges', () => {
  const unsure = { ...model, root: Array.from({ length: 6 }, (_, i) => Array.from({ length: 6 }, (_, j) => (i === j ? 2 : 0))) };
  const width = m => weekends(m, realLineup(m), { runs: 500 }).reduce((a, d) => a + d.high - d.low, 0);
  assert.ok(width(unsure) > width(model));
});
