// What to keep from each future, and what a set of futures adds up to. Also used by the tests.
const SLOW = 1.12; // the field this much slower than usual means a safety car or something like it

const middle = values => {
  const v = values.filter(Number.isFinite).sort((a, b) => a - b), n = v.length;
  return n ? (v[(n - 1) >> 1] + v[n >> 1]) / 2 : NaN;
};

// The laps on which the whole field was slow. Lap 1 never counts.
export function slowLaps(seconds) {
  const field = seconds.map(row => middle([...row])), sorted = field.filter(Number.isFinite).sort((a, b) => a - b);
  const usual = sorted[Math.floor(0.3 * (sorted.length - 1))];
  return field.map((x, t) => t > 0 && x > SLOW * usual);
}

// The place of one car at the end of each lap, NaN once it has stopped.
export function placesOf(end, column, laps) {
  return Array.from({ length: laps }, (_, t) => {
    const own = end[column][t];
    return own === undefined ? NaN : 1 + end.filter(e => e[t] < own).length;
  });
}

export function follow({ seconds, end, place, out }, race, start, column) {
  const slow = slowLaps(seconds);
  let caution = false;
  for (let t = start; t < race.laps; t++) if (slow[t] && !slow[t - 1]) caution = true;
  return { places: placesOf(end, column, race.laps), place: place[column], out: out[column], caution };
}

const mean = v => v.reduce((a, b) => a + b, 0) / v.length;

// One plan's futures as a spread: the average, the good and bad days, and the split by safety car.
export function addUp(futures) {
  const places = futures.map(f => f.place).sort((a, b) => a - b), n = places.length;
  if (!n) return null;
  const share = test => futures.filter(test).length / n, some = list => list.length ? mean(list.map(f => f.place)) : NaN;
  const bad = places.slice(Math.floor(n * 0.9));
  return {
    n, mean: mean(places), low: places[Math.floor(n * 0.1)], high: places[Math.min(n - 1, Math.floor(n * 0.9))], bad: mean(bad),
    win: share(f => f.place === 1), podium: share(f => f.place <= 3), points: share(f => f.place <= 10), out: share(f => f.out),
    caution: share(f => f.caution), withCaution: some(futures.filter(f => f.caution)), without: some(futures.filter(f => !f.caution)),
    counts: Array.from({ length: 24 }, (_, i) => places.filter(p => p === i + 1).length),
  };
}

// The gap between two plans, played with the same luck, and how unsure it is.
export function compare(a, b) {
  const other = new Map(b.map(f => [f.seed, f.place])), gaps = a.filter(f => other.has(f.seed)).map(f => f.place - other.get(f.seed));
  if (gaps.length < 10) return null;
  const m = mean(gaps), spread = Math.sqrt(mean(gaps.map(g => (g - m) ** 2)) / (gaps.length - 1));
  return { gap: m, unsure: 2 * spread, n: gaps.length };
}
