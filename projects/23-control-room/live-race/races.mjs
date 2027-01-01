// The races, starting beliefs and forecasts shared by the backtest, the test of the joined model and the
// frozen 2027 forecasts. Races come from the checked store: python -m racelab.timing --export

import { readFileSync } from 'node:fs';
import { DRY, buildRace, median, snapshot } from '../../../docs/pit-wall/engine.js';
import { fitTyres, isDry, outlook, simulate } from '../../../docs/control-room/engine.js';

export const ROOT = new URL('../../../', import.meta.url);
export const read = path => JSON.parse(readFileSync(new URL(path, ROOT)));
export const mean = v => v.reduce((a, b) => a + b, 0) / v.length;
const sd = v => { const m = mean(v); return Math.sqrt(mean(v.map(x => (x - m) ** 2))); };
export const round = (value, digits = 3) => Number(value.toFixed(digits));

// Every dry race of a season that has pit data, from the checked store.
export function season(year, { held = true } = {}) {
  return read('data/timing/races.json').filter(r => r.year === year && (held || !r.held)).flatMap(({ session_key: key, circuit }) => {
    const tables = read(`data/timing/${key}.json`);
    if (!tables.pits.length) return [];
    const race = buildRace(tables);
    return isDry(race) ? [{ year, circuit, key, race }] : [];
  });
}

// Starting beliefs: how much fuel, tyres and following matter, and how much races differ.
export function learn(races) {
  const wall = read('docs/pit-wall/model.json');
  const vague = { circuit_wear: {}, fuel: [-0.055, 0.05], SOFT: [-0.5, 1], MEDIUM: [-0.2, 1], wear: { SOFT: 0.08, MEDIUM: 0.06, HARD: 0.05 },
    wear_sd: 0.1, held: [0.1, 1], place: 0, pace_sd: 3, noise: 0.5, lap_sd: 0.4 };
  const fits = races.map(r => ({ ...r, fit: fitTyres(r.race, r.race.total, r.circuit, { prior: vague }) }));
  const of = f => fits.map(x => f(x.fit) / x.fit.scale), pair = v => [round(median(v), 4), round(sd(v.filter(x => Math.abs(x - median(v)) < 3 * sd(v))), 4)];
  const wear = Object.fromEntries(DRY.map(c => [c, round(median(of(f => f.at[`w${c}`])), 4)]));
  const extra = fits.map(x => ({ circuit: x.circuit, more: mean(DRY.map(c => x.fit.at[`w${c}`] / x.fit.scale - wear[c])) }));
  const by = Object.groupBy(extra, x => x.circuit);
  const circuit_wear = Object.fromEntries(Object.entries(by).map(([c, v]) => [c, round(mean(v.map(x => x.more)) * v.length / (v.length + 1), 4)]));
  const places = fits.flatMap(({ race, fit }) => race.cars.map((c, d) => [c.end[1] ?? Infinity, fit.pace[d] / fit.scale])
    .sort((a, b) => a[0] - b[0]).map(([, p], i) => [i - 9.5, p]));
  const slope = places.reduce((a, [x, y]) => a + x * y, 0) / places.reduce((a, [x]) => a + x * x, 0);
  const residual = fits.flatMap(({ fit }) => fit.rows.map(r => (r.time - fit.at.base - fit.at.fuel * r.lap - (fit.offset[r.tyre] ?? 0)
    - fit.at[`w${r.tyre}`] * r.age - fit.at.held * r.held - fit.pace[r.d]) / fit.scale));
  const longest = {}, any = { SOFT: [], MEDIUM: [], HARD: [] };
  for (const { circuit, race } of races) for (const car of race.cars) car.tyre.forEach((t, n) => {
    if (t === car.tyre[n + 1] && car.age[n + 1] > car.age[n]) return;
    if (!DRY.includes(t)) return;
    any[t].push(car.age[n] / race.total);
    const seen = longest[circuit] ??= {}; seen[t] = Math.max(seen[t] ?? 0, round(car.age[n] / race.total));
  });
  const top = v => { v.sort((a, b) => a - b); return round(v[Math.floor(0.97 * v.length)]); };
  const measured = readFileSync(new URL('projects/23-control-room/simulator/results/measured-2025.csv', ROOT), 'utf8').trim().split('\n').slice(1).map(l => l.split(','));
  const pass = Object.fromEntries(measured.map(m => [m[0], +m[1]]));
  let gone = 0, driven = 0;
  for (const { race } of races) for (const c of race.cars) { const n = c.end.findLastIndex(Number.isFinite); driven += n; gone += +(n < race.total - 4); }
  return {
    learned_from: '2023 and 2024', pit_loss: wall.pit_loss, pit_loss_any: wall.pit_loss_any, caution: wall.caution, sc_rate: wall.sc_rate,
    prior: { fuel: pair(of(f => f.at.fuel)), SOFT: pair(of(f => f.at.SOFT)), MEDIUM: pair(of(f => f.at.MEDIUM)), held: pair(of(f => f.at.held)),
      wear, circuit_wear, wear_sd: round(sd(extra.map(x => x.more - circuit_wear[x.circuit])) , 4), place: round(slope, 4),
      pace_sd: round(sd(places.map(([x, y]) => y - slope * x))), lap_sd: round(sd(residual)), noise: 1 },
    max_stint: { ...longest, any: Object.fromEntries(DRY.map(c => [c, top(any[c])])) },
    pass: { ...pass, any: round(median(Object.values(pass)), 2) }, retire_rate: round(gone / driven, 5),
    rivals: { stop_bias: 0, doubt: 4, lap_sd: 4, pace_drift: 0.15 },
  };
}

// The rank probability score, in places: the squared gap between the chance given to finishing in each place
// or better and what happened, added up over the places. For one certain guess it is the places out.
export const rps = (places, actual, cars) => {
  let sum = 0;
  for (let k = 1; k < cars; k++) sum += (mean(Array.from(places, p => +(p <= k))) - +(actual <= k)) ** 2;
  return sum;
};

// Forecasts for every car a quarter, half and three quarters of the way through a race.
export function forecasts(races, model, runs = 200, more = null) {
  return races.flatMap(({ year, circuit, key, race }) => {
    const end = snapshot(race, race.total).rows, final = Object.fromEntries(end.map(r => [r.name, r.position]));
    return [0.25, 0.5, 0.75].flatMap(share => {
      const lap = Math.round(share * race.total), extra = more?.(key, lap) ?? {}, o = outlook(race, lap, null, circuit, model, extra);
      const owed = o.cars.map(c => [c.name, c.clock + (c.state.free ? 0 : o.cost)]).sort((a, b) => a[1] - b[1]).map(([name]) => name);
      return simulate(o, null, model, { runs, ...extra }).flatMap(f => {
        const car = o.cars.find(c => c.name === f.name), real = race.cars[car.d];
        return final[f.name] ? [{ Year: year, Circuit: circuit, Through: share, Lap: lap, Driver: f.name, Now: car.position, Owed: owed.indexOf(f.name) + 1, Forecast: round(f.mean, 2),
          Low: f.low, High: f.high, Actual: final[f.name], Podium: round(f.podium), RankScore: round(rps(f.places, final[f.name], race.cars.length)), StopsForecast: round(f.stops, 2), StopsMade: real.pit.filter(n => n > lap).length,
          ...(more ? { Soon: round(f.soon), StoppedSoon: +real.pit.some(n => n > lap && n <= lap + 3) } : {}) }] : [];
      });
    });
  });
}
export const score = rows => ({
  Forecasts: rows.length, PlacesOut: round(mean(rows.map(r => Math.abs(r.Forecast - r.Actual))), 2), RunningOrder: round(mean(rows.map(r => Math.abs(r.Now - r.Actual))), 2),
  RankScore: round(mean(rows.map(r => r.RankScore)), 2), StopsOwed: round(mean(rows.map(r => Math.abs(r.Owed - r.Actual))), 2),
  InRange: round(mean(rows.map(r => +(r.Low <= r.Actual && r.Actual <= r.High)))), RangeWidth: round(mean(rows.map(r => r.High - r.Low)), 1),
  StopsForecast: round(mean(rows.map(r => r.StopsForecast)), 2), StopsMade: round(mean(rows.map(r => r.StopsMade)), 2),
});
