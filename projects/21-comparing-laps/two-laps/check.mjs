// Measures how far the F1 comparison can be trusted, with the page's own code.
//
// Each pair of real laps is taken as the truth. The feed that would have been recorded is
// drawn from it, with timestamps as scattered as OpenF1's, and compared again. How far the
// corner times move is the error. Writes results/ and the error each circuit's page shows.
//
// Run run.py first: this reads the laps it downloaded.

import { readFileSync, readdirSync, writeFileSync, mkdirSync } from 'node:fs';
import { compare, interp } from '../../../docs/lap-comparison/engine.js';
import { readFeed, rebuild, shared, stamp } from '../../../docs/lap-comparison/openf1.js';

const JITTER = 0.06; // seconds, the scatter of sample times found in projects/21-comparing-laps/qualifying
const RUNS = 5;
const DOUBT = 0.15; // seconds: the page warns about laps that disagree more than this
const root = new URL('../../../', import.meta.url);
const cache = new URL('data/cache/', root), circuits = new URL('docs/lap-comparison/circuits/', root);
const read = (folder, name) => JSON.parse(readFileSync(new URL(encodeURIComponent(name).replaceAll('%3D', '='), folder)));
const files = readdirSync(cache);

let seed = 1;
const random = () => { // mulberry32, so that every run gives the same answer
  seed = seed + 0x6D2B79F5 | 0;
  let t = Math.imul(seed ^ seed >>> 15, 1 | seed);
  t = t + Math.imul(t ^ t >>> 7, 61 | t) ^ t;
  return ((t ^ t >>> 14) >>> 0) / 4294967296;
};
const noise = () => JITTER * Math.sqrt(-2 * Math.log(1 - random())) * Math.cos(2 * Math.PI * random());
const mean = v => v.reduce((a, b) => a + b, 0) / v.length;

function feed(key, lap) {
  const samples = kind => {
    for (const f of files) {
      if (!f.startsWith(`${kind}-session_key=${key}-driver_number=${lap.number}-`)) continue;
      const rows = read(cache, f);
      if (rows.length && stamp(rows[0].date) < lap.start + 1 && stamp(rows.at(-1).date) > lap.start + lap.seconds - 1) return rows;
    }
    return [];
  };
  return readFeed(lap, samples('car_data'), samples('location'));
}

// The feed that might have been recorded had the rebuilt lap been the truth.
function redraw(built, reference) {
  const { shifted, grid, time } = built, start = reference.lines[0], end = grid.at(-1);
  const sample = (times, truth, outside) => times.map(t => {
    const at = t + noise();
    return at < 0 || at > shifted.seconds ? outside(at) : interp([at], time, truth)[0];
  });
  const real = channel => at => interp([at], shifted.t, shifted[channel])[0];
  const along = grid.map(d => d + start);
  return { ...shifted, speed: sample(shifted.t, built.speed, real('speed')).map(v => Math.round(3.6 * v) / 3.6),
    throttle: sample(shifted.t, built.throttle, real('throttle')),
    brake: sample(shifted.t, built.brake, real('brake')).map(b => +(b > 0.5)),
    projected: sample(shifted.at, along, at => at < 0 ? start + at * built.speed[0] : start + end + (at - shifted.seconds) * built.speed.at(-1)) };
}

const index = read(circuits, 'index.json'), table = [], all = [];
const held = [];
let doubtful = 0, pairs = 0;
for (const session of index) {
  const { key } = session, reference = read(circuits, `${key}.json`);
  const [drivers, results, laps] = ['drivers', 'session_result', 'laps'].map(e => read(cache, `${e}-session_key=${key}.json`));
  const teams = Object.values(Object.groupBy(drivers, d => d.team_name)).filter(t => t.length === 2).map(t => t.map(d => d.driver_number));
  const front = results.filter(r => r.position <= 2).map(r => r.driver_number);
  const errors = [];
  let hits = 0, listed = 0, tries = 0, used = 0;
  for (const pair of [...teams, front]) {
    const [found] = shared(results, laps, ...pair);
    const feeds = found?.pair.map(lap => feed(key, lap));
    if (!feeds || feeds.some(f => !f)) continue;
    const truth = feeds.map(f => rebuild(f, reference));
    pairs++;
    if (truth.some(l => l.check > DOUBT)) { doubtful++; console.log(`  doubtful: ${session.year} ${session.name}`); continue; }
    if (Math.abs(truth[0].time.at(-1) / truth[1].time.at(-1) - 1) > 0.02) continue; // one lap held a mistake
    used++;
    // Hold back one sector line at a time, and see how far out the gap between the real laps is there.
    for (const line of [1, 2]) {
      const without = feeds.map(f => rebuild(f, reference, [0, 1, 2, 3].filter(i => i !== line)));
      const [a, b] = without.map(l => interp([reference.lines[line] - reference.lines[0]], l.grid, l.time)[0]);
      held.push(b - a - (feeds[1].lines[line] - feeds[0].lines[line]));
    }
    const right = compare(...truth, truth[0].grid);
    for (let run = 0; run < RUNS; run++) {
      const seen = compare(...truth.map(l => rebuild(redraw(l, reference), reference)), right.grid);
      for (const c of right.corners) errors.push(seen.delta[c.end] - seen.delta[c.start] - c.lost);
      const same = (a, b) => b && a.slowest > b.start && a.slowest < b.end;
      const top = seen.worst[0];
      if (!top) continue;
      tries++;
      hits += same(top, right.worst[0]);
      listed += right.worst.some(c => same(top, c));
      all.push({ lost: top.lost, hit: same(top, right.worst[0]), listed: right.worst.some(c => same(top, c)) });
    }
  }
  const error = Math.sqrt(mean(errors.map(e => e * e)));
  if (used) session.error = +error.toFixed(3);
  table.push([session.year, session.name, used, session.error ?? '', tries ? (hits / tries).toFixed(3) : '', tries ? (listed / tries).toFixed(3) : '']);
  console.log(table.at(-1).join('  '));
}
const errors = index.filter(s => s.error), middle = errors.map(s => s.error).sort((a, b) => a - b)[errors.length >> 1];
for (const s of index) s.error ??= middle; // too few good laps to measure it
mkdirSync(new URL('results/', import.meta.url), { recursive: true });
writeFileSync(new URL('results/trust.csv', import.meta.url),
  ['Year,Circuit,Pairs,CornerError,BiggestFound,BiggestInTopThree', ...table.map(r => r.join(','))].join('\n') + '\n');
writeFileSync(new URL('index.json', circuits), JSON.stringify(index));
console.log(`${pairs} pairs, ${doubtful} doubtful, typical corner error ${middle} s`);
console.log(`Gap at a sector line held back: ${Math.sqrt(mean(held.map(e => e * e))).toFixed(3)} s out, over ${held.length} tries`);
console.log(`Biggest loss right ${(100 * mean(all.map(a => a.hit))).toFixed(1)}%, in the true top three ${(100 * mean(all.map(a => a.listed))).toFixed(1)}%`);
for (const [low, high] of [[0, 0.05], [0.05, 0.1], [0.1, 0.2], [0.2, 9]]) {
  const some = all.filter(a => a.lost >= low && a.lost < high);
  console.log(`  lost ${low} to ${high} s: ${some.length} tries, right ${(100 * mean(some.map(a => a.hit))).toFixed(0)}%`);
}
