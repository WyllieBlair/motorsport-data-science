// The strategy control room's models: a tyre model that learns during the race, a simulation of
// the laps still to come, and a stand-in car that drives the visitor's own calls.
// Used by the page in the browser and by the backtest in Node, so both run the same code.

import { DRY, pitLoss, snapshot, stopLosses, median } from '../pit-wall/engine.js';

const FOLLOW = 0.6; // seconds a held-up car stays behind the car ahead
const CLOSE = 1.5; // seconds: closer than this, a car loses time in the air of the one ahead
const PASS_SPREAD = 0.45; // softness of the pace advantage needed to overtake
const MIN_STINT = 6;
const IN_LAP = 0.15; // share of a stop's cost that falls before the finish line
const SOON = 3; // laps ahead that the pit stop model looks
const ANSWER = { gap: 3.5, age: 8 }; // a rival this close, on tyres at least this old, may answer a stop
const SAFETY_CAR = { laps: 4, window: 12 }; // stops due this soon are brought forward
const SHARED = ['base', 'fuel', 'SOFT', 'MEDIUM', 'wSOFT', 'wMEDIUM', 'wHARD', 'held'];
const B = SHARED.length;

export function random(seed) {
  let a = seed >>> 0;
  return () => {
    a = (a + 0x6d2b79f5) >>> 0;
    let t = Math.imul(a ^ (a >>> 15), 1 | a);
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}
const gaussian = next => () => Math.sqrt(-2 * Math.log(1 - next())) * Math.cos(2 * Math.PI * next());

export const isDry = (race, lap = race.total) =>
  race.cars.every(c => c.tyre.slice(1, lap + 1).every(t => !t || DRY.includes(t)));

// ---- Tyre model: Bayesian linear regression on every clean lap so far ----

// Lower triangle L of a positive definite matrix, with L times its transpose equal to it.
function cholesky(a) {
  const n = a.length, l = a.map(() => new Float64Array(n));
  for (let i = 0; i < n; i++) {
    for (let j = 0; j <= i; j++) {
      let sum = a[i][j];
      for (let k = 0; k < j; k++) sum -= l[i][k] * l[j][k];
      l[i][j] = i === j ? Math.sqrt(Math.max(sum, 1e-12)) : sum / l[j][j];
    }
  }
  return l;
}
const forward = (l, b) => {
  const x = new Float64Array(b.length);
  for (let i = 0; i < x.length; i++) { let s = b[i]; for (let k = 0; k < i; k++) s -= l[i][k] * x[k]; x[i] = s / l[i][i]; }
  return x;
};
const backward = (l, b) => {
  const n = b.length, x = new Float64Array(n);
  for (let i = n - 1; i >= 0; i--) { let s = b[i]; for (let k = i + 1; k < n; k++) s -= l[k][i] * x[k]; x[i] = s / l[i][i]; }
  return x;
};

const slowLap = (race, car, n) => race.periods.some(p => p.start < car.end[n] && p.end > car.end[n] - car.time[n]);

// Laps that show a car's pace: green, not in or out of the pits, and not the first lap.
export function cleanLaps(race, upTo) {
  const rows = [], ends = [];
  for (let n = 1; n <= upTo; n++) ends[n] = race.cars.map(c => c.end[n]).filter(Number.isFinite).sort((a, b) => a - b);
  race.cars.forEach((car, d) => {
    for (let n = 2; n <= Math.min(upTo, car.time.length - 1, (car.split ?? Infinity) - 1); n++) {
      if (!Number.isFinite(car.time[n]) || !DRY.includes(car.tyre[n]) || !Number.isFinite(car.age[n])) continue;
      if (car.visits.includes(n) || car.visits.includes(n - 1) || slowLap(race, car, n)) continue;
      const before = ends[n - 1].filter(t => t < car.end[n - 1]).at(-1);
      rows.push({ d, lap: n, tyre: car.tyre[n], age: car.age[n], time: car.time[n], held: car.end[n - 1] - before < CLOSE ? 1 : 0 });
    }
  });
  return rows;
}

const inputs = r => [[0, 1], [1, r.lap], ...(r.tyre === 'HARD' ? [] : [[SHARED.indexOf(r.tyre), 1]]),
  [SHARED.indexOf(`w${r.tyre}`), r.age], [7, r.held], [B + r.d, 1]];

// Fits every clean lap up to `lap`. The prior is what earlier seasons showed, so the model starts
// from the circuit's usual tyre wear and moves as this race's laps come in.
export function fitTyres(race, lap, circuit, model) {
  let rows = cleanLaps(race, lap);
  const scale = race.usual / 90, p = model.prior, usual = median(rows.map(r => r.time));
  rows = rows.filter(r => r.time < usual * 1.05);
  const n = B + race.cars.length, wear = (p.circuit_wear[circuit] ?? 0);
  const mean = new Float64Array(n), sd = new Float64Array(n);
  [Number.isFinite(usual) ? usual : race.usual, p.fuel[0] * scale, p.SOFT[0] * scale, p.MEDIUM[0] * scale,
    ...DRY.map(c => Math.max(p.wear[c] + wear, 0.005) * scale), p.held[0] * scale].forEach((v, i) => { mean[i] = v; });
  [5, p.fuel[1] * scale, p.SOFT[1] * scale, p.MEDIUM[1] * scale, ...DRY.map(() => p.wear_sd * scale), p.held[1] * scale]
    .forEach((v, i) => { sd[i] = v; });
  // Drivers start from what their place after lap 1 usually means for pace.
  const order = race.cars.map((c, d) => [c.end[1] ?? Infinity, d]).sort((a, b) => a[0] - b[0]).map(([, d]) => d);
  order.forEach((d, place) => { mean[B + d] = p.place * (place - 9.5) * scale; sd[B + d] = p.pace_sd * scale; });

  let theta, l, kept = rows;
  for (let pass = 0; pass < 2; pass++) { // the second leaves out laps with mistakes or damage
    const a = Array.from({ length: n }, (_, i) => { const r = new Float64Array(n); r[i] = 1 / sd[i] ** 2; return r; });
    const b = mean.map((m, i) => m / sd[i] ** 2), weight = 1 / (p.noise * scale) ** 2;
    for (const r of kept) {
      const x = inputs(r);
      for (const [i, u] of x) { b[i] += weight * u * r.time; for (const [j, v] of x) a[i][j] += weight * u * v; }
    }
    l = cholesky(a);
    theta = backward(l, forward(l, b));
    if (!pass) kept = rows.filter(r => Math.abs(r.time - inputs(r).reduce((s, [i, u]) => s + u * theta[i], 0)) < 1.6 * scale);
  }
  const at = Object.fromEntries(SHARED.map((name, i) => [name, theta[i]]));
  const column = i => { const e = new Float64Array(n); e[i] = 1; return backward(l, forward(l, e)); };
  const spread = Object.fromEntries(DRY.map(c => [c, Math.sqrt(column(SHARED.indexOf(`w${c}`))[SHARED.indexOf(`w${c}`)])]));
  return {
    theta, l, laps: kept.length, rows: kept, at, spread, lapSd: p.lap_sd * scale, scale,
    offset: { SOFT: at.SOFT, MEDIUM: at.MEDIUM, HARD: 0 },
    wear: Object.fromEntries(DRY.map(c => [c, Math.max(at[`w${c}`], 0)])),
    pace: race.cars.map((_, d) => theta[B + d]),
    prior: Object.fromEntries(DRY.map((c, i) => [c, mean[4 + i]])),
  };
}

// ---- Plans for the rest of the race ----

const stintLoss = (tyres, compound, age, laps) =>
  laps * tyres.offset[compound] + tyres.wear[compound] * (laps * age + laps * (laps + 1) / 2);

// The quickest way to the flag with exactly `stops` more stops, in clear air, or null.
// state: {lap, laps, tyre, age, free}. `free` means two compounds have already been used.
// `earliest` is the first lap a stop may be made on.
export function bestPlan(tyres, state, stops, cost, limits, earliest = state.lap + 1) {
  const { lap, laps } = state, fits = (c, n) => n <= limits[c];
  let best = null;
  const offer = (loss, at, fitted) => {
    if ((state.free || fitted.some(c => c !== state.tyre)) && (!best || loss < best.loss)) best = { loss, stops: at, tyres: fitted };
  };
  if (!stops) {
    offer(stintLoss(tyres, state.tyre, state.age, laps - lap), [], []);
    if (best && !fits(state.tyre, laps - lap + state.age)) best.loss += 3 * (laps - lap + state.age - limits[state.tyre]);
    return best;
  }
  const step = stops > 1 && laps - lap > 24 ? 2 : 1;
  for (let a = earliest; a <= laps - MIN_STINT * stops; a += stops > 1 && a > earliest ? step : 1) {
    const over = Math.max(state.age + a - lap - limits[state.tyre], 0);
    const first = stintLoss(tyres, state.tyre, state.age, a - lap) + cost + 3 * over;
    if (stops === 1) {
      for (const c of DRY) if (fits(c, laps - a)) offer(first + stintLoss(tyres, c, 0, laps - a), [a], [c]);
      continue;
    }
    for (let b = a + MIN_STINT; b <= laps - MIN_STINT; b += step) {
      for (const c of DRY) {
        if (!fits(c, b - a)) continue;
        const two = first + stintLoss(tyres, c, 0, b - a) + cost;
        if (best && two >= best.loss) continue;
        for (const e of DRY) if (fits(e, laps - b)) offer(two + stintLoss(tyres, e, 0, laps - b), [a, b], [c, e]);
      }
    }
  }
  return best;
}

const usedTwo = (car, done) => new Set(car.tyre.slice(1, done + 1).filter(Boolean)).size > 1;
// The longest stint worth planning: the longest seen at this circuit or, if greater, a long one anywhere.
export const limitsFor = (model, circuit, laps) =>
  Object.fromEntries(DRY.map(c => [c, Math.round(Math.max(model.max_stint[circuit]?.[c] ?? 0, model.max_stint.any[c]) * laps)]));

// ---- Simulating the rest of the race ----

// The best plan that stops within the next few laps, and the best ones that don't.
function soonOrLater(tyres, state, cost, limits) {
  const soon = [], first = Math.min(state.lap + 2, state.laps - 1);
  for (const tyre of DRY) {
    const then = { lap: first, laps: state.laps, tyre, age: 0, free: state.free || tyre !== state.tyre };
    for (const k of [0, 1]) {
      const rest = bestPlan(tyres, then, k, cost, limits, first + MIN_STINT);
      if (rest) soon.push({ stops: [first, ...rest.stops], tyres: [tyre, ...rest.tyres], score: rest.loss });
    }
  }
  const later = [0, 1, 2].map(k => bestPlan(tyres, state, k, cost, limits, state.lap + SOON + 1)).filter(Boolean)
    .map(plan => ({ ...plan, score: plan.loss }));
  return { soon, later };
}

// Everything known after `lap`, ready to simulate: each car's gap, tyres, pace and likely plans.
// `chances` can give, by driver, the pit stop model's chance of a stop within three laps.
export function outlook(whole, lap, name, circuit, model, { chances } = {}) {
  // The usual lap time comes from the laps so far, not from the whole race.
  const race = { ...whole, usual: median(whole.cars.flatMap(c => c.time.slice(1, lap + 1))) };
  const view = snapshot(race, lap), tyres = fitTyres(race, lap, circuit, model);
  const seen = { ...race, cars: race.cars.filter(c => !c.split) }; // a stand-in's laps are not evidence
  const cost = pitLoss(seen, lap, circuit, model), now = pitLoss(seen, lap, circuit, model, view.status);
  const limits = limitsFor(model, circuit, race.total);
  const cars = view.rows.filter(r => Number.isFinite(r.behind)).map(r => {
    const next = r.inPit && r.car.pit.includes(r.done), n = r.done + (next ? 1 : 0); // already on its new tyres
    const tyre = DRY.includes(r.car.tyre[n]) ? r.car.tyre[n] : 'HARD', age = next ? (r.car.age[n] ?? 1) - 1 : r.age ?? 0;
    const state = { lap: Math.min(lap, race.total - 1), laps: race.total, tyre, age, free: usedTwo(r.car, n) };
    return {
      name: r.name, me: r.name === name, position: r.position, state, d: race.cars.indexOf(r.car),
      clock: r.behind + r.penalty + (next ? cost * (1 - IN_LAP) : 0), stopsMade: r.stops,
      menu: r.name === name ? null : [0, 1, 2].map(k => bestPlan(tyres, state, k, cost, limits)).filter(Boolean)
        .map(plan => ({ ...plan, score: plan.loss + model.rivals.stop_bias * plan.stops.length })),
      ...(chances && r.name in chances && r.name !== name && !next ? { chance: chances[r.name], split: soonOrLater(tyres, state, cost, limits) } : {}),
    };
  });
  return { view, tyres, cost, now, limits, cars, race, lap, status: view.status, circuit };
}

// The choices worth weighing up for the chosen car: stop next lap for each tyre, or go on.
export function choices(o, name) {
  const me = o.cars.find(c => c.name === name), { lap, laps } = me.state, list = [];
  const after = (first, tyre) => {
    const state = { lap: first, laps, tyre, age: 0, free: me.state.free || tyre !== me.state.tyre };
    return [0, 1].map(k => bestPlan(o.tyres, state, k, o.cost, o.limits, first + MIN_STINT)).filter(Boolean).sort((a, b) => a.loss - b.loss)[0];
  };
  if (lap + 1 < laps) {
    for (const tyre of DRY) {
      const rest = after(lap + 1, tyre);
      if (rest) list.push({ box: true, tyre, stops: [lap + 1, ...rest.stops], tyres: [tyre, ...rest.tyres] });
    }
  }
  for (const k of [0, 1, 2]) {
    const plan = bestPlan(o.tyres, me.state, k, o.cost, o.limits, lap + 2);
    if (plan) list.push({ box: false, stops: plan.stops, tyres: plan.tyres });
  }
  return list;
}

// Runs the rest of the race many times for each of the chosen car's plans.
// Every plan meets the same luck, so differences between them come from the plan.
// With no plans, every car follows a likely plan and the result is a forecast for each of them.
// `answer` is the chance that a car close to one that stops brings its own stop forward to the next lap:
// {ahead, behind}, for the car in front of the one that stopped and the car behind it.
export function simulate(o, plans, model, { runs = 300, seed = 1, answer = null } = {}) {
  const extra = random(seed + 7919); // so that the joined models meet the same luck as the plain one
  const next = random(seed), normal = gaussian(next), { cars, race, tyres } = o, n = cars.length, laps = race.total - o.lap;
  const passAt = (model.pass[o.circuit] ?? model.pass.any) * tyres.scale, passSpread = PASS_SPREAD * tyres.scale;
  const field = !plans, mine = field ? -1 : cars.findIndex(c => c.me);
  const places = (field ? cars : plans).map(() => new Uint8Array(runs)), made = new Float64Array(n), soon = new Float64Array(n);
  const T = tyres.theta.length, wearAt = [4, 5, 6], share = { SC: model.caution.SC.share, VSC: model.caution.VSC.share };
  const clock = new Float64Array(n), age = new Float64Array(n), tyre = new Int8Array(n), stint = new Int8Array(n);
  const passed = Array.from({ length: n }, (_, i) => i), speed = new Float64Array(n), luck = new Float64Array(n * laps * 2);
  const pulled = new Float64Array(n), starts = new Float64Array(n), replies = new Float64Array(n), answers = answer && Float64Array.from({ length: runs * n }, extra);
  for (let run = 0; run < runs; run++) {
    // One possible truth about the tyres and each car's pace.
    const z = new Float64Array(T); for (let i = 0; i < T; i++) z[i] = normal();
    const shift = backward(tyres.l, z), truth = tyres.theta.map((v, i) => v + shift[i]);
    const wear = wearAt.map(i => Math.max(truth[i], 0)), offset = [truth[2], truth[3], 0];
    const pace = cars.map(c => truth[B + c.d] + model.rivals.pace_drift * tyres.scale * normal());
    const rivals = cars.map(c => {
      if (c.me) return null;
      const choose = (menu, luck) => {
        let pick = null, low = Infinity;
        for (const plan of menu) {
          const s = plan.score - model.rivals.doubt * -Math.log(-Math.log(luck() || 1e-9));
          if (s < low) { low = s; pick = plan; }
        }
        return pick;
      };
      const pick = choose(c.menu, next), move = model.rivals.lap_sd * normal();
      if (c.split) {
        const soon = extra() < c.chance && c.split.soon.length, plan = choose(soon ? c.split.soon : c.split.later, extra);
        if (plan) {
          const by = soon ? Math.floor(extra() * SOON) - 1 : Math.max(Math.round(move), o.lap + SOON + 1 - (plan.stops[0] ?? Infinity));
          return { stops: plan.stops.map(s => Math.min(s + by, race.total - 1)), tyres: plan.tyres.map(t => DRY.indexOf(t)), known: true };
        }
      }
      return pick && { stops: pick.stops.map(s => Math.min(Math.max(Math.round(s + move), o.lap + 1), race.total - 1)), tyres: pick.tyres.map(t => DRY.indexOf(t)) };
    });
    const out = cars.map(() => (next() < 1 - (1 - model.retire_rate) ** laps ? o.lap + 1 + Math.floor(next() * laps) : Infinity));
    const cautions = Array.from({ length: laps }, () => next() < model.sc_rate);
    for (let i = 0; i < luck.length; i += 2) { luck[i] = normal(); luck[i + 1] = next(); }

    if (field) rivals.forEach((p, i) => { soon[i] += (p?.stops[0] <= o.lap + 3 ? 1 : 0) / runs; });
    (plans ?? [null]).forEach((plan, k) => {
      const own = plan && { stops: plan.stops, tyres: plan.tyres.map(t => DRY.indexOf(t)) };
      cars.forEach((c, i) => { clock[i] = c.clock; age[i] = c.state.age; tyre[i] = DRY.indexOf(c.state.tyre); stint[i] = 0; passed[i] = i; pulled[i] = Infinity; });
      if (answer) for (let i = 0; i < n; i++) replies[i] = answers[run * n + i];
      let slow = o.status === 'SC' || o.status === 'RED' ? 2 : 0, virtual = o.status === 'VSC' ? 1 : 0, fresh = slow > 0 || virtual > 0;
      for (let j = 0; j < laps; j++) {
        const lap = o.lap + 1 + j;
        if (!slow && cautions[j]) { slow = SAFETY_CAR.laps; fresh = true; }
        for (let a = 1; a < n; a++) { // nearly in order already
          const c = passed[a]; let b = a - 1;
          while (b >= 0 && clock[passed[b]] > clock[c]) { passed[b + 1] = passed[b]; b--; }
          passed[b + 1] = c;
        }
        if (answer) starts.set(clock);
        let ahead = -1, before = -Infinity;
        for (let q = 0; q < n; q++) {
          const i = passed[q];
          if (lap > out[i] && i !== mine) { clock[i] = 1e6; continue; }
          const started = clock[i], held = started - before < CLOSE; before = started;
          age[i]++;
          speed[i] = pace[i] + offset[tyre[i]] + wear[tyre[i]] * age[i];
          const at = (j * n + i) * 2;
          if (!slow) clock[i] += speed[i] + tyres.lapSd * luck[at] + (held ? truth[7] : 0);
          const p = i === mine ? own : rivals[i], planned = p?.stops[stint[i]] ?? Infinity;
          const due = pulled[i] <= lap && planned < Infinity ? lap : planned;
          // The pit stop model already knows about a safety car that is out now.
          const early = fresh && lap > o.lap + (i === mine || (j === 0 && p?.known) ? 1 : 0) ? SAFETY_CAR.window : 0;
          if (lap < race.total && due <= lap + early) {
            clock[i] += o.cost * (slow ? share.SC : virtual ? share.VSC : 1);
            tyre[i] = p.tyres[stint[i]++]; age[i] = 0; pulled[i] = Infinity;
            if (answer && !slow && !virtual) {
              for (const [side, near] of [['ahead', passed[q - 1]], ['behind', passed[q + 1]]]) {
                if (near === undefined || near === mine || age[near] < ANSWER.age || replies[near] >= answer[side]) continue;
                if (Math.abs(starts[near] - started) <= ANSWER.gap) { pulled[near] = lap + 1; replies[near] = 1; }
              }
            }
            continue;
          }
          if (ahead >= 0 && clock[i] < clock[ahead] + FOLLOW) {
            const chance = 1 / (1 + Math.exp(-(speed[ahead] - speed[i] - passAt) / passSpread));
            if (slow || luck[at + 1] > chance) clock[i] = clock[ahead] + FOLLOW;
          }
          if (ahead < 0 || clock[i] > clock[ahead]) ahead = i;
        }
        if (slow) { // the field closes up
          const line = [...passed].sort((a, b) => clock[a] - clock[b]);
          for (let q = 1; q < n; q++) if (clock[line[q]] < 1e5) clock[line[q]] = Math.min(clock[line[q]], clock[line[q - 1]] + FOLLOW + 0.4);
          slow--;
        }
        virtual = 0; fresh = false;
      }
      const placeOf = m => { let place = 1; for (let i = 0; i < n; i++) if (i !== m && clock[i] < clock[m]) place++; return place; };
      if (field) for (let i = 0; i < n; i++) { places[i][run] = clock[i] < 1e6 ? placeOf(i) : 0; made[i] += stint[i] / runs; }
      else places[k][run] = placeOf(mine);
    });
  }
  if (field) return cars.map((c, i) => ({ name: c.name, stops: made[i], soon: soon[i], places: places[i].filter(Boolean), ...summary(places[i].filter(Boolean)) }));
  return plans.map((plan, k) => ({ ...plan, ...summary(places[k]) }));
}

export function summary(places) {
  const v = Array.from(places).sort((a, b) => a - b), at = q => v[Math.min(Math.floor(q * v.length), v.length - 1)];
  const share = keep => v.filter(keep).length / v.length;
  return { mean: v.reduce((a, b) => a + b, 0) / v.length, low: at(0.1), high: at(0.9),
    win: share(p => p === 1), podium: share(p => p <= 3), points: share(p => p <= 10) };
}

// The advice after a lap: every choice, best first.
export function advise(race, lap, name, circuit, model, options) {
  const o = outlook(race, lap, name, circuit, model);
  if (!o.cars.some(c => c.me)) return null;
  const plans = choices(o, name);
  return { ...o, plans: plans.length ? simulate(o, plans, model, options).sort((a, b) => a.mean - b.mean) : [] };
}

// ---- The stand-in car: what the visitor's calls would have led to ----

// What a whole race shows about its tyres. Only used to work out lap times, never for advice.
export function hindsight(race, circuit, model) {
  const fit = fitTyres(race, race.total, circuit, model), green = stopLosses(race).filter(s => s.green).map(s => s.loss);
  return { fit, cost: green.length > 2 ? median(green) : model.pit_loss[circuit] ?? model.pit_loss_any,
    passAt: (model.pass[circuit] ?? model.pass.any) * fit.scale };
}

// The chosen driver's race with different stops. Until the calls first differ from the team's, it is the
// real race. After that each lap is the real lap, changed by the difference in tyres. Laps when
// the real car stopped are filled in from the model. Everyone else races exactly as they did.
// stops: [{lap, tyre}], in order, up to `upTo`. `from` can force the model to take over earlier.
export function standIn(race, name, stops, know, model, upTo = race.total, from = Infinity) {
  const real = race.cars.find(c => c.name === name), d = race.cars.indexOf(real), { fit } = know;
  const team = real.pit.map(lap => ({ lap, tyre: real.tyre[lap + 1] }));
  const same = (a, b) => a && b && a.lap === b.lap && a.tyre === b.tyre;
  let split = from;
  for (let i = 0; i < Math.max(team.length, stops.length); i++) {
    if (same(team[i], stops[i])) continue;
    split = Math.min(split, ...[team[i], stops[i]].filter(Boolean).map(s => s.lap));
    break;
  }
  split = Math.min(split, race.total + 1);
  if (split > upTo) return { race, car: real, split: null };
  const car = { ...real, end: real.end.slice(0, split), time: real.time.slice(0, split), tyre: real.tyre.slice(0, split),
    age: real.age.slice(0, split), pit: stops.map(s => s.lap), visits: stops.map(s => s.lap), split };
  const others = race.cars.filter(c => c !== real), effect = (tyre, age) => fit.offset[tyre] + fit.wear[tyre] * age;
  let tyre = real.tyre[split - 1] ?? real.tyre[1], age = real.age[split - 1] ?? 0, clock = real.end[split - 1], cost = 0, stuck = null, blocked = 1;
  if (stops.some(s => s.lap === split - 1)) cost = know.cost * (1 - IN_LAP);
  for (let n = split; n <= upTo; n++) {
    const last = stops.find(s => s.lap === n - 1);
    if (last && n > split) { tyre = last.tyre; age = 0; }
    else if (last) { tyre = real.tyre[n]; age = (real.age[n] ?? 1) - 1; } // the shared stop just before
    // Teams change tyres for free while a race is stopped, so the stand-in gets the same ones.
    if (n > split && !real.pit.includes(n - 1) && real.age[n] <= real.age[n - 1]
      && race.periods.some(p => p.kind === 'RED' && p.start < real.end[n] && p.end > real.end[n - 2])) { tyre = real.tyre[n]; age = real.age[n] - 1; }
    age++;
    const front = others.filter(c => c.end[n - 1] < clock && Number.isFinite(c.end[n])).sort((a, b) => b.end[n - 1] - a.end[n - 1])[0];
    const field = median(others.filter(c => !c.visits.includes(n) && !c.visits.includes(n - 1)).map(c => c.time[n]));
    const slow = race.periods.some(p => p.start < clock + 0.7 * race.usual && p.end > clock + 0.3 * race.usual);
    const clean = Number.isFinite(real.time[n]) && !real.visits.includes(n) && !real.visits.includes(n - 1);
    const held = front && clock - front.end[n - 1] < CLOSE ? fit.at.held : 0;
    const model_ = fit.at.base + fit.at.fuel * n + fit.pace[d] + effect(tyre, age) + held;
    let time = slow ? Math.max(clean ? real.time[n] : field, race.usual)
      : clean && DRY.includes(real.tyre[n]) ? real.time[n] + effect(tyre, age) - effect(real.tyre[n], real.age[n]) : model_;
    // Behind a safety car the queue closes up, so a car that is further back catches it.
    if (slow && front && clock - front.end[n - 1] > 2) time = Math.min(time, Math.max(race.usual * 1.15, front.end[n] + 1 - clock));
    const share = slow ? model.caution[race.periods.some(p => p.kind === 'VSC' && p.start < clock + race.usual && p.end > clock) ? 'VSC' : 'SC'].share : 1;
    let paid = cost; cost = 0;
    if (stops.some(s => s.lap === n)) { paid += know.cost * share * IN_LAP; cost = know.cost * share * (1 - IN_LAP); }
    let end = clock + time + paid;
    if (front && !paid && !front.visits.includes(n) && !front.visits.includes(n - 1) && end < front.end[n] + FOLLOW) {
      const theirs = effect(DRY.includes(front.tyre[n]) ? front.tyre[n] : 'HARD', front.age[n] ?? 0) + fit.pace[race.cars.indexOf(front)];
      const gain = theirs - effect(tyre, age) - fit.pace[d];
      if (front !== stuck) { stuck = front; blocked = 1; }
      if (!slow) blocked *= 1 - 1 / (1 + Math.exp(-(gain - know.passAt) / (PASS_SPREAD * fit.scale)));
      if (slow || blocked > 0.5) end = front.end[n] + FOLLOW; // past once it would more likely than not have managed it
    }
    car.time[n] = end - clock; car.end[n] = end; car.tyre[n] = tyre; car.age[n] = age;
    clock = end;
  }
  const cars = race.cars.map(c => (c === real ? car : c));
  // The leader's line crossings can change if the visitor's car leads.
  const first = race.first.map((_, n) => Math.min(...cars.map(c => c.end[n]).filter(Number.isFinite)));
  return { race: { ...race, cars, first }, car, split };
}

export const legal = (car, upTo = Infinity) => new Set(car.tyre.slice(1, upTo + 1).filter(Boolean)).size > 1;
