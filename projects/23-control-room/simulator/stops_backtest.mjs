// Runs the page's own code on real races, using only what was known before each one.
import { readFileSync, writeFileSync } from 'node:fs';
import { bestPlan, compare, onTheDay, quantile, simulate } from '../../../docs/stops/engine.js';

const here = new URL('./results/', import.meta.url);
const cases = JSON.parse(readFileSync(new URL('stops-cases.json', here)));
const start = { lap: 0, tyre: null, age: 0, free: false };
const usual = c => { const w = Object.values(c.wear); return w.reduce((a, b) => a + b, 0) / w.length; };

function judge(c, wear, wearSd) {
  const day = onTheDay(c, wear);
  const [one, two] = [1, 2].map(stops => {
    const plan = bestPlan(day, start, stops);
    return simulate(day, 0, [{ gap: 0, pace: 0, age: 0, plan }], { runs: 2000, wearSd, safetyCar: c.safetyCar });
  });
  return { chance: compare(one, two).chance, time: Math.min(quantile(one.times, .5), quantile(two.times, .5)) };
}

const rows = cases.map(c => {
  const before = judge(c, usual(c), c.wearSd);
  const known = c.wearOnDay === null ? null : judge(c, Math.max(c.wearOnDay, 0), c.wearSd / 3);
  return { Race: c.race, Actual: c.actual, TwoStopChance: before.chance.toFixed(2),
    KnownWear: known ? known.chance.toFixed(2) : '', Projected: before.time.toFixed(0), RealTime: c.time ? c.time.toFixed(0) : '' };
});
writeFileSync(new URL('one-or-two.csv', here), [Object.keys(rows[0]).join(','), ...rows.map(r => Object.values(r).join(','))].join('\n') + '\n');

const right = (list, key) => list.filter(r => (r[key] > .5) === (r.Actual >= 2)).length;
const measured = rows.filter(r => r.KnownWear !== '');
console.table(rows);
console.log(`Right call: ${right(rows, 'TwoStopChance')} of ${rows.length}. Always one stop: ${rows.filter(r => r.Actual < 2).length}.`);
console.log(`Where wear was measured: ${right(measured, 'TwoStopChance')} before, ${right(measured, 'KnownWear')} with the day's wear, of ${measured.length}. Always one stop: ${measured.filter(r => r.Actual < 2).length}.`);
for (const [low, high] of [[0, .2], [.2, .4], [.4, .6], [.6, .8], [.8, 1.01]]) {
  const group = rows.filter(r => r.TwoStopChance >= low && r.TwoStopChance < high);
  console.log(`Chance ${low} to ${Math.min(high, 1)}: ${group.filter(r => r.Actual >= 2).length} of ${group.length} were two or more`);
}
const timed = rows.filter(r => r.RealTime), miss = timed.map(r => 100 * (r.Projected / r.RealTime - 1));
console.log(`Race time, ${timed.length} races: median error ${quantile(miss, .5).toFixed(2)}%, typical size ${quantile(miss.map(Math.abs), .5).toFixed(2)}%`);
