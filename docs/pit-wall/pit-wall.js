import { UNDERCUT_RANGE, buildRace, cautionChance, lapTraffic, pitLoss, recentPace, rejoin, snapshot, undercutChance }
  from './engine.js';

const API = 'https://api.openf1.org/v1/';
const SPACING = 350; // milliseconds: OpenF1 allows three requests a second
const PLAY = 1100; // milliseconds a lap
const STATUS = { GREEN: 'Green', SC: 'Safety car', VSC: 'Virtual safety car', RED: 'Red flag' };

const $ = id => document.getElementById(id);
const make = (tag, cls, text) => {
  const e = document.createElement(tag);
  if (cls) e.className = cls;
  if (text !== undefined) e.textContent = text;
  return e;
};
const option = (value, text) => { const o = make('option', '', text); o.value = value; return o; };
const wait = ms => new Promise(done => setTimeout(done, ms));
const title = t => t ? t[0] + t.slice(1).toLowerCase() : 'Unknown';
const secs = (s, digits = 1) => `${s.toFixed(digits)} s`;
const percent = p => p < 0.05 ? 'Under 5%' : p > 0.95 ? 'Over 95%' : `${Math.round(p * 20) * 5}%`;
const place = n => `${n}${n % 100 > 10 && n % 100 < 14 ? 'th' : ['th', 'st', 'nd', 'rd'][n % 10] ?? 'th'}`;
const fullName = car => (car?.full ?? car?.name ?? '').replace(/\p{Lu}{2,}/gu, w => w[0] + w.slice(1).toLowerCase());
const lapTime = t => Number.isFinite(t) ? `${Math.floor(t / 60)}:${(t % 60).toFixed(3).padStart(6, '0')}` : '–';

const sessions = {}, cache = {};
let model, race, circuit, chosen, timer, wanted = 0, free = 0;

async function get(path) {
  for (let attempt = 0; ; attempt++) {
    const start = Math.max(Date.now(), free);
    free = start + SPACING;
    await wait(start - Date.now());
    const response = await fetch(API + path);
    if (response.ok) return response.json();
    if (response.status !== 429 || attempt === 3) throw new Error(`OpenF1 answered ${response.status}`);
    await wait(4000 * (attempt + 1));
  }
}

async function listRaces(year) {
  const all = sessions[year] ??= await get(`sessions?year=${year}&session_name=Race`);
  return all.filter(s => !s.is_cancelled && Date.parse(s.date_end) < Date.now());
}

async function loadRace(key) {
  const [laps, stints, drivers, pits, messages] = await Promise.all(
    ['laps', 'stints', 'drivers', 'pit', 'race_control'].map(e => get(`${e}?session_key=${key}`)));
  return buildRace({ laps, stints, drivers, pits, messages });
}

function call(heading, value, detail) {
  const box = make('div', 'call');
  box.append(make('h3', '', heading), make('strong', '', value), make('p', '', detail));
  return box;
}

function undercutCalls(view, me) {
  const calls = [], i = view.rows.indexOf(me), ahead = view.rows[i - 1], behind = view.rows[i + 1];
  if (view.status !== 'GREEN') return [call('Undercut', 'Wait', 'Undercut chances only apply under green flags.')];
  for (const [rival, gap, heading, detail] of [
    [ahead, me.interval, 'Chance to undercut', 'if they stop within five laps too'],
    [behind, behind?.interval, 'Risk of being undercut by', `if ${me.name} stops within five laps too`]]) {
    if (!rival) continue;
    const [first, second] = rival === ahead ? [me, rival] : [rival, me];
    const chance = undercutChance(gap, model, first.penalty - second.penalty);
    const owed = [first, second].filter(r => r.penalty).map(r => ` ${r.name} has a ${r.penalty} s penalty to serve.`).join('');
    calls.push(chance === null
      ? call(`${heading} ${rival.name}`, 'Too far apart', `The gap is ${Number.isFinite(gap) ? secs(gap) : 'over a lap'}. The model covers ${UNDERCUT_RANGE} s or less.`)
      : call(`${heading} ${rival.name}`, percent(chance), `Gap ${secs(gap)}, ${detail}.${owed}`));
  }
  return calls;
}

function drawCalls(view, me, loss, after) {
  const calls = [];
  const own = loss.own;
  if (after) {
    const beside = (car, side) => car && (car.by < 0.05 ? `level with ${car.name}` : `${secs(car.by)} ${side} ${car.name}`);
    const traffic = view.status === 'GREEN' && lapTraffic(view, me.name, after.gap, race.usual);
    const places = [beside(after.ahead, 'behind'), beside(after.behind, 'ahead of')].filter(Boolean).join(', ');
    calls.push(call('Comes out of the pits', place(after.position), `${after.best === after.worst ? '' : `Likely ${place(after.best)} to ${place(after.worst)}, as others may stop too. `}As they stand: ${places}.${
      traffic ? ` ${traffic.name}, on another lap, would be ${secs(traffic.by)} in front on the road. That has usually cost about ${secs(model.traffic_cost)} more.` : ''}`));
  }
  if (view.lap < race.total) calls.push(call('Cost of a stop', secs(loss.value), `${own
    ? 'Measured from stops already made in this race.' : 'From earlier races, until this one has three stops.'}${
    me.penalty ? ` Includes a ${me.penalty} s penalty to serve.` : ''}`));
  if (view.lap < race.total && view.status === 'GREEN' && !pitting(me)) {
    const [sc, vsc] = ['SC', 'VSC'].map(status => {
      const cost = pitLoss(race, view.lap, circuit, model, status) + me.penalty;
      return { cost, ...rejoin(view, me.name, cost, model, status) };
    });
    calls.push(call('If a safety car came out now', place(sc.position), `Likely ${place(sc.best)} to ${place(sc.worst)} after a stop costing ${secs(sc.cost)}, as about half of rivals stop too. Under a virtual safety car: ${place(vsc.position)}.`));
  }
  if (view.lap < race.total && !pitting(me)) calls.push(...undercutCalls(view, me));
  const usual = model.stints[me.tyre];
  calls.push(call('Tyres', `${title(me.tyre)}, ${me.age ?? '?'} laps`, usual
    ? `In 2023 and 2024, half of the green flag stops on this tyre came by lap ${Math.round(usual)}.` : 'No comparison for wet weather tyres.'));
  const ahead = view.rows[view.rows.indexOf(me) - 1], pace = recentPace(race, me.name, view.lap);
  const theirs = ahead && recentPace(race, ahead.name, view.lap);
  if (Number.isFinite(pace) && Number.isFinite(theirs)) {
    const gain = theirs - pace;
    calls.push(call(`Pace against ${ahead.name}`, `${secs(Math.abs(gain), 2)} ${gain >= 0 ? 'quicker' : 'slower'}`,
      'Average of the last three clean laps.'));
  }
  const left = Math.min(5, race.total - view.lap);
  if (left > 0) calls.push(call(`Safety car in the next ${left === 1 ? 'lap' : `${left} laps`}`, `${Math.round(100 * cautionChance(model.sc_rate, left))}%`,
    `Or ${Math.round(100 * cautionChance(model.either_rate, left))}% counting virtual ones. The average rate after lap 1 in 2023 and 2024, not a forecast for this race.`));
  $('calls').replaceChildren(...calls);
}

function drawStrip(view, me, after) {
  const svg = $('strip'), width = svg.clientWidth || 900, NS = 'http://www.w3.org/2000/svg';
  svg.setAttribute('viewBox', `0 0 ${width} 150`);
  const cars = view.rows.filter(r => Number.isFinite(r.gap) || r === me);
  const far = Math.max(10, ...cars.map(r => r.behind), after?.gap ?? 0), pad = 22;
  const x = gap => pad + (width - 2 * pad) * gap / far;
  const add = (tag, attrs, text) => {
    const e = document.createElementNS(NS, tag);
    for (const [k, v] of Object.entries(attrs)) e.setAttribute(k, v);
    if (text !== undefined) e.textContent = text;
    svg.append(e);
    return e;
  };
  svg.replaceChildren(svg.querySelector('title'));
  add('line', { x1: pad, x2: width - pad, y1: 84, y2: 84, stroke: '#c3d5db', 'stroke-width': 2 });
  const step = [5, 10, 20, 30, 60].find(s => far / s <= Math.max(3, width / 110)) ?? 120;
  for (let t = 0; t <= far; t += step) {
    add('text', { x: x(t), y: 146, 'text-anchor': 'middle', class: 'tick' }, t ? `+${t} s` : 'Leader');
  }
  const taken = [-99, -99, -99]; // right-hand end of the last label on each row
  for (const r of cars) {
    const mine = r === me, group = add('g', { class: 'car' }), cx = x(r.behind);
    const dot = add('circle', { cx, cy: 84, r: mine ? 9 : 6, fill: mine ? '#f2a61a' : '#025f73', stroke: mine ? '#001f27' : '#f8f8ff', 'stroke-width': 2 });
    group.append(dot);
    const tip = document.createElementNS(NS, 'title');
    tip.textContent = `${r.name}, P${r.position}, ${r.behind ? `${secs(r.behind)} behind the leader` : 'leading'}`;
    group.append(tip);
    const row = taken.findIndex(end => cx - 17 > end + 4);
    if (row >= 0 || mine) {
      const level = Math.max(row, 0);
      taken[level] = cx + 17;
      group.append(add('text', { x: cx, y: 66 - 19 * level, 'text-anchor': 'middle', 'font-weight': mine ? 800 : 600 }, r.name));
    }
    group.addEventListener('click', () => choose(r.name));
  }
  if (after) {
    const from = x(me.behind), to = x(after.gap);
    add('path', { d: `M${from} 97 Q${(from + to) / 2} 128 ${to} 99`, fill: 'none', stroke: '#f2a61a', 'stroke-width': 3, 'stroke-dasharray': '6 5' });
    add('circle', { cx: to, cy: 84, r: 9, fill: '#f8f8ff', stroke: '#f2a61a', 'stroke-width': 4 });
  }
  $('stripname').textContent = after
    ? `${me.name} is ${secs(me.behind)} behind the leader and would be ${secs(after.gap)} behind after a stop.` : 'Gaps to the leader';
}

function drawOrder(view, me) {
  $('order').replaceChildren(...view.rows.map(r => {
    const row = make('tr', r === me ? 'chosen' : ''), name = make('td'), button = make('button', '', r.name);
    button.type = 'button';
    button.title = r.car.full ?? r.name;
    button.setAttribute('aria-pressed', r === me);
    name.append(button);
    const gap = r.down ? `+${r.down} lap${r.down > 1 ? 's' : ''}` : r.position === 1 ? 'Leader' : `+${r.gap.toFixed(1)}`;
    row.append(make('td', '', r.position), name, make('td', '', gap),
      make('td', '', Number.isFinite(r.interval) ? `+${r.interval.toFixed(1)}` : '–'),
      make('td', '', title(r.tyre)), make('td', '', r.age ?? '–'), make('td', '', r.stops), make('td', '', lapTime(r.last)));
    row.addEventListener('click', () => {
      choose(r.name);
      if (document.activeElement === document.body) $('order').querySelector('[aria-pressed=true]')?.focus({ preventScroll: true });
    });
    return row;
  }));
}

function draw() {
  if (!race) return;
  const lap = +$('lap').value, view = snapshot(race, lap), me = view.rows.find(r => r.name === chosen);
  $('lapname').textContent = `Lap ${lap} of ${race.total}`;
  $('lap').setAttribute('aria-valuetext', `Lap ${lap} of ${race.total}`);
  $('status').textContent = STATUS[view.status];
  $('status').className = `status ${view.status}`;
  $('driver').value = chosen;
  const past = pitLoss(race, 0, circuit, model, view.status), value = pitLoss(race, lap, circuit, model, view.status);
  const loss = { value: value + (me?.penalty ?? 0), own: value !== past };
  const stopping = me && lap < race.total && pitting(me);
  const after = me && !stopping && lap < race.total && view.status !== 'RED' ? rejoin(view, chosen, loss.value, model) : null;
  const who = fullName(race.cars.find(c => c.name === chosen)) || chosen;
  $('answer').textContent = !me ? `${who} is out of the race.`
    : lap === race.total ? `${who} finishes ${place(me.position)} on the road.`
      : view.status === 'RED' ? `The race is stopped. ${who} is ${place(me.position)}.`
        : stopping ? `${who} is ${place(me.position)} and stopping now. Move on a lap or two to see the result.`
        : `${who} is ${place(me.position)}${me.down ? `, ${me.down === 1 ? 'a lap' : `${me.down} laps`} down` : ''}. A pit stop on the next lap would ${after.position === me.position ? 'keep them' : 'drop them to'} ${place(after.position)}.`;
  drawOrder(view, me);
  drawStrip(view, me, after);
  if (me) drawCalls(view, me, loss, after);
  else $('calls').replaceChildren(call(chosen, 'Out', 'Pick another driver from the order.'));
  history.replaceState(null, '', `#${$('race').value}-${chosen}-${lap}`);
}

// A stop at the end of this lap is already under way, so there is nothing left to forecast.
const pitting = row => row.car.pit.includes(row.done);

function choose(name) { chosen = name; draw(); }

function stop() { clearInterval(timer); timer = undefined; $('play').textContent = 'Play'; }
function move(by) {
  const lap = $('lap');
  lap.value = +lap.value + by;
  draw();
  if (+lap.value >= race.total) stop();
}

function fail(error) {
  race = undefined;
  $('wall').hidden = true;
  $('message').hidden = false;
  const retry = make('button', 'button', 'Try again');
  retry.type = 'button';
  retry.addEventListener('click', () => start());
  $('message').replaceChildren(make('span', '', 'The race could not be loaded. OpenF1 is closed to free users while an F1 session is running, so it may work later. '), retry);
  console.error(error);
}

async function openRace(key, driver, lap) {
  const ticket = ++wanted;
  stop();
  $('message').hidden = false;
  $('message').textContent = 'Loading the race from OpenF1…';
  $('wall').hidden = true;
  try {
    const loaded = cache[key] ??= await loadRace(key);
    if (ticket !== wanted) return; // another race was picked meanwhile
    race = loaded;
  } catch (error) {
    if (ticket === wanted) fail(error);
    return;
  }
  circuit = sessions[$('year').value].find(s => s.session_key === +key).circuit_short_name;
  $('lap').max = race.total;
  let shown = lap || Math.round(race.total / 4);
  while (!lap && shown > 2 && pitting(snapshot(race, shown).rows[0])) shown--; // open on a decision still to be made
  $('lap').value = shown;
  const first = snapshot(race, +$('lap').value).rows;
  $('driver').replaceChildren(...race.cars.slice().sort((a, b) => a.name.localeCompare(b.name)).map(c => option(c.name, `${fullName(c)} (${c.name})`)));
  chosen = race.cars.some(c => c.name === driver) ? driver : first[0].name;
  $('message').hidden = true;
  $('wall').hidden = false;
  draw();
}

async function setYear(year, key, driver, lap) {
  const races = await listRaces(year);
  $('race').replaceChildren(...races.map(s => option(s.session_key, `${s.circuit_short_name}, ${s.country_name}`)));
  $('race').value = races.some(s => s.session_key === +key) ? key : races.at(-1).session_key;
  await openRace($('race').value, driver, lap);
}

async function start() {
  try {
    model ??= await (await fetch('model.json')).json();
    $('trust').textContent = model.trust;
    const [key, driver, lap] = location.hash.slice(1).split('-');
    let year = $('year').value;
    if (/^\d+$/.test(key)) {
      for (const y of ['2026', '2025']) if ((await listRaces(y)).some(s => s.session_key === +key)) year = y;
    }
    $('year').value = year;
    await setYear(year, key, driver, +lap);
  } catch (error) { fail(error); }
}

$('year').replaceChildren(option('2026', '2026'), option('2025', '2025'));
$('pick').addEventListener('submit', e => e.preventDefault());
$('year').addEventListener('change', e => setYear(e.target.value).catch(fail));
$('race').addEventListener('change', e => openRace(e.target.value));
$('driver').addEventListener('change', e => choose(e.target.value));
$('lap').addEventListener('input', () => { stop(); draw(); });
$('back').addEventListener('click', () => { stop(); move(-1); });
$('next').addEventListener('click', () => { stop(); move(1); });
$('play').addEventListener('click', () => {
  if (timer) return stop();
  if (+$('lap').value >= race.total) $('lap').value = 1;
  $('play').textContent = 'Pause';
  timer = setInterval(() => move(1), PLAY);
});
addEventListener('resize', draw);
start();
