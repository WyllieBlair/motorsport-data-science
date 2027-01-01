// Puts futures into words: what the choices are, how a set of races ended, and what happened in one of them.
// Also used by the tests.
import { PIT, OUT } from './engine.js';
import { compare, slowLaps } from './futures.js';

export const nth = n => `${n}${n % 100 > 10 && n % 100 < 14 ? 'th' : ['th', 'st', 'nd', 'rd'][n % 10] ?? 'th'}`;
const list = names => names.length < 2 ? names.join('') : `${names.slice(0, -1).join(', ')} and ${names.at(-1)}`;

// The laps offered as buttons: stop straight away, do what the team did, or wait. `team` is 0 if it never stopped again.
export function choices(start, laps, team) {
  const last = laps - 1, calls = [{ call: team, name: team ? `Lap ${team}` : 'No fixed lap', note: team ? 'what the team did' : 'the AI chooses' }];
  if (start + 1 !== team) calls[team ? 'unshift' : 'push']({ call: start + 1, name: `Lap ${start + 1}`, note: 'the very next lap' });
  const wait = Math.min(last, (team || start + 1) + 8);
  if (wait > (team || start + 1)) calls.push({ call: wait, name: `Lap ${wait}`, note: 'stay out longer' });
  return calls;
}

// Everyone's place at the end of a lap, best first. Cars that have retired go last.
export function order(one, lap) {
  return one.end.map((end, c) => {
    const laps = Math.min(lap, end.length), out = one.event.findIndex(row => row[c] === OUT);
    return { c, laps, time: end[laps - 1] ?? 0, gone: out >= 0 && lap > out, pit: one.event[lap - 1]?.[c] === PIT };
  }).sort((a, b) => a.gone - b.gone || b.laps - a.laps || a.time - b.time);
}

// What one driver's race looked like from a lap onwards, in short sentences.
export function story(one, names, start, column, laps) {
  const seconds = Array.from({ length: laps }, (_, t) => one.end.map(end => t < end.length ? end[t] - (end[t - 1] ?? 0) : NaN));
  const slow = slowLaps(seconds), told = [], say = (lap, text) => told.push({ lap, text });
  const pits = (lap, c) => one.event[lap - 1]?.[c] === PIT || one.event[lap - 2]?.[c] === PIT;
  let before = order(one, start), quiet = 0;
  for (let lap = start + 1; lap <= laps; lap++) {
    const now = order(one, lap), at = rows => rows.findIndex(r => r.c === column), was = at(before), is = at(now);
    if (now[is].gone) { say(lap, `${names[column]} is out of the race.`); return told; }
    if (slow[lap - 1] && !slow[lap - 2]) say(lap, 'The whole field slows down, as it does behind a safety car.');
    if (now[is].pit) {
      const back = at(order(one, Math.min(laps, lap + 1)));
      say(lap, back > was ? `${names[column]} stops for new tyres and drops from ${nth(was + 1)} to ${nth(back + 1)}.` : `${names[column]} stops for new tyres and is still ${nth(back + 1)}.`);
      quiet = lap + 1;
    } else if (lap > quiet && is !== was) {
      const ahead = rows => new Set(rows.slice(0, at(rows)).map(r => r.c)), [a, b] = [ahead(before), ahead(now)];
      const lost = [...b].filter(c => !a.has(c)), won = [...a].filter(c => !b.has(c)), name = cars => list(cars.map(c => names[c]));
      if (is < was) {
        const gone = won.filter(c => now.find(r => r.c === c).gone), stops = won.filter(c => !gone.includes(c) && pits(lap, c)), passed = won.filter(c => !gone.includes(c) && !stops.includes(c));
        const why = [gone.length && `${name(gone)} ${gone.length > 1 ? 'retire' : 'retires'}`, stops.length && `${name(stops)} ${stops.length > 1 ? 'stop' : 'stops'} for tyres`, passed.length && `${names[column]} passes ${name(passed)}`].filter(Boolean);
        say(lap, `${list(why)}. Up to ${nth(is + 1)}.`);
      } else say(lap, `${name(lost)} ${lost.length > 1 ? 'get' : 'gets'} past. Down to ${nth(is + 1)}.`);
    }
    before = now;
  }
  say(laps, `${names[column]} finishes ${nth(before.findIndex(r => r.c === column) + 1)}.`);
  return told;
}

// The columns of the chart: ten places in a row around the usual result, with the rest gathered at either end.
export function columns(futures, cars) {
  const places = futures.filter(f => !f.out).map(f => f.place).sort((a, b) => a - b), middle = places[places.length >> 1] ?? 1;
  let from = Math.max(1, Math.min(middle - 4, cars - 9)), to = Math.min(cars, from + 9);
  if (from === 2) from = 1; // a gathered column for one place would say nothing
  if (to === cars - 1) to = cars;
  const cols = [];
  if (from > 1) cols.push({ name: `1–${from - 1}`, long: `${nth(1)} to ${nth(from - 1)}`, test: f => !f.out && f.place < from });
  for (let p = from; p <= to; p++) cols.push({ name: String(p), long: nth(p), test: f => !f.out && f.place === p });
  if (to < cars) cols.push({ name: `${to + 1}+`, long: `${nth(to + 1)} or lower`, test: f => !f.out && f.place > to });
  cols.push({ name: 'Out', long: 'Out of the race', test: f => f.out });
  return cols;
}

const GOALS = [[1, 'wins'], [3, 'is on the podium in'], [5, 'is in the top five in'], [10, 'scores points in']];
const count = (futures, top) => futures.filter(f => !f.out && f.place <= top).length;

// The result that says most about these races: the one that happens closest to half the time.
function goal(sets) {
  const far = ([top]) => Math.max(...sets.map(s => Math.abs(count(s, top) / s.length - 0.5)));
  return GOALS.reduce((best, g) => far(g) < far(best) ? g : best);
}

const withStop = call => call ? `with a stop on lap ${call}` : 'with the stop left to the AI';

// A heading and a sentence for one call, or for two calls played with the same luck.
// Until every race is in (`all`), it only counts: a few races can make either call look far better.
export function verdict(name, all, [callA, a], [callB, b] = []) {
  if (!b) {
    const [place, does] = goal([a]), n = count(a, place);
    return { head: `${all ? '' : 'So far: '}${name} ${does} ${n} of ${a.length} races`, text: `That is ${withStop(callA)}. Choose another lap above to compare.` };
  }
  const [place, does] = goal([a, b]), found = compare(a, b), { gap, unsure } = found ?? { gap: 0, unsure: 1 };
  const text = `${name} ${does} ${count(b, place)} of ${b.length} races ${withStop(callB)}, and ${count(a, place)} ${withStop(callA)}.`;
  if (!all) return { head: 'Playing out both choices…', text: `So far, ${text}` };
  const best = gap > 0 ? callB : callA, size = Math.abs(gap), much = size < 0.95 ? `${size.toFixed(1)} of a place` : `${size.toFixed(1)} ${size.toFixed(1) === '1.0' ? 'place' : 'places'}`;
  if (size <= unsure || size < 0.2) return { head: 'There is not much in it', text: `${text} The average finish is too close to separate them.` };
  return { head: `${best ? `Lap ${best}` : 'Leaving it to the AI'} works out better`, text: `${text} On average, ${name} finishes ${much} higher ${withStop(best)}.` };
}
