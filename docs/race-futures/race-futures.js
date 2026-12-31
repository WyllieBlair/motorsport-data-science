import { loadRace, make, option, canvas, CLOSED, fullName } from '../assets/openf1.js';
import { PIT, OUT } from './engine.js';
import { toRace } from './races.js';
import { addUp, compare, placesOf } from './futures.js';

const $ = id => document.getElementById(id);
const FUTURES = 100, FEW = 8, PLACES = 20;
const DEFAULT = { year: 2025, name: 'Hungarian Grand Prix', driver: 'NOR' };

let races = [], race, column, start, plans = [], futures = [[], []], job = 0, shown = false, watching = 0;
let workers = [], timer, playing;

const lapText = n => `lap ${n}`;
const planName = call => call ? `Stop on lap ${call}` : 'Let the AI decide';
const percent = x => x > 0 && x < 0.01 ? 'under 1%' : x < 1 && x > 0.99 ? 'over 99%' : `${Math.round(100 * x)}%`;
const real = () => race.seconds[0].map((_, c) => {
  const end = [];
  for (let t = 0, total = 0; t < race.laps && Number.isFinite(race.seconds[t][c]); t++) end.push(total += race.seconds[t][c]);
  return end;
});

async function begin() {
  const [list, weights] = await Promise.all([fetch('races.json').then(r => r.json()), fetch('model.bin').then(r => r.arrayBuffer())]);
  races = list;
  const count = Math.max(1, Math.min(6, (navigator.hardwareConcurrency || 2) - 1));
  workers = Array.from({ length: count }, () => {
    const w = new Worker('worker.js', { type: 'module' });
    w.postMessage({ weights });
    w.addEventListener('message', ({ data }) => arrived(data));
    return w;
  });
  for (const y of [...new Set(races.map(r => r.year))].sort((a, b) => b - a)) $('year').append(option(y, y));
  const [key, driver, lap, a, b] = location.hash.slice(1).split('-');
  const asked = races.find(r => String(r.key) === key) ?? races.find(r => r.year === DEFAULT.year && r.name === DEFAULT.name) ?? races[0];
  $('year').value = asked.year;
  fillRaces(asked.key);
  await openRace(driver ?? DEFAULT.driver, +lap, a, b);
}

function fillRaces(key) {
  $('race').replaceChildren(...races.filter(r => r.year === +$('year').value).map(r => option(r.key, r.name)));
  if (key) $('race').value = key;
}

async function openRace(driver, lap, a, b) {
  stop();
  job++;
  $('message').hidden = false;
  $('message').textContent = 'Loading the race from OpenF1…';
  const before = races.find(r => r.key === +$('race').value);
  try {
    race = toRace(await loadRace(before.key), before);
  } catch {
    $('room').hidden = true;
    $('message').textContent = `${CLOSED} The race kept on this site is the 2026 Abu Dhabi Grand Prix, so that one still works.`;
    return;
  }
  if (before.key !== +$('race').value) return; // another race was picked while this one loaded
  const running = race.cars.map((c, i) => i).filter(c => Number.isFinite(race.seconds[2]?.[c]));
  $('driver').replaceChildren(...running.map(c => option(c, fullName(race.cars[c]))));
  const wanted = running.find(c => race.cars[c].name === driver) ?? running[0];
  $('driver').value = wanted;
  $('message').hidden = true;
  $('room').hidden = false;
  chooseDriver(lap, a, b);
}

function realStops(c) { return race.event.flatMap((row, t) => row[c] === PIT ? [t + 1] : []); }

function chooseDriver(lap, a, b) {
  column = +$('driver').value;
  const last = race.seconds.filter(row => Number.isFinite(row[column])).length, first = realStops(column).find(n => n > 6);
  $('lap').max = Math.max(1, Math.min(last, race.laps - 2));
  $('lap').value = lap || Math.max(3, (first ?? Math.round(race.laps / 3)) - 3);
  chooseLap(a, b);
}

function chooseLap(a, b) {
  start = +$('lap').value;
  $('lap-now').textContent = `${start} of ${race.laps}`;
  const next = realStops(column).find(n => n > start);
  for (const id of ['call-a', 'call-b']) {
    $(id).replaceChildren(option(0, 'Let the AI decide'), ...Array.from({ length: race.laps - start - 1 }, (_, i) => {
      const n = start + 1 + i;
      return option(n, `Stop on lap ${n}${n === next ? ', as the team did' : ''}`);
    }));
  }
  const top = race.laps - 1;
  $('call-a').value = a ?? (next && next <= top ? next : start + 1);
  $('call-b').value = b ?? Math.min(top, +$('call-a').value + 8);
  shown = false;
  $('truth').setAttribute('aria-pressed', 'false');
  $('truth').textContent = 'Show what really happened';
  const places = placesOf(real(), column, race.laps), stops = realStops(column).filter(n => n <= start);
  $('now').textContent = `${fullName(race.cars[column])} is P${places[start - 1]} after ${lapText(start)}, ${stops.length ? `having stopped on ${stops.map(lapText).join(' and ')}` : 'with no stops yet'}.`;
  run();
}

function run() {
  clearTimeout(timer);
  stop();
  plans = [+$('call-a').value, +$('call-b').value];
  futures = [[], []];
  watching = 0;
  job++;
  history.replaceState(null, '', `#${$('race').value}-${race.cars[column].name}-${start}-${plans[0]}-${plans[1]}`);
  show();
  const mine = job;
  timer = setTimeout(() => {
    const slim = { year: race.year, laps: race.laps, circuit: race.circuit, pole: race.pole, seconds: race.seconds, event: race.event,
      cars: race.cars.map(({ quali, driverForm, teamForm }) => ({ quali, driverForm, teamForm })) };
    workers.forEach((w, i) => w.postMessage({ job: mine, race: slim, start, column, plans,
      seeds: Array.from({ length: FUTURES }, (_, k) => k + 1).filter((_, k) => k % workers.length === i) }));
  }, 250);
}

let due;
function arrived(data) {
  if (data.job !== job) return;
  futures[data.plan].push(data);
  if (data.plan === 0 && futures[0].length === 1) watch();
  due ??= requestAnimationFrame(() => { due = null; show(); });
}

function show() {
  const [a, b] = futures.map(addUp), done = Math.min(futures[0].length, futures[1].length), all = done === FUTURES;
  $('head-a').textContent = $('name-a').textContent = planName(plans[0]);
  $('head-b').textContent = $('name-b').textContent = planName(plans[1]);
  $('progress').textContent = all ? `Each call was played ${FUTURES} times, with the same luck for both.` : `Played ${done} of ${FUTURES} futures for each call…`;
  verdict(done, all);
  const rows = [
    ['Average finish', s => s.mean.toFixed(1)],
    ['Likely range, 8 times in 10', s => s.low === s.high ? `P${s.low}` : `P${s.low} to P${s.high}`],
    ['Bad day: average of the worst 1 in 10', s => s.bad.toFixed(1)],
    ['Futures where a safety car or similar slows the field', s => percent(s.caution)],
    ['Average finish in those', s => s.caution * s.n < FEW ? 'too few' : s.withCaution.toFixed(1)],
    ['Average finish in the rest', s => (1 - s.caution) * s.n < FEW ? 'too few' : s.without.toFixed(1)],
    ['Podium', s => percent(s.podium)],
    ['Points', s => percent(s.points)],
  ];
  $('sums').tBodies[0].replaceChildren(...rows.map(([name, text]) => {
    const tr = make('tr');
    tr.append(make('td', '', name), make('td', 'num', a ? text(a) : '…'), make('td', 'num', b ? text(b) : '…'));
    return tr;
  }));
  map($('map-a'), futures[0]);
  map($('map-b'), futures[1]);
}

function verdict(done, all) {
  if (plans[0] === plans[1]) { $('verdict').textContent = 'Both calls are the same. Change one to compare them.'; return; }
  const found = compare(futures[0], futures[1]);
  if (!found || !all) { $('verdict').textContent = `Playing out the race from ${lapText(start)}…`; return; }
  const { gap, unsure } = found, best = plans[gap < 0 ? 0 : 1], size = Math.abs(gap);
  const lead = size < 0.95 ? `${size.toFixed(1)} of a place` : `${size.toFixed(1)} places`;
  $('verdict').textContent = size > unsure && size >= 0.2
    ? `${planName(best)}${best ? '' : ' how to stop'}: it finishes ${lead} higher on average.`
    : 'Too close to call. The two finish within the noise of each other.';
}

function map(svg, list) {
  const height = 340, { width, add } = canvas(svg, height), n = Math.min(PLACES, race.cars.length);
  const left = 30, right = 44, top = 4, bottom = 24, from = Math.max(1, start - 12), columns = race.laps - from + 1;
  const w = (width - left - right) / columns, h = (height - top - bottom) / n, x = t => left + (t - from) * w, y = p => top + (p - 1) * h;
  add('rect', { class: 'ground', x: x(start + 1), y: top, width: (race.laps - start) * w, height: n * h });
  if (list.length) {
    for (let t = start + 1; t <= race.laps; t++) {
      const count = new Array(n + 1).fill(0);
      for (const f of list) if (f.places[t - 1] <= n) count[f.places[t - 1]]++;
      for (let p = 1; p <= n; p++) if (count[p]) add('rect', { class: 'cell', x: x(t), y: y(p) + 0.5, width: Math.max(1, w - 0.5), height: h - 1, 'fill-opacity': Math.min(1, 0.08 + 0.92 * Math.sqrt(count[p] / list.length)).toFixed(3) });
    }
  }
  const places = placesOf(real(), column, race.laps);
  const path = (a, b) => places.map((p, t) => [t + 1, p]).filter(([t, p]) => t >= a && t <= b && Number.isFinite(p)).map(([t, p], i) => `${i ? 'L' : 'M'}${(x(t) + w / 2).toFixed(1)} ${(y(p) + h / 2).toFixed(1)}`).join('');
  if (shown) { add('path', { class: 'halo', d: path(start, race.laps) }); add('path', { class: 'real', d: path(start, race.laps) }); }
  add('path', { class: 'done', d: path(from, start) });
  for (const p of [1, 5, 10, 15, 20]) if (p <= n) add('text', { x: left - 8, y: y(p) + h / 2 + 4, 'text-anchor': 'end' }, `P${p}`);
  const sums = addUp(list);
  if (sums && list.length > 20) {
    for (let p = 1; p <= n; p++) { const s = sums.counts[p - 1] / sums.n; if (s >= 0.05) add('text', { class: s === Math.max(...sums.counts) / sums.n ? 'strong' : '', x: width - right + 6, y: y(p) + h / 2 + 4 }, `${Math.round(100 * s)}%`); }
  }
  add('text', { x: x(from), y: height - 4 }, `Lap ${from}`);
  if (start - from > 6 || width > 500) add('text', { x: x(start + 1), y: height - 4, 'text-anchor': 'middle' }, `Lap ${start}`);
  add('text', { x: width - right, y: height - 4, 'text-anchor': 'end' }, `Lap ${race.laps}`);
}

// One future, as a running order.
function watch() {
  const one = futures[0][watching];
  if (!one) return;
  $('one-note').textContent = `One of the futures behind the charts above, for the first call. It is what could happen, not what did.`;
  $('at').min = start; $('at').max = race.laps;
  if (+$('at').value < start || $('at').dataset.job !== String(job)) { $('at').value = start; $('at').dataset.job = job; }
  tower();
}

function tower() {
  const one = futures[0][watching], lap = +$('at').value;
  if (!one) return;
  $('at-now').textContent = `${lap} of ${race.laps}`;
  const rows = race.cars.map((car, c) => {
    const laps = Math.min(lap, one.end[c].length), stopped = one.event.findIndex(row => row[c] === OUT);
    return { car, c, laps, time: one.end[c][laps - 1] ?? 0, gone: one.stopped[c] && stopped >= 0 && lap > stopped, pit: one.event[lap - 1]?.[c] === PIT };
  }).sort((a, b) => a.gone - b.gone || b.laps - a.laps || a.time - b.time);
  $('tower').style.setProperty('--half', Math.ceil(rows.length / 2));
  $('tower').replaceChildren(...rows.map((r, i) => {
    const li = make('li', `${r.c === column ? 'own' : ''}${r.gone ? ' gone' : ''}`), down = rows[0].laps - r.laps;
    const gap = r.gone ? 'Out' : i === 0 ? 'Leader' : down ? `${down} lap${down > 1 ? 's' : ''}` : `+${(r.time - rows[0].time).toFixed(1)}`;
    li.append(make('span', '', i + 1), make('b', '', r.car.name), make('span', '', gap), make('span', 'pit', r.pit && !r.gone ? 'In the pits' : ''));
    return li;
  }));
}

function stop() { clearInterval(playing); playing = null; $('play').textContent = 'Play'; }
function play() {
  if (+$('at').value >= race.laps) $('at').value = start;
  $('play').textContent = 'Pause';
  clearInterval(playing);
  playing = setInterval(() => {
    $('at').value = +$('at').value + 1;
    tower();
    if (+$('at').value >= race.laps) stop();
  }, 450);
}

$('year').addEventListener('change', () => { fillRaces(); openRace(); });
$('race').addEventListener('change', () => openRace());
$('driver').addEventListener('change', () => chooseDriver());
$('lap').addEventListener('input', () => { $('lap-now').textContent = `${$('lap').value} of ${race.laps}`; });
$('lap').addEventListener('change', () => chooseLap());
$('call-a').addEventListener('change', run);
$('call-b').addEventListener('change', run);
$('truth').addEventListener('click', () => {
  shown = !shown;
  $('truth').setAttribute('aria-pressed', shown);
  $('truth').textContent = shown ? 'Hide what really happened' : 'Show what really happened';
  show();
});
$('play').addEventListener('click', () => playing ? stop() : play());
$('another').addEventListener('click', () => { stop(); watching = (watching + 1) % futures[0].length; $('at').value = start; watch(); });
$('at').addEventListener('input', () => { stop(); tower(); });
let size;
addEventListener('resize', () => { clearTimeout(size); size = setTimeout(() => race && show(), 150); });

begin().catch(() => { $('message').textContent = 'This page could not load. Reload it to try again.'; });
