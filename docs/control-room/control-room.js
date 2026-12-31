import { drawIn, slide } from '../assets/motion.js';
import { CLOSED, canvas as blank, fullName, listRaces, loadRace, make, option, surname } from '../assets/openf1.js';
import { DRY, snapshot } from '../pit-wall/engine.js';
import { advise, hindsight, isDry, legal, outlook, simulate, standIn } from './engine.js';

const FIRST = 3; // the lap the visitor takes over after
const STATUS = { GREEN: 'Green flag', SC: 'Safety car', VSC: 'Virtual safety car', RED: 'Red flag' };
const COLOUR = { SOFT: 'var(--soft)', MEDIUM: 'var(--medium)', HARD: 'var(--hard)' };

const $ = id => document.getElementById(id);
const wait = ms => new Promise(done => setTimeout(done, ms));
const title = t => t ? t[0] + t.slice(1).toLowerCase() : 'Unknown';
const place = n => `${n}${n % 100 > 10 && n % 100 < 14 ? 'th' : ['th', 'st', 'nd', 'rd'][n % 10] ?? 'th'}`;
const percent = p => p < 0.01 ? 'Under 1%' : p > 0.99 ? 'Over 99%' : `${Math.round(100 * p)}%`;
const listed = words => words.length < 2 ? words.join('') : `${words.slice(0, -1).join(', ')} and ${words.at(-1)}`;

let model, race, circuit, chosen, know, wanted = 0;
let lap, stops, calls, log, advice, made, busy = false;

// ---- Loading ----

function say(text, retry) {
  $('room').hidden = $('debrief').hidden = true;
  $('message').hidden = false;
  $('message').replaceChildren(make('span', '', text));
  if (retry) {
    const button = make('button', 'button', 'Try again');
    button.type = 'button';
    button.addEventListener('click', () => start());
    $('message').append(' ', button);
  }
}
function fail(error) {
  say(CLOSED, true);
  console.error(error);
}

async function openRace(key, driver) {
  const ticket = ++wanted;
  say('Loading the race from OpenF1…');
  try {
    const loaded = await loadRace(key);
    if (ticket !== wanted) return; // another race was picked meanwhile
    race = loaded;
  } catch (error) { if (ticket === wanted) fail(error); return; }
  circuit = (await listRaces($('year').value)).find(s => s.session_key === +key).circuit_short_name;
  if (!isDry(race)) return say('Rain tyres were used in this race. The tyre model only knows dry tyres, so please pick another race.');
  // Only cars that reached the flag on the lead lap have a whole race to compare with.
  const finishers = snapshot(race, race.total).rows.filter(r => !r.down).map(r => r.car);
  $('driver').replaceChildren(...finishers.slice().sort((a, b) => a.name.localeCompare(b.name)).map(c => option(c.name, `${fullName(c)} (${c.name})`)));
  know = hindsight(race, circuit, model);
  takeOver(finishers.some(c => c.name === driver) ? driver : finishers[Math.min(3, finishers.length - 1)].name);
}

function takeOver(name) {
  chosen = name;
  $('driver').value = name;
  history.replaceState(null, '', `#${$('race').value}-${name}`);
  lap = FIRST; stops = []; calls = []; log = [];
  note(lap, `You have ${fullName(race.cars.find(c => c.name === name))}'s strategy from here.`);
  $('message').hidden = $('debrief').hidden = true;
  $('room').hidden = false;
  think();
  draw();
}

// ---- Racing ----

const note = (at, text) => log.unshift({ lap: at, text });
const teamStop = n => { const car = race.cars.find(c => c.name === chosen); return car.pit.includes(n) ? car.tyre[n + 1] : null; };

function think() {
  made = standIn(race, chosen, stops, know, model, Math.min(lap + 1, race.total));
  // Cut the stand-in back to the laps already driven.
  advice = advise(made.race, lap, chosen, circuit, model, { runs: 300, seed: lap });
  if (advice) advice.field = simulate(outlook(made.race, lap, null, circuit, model), null, model, { runs: 150, seed: lap });
}

// One lap forward. `tyre` is what to fit at the end of it, or null to stay out.
function go(tyre) {
  const before = advice, next = lap + 1;
  if (before?.plans.length) {
    const taken = before.plans.find(p => (tyre ? p.box && p.tyre === tyre : !p.box)), best = before.plans[0];
    if (taken) calls.push({ lap: next, tyre, mean: taken.mean, best, cost: taken.mean - best.mean });
  }
  if (tyre) { stops.push({ lap: next, tyre }); note(next, `You stop for ${title(tyre).toLowerCase()} tyres.`); }
  const real = teamStop(next);
  if (real) note(next, `The real team stopped here for ${title(real).toLowerCase()} tyres.`);
  const was = before?.status;
  lap = next;
  if (lap >= race.total) return true;
  think();
  if (advice && advice.status !== was) note(lap, advice.status === 'GREEN' ? 'Green flag again.' : `${STATUS[advice.status]}.`);
  return !advice;
}

// Something worth stopping for: a change of flag, a rival's stop close by, new advice to stop,
// or the last chance to fit the second type of tyre. `told` is whether the advice was already to stop.
function worthAsking(status, near, told) {
  if (!advice || advice.status !== status) return true;
  if (advice.plans[0]?.box && !told) return true;
  if (race.total - lap === 2 && !legal(advice.view.rows.find(r => r.name === chosen).car, lap)) return true;
  const stopped = advice.view.rows.filter(r => near.includes(r.name) && r.inPit);
  if (stopped.length) note(lap, `${listed(stopped.map(r => surname(r.car)))} stopped, close to you.`);
  return stopped.length > 0;
}

async function run(many, tyre = null) {
  if (busy) return;
  busy = true;
  document.querySelectorAll('#room .controls button').forEach(b => { b.disabled = true; });
  await wait(20); // let the page show it is working
  let over = false;
  for (let i = 0; i < (many ? 10 : 1) && !over; i++) {
    const { status, view, plans } = advice, at = view.rows.findIndex(r => r.name === chosen);
    const near = view.rows.filter((r, k) => Math.abs(k - at) <= 2 && k !== at).map(r => r.name);
    over = go(tyre);
    if (over || worthAsking(status, near, plans[0]?.box)) break;
    if (many) { draw(); await wait(120); }
  }
  busy = false;
  if (over) debrief(); else draw();
}

// ---- Drawing the room ----

const tyreCell = (tyre, text) => { const cell = make('td'); cell.append(make('i', `tyre ${tyre}`), text); return cell; };
const canvas = (id, height) => blank($(id), height);

const planText = p => p.stops.length === (p.box ? 1 : 0) ? 'Run to the flag'
  : `Then ${listed(p.stops.slice(p.box ? 1 : 0).map((s, i) => `${title(p.tyres[i + (p.box ? 1 : 0)]).toLowerCase()}s about lap ${s}`))}`;
const callText = p => p.box ? `Stop for ${title(p.tyre).toLowerCase()}s` : 'Stay out';
// Two plans can both stay out for now, so this says for how long.
const optionText = p => p.box ? `${callText(p)} next lap` : p.stops.length ? `Stay out until about lap ${p.stops[0]}` : 'Stay out to the flag';

const doing = p => p.box ? `Stopping for ${title(p.tyre).toLowerCase()}s` : 'Staying out';

function draw() {
  const { view, plans, status } = advice, me = view.rows.find(r => r.name === chosen), who = fullName(me.car);
  const stopping = me.car.pit.includes(lap);
  const tyre = me.car.tyre[lap + (stopping ? 1 : 0)] ?? me.tyre, age = stopping ? 0 : me.age;
  $('n-lap').textContent = `${lap}/${race.total}`;
  $('n-place').textContent = place(me.position);
  $('n-tyre').textContent = title(tyre);
  $('n-age').textContent = stopping ? 'just fitted' : `${age} ${age === 1 ? 'lap' : 'laps'} old`;
  $('n-stops').textContent = me.car.pit.filter(n => n <= lap).length;
  $('status').textContent = STATUS[status];
  $('status').className = `flag ${status}`;
  const [best, second] = plans, last = lap + 1 >= race.total;
  const rival = best && plans.find(p => p.box !== best.box);
  $('headline').textContent = !best ? `${who} is ${place(me.position)}. ${last ? 'Last lap.' : 'No plan fits the tyres left.'}`
    : best.box ? `${who} is ${place(me.position)}. The model says stop next lap for ${title(best.tyre).toLowerCase()}s.`
      : `${who} is ${place(me.position)}. The model says stay out${best.stops.length ? `, and stop about lap ${best.stops[0]}` : ' to the flag'}.`;
  $('why').textContent = !best ? '' : `It expects an average finish of ${best.mean.toFixed(1)}. ${!rival ? ''
    : rival.mean - best.mean < 0.25 ? `${doing(rival)} is about as good at ${rival.mean.toFixed(1)}, so this one is your judgement.`
      : `${doing(rival)} instead costs about ${(rival.mean - best.mean).toFixed(1)} places.`}${
    legal(me.car, lap + (stopping ? 1 : 0)) ? '' : ' You still have to use a second type of tyre.'}`;
  document.querySelectorAll('#room .controls button').forEach(b => { b.disabled = busy || Boolean(b.dataset.tyre && (last || !plans.some(p => p.box))); });
  $('stay').textContent = last ? 'Finish the race' : 'Stay out one lap';
  $('skip').hidden = last;

  // Every bar shares one scale, from first place to the worst that any plan is likely to give.
  const worst = Math.max(...plans.map(p => p.high), me.position, 4), at = p => `${100 * (p - 1) / (worst - 1)}%`;
  $('options').replaceChildren(...plans.map(p => {
    const row = make('tr', p === best ? 'best' : ''), cell = make('td'), bar = make('span', 'span'), now = make('u'), line = make('i'), dot = make('b');
    line.style.left = at(p.low); line.style.right = `calc(100% - ${at(p.high)})`; dot.style.left = at(p.mean); now.style.left = at(Math.min(me.position, worst));
    bar.title = `${place(p.low)} to ${place(p.high)}`;
    bar.append(line, dot, now);
    cell.append(make('span', '', p.low === p.high ? place(p.low) : `${place(p.low)} to ${place(p.high)}`), bar);
    row.append(make('td', '', optionText(p)), make('td', '', planText(p)), make('td', 'num', p.mean.toFixed(1)), cell,
      make('td', 'num', percent(p.podium)), make('td', 'num', percent(p.points)));
    return row;
  }));
  $('scale').textContent = `Likely range, 1st to ${place(worst)}`;
  $('scale-note').textContent = `Every bar runs from 1st on the left to ${place(worst)} on the right.`;
  $('options-panel').hidden = !plans.length;

  slide($('strip'), () => drawStrip(view, me));
  drawTyres(advice.tyres, tyre, age);
  const i = view.rows.indexOf(me);
  $('rivals').replaceChildren(...view.rows.slice(Math.max(0, i - 3), i + 4).filter(r => r !== me).map(r => {
    const row = make('tr'), gap = r.behind - me.behind, f = advice.field.find(x => x.name === r.name);
    row.append(make('td', '', r.position), make('td', '', surname(r.car)), make('td', '', r.down ? `${r.down} lap${r.down > 1 ? 's' : ''} down`
      : `${Math.abs(gap).toFixed(1)} s ${gap < 0 ? 'ahead' : 'behind'}`), tyreCell(r.tyre, `${title(r.tyre)}, ${r.age ?? '?'}`),
      make('td', '', r.inPit ? 'Stopping now' : f && lap + 3 < race.total ? percent(f.soon) : '–'));
    return row;
  }));
  $('log').replaceChildren(...log.map(l => { const item = make('li'); item.append(make('b', '', `Lap ${l.lap}`), l.text); return item; }));
}

function drawStrip(view, me) {
  const { width, add } = canvas('strip', 130), pad = 22, mid = 72;
  const cars = view.rows.filter(r => Number.isFinite(r.gap) || r === me), far = Math.max(10, ...cars.map(r => r.behind));
  const x = gap => pad + (width - 2 * pad) * gap / far;
  add('line', { x1: pad, x2: width - pad, y1: mid, y2: mid, stroke: 'var(--line)', 'stroke-width': 2 });
  const step = [5, 10, 20, 30, 60].find(s => far / s <= Math.max(3, width / 110)) ?? 120;
  for (let t = 0; t <= far; t += step) add('text', { x: x(t), y: 118, 'text-anchor': t ? 'middle' : 'start', class: 'tick' }, t ? `+${t} s` : 'Leader');
  const taken = [-99, -99, -99];
  const label = (r, mine) => {
    const cx = x(r.behind);
    if (mine) return add('text', { x: cx, y: mid + 26, 'text-anchor': 'middle', 'font-weight': 800 }, r.name); // on its own, below the line
    const row = taken.findIndex(end => cx - 17 > end + 4);
    if (row < 0) return;
    taken[row] = cx + 17;
    add('text', { x: cx, y: mid - 16 - 18 * row, 'text-anchor': 'middle', 'font-weight': 600 }, r.name);
  };
  for (const r of cars) {
    const mine = r === me;
    add('circle', { cx: x(r.behind), cy: mid, r: mine ? 10 : 6, fill: mine ? 'var(--ink)' : COLOUR[r.tyre] ?? 'var(--muted)', stroke: mine ? 'var(--ink)' : 'var(--bg)', 'stroke-width': 2, 'data-key': r.name });
    label(r, mine);
  }
  $('stripname').textContent = `${chosen} is ${me.behind.toFixed(1)} seconds behind the leader. Dots are coloured by tyre.`;
}

function drawTyres(fit, tyre, age) {
  const { width, add } = canvas('tyres', 262), left = 46, bottom = 222, span = 40;
  const before = c => fit.prior[c], loss = (c, a) => fit.offset[c] + fit.wear[c] * a;
  const low = Math.min(...DRY.map(c => fit.offset[c])), high = Math.max(2, ...DRY.map(c => loss(c, span) + 1.3 * fit.spread[c] * span));
  const x = a => left + (width - left - 12) * a / span, y = v => bottom - (bottom - 34) * (v - low) / (high - low);
  const step = high - low > 5 ? 2 : 1;
  for (let v = Math.ceil(low); v <= high; v += step) {
    add('line', { x1: left, x2: width - 12, y1: y(v), y2: y(v), stroke: 'var(--line)' });
    add('text', { x: left - 8, y: y(v) + 5, 'text-anchor': 'end', class: 'tick' }, `${v > 0 ? '+' : ''}${v} s`);
  }
  for (const a of [0, 10, 20, 30, 40]) add('text', { x: x(a), y: bottom + 20, 'text-anchor': 'middle', class: 'tick' }, a);
  add('text', { x: (left + width) / 2, y: bottom + 38, 'text-anchor': 'middle', class: 'tick' }, 'Laps on the tyre');
  add('text', { x: 0, y: 14, class: 'tick' }, 'Time lost on each lap');
  for (const c of [...DRY].sort((a, b) => (a === tyre) - (b === tyre))) {
    const s = 1.28 * fit.spread[c];
    if (c === tyre) add('path', { d: `M${x(0)},${y(fit.offset[c])} L${x(span)},${y(fit.offset[c] + (fit.wear[c] + s) * span)} L${x(span)},${y(Math.max(fit.offset[c] + (fit.wear[c] - s) * span, low))}Z`, fill: COLOUR[c], 'fill-opacity': 0.2 });
    if (c === tyre) add('path', { d: `M${x(0)},${y(fit.offset[c])} L${x(span)},${y(Math.max(fit.offset[c] + before(c) * span, low))}`, stroke: COLOUR[c], 'stroke-width': 1.5, 'stroke-dasharray': '5 5', fill: 'none' });
    add('path', { d: `M${x(0)},${y(fit.offset[c])} L${x(span)},${y(loss(c, span))}`, stroke: COLOUR[c], 'stroke-width': c === tyre ? 4 : 2, fill: 'none' });
  }
  if (DRY.includes(tyre)) add('circle', { cx: x(Math.min(age, span)), cy: y(loss(tyre, Math.min(age, span))), r: 7, fill: 'var(--ink)', stroke: 'var(--ink)', 'stroke-width': 2 });
  $('tyre-text').textContent = `From ${fit.laps} clean laps so far, a ${title(tyre).toLowerCase()} tyre loses ${(fit.wear[tyre] ?? 0).toFixed(3)} s with every lap of age. The thick line is the tyre you are on and the dot is your car. The real loss should fall in the shaded band 8 times in 10.`;
  $('tyresname').textContent = `Seconds lost a lap against tyre age. ${DRY.map(c => `${title(c)}: ${fit.wear[c].toFixed(3)} s a lap`).join('. ')}.`;
}

// ---- Debrief ----

let report = '';
function debrief() {
  made = standIn(race, chosen, stops, know, model);
  const real = race.cars.find(c => c.name === chosen), who = fullName(real), end = race.total;
  const was = snapshot(race, end).rows.find(r => r.name === chosen).position, now = snapshot(made.race, end).rows.find(r => r.name === chosen)?.position;
  const ahead = real.end[end] - made.car.end[end], allowed = legal(made.car);
  const days = `${$('race').selectedOptions[0].textContent} ${$('year').value}`;
  $('d-title').textContent = !allowed ? `${who} is disqualified for using only one type of tyre`
    : made.split === null ? `You made the same calls as the team: ${place(was)}`
      : `Your ${who} finishes ${place(now)}. The team's finished ${place(was)}.`;
  $('d-text').textContent = !allowed ? 'A dry race needs at least two types of tyre. Run it again and fit another one.'
    : made.split === null ? 'With the same stops, your race is their real race.'
      : `Your race takes ${Math.abs(ahead).toFixed(1)} seconds ${ahead >= 0 ? 'less' : 'more'} than the real one. ${model.stand_in}`;
  const team = real.pit.map(n => ({ lap: n, tyre: real.tyre[n + 1] }));
  // Calls worth listing: every stop, and staying out when it gave something up.
  const shown = calls.filter(c => c.tyre || c.cost >= 0.25);
  $('d-calls').replaceChildren(...shown.map(c => {
    const row = make('tr');
    row.append(make('td', '', c.lap), make('td', '', c.tyre ? `Stop for ${title(c.tyre).toLowerCase()}s` : 'Stay out'), make('td', '', c.mean.toFixed(1)),
      make('td', '', `${callText(c.best)} (${c.best.mean.toFixed(1)})`), make('td', '', c.cost < 0.05 ? 'Nothing' : `${c.cost.toFixed(1)} places`));
    return row;
  }));
  const text = s => s.length ? s.map(x => `lap ${x.lap} (${title(x.tyre).toLowerCase()})`).join(', ') : 'none';
  report = [`# Strategy debrief: ${who}, ${days}`, '', $('d-title').textContent, '', $('d-text').textContent, '',
    `- Your stops: ${text(stops)}`, `- The team's stops: ${text(team)}`, '', '| Lap | Call | Average finish expected | Best option then | Given up |', '|---|---|---|---|---|',
    ...shown.map(c => `| ${c.lap} | ${c.tyre ? `Stop for ${title(c.tyre).toLowerCase()}s` : 'Stay out'} | ${c.mean.toFixed(1)} | ${callText(c.best)} (${c.best.mean.toFixed(1)}) | ${c.cost.toFixed(1)} |`),
    '', '## Log', '', ...log.slice().reverse().map(l => `- Lap ${l.lap}: ${l.text}`), '',
    'Your car is a stand-in and rivals do not react to it, so this is an estimate. Timing data: OpenF1, CC BY-NC-SA 4.0.', ''].join('\n');
  $('room').hidden = true;
  $('debrief').hidden = false;
  drawCharts();
  drawIn($('stints'));
  drawIn($('trace'), 1400);
  $('d-title').focus();
}

function drawCharts() {
  const real = race.cars.find(c => c.name === chosen);
  drawStints([['You', made.car], ['Team', real]]);
  drawTrace(real, made.car);
}

function drawStints(rows) {
  const { width, add } = canvas('stints', 118), left = 58, x = n => left + (width - left - 4) * n / race.total;
  rows.forEach(([name, car], k) => {
    const y = 8 + 42 * k;
    add('text', { x: 0, y: y + 20, 'font-weight': 700 }, name);
    for (let from = 1; from <= race.total;) {
      let to = from;
      while (to < race.total && car.tyre[to + 1] === car.tyre[from] && car.age[to + 1] > car.age[to]) to++;
      add('rect', { x: x(from - 1) + 1, y, width: Math.max(x(to) - x(from - 1) - 2, 1), height: 30, fill: COLOUR[car.tyre[from]] ?? 'var(--muted)' });
      const room = x(to) - x(from - 1);
      if (room > 30) add('text', { x: x(from - 1) + 8, y: y + 20, style: 'fill:var(--bg);font-weight:700' }, room > 105 ? `${title(car.tyre[from])} ${to - from + 1}` : to - from + 1);
      from = to + 1;
    }
  });
  for (let n = 0; n <= race.total; n += 10) add('text', { x: x(n), y: 110, 'text-anchor': 'middle', class: 'tick' }, n);
}

function drawTrace(real, mine) {
  const { width, add } = canvas('trace', 250), left = 58, bottom = 214;
  const lead = Array.from(real.end, (t, n) => (Number.isFinite(t - mine.end[n]) ? t - mine.end[n] : null));
  const high = Math.max(5, ...lead), low = Math.min(-5, ...lead), x = n => left + (width - left - 8) * n / race.total;
  const y = v => bottom - (bottom - 12) * (v - low) / (high - low), step = [5, 10, 20, 50].find(s => (high - low) / s <= 7) ?? 100;
  for (let v = Math.ceil(low / step) * step; v <= high; v += step) {
    add('line', { x1: left, x2: width - 8, y1: y(v), y2: y(v), stroke: v ? 'var(--line)' : 'var(--muted)' });
    add('text', { x: left - 8, y: y(v) + 5, 'text-anchor': 'end', class: 'tick' }, `${v > 0 ? '+' : ''}${v} s`);
  }
  for (let n = 0; n <= race.total; n += 10) add('text', { x: x(n), y: 236, 'text-anchor': 'middle', class: 'tick' }, n);
  add('path', { d: lead.map((v, n) => (v === null ? '' : `${n},${v}`)).filter(Boolean).map((p, i) => { const [n, v] = p.split(',').map(Number); return `${i ? 'L' : 'M'}${x(n)},${y(v)}`; }).join(' '), fill: 'none', stroke: 'var(--ink)', 'stroke-width': 3 });
  if (y(0) > 40) add('text', { x: left + 6, y: 24 }, 'You are ahead of the real car');
  if (y(0) < bottom - 26) add('text', { x: left + 6, y: bottom - 8 }, 'You are behind the real car');
  $('tracename').textContent = `At the flag you are ${Math.abs(lead[race.total] ?? 0).toFixed(1)} seconds ${lead[race.total] >= 0 ? 'ahead of' : 'behind'} the real car.`;
}

// ---- Controls ----

async function setYear(year, key, driver) {
  const races = await listRaces(year);
  $('year').value = races.at(-1).year; // a saved race may be from another season
  $('race').replaceChildren(...races.map(s => option(s.session_key, `${s.circuit_short_name}, ${s.country_name}`)));
  $('race').value = races.some(s => s.session_key === +key) ? key : races.at(-1).session_key;
  await openRace($('race').value, driver);
}

async function start() {
  try {
    model ??= await (await fetch('model.json')).json();
    $('trust').textContent = model.trust;
    const [key, driver] = location.hash.slice(1).split('-');
    let year = $('year').value;
    if (/^\d+$/.test(key)) {
      for (const y of ['2026', '2025']) if ((await listRaces(y)).some(s => s.session_key === +key)) { year = y; break; }
    }
    $('year').value = year;
    await setYear(year, key, driver);
  } catch (error) { fail(error); }
}

$('year').replaceChildren(option('2026', '2026'), option('2025', '2025'));
$('pick').addEventListener('submit', e => e.preventDefault());
$('year').addEventListener('change', e => { say('Loading the race from OpenF1…'); setYear(e.target.value).catch(fail); });
$('race').addEventListener('change', e => openRace(e.target.value));
$('driver').addEventListener('change', e => takeOver(e.target.value));
$('skip').addEventListener('click', () => run(true));
$('stay').addEventListener('click', () => run(false));
document.querySelectorAll('[data-tyre]').forEach(b => b.addEventListener('click', () => run(false, b.dataset.tyre)));
$('again').addEventListener('click', () => { takeOver(chosen); $('headline').scrollIntoView({ block: 'center' }); });
$('save').addEventListener('click', () => {
  const link = make('a');
  link.href = URL.createObjectURL(new Blob([report], { type: 'text/markdown' }));
  link.download = `debrief-${chosen}-lap-by-lap.md`;
  link.click();
  setTimeout(() => URL.revokeObjectURL(link.href), 1000);
});
addEventListener('resize', () => { if (race && !busy && !$('room').hidden) draw(); else if (!$('debrief').hidden) drawCharts(); });
start();
