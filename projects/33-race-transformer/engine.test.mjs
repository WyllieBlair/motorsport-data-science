// The browser's sums against PyTorch's, on an invented race. Run with: node --test
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import test from 'node:test';
import { Player, PIT, finish, readModel } from '../../docs/race-futures/engine.js';

const at = name => readFileSync(new URL(`../../docs/race-futures/${name}`, import.meta.url));
const file = at('model.bin'), model = readModel(file.buffer.slice(file.byteOffset, file.byteOffset + file.length));
const { race, likely } = JSON.parse(at('check.json'));
race.seconds = race.seconds.map(row => row.map(x => x ?? NaN));

test('the browser finds the same race as likely as PyTorch does', () => {
  const said = new Player(model, race, 0).play(1, { follow: race }).likely.reduce((a, b) => a + b, 0);
  assert.ok(Math.abs(said - likely) < 0.05, `${said} against ${likely}`);
});

test('starting part way gives the same chances as starting from the grid', () => {
  const from = start => new Player(model, race, start).play(1, { follow: race }).likely;
  const all = from(0), late = from(6);
  late.reverse().forEach((x, i) => assert.ok(Math.abs(x - all.at(-1 - i)) < 1e-4));
});

test('the future of the real race is never read', () => {
  const other = structuredClone(race);
  for (let t = 6; t < race.laps; t++) other.seconds[t] = other.seconds[t].map(x => x + 9);
  assert.deepEqual(new Player(model, race, 6).play(3).place, new Player(model, other, 6).play(3).place);
});

test('a chosen stop happens on that lap and none come before it', () => {
  const { event, out } = new Player(model, race, 4).play(2, { calls: { 0: 12 } });
  const stops = event.flatMap((row, t) => t >= 4 && t < 12 && row[0] === PIT ? [t + 1] : []);
  assert.deepEqual(stops, out[0] ? stops : [12]);
});

test('finishing order counts laps first, then time', () => {
  const seconds = [[90, 89, 134, 90], [90, 89, 134, 90], [90, 89, 134, NaN]], event = [[0, 0, 0, 0], [0, 0, 0, 0], [0, 0, 0, 2]];
  const done = finish(seconds, event, 4);
  assert.deepEqual(done.place, [2, 1, 3, 4]);
  assert.equal(done.end[2].length, 2);
});

test('the words about a race follow what happened in it', async () => {
  const { choices, columns, story, verdict } = await import('../../docs/race-futures/story.js');
  // Three cars, six laps of 90 s. A pits on lap 3, B passes C on lap 5, and C retires on lap 6.
  const laps = [[90, 91, 92], [90, 90, 90], [110, 90, 90], [90, 90, 90], [90, 92, 90], [90, 90, NaN]];
  const event = [[0, 0, 0], [0, 0, 0], [PIT, 0, 0], [0, 0, 0], [0, 0, 0], [0, 0, 2]];
  const end = [0, 1, 2].map(c => laps.reduce((all, row) => Number.isFinite(row[c]) ? [...all, (all.at(-1) ?? 0) + row[c]] : all, []));
  const text = c => story({ end, event }, ['A', 'B', 'C'], 1, c, 6).map(e => `${e.lap} ${e.text}`);
  assert.deepEqual(text(0), ['3 A stops for new tyres and drops from 1st to 3rd.', '6 C retires. Up to 2nd.', '6 A finishes 2nd.']);
  assert.deepEqual(text(1), ['3 A stops for tyres. Up to 1st.', '5 C gets past. Down to 2nd.', '6 C retires. Up to 1st.', '6 B finishes 1st.']);
  assert.equal(text(2).at(-1), '6 C is out of the race.');

  assert.deepEqual(choices(25, 70, 31).map(c => c.call), [26, 31, 39]);
  assert.deepEqual(choices(30, 70, 31).map(c => c.call), [31, 39]);
  assert.deepEqual(choices(68, 70, 0).map(c => c.call), [0, 69]);

  // Every race lands in one column, whatever place it ended in.
  for (const around of [1, 6, 12, 20]) {
    const set = Array.from({ length: 60 }, (_, i) => ({ seed: i, place: i % 3 ? around : 1 + i % 20, out: i % 20 === 19 }));
    const cols = columns(set, 20);
    for (const f of set) assert.equal(cols.filter(c => c.test(f)).length, 1);
  }
  const wins = n => Array.from({ length: 100 }, (_, i) => ({ seed: i, place: i < n ? 1 : 4, out: false }));
  assert.equal(verdict('A', true, [31, wins(40)], [39, wins(80)]).head, 'Lap 39 works out better');
  assert.equal(verdict('A', true, [31, wins(50)], [39, wins(51)]).head, 'There is not much in it');
  assert.doesNotMatch(verdict('A', false, [31, wins(40)], [39, wins(80)]).head, /better/);
});
