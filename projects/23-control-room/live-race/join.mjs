// Does the pit stop model, or a rival that answers, make the control room's forecasts better?
// Chosen on 2023 and 2024 only: each season is forecast with beliefs learned from the other.
//
// Usage: python -m racelab.timing --export && python chances.py && node join.mjs [runs] [--freeze]
// Writes results/joined.csv, and how often a rival answers in both seasons for the frozen 2027 forecasts.

import { writeFileSync } from 'node:fs';
import { forecasts, learn, mean, read, round, score, season } from './races.mjs';

export const VARIANTS = {
  'As it was': () => ({}),
  'Pit stop model': chances => ({ chances }),
  'Rivals answer': (_, answer) => ({ answer }),
  Both: (chances, answer) => ({ chances, answer }),
};

// How often a car running close to one that stops, on tyres old enough to change, stops on the next lap,
// beyond how often it does when nobody close has stopped.
export function answering(races) {
  const seen = { ahead: [], behind: [], none: [] };
  for (const { race } of races) for (let lap = 6; lap < race.total - 6; lap++) {
    const slow = race.periods.some(p => p.start < race.first[lap + 1] + 30 && p.end > race.first[lap - 1]);
    if (slow) continue;
    const order = race.cars.filter(c => Number.isFinite(c.end[lap - 1])).sort((a, b) => a.end[lap - 1] - b.end[lap - 1]);
    order.forEach((car, i) => {
      if (car.age[lap] < 8 || car.visits.includes(lap) || car.visits.includes(lap - 1)) return;
      const near = k => order[k] && Math.abs(order[k].end[lap - 1] - car.end[lap - 1]) <= 3.5 && order[k];
      const front = near(i - 1), back = near(i + 1), stopped = c => c && c.pit.includes(lap), next = +car.pit.includes(lap + 1);
      if (stopped(back)) seen.ahead.push(next); // it is ahead of the one that stopped
      else if (stopped(front)) seen.behind.push(next);
      else if (front || back) seen.none.push(next);
    });
  }
  const usual = mean(seen.none), above = v => round(Math.max((mean(v) - usual) / (1 - usual), 0));
  return { ahead: above(seen.ahead), behind: above(seen.behind), counts: [seen.ahead.length, seen.behind.length],
    rates: [mean(seen.ahead), mean(seen.behind), usual].map(v => round(v)) };
}

// The average saving in places a car over whole races, with a 95% range from resampling races.
export function compare(races, before, after) {
  const saved = races.map(r => { const own = v => v.filter(x => x.Year === r.year && x.Circuit === r.circuit).map(x => Math.abs(x.Forecast - x.Actual)); return mean(own(before)) - mean(own(after)); });
  let state = 7; const pick = n => { state = (state * 48271) % 2147483647; return state % n; };
  const boot = Array.from({ length: 2000 }, () => mean(saved.map(() => saved[pick(saved.length)]))).sort((a, b) => a - b);
  return { Saved: round(mean(saved)), Low: round(boot[50]), High: round(boot[1950]), Better: saved.filter(s => s > 0).length, Races: saved.length };
}

if (process.argv[1] === new URL(import.meta.url).pathname) {
  const runs = Number(process.argv[2] ?? 1000), found = read('data/timing/chances-develop.json');
  const years = { 2023: season(2023, { held: false }), 2024: season(2024, { held: false }) }, all = Object.values(years).flat();
  const rows = Object.fromEntries(Object.keys(VARIANTS).map(name => [name, []]));
  for (const [from, to] of [[2023, 2024], [2024, 2023]]) {
    const model = learn(years[from]), answer = answering(years[from]);
    console.log(`Learned from ${from}: a rival answers`, answer);
    for (const [name, use] of Object.entries(VARIANTS)) {
      rows[name].push(...forecasts(years[to], model, runs, (key, lap) => use(found[key]?.[lap] ?? {}, answer)));
    }
  }
  const table = Object.entries(rows).map(([Variant, v]) => ({ Variant, ...score(v), StopError: round(mean(v.map(r => (r.Soon - r.StoppedSoon) ** 2)), 4),
    SaidSoon: round(mean(v.map(r => r.Soon))), StoppedSoon: round(mean(v.map(r => r.StoppedSoon))),
    ...Object.fromEntries([0.25, 0.5, 0.75].map(s => [`At${100 * s}`, score(v.filter(r => r.Through === s)).PlacesOut])),
    ...compare(all, rows['As it was'], v) }));
  console.table(table);
  writeFileSync(new URL('results/joined.csv', import.meta.url), [Object.keys(table[0]).join(','), ...table.map(r => Object.values(r).join(','))].join('\n') + '\n');
  const { ahead, behind, counts, rates } = answering(all);
  console.log('A rival answers, both seasons', { ahead, behind, counts, rates });
  if (process.argv.includes('--freeze')) writeFileSync(new URL('../forecasts/frozen/answer.json', import.meta.url), JSON.stringify({ ahead, behind }) + '\n');
}
