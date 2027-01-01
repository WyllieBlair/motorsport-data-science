import { loadRace, make, option, CLOSED, fullName, surname } from '../assets/openf1.js';
import { slide } from '../assets/motion.js';
import { PIT } from './engine.js';
import { toRace } from './races.js';
import { addUp } from './futures.js';
import { choices, columns, nth, order, story, verdict } from './story.js';

const $ = id => document.getElementById(id);
const FUTURES = 100, ENOUGH = 10, FEW = 8, NEAR = 7;
const DEFAULT = { year: 2025, name: 'Hungarian Grand Prix', driver: 'NOR' };

let races = [], race, names, truth, column, start, team, call, scene = 0, job = 0;
let played = new Map(), workers = [], timer;
let watching = null, untouched = false, playing;

const percent = x => x > 0 && x < 0.01 ? 'under 1%' : x < 1 && x > 0.99 ? 'over 99%' : `${Math.round(100 * x)}%`;
const who = () => names[column];
const got = c => played.get(c) ?? [];
const calls = () => call === team ? [team] : [team, call];
const title = c => c ? `Stop on lap ${c}` : 'No fixed lap';

async function begin() {
  const [all, weights] = await Promise.all([fetch('races.json').then(r => r.json()), fetch('model.bin').then(r => r.arrayBuffer())]);
  races = all;
  const count = Math.max(1, Math.min(6, (navigator.hardwareConcurrency || 2) - 1));
  workers = Array.from({ length: count }, () => {
    const w = new Worker('worker.js', { type: 'module' });
    w.postMessage({ weights });
    w.addEventListener('message', ({ data }) => arrived(data));
    return w;
  });
  for (const y of [...new Set(races.map(r => r.year))].sort((a, b) => b - a)) $('year').append(option(y, y));
  const [key, driver, lap, ...asks] = location.hash.slice(1).split('-');
  const asked = races.find(r => String(r.key) === key) ?? races.find(r => r.year === DEFAULT.year && r.name === DEFAULT.name) ?? races[0];
  $('year').value = asked.year;
  fillRaces(asked.key);
  await openRace(driver ?? DEFAULT.driver, +lap, asks.at(-1));
}

function fillRaces(key) {
  $('race').replaceChildren(...races.filter(r => r.year === +$('year').value).map(r => option(r.key, r.name)));
  if (key) $('race').value = key;
}

async function openRace(driver, lap, ask) {
  stop();
  clearTimeout(timer);
  scene++;
  $('message').hidden = false;
  $('message').textContent = 'Loading the race from OpenF1…';
  const before = races.find(r => r.key === +$('race').value);
  let loaded;
  try {
    loaded = toRace(await loadRace(before.key), before);
  } catch {
    if (before.key !== +$('race').value) return;
    $('room').hidden = true;
    $('message').textContent = `${CLOSED} The race kept on this site is the 2026 Abu Dhabi Grand Prix, so that one still works.`;
    return;
  }
  if (before.key !== +$('race').value) return; // another race was picked while this one loaded
  race = loaded;
  names = race.cars.map(c => c.car ? surname(c) : c.name);
  // The real race, in the same form as a simulated one.
  const end = race.cars.map((_, c) => {
    const ends = [];
    for (let t = 0, total = 0; t < race.laps && Number.isFinite(race.seconds[t][c]); t++) ends.push(total += race.seconds[t][c]);
    return ends;
  });
  truth = { end, event: race.event, real: true };
  const running = race.cars.map((_, i) => i).filter(c => Number.isFinite(race.seconds[2]?.[c]));
  $('driver').replaceChildren(...running.map(c => option(c, fullName(race.cars[c]))));
  $('driver').value = running.find(c => race.cars[c].name === driver) ?? running[0];
  $('message').hidden = true;
  $('room').hidden = false;
  chooseDriver(lap, ask);
}

const realStops = c => race.event.flatMap((row, t) => row[c] === PIT ? [t + 1] : []);

function chooseDriver(lap, ask) {
  column = +$('driver').value;
  const first = realStops(column).find(n => n > 8);
  $('lap').max = Math.max(1, Math.min(truth.end[column].length, race.laps - 2));
  $('lap').value = lap || Math.max(3, (first ?? Math.round(race.laps / 3)) - 6);
  chooseLap(ask);
}

function chooseLap(ask) {
  stop();
  start = +$('lap').value;
  team = realStops(column).find(n => n > start && n < race.laps) ?? 0;
  scene++;
  played = new Map();
  watching = null;
  const wanted = +ask;
  call = ask !== undefined && (wanted === 0 || (wanted > start && wanted < race.laps)) ? wanted : team;
  setScene();
  $('call').replaceChildren(option('', 'Choose a lap'), ...Array.from({ length: race.laps - start - 1 }, (_, i) => option(start + 1 + i, `Lap ${start + 1 + i}`)), option(0, 'No fixed lap: the AI chooses'));
  choose();
}

const seconds = x => `${x.toFixed(1)} seconds`;

// Where the driver is when the race is paused, in two sentences.
function setScene() {
  $('lap-now').textContent = `lap ${start} of ${race.laps}`;
  const rows = order(truth, start), at = rows.findIndex(r => r.c === column), own = rows[at], ahead = rows[at - 1], behind = rows[at + 1];
  const stops = realStops(column).filter(n => n <= start).length, level = r => r && !r.gone && r.laps === own.laps;
  $('where').textContent = at ? `${who()} is ${nth(at + 1)}` : `${who()} is leading`;
  const gaps = [level(ahead) && `${seconds(own.time - ahead.time)} behind ${names[ahead.c]}`, level(behind) && `${seconds(behind.time - own.time)} ahead of ${names[behind.c]}`].filter(Boolean).join(' and ');
  const tyres = stops ? `${stops === 1 ? 'One pit stop' : `${stops} pit stops`} so far.` : 'No pit stop yet.';
  $('gaps').textContent = `${gaps ? `${gaps[0].toUpperCase()}${gaps.slice(1)}. ` : ''}${tyres}`;
  $('ask').textContent = `When should ${who()} stop${stops ? ' again' : ''}?`;
}

function choose() {
  const offered = choices(start, race.laps, team);
  $('choices').replaceChildren(...offered.map(o => {
    const b = make('button', '');
    b.type = 'button';
    b.append(make('strong', '', o.name), make('span', '', o.note));
    b.setAttribute('aria-pressed', o.call === call);
    b.addEventListener('click', () => pick(o.call));
    return b;
  }));
  $('call').value = offered.some(o => o.call === call) ? '' : call;
  run();
}

function pick(next) {
  if (next === call) return;
  const at = [...$('choices').children].indexOf(document.activeElement);
  call = next;
  choose();
  if (at >= 0) $('choices').children[at]?.focus();
}

function run() {
  clearTimeout(timer);
  stop();
  if (watching && !watching.real) watching = null;
  history.replaceState(null, '', `#${$('race').value}-${race.cars[column].name}-${start}-${call}`);
  for (const c of calls()) if (!played.has(c)) played.set(c, []);
  charts();
  show();
  const mine = ++job, here = scene;
  // Only the races not played yet, one of each call at a time so that the two fill up together.
  const done = new Map(calls().map(c => [c, new Set(got(c).map(f => f.seed))])), todo = [];
  for (let seed = 1; seed <= FUTURES; seed++) for (const c of calls()) if (!done.get(c).has(seed)) todo.push([seed, c]);
  if (!todo.length) return;
  timer = setTimeout(() => {
    const slim = { year: race.year, laps: race.laps, circuit: race.circuit, pole: race.pole, seconds: race.seconds, event: race.event,
      cars: race.cars.map(({ quali, driverForm, teamForm }) => ({ quali, driverForm, teamForm })) };
    workers.forEach((w, i) => w.postMessage({ job: mine, scene: here, race: slim, start, column, todo: todo.filter((_, k) => k % workers.length === i) }));
  }, 250);
}

let due;
function arrived(data) {
  if (data.scene !== scene || !played.has(data.call) || got(data.call).some(f => f.seed === data.seed)) return;
  got(data.call).push(data);
  due ??= requestAnimationFrame(() => { due = null; show(); });
}

// One chart for each call: a column of small squares for each finishing place, one square a race.
let drawn = [];
function charts() {
  drawn = calls().map(c => {
    const box = make('section', 'outcome'), head = make('h3', '', title(c)), tag = make('span', '', c === team ? (team ? 'what the team did' : 'the AI chooses') : 'your choice');
    const piles = make('div', 'piles'), usual = make('p', 'usual');
    head.append(tag);
    box.append(head, piles, usual);
    return { c, box, piles, usual, key: '', buttons: [] };
  });
  $('outcomes').replaceChildren(...drawn.map(d => d.box));
}

function show() {
  const sets = calls().map(c => got(c)), cols = columns(sets.flat(), race.cars.length), least = Math.min(...sets.map(s => s.length)), all = least === FUTURES;
  const key = cols.map(c => c.name).join();
  for (const [i, d] of drawn.entries()) {
    if (d.key !== key) {
      d.key = key;
      d.buttons = cols.map(col => {
        const b = make('button', 'pile'), stack = make('span', 'squares');
        b.type = 'button';
        b.append(make('b', ''), stack, make('span', 'place', col.name));
        b.addEventListener('click', () => watchFrom(d.c, col));
        return b;
      });
      d.piles.replaceChildren(...d.buttons);
      d.piles.style.setProperty('--n', cols.length);
    }
    cols.forEach((col, k) => {
      const n = sets[i].filter(col.test).length, b = d.buttons[k], stack = b.children[1];
      while (stack.childElementCount < n) stack.append(make('i', ''));
      b.firstChild.textContent = n || '';
      b.disabled = !n;
      b.setAttribute('aria-label', `${col.long}: ${n} of ${sets[i].length} races${n ? '. Watch one of them' : ''}`);
    });
    const s = addUp(sets[i]);
    d.usual.textContent = s && s.n >= FUTURES / 2 ? `Usually ${s.low === s.high ? nth(s.low) : `${nth(s.low)} to ${nth(s.high)}`}. The worst one in ten average ${nth(Math.round(s.bad))}.` : '';
  }
  const said = least >= ENOUGH ? verdict(who(), all, ...calls().map((c, i) => [c, sets[i]])) : null;
  $('verdict').textContent = said?.head ?? 'Playing out the rest of the race…';
  $('because').textContent = said?.text ?? '';
  $('progress').textContent = all ? '' : `${least} of ${FUTURES} races played${calls().length > 1 ? ' for each choice' : ''}`;
  $('bar').value = least;
  $('bar').hidden = all;
  const end = order(truth, race.laps), place = end.findIndex(r => r.c === column), out = end[place].gone;
  $('real').textContent = `In the real race, ${who()} ${team ? `stopped on lap ${team}` : 'did not stop again'} and ${out ? 'did not finish' : `finished ${nth(place + 1)}`}.`;
  numbers(sets.map(addUp));
  // Until the visitor picks a race to watch, it is one with a typical ending.
  if (sets.at(-1).length && (!watching || (all && untouched))) { watch(typical(sets.at(-1)), false); untouched = !all; }
}

function numbers(sums) {
  const rows = [
    ['Average finish', s => s.mean.toFixed(1)],
    ['Eight times in ten, finishes between', s => s.low === s.high ? nth(s.low) : `${nth(s.low)} and ${nth(s.high)}`],
    ['Average of the worst one in ten', s => s.bad.toFixed(1)],
    ['Wins', s => percent(s.win)],
    ['Podium', s => percent(s.podium)],
    ['Points', s => percent(s.points)],
    ['Does not finish', s => percent(s.out)],
    ['A safety car or similar slows the field', s => percent(s.caution)],
    ['Average finish when it does', s => s.caution * s.n < FEW ? 'too few' : s.withCaution.toFixed(1)],
    ['Average finish when it does not', s => (1 - s.caution) * s.n < FEW ? 'too few' : s.without.toFixed(1)],
  ];
  const head = make('tr');
  head.append(make('th'), ...calls().map(c => make('th', 'num', title(c))));
  $('sums').tHead.replaceChildren(head);
  $('sums').tBodies[0].replaceChildren(...rows.map(([name, text]) => {
    const tr = make('tr');
    tr.append(make('td', '', name), ...sums.map(s => make('td', 'num', s ? text(s) : '…')));
    return tr;
  }));
}

// Watching one race.
function typical(set) {
  const mid = set.map(f => f.place).sort((a, b) => a - b)[set.length >> 1];
  return set.find(f => f.place === mid);
}

function watchFrom(c, col) {
  const set = got(c).filter(col.test), at = set.indexOf(watching);
  watch(set[(at + 1) % set.length], true);
  $('viewer').scrollIntoView({ block: 'start', behavior: matchMedia('(prefers-reduced-motion:reduce)').matches ? 'auto' : 'smooth' });
  $('play').focus({ preventScroll: true });
}

function watch(one, go) {
  stop();
  untouched = false;
  watching = one;
  one.told ??= story(one, names, start, column, race.laps);
  $('which').textContent = one.real ? 'The real race. This is what happened.' : `Simulated race ${one.seed} of ${FUTURES}, with ${one.call ? `a stop on lap ${one.call}` : 'the stop left to the AI'}. This could have happened, but did not.`;
  $('truth').hidden = Boolean(one.real);
  $('at').min = start;
  $('at').max = race.laps;
  $('at').value = start;
  board(false);
  if (go) play();
}

function board(move = true) {
  const lap = +$('at').value, rows = order(watching, lap), at = rows.findIndex(r => r.c === column), own = rows[at];
  $('at-now').textContent = `Lap ${lap} of ${race.laps}`;
  // The cars around the driver, or the leaders once the driver is out.
  const from = own.gone ? 0 : Math.max(0, Math.min(at - (NEAR >> 1), rows.length - NEAR)), near = rows.slice(from, from + NEAR);
  if (!near.includes(own)) near.splice(-1, 1, own);
  const draw = () => $('board').replaceChildren(...near.map((r, i) => {
    const li = make('li', `${r.c === column ? 'own' : ''}${r.gone ? ' gone' : ''}`), gap = r.time - own.time, down = own.laps - r.laps;
    li.dataset.key = r.c;
    const text = r.gone ? 'Out' : r.pit ? 'In the pits' : r.c === column || own.gone ? '' : down ? `${Math.abs(down)} lap${Math.abs(down) > 1 ? 's' : ''} ${down > 0 ? 'behind' : 'ahead'}` : `${Math.abs(gap).toFixed(1)} s ${gap < 0 ? 'ahead' : 'behind'}`;
    li.append(make('span', '', r.gone ? '' : from + i + 1), make('b', '', names[r.c]), make('span', '', text));
    return li;
  }));
  if (move) slide($('board'), draw, 350); else draw();
  const told = watching.told.filter(e => e.lap <= lap).reverse();
  $('told').replaceChildren(...(told.length ? told : [{ lap: start, text: 'The race carries on from here.' }]).map(e => {
    const li = make('li');
    li.append(make('b', '', `Lap ${e.lap}`), make('span', '', e.text));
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
    board();
    if (+$('at').value >= race.laps) stop();
  }, 500);
}

$('year').addEventListener('change', () => { fillRaces(); openRace(); });
$('race').addEventListener('change', () => openRace());
$('driver').addEventListener('change', () => chooseDriver());
$('lap').addEventListener('input', () => { $('lap-now').textContent = `lap ${$('lap').value} of ${race.laps}`; });
$('lap').addEventListener('change', () => chooseLap());
$('call').addEventListener('change', () => { if ($('call').value !== '') pick(+$('call').value); });
$('play').addEventListener('click', () => { untouched = false; if (watching) playing ? stop() : play(); });
$('truth').addEventListener('click', () => { watch(truth, true); $('play').focus(); });
$('at').addEventListener('input', () => { untouched = false; stop(); if (watching) board(false); });

begin().catch(() => { $('message').textContent = 'This page could not load. Reload it to try again.'; });
