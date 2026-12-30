// Puts any driver in any car and works out the likely race pace order.
// The model comes from projects/05-driver-vs-car: a gap for each car and driver, and how unsure they are together.
import { random } from '../control-room/engine.js';

export const realLineup = model => Object.fromEntries(model.drivers.map(d => [d.id, d.team]));

// Puts a driver in a car, and whoever had that seat in the driver's old one.
export function swap(lineup, driver, other) {
  return { ...lineup, [driver]: lineup[other], [other]: lineup[driver] };
}

// Runs many race weekends. Each draws one possible truth about every car and driver, then the
// car's weekend and the driver's luck. Returns each driver's expected gap, places and chance of being quickest.
export function weekends(model, lineup, { runs = 4000, seed = 1 } = {}) {
  const next = random(seed), normal = () => Math.sqrt(-2 * Math.log(1 - next())) * Math.cos(2 * Math.PI * next());
  const { teams, drivers, root } = model, seat = drivers.map(d => teams.findIndex(t => t.id === lineup[d.id]));
  const places = drivers.map(() => new Uint8Array(runs)), size = root[0].length;
  for (let run = 0; run < runs; run++) {
    const z = Array.from({ length: size }, normal), shift = root.map(r => r.reduce((a, v, i) => a + v * z[i], 0));
    const car = teams.map((t, i) => t.gap + shift[i] + model.weekend * normal());
    const gap = drivers.map((d, i) => car[seat[i]] + d.gap + shift[teams.length + i] + model.noise * normal());
    [...gap.keys()].sort((a, b) => gap[a] - gap[b]).forEach((d, k) => { places[d][run] = k + 1; });
  }
  return drivers.map((d, i) => {
    const v = Array.from(places[i]).sort((a, b) => a - b), at = q => v[Math.floor(q * (runs - 1))];
    return { ...d, seat: teams[seat[i]], gap: teams[seat[i]].gap + d.gap, mean: v.reduce((a, b) => a + b) / runs, low: at(0.1), high: at(0.9),
      quickest: v.filter(p => p === 1).length / runs };
  }).sort((a, b) => a.mean - b.mean);
}
