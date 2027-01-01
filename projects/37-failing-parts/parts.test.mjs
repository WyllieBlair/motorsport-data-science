import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import test from 'node:test';
import { PARTS, envelope, suspect } from '../../docs/bearing-alarm/engine.js';

const RATE = 16000, TURNS = 40; // samples and turns of the shaft in a second
const page = new URL('../../docs/bearing-alarm/', import.meta.url);

/** Steady noise, with a ring of metal at each knock. */
function shaking(beats) {
  let seed = 7;
  const noise = () => ((seed = (seed * 16807) % 2147483647) / 2147483647 - 0.5);
  return Float32Array.from({ length: 65536 }, (_, i) => {
    const since = beats ? (i / RATE) % (1 / (beats * TURNS)) : 1;
    return noise() + 3 * Math.exp(-since * 900) * Math.sin(2 * Math.PI * 3000 * since);
  });
}

test('the beats are the ones a bearing of this shape should make', () => {
  assert.deepEqual(PARTS.map(p => p.order.toFixed(2)), ['5.54', '8.65', '10.35']);
});

test('knocks at a part\'s own beat name that part', () => {
  for (const part of PARTS) {
    const found = suspect(envelope(shaking(part.order), RATE, TURNS));
    assert.equal(found?.name, part.name);
    assert.ok(Math.abs(found.at - part.order) < 0.05);
  }
});

test('noise alone names nothing', () => assert.equal(suspect(envelope(shaking(0), RATE, TURNS)), null));

test('every sound on the page has a shaft speed', () => {
  const turns = JSON.parse(readFileSync(new URL('turns.json', page)));
  for (const [name, speeds] of Object.entries(turns)) {
    assert.ok(readFileSync(new URL(`${name}.bin`, page)).length);
    assert.ok(speeds.length === 4 && speeds.every(rpm => rpm > 500 && rpm < 3100));
  }
});
