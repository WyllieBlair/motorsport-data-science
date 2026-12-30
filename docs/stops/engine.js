// Projects race finish times for plans with different numbers of stops.
// Used by the page in the browser and by the backtest in Node, so both run the same code.
// The race itself follows src/racelab/strategy.py, with only the cars either side.

export const FOLLOW = 0.6; // seconds a held-up car stays behind the car ahead
export const SAFETY_CAR = { laps: 4, pitShare: 0.5, window: 10, pace: 1.4 };
export const MIN_STINT = 6;

// The circuit on a day when tyres lose `wear` seconds a lap, averaged over the compounds.
export function onTheDay(circuit, wear) {
  const names = Object.keys(circuit.wear), usual = names.reduce((a, c) => a + circuit.wear[c], 0) / names.length;
  return { ...circuit, wear: Object.fromEntries(names.map(c => [c, Math.max(circuit.wear[c] + wear - usual, 0)])) };
}

// Seconds lost to a tyre over `laps` laps, starting when it is already `age` laps old.
export function tyreLoss(circuit, compound, age, laps) {
  return laps * circuit.offset[compound] + circuit.wear[compound] * (laps * age + laps * (laps + 1) / 2);
}

// Time a stop on this lap costs. While a safety car is out the field is slow, so it costs less.
const stopCost = (circuit, state, lap) =>
  circuit.pitLoss * (state.safetyCar && lap <= state.lap + SAFETY_CAR.laps ? SAFETY_CAR.pitShare : 1);

// Time lost to tyres and stops from now to the flag, with no other cars.
export function clearAirLoss(circuit, state, plan) {
  let lap = state.lap, age = state.age, total = plan.stops.reduce((a, stop) => a + stopCost(circuit, state, stop), 0);
  plan.tyres.forEach((tyre, i) => {
    const end = plan.stops[i] ?? circuit.laps;
    total += tyreLoss(circuit, tyre, age, end - lap);
    lap = end;
    age = 0;
  });
  return total;
}

// The quickest plan in clear air with exactly this many stops left, or null if there is no room.
// Stints stay within the longest seen at the circuit. If that is impossible, the limit is
// dropped and `stretch` says by how much.
// state: {lap, tyre, age, free, safetyCar}. A null tyre leaves the starting tyre open. `free` means the
// rule that every driver uses two compounds has already been met, and `safetyCar` that one is out now.
export function bestPlan(circuit, state, stops) {
  return search(circuit, state, stops, true) ?? search(circuit, state, stops, false);
}

function search(circuit, state, stops, limited) {
  const names = Object.keys(circuit.wear), first = state.tyre ? [state.tyre] : names;
  let best = null;
  const laps = [];
  const tryLaps = () => {
    const edges = [state.lap, ...laps, circuit.laps];
    const visit = (i, tyres, total) => {
      if (best && total >= best.loss) return;
      if (i > stops) {
        if (state.free || new Set(tyres).size > 1) best = { tyres: [...tyres], stops: [...laps], loss: total };
        return;
      }
      const stint = edges[i + 1] - edges[i], age = i ? 0 : state.age;
      for (const c of i ? names : first) {
        if (limited && stint + age > circuit.maxStint[c]) continue;
        visit(i + 1, [...tyres, c], total + tyreLoss(circuit, c, age, stint));
      }
    };
    visit(0, [], laps.reduce((a, stop) => a + stopCost(circuit, state, stop), 0));
  };
  const place = from => {
    if (laps.length === stops) return tryLaps();
    const left = stops - laps.length;
    for (let lap = from; lap <= circuit.laps - MIN_STINT * left; lap++) {
      laps.push(lap);
      place(lap + MIN_STINT);
      laps.pop();
    }
  };
  // A new stint needs a few laps to be worth fitting, but worn tyres can come off at once.
  place(state.lap + (state.age + 1 >= MIN_STINT ? 1 : MIN_STINT - state.age));
  return best;
}

// The longest stint a plan asks for beyond anything seen at the circuit, or null.
export function stretch(circuit, state, plan) {
  const edges = [state.lap, ...plan.stops, circuit.laps];
  return plan.tyres.map((tyre, i) => ({ tyre, laps: edges[i + 1] - edges[i] + (i ? 0 : state.age), seen: circuit.maxStint[tyre] }))
    .filter(s => s.laps > s.seen).sort((a, b) => (b.laps - b.seen) - (a.laps - a.seen))[0] ?? null;
}

export function random(seed) {
  let a = seed >>> 0;
  return () => {
    a = (a + 0x6d2b79f5) >>> 0;
    let t = Math.imul(a ^ (a >>> 15), 1 | a);
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

// Simulates the rest of the race many times.
// cars[0] is you: {gap, pace, tyre, age, plan}. gap is seconds behind you (negative if ahead)
// and pace is seconds a lap slower than you. The same seed gives every plan the same luck.
// Returns your time to the flag in each run, and for each other car how often you beat it.
export function simulate(circuit, lap, cars, { runs = 1000, seed = 1, wearSd = 0, safetyCar = 0, safetyCarNow = false } = {}) {
  const next = random(seed), n = cars.length;
  const normal = () => Math.sqrt(-2 * Math.log(1 - next())) * Math.cos(2 * Math.PI * next());
  const times = new Float64Array(runs), beaten = new Array(n).fill(0), gaps = cars.map(() => new Float64Array(runs));
  for (let run = 0; run < runs; run++) {
    const shift = wearSd * normal();
    const state = cars.map((car, i) => ({ i, clock: car.gap, tyre: car.plan.tyres[0], age: car.age, stint: 0, pace: car.pace }));
    let slow = safetyCarNow ? SAFETY_CAR.laps : 0, fresh = false;
    for (let now = lap + 1; now <= circuit.laps; now++) {
      const called = next() < safetyCar && now > 1;
      if (!slow && called) { slow = SAFETY_CAR.laps; fresh = true; }
      const base = circuit.base + circuit.fuel * now;
      const order = [...state].sort((a, b) => a.clock - b.clock);
      // Draw for every car in a fixed order, so plans share the same luck.
      const luck = state.map(() => ({ lap: normal(), pit: normal(), pass: next() }));
      let ahead = null;
      for (const car of order) {
        car.age++;
        const tyre = circuit.offset[car.tyre] + Math.max(circuit.wear[car.tyre] + shift, 0) * car.age;
        const speed = car.pace + tyre, draw = luck[car.i], plan = cars[car.i].plan;
        const due = plan.stops[car.stint] ?? Infinity;
        const pits = now < circuit.laps && due <= now + (fresh ? SAFETY_CAR.window : 0);
        car.clock += slow ? base * SAFETY_CAR.pace : base + speed + circuit.lapSd * draw.lap;
        if (pits) {
          car.clock += Math.max(circuit.pitLoss + circuit.pitSd * draw.pit, circuit.pitLoss / 2) * (slow ? SAFETY_CAR.pitShare : 1);
          car.stint++;
          car.tyre = plan.tyres[car.stint];
          car.age = 0;
          continue; // cars behind do not follow it into the pits
        }
        if (ahead && car.clock < ahead.clock + FOLLOW) {
          const chance = 1 / (1 + Math.exp(-(ahead.speed - speed - circuit.passAdvantage) / circuit.passSpread));
          if (slow || draw.pass > chance) car.clock = ahead.clock + FOLLOW;
        }
        if (!ahead || car.clock > ahead.clock) ahead = { clock: car.clock, speed };
      }
      if (slow) { // the field closes up
        const line = [...state].sort((a, b) => a.clock - b.clock);
        for (let k = 1; k < n; k++) line[k].clock = Math.min(line[k].clock, line[k - 1].clock + FOLLOW);
        slow--;
      }
      fresh = false;
    }
    times[run] = state[0].clock;
    state.forEach((car, i) => {
      gaps[i][run] = car.clock - state[0].clock;
      if (car.clock > state[0].clock) beaten[i]++;
    });
  }
  return { times, gaps, beaten: beaten.map(b => b / runs) };
}

// How far the second plan is ahead of the first after each lap, in seconds, with no other cars.
export function raceTrace(circuit, state, first, second) {
  const run = plan => {
    let tyre = plan.tyres[0], age = state.age, stint = 0, total = 0;
    return Array.from({ length: circuit.laps - state.lap }, (_, i) => {
      const lap = state.lap + 1 + i;
      total += tyreLoss(circuit, tyre, age++, 1);
      if (plan.stops[stint] === lap) {
        total += stopCost(circuit, state, lap);
        tyre = plan.tyres[++stint];
        age = 0;
      }
      return total;
    });
  };
  const a = run(first), b = run(second);
  return a.map((loss, i) => ({ lap: state.lap + 1 + i, ahead: loss - b[i] }));
}

export function quantile(values, q) {
  const v = Float64Array.from(values).sort(), at = (v.length - 1) * q, i = Math.floor(at);
  return v[i] + (at - i) * ((v[i + 1] ?? v[i]) - v[i]);
}

// How often, and by how much, plan b finishes sooner than plan a.
export function compare(a, b) {
  const saved = a.times.map((t, i) => t - b.times[i]);
  return { chance: saved.filter(s => s > 0).length / saved.length, mean: saved.reduce((x, y) => x + y, 0) / saved.length };
}

// Seconds that `stops + 1` more stops saves over `stops` in clear air, on a day with this much wear.
export function saving(circuit, state, stops, wear) {
  const day = onTheDay(circuit, wear), fewer = bestPlan(day, state, stops), more = bestPlan(day, state, stops + 1);
  return fewer && more ? fewer.loss - more.loss : NaN;
}

// The wear rate at which both numbers of stops take the same time in clear air, or null if none.
export function tippingPoint(circuit, state, stops = 1, low = 0, high = 0.25) {
  const saved = wear => saving(circuit, state, stops, wear);
  if (!(saved(low) < 0 && saved(high) > 0)) return null;
  for (let i = 0; i < 12; i++) {
    const middle = (low + high) / 2;
    if (saved(middle) > 0) high = middle; else low = middle;
  }
  return (low + high) / 2;
}
