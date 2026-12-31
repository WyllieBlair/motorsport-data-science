// Checks the tyre fit page's engine on laps with a known answer. Run with: node --test
import assert from 'node:assert/strict';
import { test } from 'node:test';
import { alone, errorMap, explain } from '../../../docs/tyre-fit/engine.js';

const laps = stop => Array.from({ length: 50 }, (_, i) => {
  const lap = i + 2, second = lap > stop, age = second ? lap - stop : lap;
  return { lap, age, tyre: second ? 'HARD' : 'MEDIUM', time: 90 - 0.05 * lap + 0.08 * age + (second ? 0.4 : 0) + 0.05 * Math.sin(lap * 7) };
});

test('two stints on the same tyre recover fuel and wear', () => {
  const same = laps(25).map(r => ({ ...r, tyre: 'HARD', time: r.time - (r.tyre === 'HARD' ? 0.4 : 0) })), fit = alone(same);
  assert.ok(Math.abs(fit.fuel + 0.05) < 0.005 && Math.abs(fit.wear - 0.08) < 0.005);
});
test('one stint on each tyre cannot separate fuel from wear', () => {
  assert.equal(alone(laps(25)).wear, null); // each tyre has its own pace, so lap and age rise together
  const rows = laps(25);
  assert.ok(Math.abs(explain(rows, -0.05, 0.08).error - explain(rows, 0, 0.03).error) < 1e-9);
});
test('the map is darkest along the pairs that fit', () => {
  const best = errorMap(laps(25)).flat().sort((a, b) => a.error - b.error)[0];
  assert.ok(Math.abs(best.fuel + best.wear - 0.03) < 0.01);
});
