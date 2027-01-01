// What hard, intermediate and wet tyres, and a wet track, were really worth at Interlagos, for the race planner.
// Run: NODE_USE_ENV_PROXY=1 node projects/38-race-engineer/wet.mjs   (about five minutes the first time, from OpenF1, then about one from the cache)
import { existsSync, mkdirSync, readFileSync, writeFileSync } from 'node:fs';
import { interp } from '../../docs/lap-comparison/engine.js';
import { findLap, readFeed, rebuild, stamp } from '../../docs/lap-comparison/openf1.js';
import { SETUP, buildTrack, fuelOn, lapOf } from '../../docs/race-engineer/engine.js';

const read = path => JSON.parse(readFileSync(new URL(`../../${path}`, import.meta.url), 'utf8'));
const circuit = read('docs/race-engineer/circuit.json'), model = read('docs/race-engineer/model.json'), reference = read('docs/lap-comparison/circuits/9865.json');
const track = buildTrack(circuit), n = track.n, TOTAL = model.race.laps;
const mean = list => list.reduce((s, v) => s + v, 0) / list.length, round = (v, d = 3) => v == null || !Number.isFinite(v) ? null : +v.toFixed(d);
const sorted = list => [...list].sort((a, b) => a - b), share = (list, q) => { const s = sorted(list), at = (s.length - 1) * q, i = Math.floor(at); return s[i] + (at - i) * ((s[i + 1] ?? s[i]) - s[i]); }, median = list => share(list, 0.5);
const range = (list, d = 3) => [round(share(list, 0.025), d), round(share(list, 0.975), d)];

// --- OpenF1, kept on disk --------------------------------------------------------------------------------------

const CACHE = new URL('data/openf1/', import.meta.url);
mkdirSync(CACHE, { recursive: true });
async function get(path) {
  const file = new URL(`${path.replace(/[^\w.=-]+/g, '_')}.json`, CACHE);
  for (let tries = 0; !existsSync(file); tries++) {
    if (tries === 6) throw new Error(`OpenF1 did not answer: ${path}`);
    await new Promise(r => setTimeout(r, tries ? 15000 : 2200)); // the free limit is 30 calls a minute
    const reply = await fetch(`https://api.openf1.org/v1/${path}`);
    if (reply.ok) writeFileSync(file, await reply.text()); else if (reply.status === 404) writeFileSync(file, '[]'); // 404 is how it says "no rows"
  }
  return JSON.parse(readFileSync(file, 'utf8'));
}

// Every lap of a session with its tyre, and what makes it unfit to measure from.
async function session(key) {
  const [laps, stints, pits, drivers, messages, weather] = await Promise.all([0, 1, 2, 3, 4, 5].map(async i => { const what = ['laps', 'stints', 'pit', 'drivers', 'race_control', 'weather'][i]; return get(`${what}?session_key=${key}`); }));
  const names = Object.fromEntries(drivers.map(d => [d.driver_number, d.name_acronym])), slow = [];
  let since = null, kind = null; // only what slows the whole track: a yellow in one sector touches few cars, and the fit drops those laps as misfits
  for (const m of messages.sort((a, b) => stamp(a.date) - stamp(b.date))) {
    const text = m.message.toUpperCase(), now = stamp(m.date), called = text.startsWith('RED FLAG') ? 'red' : /^VIRTUAL SAFETY CAR DEPLOYED|^VSC DEPLOYED/.test(text) ? 'vsc' : text === 'SAFETY CAR DEPLOYED' ? 'sc' : null;
    if (called) { if (kind) slow.push([since, now, kind]); since = now; kind = called; }
    else if (kind && (text === 'TRACK CLEAR' || /SESSION (STARTED|RESUMED)/.test(text))) { slow.push([since, now, kind]); kind = null; }
  }
  if (kind) slow.push([since, Infinity, kind]);
  const rows = [], visits = new Set(pits.map(p => `${p.driver_number} ${p.lap_number}`));
  for (const [number, list] of Object.entries(Object.groupBy(laps, l => l.driver_number))) {
    const own = stints.filter(s => s.driver_number === +number && s.lap_end >= s.lap_start).sort((a, b) => a.lap_start - b.lap_start);
    let fitted = own[0];
    for (const l of list.sort((a, b) => a.lap_number - b.lap_number)) {
      const now = own.findLast(s => l.lap_number >= s.lap_start) ?? own[0];
      // Tyres can only change in the pit lane. OpenF1 has one 2026 car on slicks six laps before it stopped.
      if (now !== fitted && (!pits.length || visits.has(`${number} ${l.lap_number - 1}`) || l.is_pit_out_lap)) fitted = now;
      if (!fitted) continue;
      const start = l.date_start ? stamp(l.date_start) : null, end = start + l.lap_duration;
      rows.push({ raw: l, number: +number, driver: names[number], lap: l.lap_number, start, end, seconds: l.lap_duration, tyre: fitted.compound, stint: `${number}-${fitted.stint_number}`, age: fitted.tyre_age_at_start + l.lap_number - Math.min(fitted.lap_start, l.lap_number) + 1,
        enters: visits.has(`${number} ${l.lap_number}`), leaves: !!l.is_pit_out_lap, slow: start ? slow.find(([a, b]) => start < b && end > a)?.[2] ?? null : null });
    }
  }
  for (const list of Object.values(Object.groupBy(rows.filter(r => r.seconds), r => r.lap))) list.sort((a, b) => a.end - b.end).forEach((r, i) => { r.close = i > 0 && r.end - list[i - 1].end < 1.5; });
  return { key, rows, weather, messages, timed: rows.filter(r => r.seconds && r.start) };
}
const clean = r => r.lap > 1 && !r.enters && !r.leaves && !r.slow;

// --- Least squares with one column per driver, lap and so on ---------------------------------------------------

// Each row is { y, terms: [[name, value]] }. A faint pull to zero settles columns that the data can't tell apart.
function solve(rows, tiny = 1e-6) {
  const at = new Map(); for (const r of rows) for (const [k] of r.terms) if (!at.has(k)) at.set(k, at.size);
  const m = at.size, A = Array.from({ length: m }, () => new Float64Array(m)), b = new Float64Array(m), centre = median(rows.map(r => r.y));
  for (const r of rows) { const w = r.weight ?? 1; for (const [k, u] of r.terms) { const i = at.get(k); b[i] += w * u * (r.y - centre); for (const [j, v] of r.terms) A[i][at.get(j)] += w * u * v; } }
  for (let i = 0; i < m; i++) A[i][i] += tiny;
  for (let i = 0; i < m; i++) for (let j = 0; j <= i; j++) { let s = A[i][j]; for (let k = 0; k < j; k++) s -= A[i][k] * A[j][k]; A[i][j] = i === j ? Math.sqrt(s) : s / A[j][j]; }
  for (let i = 0; i < m; i++) { for (let k = 0; k < i; k++) b[i] -= A[i][k] * b[k]; b[i] /= A[i][i]; }
  for (let i = m - 1; i >= 0; i--) { for (let k = i + 1; k < m; k++) b[i] -= A[k][i] * b[k]; b[i] /= A[i][i]; }
  const value = k => at.has(k) ? b[at.get(k)] : undefined;
  return { value, centre, says: r => centre + r.terms.reduce((s, [k, u]) => s + u * (value(k) ?? 0), 0) };
}
// Spins, damage and traffic jams leave laps far from the rest, so those go and the sum is done again.
function settle(rows) {
  let keep = rows, fit = solve(keep);
  for (let turn = 0; turn < 4; turn++) { const miss = rows.map(r => r.y - fit.says(r)), spread = 1.4826 * median(keep.map(r => Math.abs(r.y - fit.says(r)))); keep = rows.filter((_, i) => Math.abs(miss[i]) < 4 * spread); fit = solve(keep); }
  return { fit, keep };
}
function chance(seed) { let a = seed; return () => { a = (a + 0x6d2b79f5) | 0; let t = Math.imul(a ^ (a >>> 15), 1 | a); t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t; return ((t ^ (t >>> 14)) >>> 0) / 4294967296; }; }
// Ranges come from drawing whole drivers again and again, since one driver's laps are all alike.
function redraw(rows, times, ask) {
  const next = chance(38), groups = Object.values(Object.groupBy(rows, r => r.driver)), out = [];
  for (let i = 0; i < times; i++) { const drawn = groups.flatMap((_, j) => groups[Math.floor(next() * groups.length)].map(r => ({ ...r, terms: r.terms.map(([k, v]) => k.startsWith('driver') ? [`${k} ${j}`, v] : [k, v]) }))); const a = ask(solve(drawn), drawn); if (a) out.push(a); }
  return out;
}

// --- 1. The hard tyre ------------------------------------------------------------------------------------------

const DRY = { SOFT: 1, MEDIUM: 1, HARD: 1 }, TIMES = 300;
async function slicks(keys) {
  const rows = (await Promise.all(keys.map(session))).flatMap(s => s.timed.filter(r => clean(r) && DRY[r.tyre]).map(r => ({ ...r, driver: `${s.key} ${r.driver}`, y: r.seconds, terms: [[`driver ${s.key} ${r.driver}`, 1], [`lap ${s.key} ${r.lap}`, 1], ['close', +r.close], ...(r.tyre === 'MEDIUM' ? [] : [[`offset ${r.tyre}`, 1]]), [`wear ${r.tyre}`, r.age]] })));
  const { fit, keep } = settle(rows), draws = redraw(keep, TIMES, f => f), out = {};
  for (const tyre of Object.keys(DRY)) {
    const own = keep.filter(r => r.tyre === tyre); if (!own.length) continue;
    const at = (f, age) => (f.value(`offset ${tyre}`) ?? 0) + (f.value(`wear ${tyre}`) - (f.value('wear MEDIUM') ?? 0)) * age, seen = draws.filter(f => f.value(`wear ${tyre}`) !== undefined);
    out[tyre] = { laps: own.length, drivers: new Set(own.map(r => r.driver)).size, stints: new Set(own.map(r => r.driver + r.stint)).size, oldest: Math.max(...own.map(r => r.age)), offset: round(fit.value(`offset ${tyre}`) ?? 0), wear: round(fit.value(`wear ${tyre}`), 4), wearRange: range(seen.map(f => f.value(`wear ${tyre}`)), 4),
      ...(tyre === 'MEDIUM' ? {} : { offsetRange: range(seen.map(f => f.value(`offset ${tyre}`))), slowerAtTenLaps: round(at(fit, 10)), slowerAtTenLapsRange: range(seen.map(f => at(f, 10))) }) };
  }
  return out;
}
// Practice: the same driver in the same session on two tyres. Nobody publishes the fuel, which is worth more than the tyres are.
async function practice(key) {
  const { timed } = await session(key), laps = timed.filter(r => clean(r) && DRY[r.tyre]), quickest = Math.min(...laps.map(r => r.seconds)), runs = [], gaps = {};
  for (const own of Object.values(Object.groupBy(laps, r => r.driver))) {
    const best = Object.fromEntries(Object.keys(DRY).map(t => [t, own.filter(r => r.tyre === t && r.seconds < 1.03 * quickest).map(r => r.seconds)]).filter(([, l]) => l.length).map(([t, l]) => [t, Math.min(...l)]));
    for (const [a, b] of [['HARD', 'MEDIUM'], ['HARD', 'SOFT'], ['MEDIUM', 'SOFT']]) if (best[a] && best[b]) (gaps[`${a} minus ${b}`] ??= []).push(best[a] - best[b]);
    for (const run of Object.values(Object.groupBy(own, r => r.stint))) { // five or more laps in a row near one pace is a long run
      const middle = median(run.map(r => r.seconds)), steady = run.filter(r => Math.abs(r.seconds / middle - 1) < 0.015); if (steady.length < 6) continue;
      const x = mean(steady.map(r => r.age)), y = mean(steady.map(r => r.seconds)); runs.push({ tyre: run[0].tyre, laps: steady.length, slope: steady.reduce((s, r) => s + (r.age - x) * (r.seconds - y), 0) / steady.reduce((s, r) => s + (r.age - x) ** 2, 0) });
    }
  }
  return { key, laps: Object.fromEntries(Object.keys(DRY).map(t => [t, laps.filter(r => r.tyre === t).length])), bestLapGap: Object.fromEntries(Object.entries(gaps).map(([k, l]) => [k, { drivers: l.length, middle: round(median(l)), from: round(share(l, 0.25)), to: round(share(l, 0.75)) }])),
    longRuns: Object.fromEntries(Object.keys(DRY).map(t => [t, runs.filter(r => r.tyre === t)]).filter(([, l]) => l.length).map(([t, l]) => [t, { runs: l.length, laps: l.reduce((s, r) => s + r.laps, 0), secondsPerLap: round(median(l.map(r => r.slope))), from: round(share(l.map(r => r.slope), 0.25)), to: round(share(l.map(r => r.slope), 0.75)) }])) };
}
const hard = { race2025: await slicks([9869]), check2023: await slicks([9205]), both: await slicks([9205, 9869]), practice: [] };
for (const key of [9198, 9859, 11405, 11406]) hard.practice.push(await practice(key));

// --- 2. Grip on a wet track -------------------------------------------------------------------------------------

// Turns a speed trace from OpenF1 into speed at each place on the track, as laps.mjs does.
const turn = { re: 1.0010203676992118, im: 0.004083082830011549, x: 143.4759470340519, y: 281.195482052688 }; // printed by circuit.mjs
const path = reference.points.map(([x, y]) => [turn.re * x - turn.im * y + turn.x, turn.im * x + turn.re * y + turn.y]), places = path.map(([p, q]) => {
  let best = [Infinity];
  circuit.middle.forEach(([ax, ay], i) => { const [bx, by] = circuit.middle[(i + 1) % n], dx = bx - ax, dy = by - ay, f = Math.min(Math.max(((p - ax) * dx + (q - ay) * dy) / (dx * dx + dy * dy), 0), 1), away = Math.hypot(p - ax - f * dx, q - ay - f * dy); if (away < best[0]) best = [away, i + f]; });
  return best[1];
});
for (let i = 1; i < places.length; i++) while (places[i] < places[i - 1] - n / 2) places[i] += n;
function onTrack(built) {
  const step = reference.length / reference.points.length, m = places.length;
  const at = built.grid.map(d => { const a = (d + reference.lines[0]) / step, i = Math.floor(a), j = ((i % m) + m) % m, turns = Math.floor(i / m) * n, u = places[j] + turns, v = (j + 1 < m ? places[j + 1] : places[0] + n) + turns; return u + (a - i) * (v - u); });
  for (let i = 1; i < at.length; i++) at[i] = Math.max(at[i], at[i - 1] + 1e-6);
  const first = Math.ceil(at[0]), out = new Array(n); interp(Array.from({ length: n }, (_, i) => first + i), at, built.speed).forEach((v, i) => { out[(first + i) % n] = v; });
  return out;
}
const day = seconds => new Date(seconds * 1000).toISOString().slice(0, -1);
async function trace(key, row) {
  const lap = findLap([row.raw], row.number, row.seconds); if (!lap) return null;
  const window = `session_key=${key}&driver_number=${row.number}&date>=${day(lap.start - 5)}&date<=${day(lap.start + lap.seconds + 5)}`;
  const feed = readFeed(lap, await get(`car_data?${window}`), await get(`location?${window}`)); if (!feed) return null;
  const built = rebuild(feed, reference); return built.check < 0.25 ? { driver: row.driver, tyre: row.tyre, lap: row.lap, seconds: row.seconds, speed: onTrack(built) } : null;
}

// Past the climb on to the pit straight, the drawn line has a kink twice as tight as the path real cars take. It never matters in the dry, where
// the car is short of power there. In the wet it made the model brake for a bend that real cars take flat, so there the bend comes from real cars.
const KINK = [690, 768], m = path.length, real = path.map((b, i) => { const a = path[(i + m - 4) % m], c = path[(i + 4) % m], one = [b[0] - a[0], b[1] - a[1]], two = [c[0] - b[0], c[1] - b[1]]; return 2 * (one[0] * two[1] - one[1] * two[0]) / (Math.hypot(...one) * Math.hypot(...two) * Math.hypot(c[0] - a[0], c[1] - a[1])); });
const bend = track.bend.map((b, i) => i >= KINK[0] && i <= KINK[1] ? interp([i], places, real)[0] : b), smooth = { ...track, bend };
const run = (grip, { road = smooth, fuel = SETUP.fuel, air = track.density, ...more } = {}) => lapOf({ ...model, car: { ...model.car, ...Object.fromEntries(Object.entries(more).map(([k, v]) => [k, model.car[k] * v])) } }, { ...road, density: air }, { ...SETUP, fuel }, model.usual, { flap: false, grip });
const gripFor = (seconds, how) => { let a = 0.3, b = 1.3; for (let i = 0; i < 24; i++) { const g = (a + b) / 2; if (run(g, how).lap > seconds) a = g; else b = g; } return (a + b) / 2; };
const plain = run(0.8).speed, slowest = []; for (let i = 0; i < n; i++) if (plain[i] < 70 && Array.from({ length: 25 }, (_, k) => plain[(i + k - 12 + n) % n]).every(v => v >= plain[i])) slowest.push(i);
const corner = (speed, i) => 3.6 * Math.min(...Array.from({ length: 21 }, (_, k) => speed[(i + k - 10 + n) % n])), corners = speed => slowest.map(i => corner(speed, i));
// The model is too quick in slow corners even in the dry, so the fair question is how much slower the corners got.
const dryLaps = read('projects/38-race-engineer/results/laps.json').slice(1), dryRuns = dryLaps.map(o => { const r = lapOf(model, { ...track, density: o.air }, { ...SETUP }, model.usual), c = corners(o.speed); return { corners: corners(r.speed), corner: corners(r.speed).map((v, i) => v - c[i]), miss: mean(o.speed.map((v, i) => 3.6 * Math.abs(v - r.speed[i]))) }; });
const dryCorners = { real: mean(dryLaps.flatMap(o => corners(o.speed))), model: mean(dryRuns.flatMap(r => r.corners)) };
const gripOfCorners = (o, how) => { let a = 0.3, b = 1.3; const real = mean(corners(o.speed)) * dryCorners.model / dryCorners.real; for (let i = 0; i < 20; i++) { const g = (a + b) / 2; if (mean(corners(run(g, how).speed)) < real) a = g; else b = g; } return (a + b) / 2; };

const quali = await session(9627), density = mean(quali.weather.map(w => w.pressure * 100 / (287.05 * (w.air_temperature + 273.15)))), wet = [];
for (const list of Object.values(Object.groupBy(quali.timed.filter(r => !r.leaves && ['WET', 'INTERMEDIATE'].includes(r.tyre)), r => r.driver + r.tyre))) { const row = list.sort((a, b) => a.seconds - b.seconds)[0]; if (row.seconds < 95) { const t = await trace(9627, row); if (t) wet.push(t); } }
const top = Object.fromEntries(['WET', 'INTERMEDIATE'].map(t => [t, Math.min(...wet.filter(o => o.tyre === t).map(o => o.seconds))])), pushed = wet.filter(o => o.seconds < 1.07 * top[o.tyre]); // the sport's own 107% line, which drops laps spoiled by flags
const people = [...new Set(pushed.map(o => o.driver))].sort(), learn = pushed.filter(o => people.indexOf(o.driver) % 2 === 0), held = pushed.filter(o => people.indexOf(o.driver) % 2);
const missed = (list, how = {}) => mean(list.map(o => { const r = run(gripFor(o.seconds, { air: density, ...how }), { air: density, ...how }); return mean(o.speed.map((v, i) => 3.6 * Math.abs(v - r.speed[i]))); }));
const MOST = { traction: 1 / model.car.traction, braking: 1 / model.car.braking };
function tune(list, keys) {
  let best = Object.fromEntries(keys.map(k => [k, 1])), cost = missed(list, best);
  for (let size = 0.2; size > 0.02; size /= 2) for (let found = true; found;) { found = false; for (const k of keys) for (const way of [1, -1]) { const next = { ...best, [k]: Math.min(best[k] * (1 + way * size), MOST[k] ?? Infinity) }, c = missed(list, next); if (c < cost - 1e-4) { best = next; cost = c; found = true; } } }
  return best;
}
const report = (name, how, list = held) => {
  const gaps = list.map(o => { const h = { air: density, ...how }, g = gripFor(o.seconds, h), r = run(g, h), c = corners(o.speed), from = gripOfCorners(o, h); return { g, corner: corners(r.speed).map((v, i) => v - c[i]), top: 3.6 * (Math.max(...r.speed) - Math.max(...o.speed)), from, lap: 100 * (run(from, h).lap / o.seconds - 1) }; });
  return { name, factors: Object.fromEntries(Object.entries(how).filter(([k]) => k !== 'road').map(([k, v]) => [k, round(v)])), laps: list.length, speedMiss: round(missed(list, how), 1), cornerMiss: round(mean(gaps.flatMap(g => g.corner.map(Math.abs))), 1), cornerBias: round(mean(gaps.flatMap(g => g.corner)), 1), topSpeedMiss: round(mean(gaps.map(g => Math.abs(g.top))), 1),
    gripFromLapTime: round(mean(gaps.map(g => g.g))), gripFromCornerDrop: round(mean(gaps.map(g => g.from))), lapTimeMissUsingCornerDrop: round(mean(gaps.map(g => Math.abs(g.lap))), 1) };
};
const grip = { trials: [report('one grip factor, drawn line', { road: track }), report('one grip factor', {})] }, TYRES = { traction: tune(learn, ['traction']), both: tune(learn, ['traction', 'braking']), all: tune(learn, ['traction', 'braking', 'downforce', 'drag']) };
grip.trials.push(report('and its own traction', TYRES.traction), report('and its own traction and braking', TYRES.both), report('and its own traction, braking, downforce and drag', TYRES.all));
const inters = pushed.filter(o => o.tyre === 'INTERMEDIATE'), wets = pushed.filter(o => o.tyre === 'WET');
grip.acrossTyres = [report('traction tuned on intermediate laps, tested on wet-tyre laps', tune(inters, ['traction']), wets), report('traction tuned on wet-tyre laps, tested on intermediate laps', tune(wets, ['traction']), inters)];
grip.dryForComparison = { laps: dryLaps.length, speedMiss: round(mean(dryRuns.map(r => r.miss)), 1), cornerMiss: round(mean(dryRuns.flatMap(r => r.corner.map(Math.abs))), 1), cornerBias: round(mean(dryRuns.flatMap(r => r.corner)), 1) };
grip.kink = { from: KINK[0], to: KINK[1], bend: [...bend.slice(KINK[0], KINK[1] + 1)].map(v => round(v, 6)), dryQualifyingLapChange: round(lapOf(model, smooth, SETUP, model.usual).lap - lapOf(model, track, SETUP, model.usual).lap), dryRaceLapChange: round(run(model.race.grip, { fuel: 50 }).lap - run(model.race.grip, { fuel: 50, road: track }).lap) };
grip.qualifying2024 = Object.fromEntries([['WET', wets], ['INTERMEDIATE', inters]].map(([t, list]) => { const g = list.map(o => gripFor(o.seconds, { air: density, ...TYRES.traction })); return [t, { laps: list.length, seconds: [Math.min(...list.map(o => o.seconds)), Math.max(...list.map(o => o.seconds))], grip: round(median(g)), gripRange: [round(Math.min(...g)), round(Math.max(...g))] }]; }));

// --- 3. Real conditions, lap by lap ------------------------------------------------------------------------------

const WET = { INTERMEDIATE: 1, WET: 1 }, short = { SOFT: 'soft', INTERMEDIATE: 'intermediate', WET: 'wet' };
const r24 = await session(9636), r26 = await session(11412);

// An average car's time on every lap, on each tyre: driver and lap get a column each, so a slow car on a quick lap confuses nothing.
function conditions(race, wears) {
  const rows = race.timed.filter(r => clean(r) && short[r.tyre]).map(r => ({ ...r, y: r.seconds, terms: [[`driver ${r.driver}`, 1], [`${r.tyre} ${r.lap}`, 1], ['close', +r.close], ...(wears && DRY[r.tyre] ? [['wear', r.age]] : [])] }));
  const { fit, keep } = settle(rows), drivers = [...new Set(keep.map(r => r.driver))], level = mean(drivers.map(d => fit.value(`driver ${d}`)));
  const own = (r, f = fit) => (f.value(`driver ${r.driver}`) ?? NaN) - level + +r.close * f.value('close') + (wears && DRY[r.tyre] ? f.value('wear') * r.age : 0), noise = Math.sqrt(mean(keep.map(r => (r.y - fit.says(r)) ** 2)));
  return { fit, keep, own, noise, base: fit.centre + level, wear: fit.value('wear'), offered: rows.length };
}
const c24 = conditions(r24, false), c26 = conditions(r26, true);
const wearDraws = redraw(c26.keep, TIMES, f => f.value('wear'));

// What a stop costs in 2026, split between the lap into the pits and the lap out, from stops between dry laps.
const dryStops = r26.timed.filter(r => r.tyre === 'SOFT' && r.lap > 24 && r.lap < 57 && (r.enters || r.leaves)).map(r => ({ enters: r.enters, y: r.seconds - c26.own(r) - c26.base - (c26.fit.value(`SOFT ${r.lap}`) ?? NaN) })).filter(r => Number.isFinite(r.y));
const into = dryStops.filter(r => r.enters).map(r => r.y), outOf = dryStops.filter(r => !r.enters).map(r => r.y), stop26 = { stops: into.length, lapIn: round(median(into), 2), lapInRange: [0.25, 0.75].map(q => round(share(into, q), 2)), lapOut: round(median(outOf), 2), lapOutRange: [0.25, 0.75].map(q => round(share(outOf, q), 2)) };
stop26.total = round(stop26.lapIn + stop26.lapOut, 2);

// Each lap's time on each tyre for an average car, in clear air, on new tyres where wear could be measured. Laps in and out of the pits are
// used only where a tyre has under three clean laps, with the cost of the stop taken off, and say so.
function table(race, c, stops) {
  const out = {}, last = Math.max(...race.rows.map(r => r.lap));
  for (let lap = 2; lap <= last; lap++) {
    const all = race.timed.filter(r => r.lap === lap), slow = Object.entries(Object.groupBy(all.filter(r => r.slow), r => r.slow)).sort((a, b) => b[1].length - a[1].length)[0]?.[0];
    const entry = { start: day(Math.min(...all.map(r => r.start))).slice(11, 19), cars: all.length, neutral: slow ?? null, seconds: round(median(all.map(r => r.seconds)), 2), tyres: {} };
    for (const tyre of Object.keys(short)) {
      const good = c.keep.filter(r => r.lap === lap && r.tyre === tyre).map(r => r.y - c.own(r)), pits = good.length < 3 && stops && !slow ? all.filter(r => r.tyre === tyre && (r.enters !== r.leaves)).map(r => r.seconds - c.own(r) - (r.enters ? stops.lapIn : stops.lapOut)).filter(Number.isFinite) : [];
      const list = [...good, ...pits]; if (!list.length || slow) continue;
      const centre = pits.length ? median(list) : mean(list), spread = Math.max(list.length > 2 ? Math.sqrt(mean(list.map(v => (v - mean(list)) ** 2)) * list.length / (list.length - 1)) : 0, c.noise, pits.length ? 2 : 0), margin = 2 * spread / Math.sqrt(list.length);
      entry.tyres[short[tyre]] = { seconds: round(centre, 2), low: round(centre - margin, 2), high: round(centre + margin, 2), clean: good.length, fromStops: pits.length };
    }
    out[lap] = entry;
  }
  return out;
}
const t24 = table(r24, c24, null), t26 = table(r26, c26, stop26);

// 2024 cars are the model's own kind, so grip comes straight from the lap time. Wear of intermediates can't be told from the changing track, so it is inside.
const slip = TYRES.traction, toGrip = (seconds, lap, wetTyre) => round(gripFor(seconds, { fuel: fuelOn(model.race, lap), ...(wetTyre ? slip : {}) }), 4);
const attach = (races, turnInto) => { for (const [lap, e] of Object.entries(races)) for (const [name, t] of Object.entries(e.tyres)) { const wetTyre = name !== 'soft'; t.grip = toGrip(turnInto(t.seconds, +lap), +lap, wetTyre); t.gripLow = toGrip(turnInto(t.high, +lap), +lap, wetTyre); t.gripHigh = toGrip(turnInto(t.low, +lap), +lap, wetTyre); } };
attach(t24, s => s);
// 2026 cars are not, so a lap there counts only as a share of the same race's dry pace on new softs, and our car is given that same share.
const DRYLAPS = [41, 56], softs = Object.entries(t26).filter(([l, e]) => +l >= DRYLAPS[0] && +l <= DRYLAPS[1] && e.tyres.soft).map(([l, e]) => [+l, e.tyres.soft.seconds]), middle = mean(softs.map(([l]) => l)), dry26 = median(softs.map(([l, s]) => s + model.day.fuel * -(l - middle)));
const dryAt = lap => dry26 + model.day.fuel * (lap - middle), softGrip = model.race.grip * (1 + model.race.offset.SOFT), ownDry = Array.from({ length: TOTAL + 1 }, (_, lap) => lap ? run(softGrip, { fuel: fuelOn(model.race, lap) }).lap : 0);
for (const [lap, e] of Object.entries(t26)) for (const t of Object.values(e.tyres)) t.share = round(t.seconds / dryAt(+lap), 4);
attach(t26, (s, lap) => s / dryAt(lap) * ownDry[lap]);
const steady = (() => { const x = mean(softs.map(([l]) => l)), y = mean(softs.map(([, s]) => s)); return softs.reduce((a, [l, s]) => a + (l - x) * (s - y), 0) / softs.reduce((a, [l]) => a + (l - x) ** 2, 0); })();
// The same share of 2024's own worth: how much does fuel, which we can't see in 2026, matter to the share?
const usable = (race, c, t) => { const laps = Object.entries(t), measured = laps.filter(([, e]) => Object.values(e.tyres).some(x => x.clean >= 3)); return { laps: TOTAL, raced: laps.length + 1, measuredLaps: measured.length, shareOfRaceLaps: round(measured.length / (laps.length + 1), 2), carLaps: race.timed.length, cleanCarLaps: c.keep.length, shareOfCarLaps: round(c.keep.length / race.rows.length, 2), neutralLaps: laps.filter(([, e]) => e.neutral).map(([l]) => +l), noMeasure: laps.filter(([, e]) => !Object.values(e.tyres).some(x => x.clean >= 3)).map(([l]) => +l) }; };

// Does grip read from 2024 race lap times give the right speeds? The traction came from qualifying, so these laps are new to it.
const checks = [];
for (const [who, lap] of [['VER', 20], ['VER', 60], ['OCO', 20], ['OCO', 60], ['RUS', 12], ['RUS', 50]]) {
  const row = r24.timed.find(r => r.driver === who && r.lap === lap), o = row && await trace(9636, row); if (!o) { checks.push({ driver: who, lap, speedMiss: null }); continue; }
  const miss = how => { const h = { fuel: fuelOn(model.race, lap), ...how }, r = run(gripFor(o.seconds, h), h); return round(mean(o.speed.map((v, i) => 3.6 * Math.abs(v - r.speed[i]))), 1); };
  checks.push({ driver: who, lap, seconds: o.seconds, grip: round(gripFor(o.seconds, { fuel: fuelOn(model.race, lap), ...slip })), speedMiss: miss(slip), speedMissOneFactor: miss({}) });
}

// --- 4. When to change tyres --------------------------------------------------------------------------------------

const change = {};
for (const [lap, e] of Object.entries(t26)) if (e.tyres.soft && e.tyres.intermediate) { const s = e.tyres.soft, i = e.tyres.intermediate, by = s.seconds - i.seconds, give = Math.hypot(s.high - s.seconds, i.high - i.seconds); change[lap] = { softMinusIntermediate: round(by, 1), low: round(by - give, 1), high: round(by + give, 1), intermediateSeconds: i.seconds, intermediateShareOfDry: i.share, soft: s, intermediate: i }; }

// Could the table have told a driver what their stops would cost? Leave each driver out, take their pace from laps away from the stops, then predict the laps round them.
const tests = [];
for (const d of [...new Set(r26.timed.map(r => r.driver))]) {
  const rest = { ...r26, rows: r26.rows.filter(r => r.driver !== d), timed: r26.timed.filter(r => r.driver !== d) }, c = conditions(rest, true), t = table(rest, c, stop26), mine = r26.timed.filter(r => r.driver === d);
  const says = r => { const v = t[r.lap]?.tyres[short[r.tyre]]; return v ? v.seconds + (DRY[r.tyre] ? c.wear * r.age : 0) + (r.enters ? stop26.lapIn : 0) + (r.leaves ? stop26.lapOut : 0) : null; };
  const pace = mine.filter(r => clean(r) && ((r.lap > 1 && r.lap < 14) || (r.lap > 24 && r.lap < 58))).map(r => r.seconds - says(r)); if (pace.length < 20) continue;
  for (const [name, a, b] of [['to slicks', 14, 20], ['to intermediates', 59, 65]]) { const some = mine.filter(r => r.lap >= a && r.lap <= b), told = some.map(says); if (some.length === b - a + 1 && told.every(v => v != null)) tests.push({ driver: d, change: name, miss: round(some.reduce((s, r) => s + r.seconds, 0) - told.reduce((s, v) => s + v + median(pace), 0), 1) }); else tests.push({ driver: d, change: name, miss: null }); }
}
const scored = tests.filter(t => t.miss != null);

// Full wets against intermediates: no race lap compares them, so only qualifying, in the minutes when both were out.
async function bothOut(key) {
  const s = await session(key), rows = s.timed.filter(r => !r.leaves && WET[r.tyre] && r.seconds < 95 && !r.slow).sort((a, b) => a.start - b.start), first = rows.findIndex(r => r.tyre === 'INTERMEDIATE'), since = rows[first]?.start;
  const near = rows.filter(r => Math.abs(r.start - since) < 300), pick = t => near.filter(r => r.tyre === t).map(r => round(r.seconds, 1));
  const same = []; for (const list of Object.values(Object.groupBy(rows, r => r.driver))) { const w = list.filter(r => r.tyre === 'WET' && r.start > since - 420), i = list.filter(r => r.tyre === 'INTERMEDIATE' && r.start < since + 420); if (w.length && i.length) same.push({ driver: list[0].driver, wet: Math.min(...w.map(r => r.seconds)), intermediate: Math.min(...i.map(r => r.seconds)) }); }
  return { key, firstIntermediate: day(since).slice(11, 19), wetLaps: pick('WET'), intermediateLaps: pick('INTERMEDIATE'), sameDriverWithinMinutes: same };
}
const wetOrInter = [await bothOut(9627), await bothOut(11408)];
const sprint = await session(9635), rained = sprint.weather.filter(w => w.rainfall).map(w => stamp(w.date)), wetFlag = r => rained.some(t => t >= r.start && t <= r.end), sprintLaps = Object.values(Object.groupBy(sprint.timed.filter(r => clean(r)), r => r.lap)).map(l => ({ lap: l[0].lap, seconds: round(median(l.map(r => r.seconds)), 2), rain: l.filter(wetFlag).length > l.length / 2 }));

// The 2026 race as a plan: on to slicks, maybe new softs in between, then back to intermediates, adding up only laps that were measured.
const WINDOWS = { toSlicks: [14, 17], toIntermediates: [59, 62], softs: [18, 58], shortest: 8 };
function replay(stops) {
  let total = 0, age = 0, tyre = 0;
  for (let lap = 2; lap <= TOTAL; lap++) { const wetTyre = tyre === 0 || tyre === stops.length; age++; total += t26[lap].tyres[wetTyre ? 'intermediate' : 'soft'].seconds + (wetTyre ? 0 : c26.wear * age); if (stops[tyre] === lap) { total += stop26.total; tyre++; age = 0; } }
  return total;
}
const plans = { 2: [], 3: [], 4: [] };
for (let a = WINDOWS.toSlicks[0]; a <= WINDOWS.toSlicks[1]; a++) for (let z = WINDOWS.toIntermediates[0]; z <= WINDOWS.toIntermediates[1]; z++) {
  plans[2].push([a, z]);
  for (let b = a + WINDOWS.shortest; b <= Math.min(z - WINDOWS.shortest, WINDOWS.softs[1]); b++) { plans[3].push([a, b, z]); for (let c = b + WINDOWS.shortest; c <= z - WINDOWS.shortest; c++) plans[4].push([a, b, c, z]); }
}
const quickest = Object.fromEntries(Object.entries(plans).map(([k, list]) => { const [stops, total] = list.map(p => [p, replay(p)]).sort((x, y) => x[1] - y[1])[0]; return [k, { stops, total: round(total, 1) }]; }));
const done = Object.values(Object.groupBy(r26.timed.filter(r => r.enters), r => r.driver)).map(l => l.length), really = { 2: done.filter(v => v === 2).length, 3: done.filter(v => v === 3).length, other: done.filter(v => v !== 2 && v !== 3).length };
for (const [lap, e] of Object.entries(t24)) for (const t of Object.values(e.tyres)) t.shareOfModelDry = round(t.seconds / ownDry[lap], 4);

const worth = model.day.wear.MEDIUM / model.race.wear.MEDIUM, h = hard.race2025.HARD; // seconds for all of the grip, as fit.mjs had it
const asGrip = { offset: round(-h.offset / worth, 5), offsetRange: h.offsetRange.map(v => round(-v / worth, 5)).reverse(), wear: round(model.race.wear.MEDIUM, 6), wearIs: 'the medium\'s, because the hard\'s own could not be measured', longest: h.oldest };
const advice = {
  offer: ['Replay of 2026: start on intermediates, stop for slicks at the end of lap 14 to 17, any number of new softs in between, back to intermediates at the end of lap 59 to 62.', 'Replay of 2024: the set-up only, on intermediates, with the real safety cars and red flag.', 'Hard tyre by hand in a dry race, marked as measured on few laps, for stints up to the longest seen.'],
  never: ['A wetness slider.', 'Full wets in a race.', 'Slicks in 2024, or stops outside the 2026 laps above.', 'Wear of intermediates, or what a new set of them is worth.', 'The hard tyre in the automatic search for the quickest plan.'],
};

const all = {
  about: 'Measured at Interlagos from OpenF1 by projects/38-race-engineer/wet.mjs. Ranges are 95% unless they say otherwise. Grip is the number drive() takes as `grip`, with the flap shut and the fuel of that lap.',
  advice, hardInTheModel: asGrip, hard, grip: { ...grip, raceLapChecks: checks }, wetTyreTraction: round(slip.traction),
  race2024: { session: 9636, tyres: ['intermediate'], usable: usable(r24, c24, t24), noise: round(c24.noise, 2), laps: t24 },
  race2026: { session: 11412, tyres: ['soft', 'intermediate'], usable: usable(r26, c26, t26), noise: round(c26.noise, 2), softWear: { secondsPerLap: round(c26.wear, 4), range: range(wearDraws, 4), laps: c26.keep.filter(r => r.tyre === 'SOFT').length }, stop: stop26, dry: { laps: DRYLAPS, seconds: round(dry26, 2), trendPerLap: round(steady, 4) }, laps: t26 },
  crossover: { slicksAndIntermediates2026: change, stopsPredicted: { stops: scored.length, leftOut: tests.length - scored.length, typicalMiss: round(median(scored.map(t => Math.abs(t.miss))), 1), averageMiss: round(mean(scored.map(t => t.miss)), 1), worst: Math.max(...scored.map(t => Math.abs(t.miss))), each: tests }, wetsAndIntermediates: wetOrInter },
  planner: { windows2026: WINDOWS, quickest2026: quickest, stopsReallyMade2026: really },
  sprint2024: { session: 9635, tyre: 'MEDIUM', laps: sprintLaps },
};
writeFileSync(new URL('results/wet.json', import.meta.url), `${JSON.stringify(all)}\n`);
// What the page needs to replay both races.
const laps = t => Object.entries(t).filter(([, e]) => e.neutral !== 'red').map(([lap, e]) => ({ lap: +lap, ...(e.neutral ? { neutral: e.neutral, seconds: e.seconds } : {}), ...(e.tyres.soft ? { SOFT: e.tyres.soft.grip } : {}), ...(e.tyres.intermediate ? { INTERMEDIATE: e.tyres.intermediate.grip } : {}) }));
writeFileSync(new URL('../../docs/race-engineer/rain.json', import.meta.url), `${JSON.stringify({
  kink: { from: grip.kink.from, bend: grip.kink.bend }, traction: all.wetTyreTraction, hard: { offset: asGrip.offset, wear: asGrip.wear, longest: asGrip.longest },
  races: { 2024: { laps: laps(t24), stop: null, wear: 0 }, 2026: { laps: laps(t26), stop: stop26.total, wear: all.race2026.softWear.secondsPerLap, windows: WINDOWS, plans: quickest } },
})}\n`);
console.log(JSON.stringify(all.grip.raceLapChecks)); console.log(all.race2024.usable, all.race2026.usable, all.race2024.noise, all.race2026.noise, all.race2026.softWear, stop26, all.race2026.dry);
for (const t of [t24, t26]) for (const [l, e] of Object.entries(t)) console.log(l, e.start, e.neutral ?? '', e.seconds, ...Object.entries(e.tyres).map(([k, v]) => `${k} ${v.seconds} (${v.low} to ${v.high}) ${v.clean}+${v.fromStops} grip ${v.grip} (${v.gripLow} to ${v.gripHigh}) ${v.share ?? ''}`));
for (const [l, c] of Object.entries(change)) console.log(l, c.softMinusIntermediate, c.low, c.high, 'inter', c.intermediateSeconds, c.intermediateShareOfDry, 'n', c.soft.clean, c.soft.fromStops, c.intermediate.clean, c.intermediate.fromStops);
console.log(JSON.stringify(all.crossover.stopsPredicted), JSON.stringify(wetOrInter)); console.log(JSON.stringify(all.planner), share(Object.values(t24).flatMap(e => Object.values(e.tyres).map(t => t.shareOfModelDry)), 0), wearDraws.length, hard.race2025.HARD);
