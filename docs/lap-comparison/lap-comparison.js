import { drawIn } from '../assets/motion.js';
import { get } from '../assets/openf1.js';
import { compare } from './engine.js';
import { lineUp, readLap } from './garage61.js';
import { MARGIN, readFeed, rebuild, shapeOf, shared } from './openf1.js';

const DOUBT = 0.15; // seconds a lap may disagree with official timing before it is called doubtful
const BIGGEST = 20e6; // bytes: a lap file is about one million
const PAD = { left: 44, right: 6, top: 8, bottom: 6 };
const AXIS = 22; // pixels under the last chart for its distance scale
const FIRST = [11276]; // the session shown first
const MINUS = '−';

const $ = id => document.getElementById(id);
const make = (tag, cls, text) => {
  const e = document.createElement(tag);
  if (cls) e.className = cls;
  if (text !== undefined) e.textContent = text;
  return e;
};
const draw = (tag, attributes, parent) => {
  const e = document.createElementNS('http://www.w3.org/2000/svg', tag);
  for (const [name, value] of Object.entries(attributes)) e.setAttribute(name, value);
  parent?.append(e);
  return e;
};
const option = (value, text) => { const o = make('option', '', text); o.value = value; return o; };
const lapTime = t => { const ms = Math.round(t * 1000); return `${Math.floor(ms / 60000)}:${(ms % 60000 / 1000).toFixed(3).padStart(6, '0')}`; };
const signed = (v, digits = 3) => { const s = Math.abs(v).toFixed(digits); return +s === 0 ? s : `${v < 0 ? MINUS : '+'}${s}`; };
const fullName = d => (d.full_name ?? d.name_acronym).replace(/\p{Lu}{2,}/gu, w => w[0] + w.slice(1).toLowerCase());
const km = i => `${(view.grid[i] / 1000).toFixed(2)} km`;

const own = [], asked = {}, stored = {};
let sessions, session, view, charts = [], lens, cursor = 0, wanted = 0, dot;

// Loading

const SAVED = { missing: [], what: 'saved laps from Miami in 2026' };
const once = path => asked[path] ??= get(path, SAVED).catch(error => { delete asked[path]; throw error; });

const surname = d => fullName({ full_name: d.full_name?.match(/\p{Lu}{2,}.*/u)?.[0], name_acronym: d.name_acronym });

async function file(name) {
  const response = await fetch(`circuits/${name}.json`);
  if (!response.ok) throw new Error(response.status);
  return response.json();
}

// While laps load, the last comparison stays, faded. Any other message replaces it.
function say(text) {
  const loading = /^(Loading|Reading)/.test(text);
  $('message').textContent = text;
  $('message').hidden = !text;
  $('result').classList.toggle('busy', loading);
  if (text && !loading) $('result').hidden = true;
}

// OpenF1 is closed. One pair of laps is kept on this site.
function offerSaved(text) {
  say(text);
  const button = make('button', 'button', 'Show the saved laps');
  button.type = 'button';
  button.addEventListener('click', () => chooseSession(...FIRST));
  $('message').append(' ', button);
}

function feed(lap) {
  const when = t => new Date(t * 1000).toISOString().slice(0, 23);
  const window = `session_key=${session.key}&driver_number=${lap.number}&date%3E=${when(lap.start - MARGIN)}&date%3C=${when(lap.start + lap.seconds + MARGIN)}`;
  return Promise.all([once(`car_data?${window}`), once(`location?${window}`)]).then(([car, place]) => readFeed(lap, car, place));
}

async function chooseSession(key, one, two) {
  const mine = ++wanted;
  say('Loading the laps from OpenF1…');
  try {
    const found = sessions.find(s => s.key === key);
    const [reference, drivers, results, laps] = await Promise.all([stored[key] ??= file(key),
      ...['drivers', 'session_result', 'laps'].map(e => once(`${e}?session_key=${key}`))]);
    if (mine !== wanted) return;
    session = { ...found, reference, drivers, results, laps };
    $('year').value = found.year;
    listCircuits(found.year, key);
    const order = results.filter(r => [].concat(r.duration).some(Boolean)).sort((a, b) => (+a.position || 99) - (+b.position || 99));
    const options = () => order.map(r => {
      const d = drivers.find(d => d.driver_number === r.driver_number);
      return option(r.driver_number, d ? fullName(d) : `Car ${r.driver_number}`);
    });
    $('one').replaceChildren(...options());
    $('two').replaceChildren(...options());
    const has = n => order.some(r => r.driver_number === n);
    $('one').value = has(one) ? one : order[0].driver_number;
    $('two').value = has(two) && two !== +$('one').value ? two : order.find(r => r.driver_number !== +$('one').value).driver_number;
    await compareDrivers();
  } catch {
    if (mine === wanted) offerSaved('The timing data could not be loaded. OpenF1 closes its free access while an F1 session is running. Check your connection, or choose the circuit again in a minute.');
  }
}

async function compareDrivers() {
  const mine = ++wanted, numbers = [+$('one').value, +$('two').value];
  const names = numbers.map(n => session.drivers.find(d => d.driver_number === n)).map((d, i) => d ? surname(d) : `Car ${numbers[i]}`);
  if (numbers[0] === numbers[1]) return say('Choose two different drivers.');
  say(`Loading laps by ${names.join(' and ')}…`);
  try {
    let best;
    for (const { part, pair } of shared(session.results, session.laps, ...numbers)) {
      const feeds = await Promise.all(pair.map(feed));
      if (mine !== wanted) return;
      if (feeds.some(f => !f)) continue;
      const laps = feeds.map(f => rebuild(f, session.reference)), check = Math.max(...laps.map(l => l.check));
      if (!best || check < best.check) best = { part, laps, check };
      if (check <= DOUBT) break; // otherwise an earlier part of qualifying may have been recorded better
    }
    if (!best) return say('OpenF1 did not record a full lap by both drivers in the same part of qualifying. Try another pair.');
    const laps = best.laps.map((l, i) => ({ ...l, name: names[i], sectors: [1, 2, 3].map(k => l.shifted.lines[k] - l.shifted.lines[k - 1]) }));
    history.replaceState(null, '', `#${session.key}-${numbers.join('-')}`);
    show(laps, laps[0].grid, shapeOf(session.reference, laps[0].grid), {
      error: best.check > DOUBT ? best.check : session.error, loser: names[+(laps[1].time.at(-1) >= laps[0].time.at(-1))], context: `${best.part} at ${session.name} in ${session.year}${session.reference.wet ? ', with some laps on wet tyres' : ''}.`,
      warning: best.check > DOUBT ? `The feed disagrees with official timing by ${best.check.toFixed(1)} s on one of these laps, so treat the corners as a rough guide.` : '' });
  } catch {
    if (mine === wanted) offerSaved('These laps could not be loaded. OpenF1 closes its free access while an F1 session is running. Check your connection and choose again in a minute.');
  }
}

async function addFiles(files) {
  const mine = ++wanted, problems = [];
  say('Reading the laps…');
  for (const f of files) {
    try {
      if (f.size > BIGGEST) throw new Error('it is too large to be a lap file');
      const lap = readLap(await f.text(), f.name);
      if (!own.some(o => o.name === lap.name && o.seconds === lap.seconds)) own.push(lap);
    } catch (error) { problems.push(`${f.name} was left out because ${error.message}.`); }
  }
  own.sort((a, b) => a.seconds - b.seconds);
  if (mine !== wanted) return;
  const options = () => own.map((l, i) => option(i, `${lapTime(l.seconds)} ${l.name.replace(/\.csv$/i, '')}`));
  $('lapone').replaceChildren(...options());
  $('laptwo').replaceChildren(...options());
  $('chosen').hidden = own.length < 2;
  if (own.length > 1) $('laptwo').value = 1;
  compareOwn(problems.join(' '));
}

function compareOwn(problems = '') {
  wanted++;
  if (own.length < 2) {
    return say(`${problems} ${own.length ? 'One lap is ready. Choose another to compare it with.' : 'Choose two or more laps to compare.'}`.trim());
  }
  const pair = [own[$('lapone').value], own[$('laptwo').value]];
  if (pair[0] === pair[1]) return say('Choose two different laps.');
  try {
    const { grid, laps, shape } = lineUp(...pair);
    laps.forEach((l, i) => { l.name = pair[i].seconds < pair[1 - i].seconds || i === 0 && pair[0].seconds === pair[1].seconds ? 'Faster' : 'Slower'; });
    const far = Math.abs(pair[0].seconds / pair[1].seconds - 1) > 0.02;
    show(laps, grid, shape, { error: 0, loser: 'the slower lap', context: 'Your laps, read on this device.',
      warning: [problems, far ? 'One lap is more than 2% slower, so it probably holds a mistake that hides the smaller losses.' : ''].filter(Boolean).join(' ') });
  } catch (error) {
    say(`${problems} ${error.message}`.trim());
  }
}

// Showing

function show(laps, grid, shape, details) {
  view = { ...compare(...laps, grid), ...details, shape };
  say('');
  $('result').hidden = false;
  const { worst, gap } = view, top = worst[0];
  const sure = worst.filter(c => c.lost > view.error);
  $('answer').textContent = gap < 0.0005 ? 'These laps took the same time.' : `The gap was ${gap.toFixed(3)} s.${sure.length ? ` ${view.loser[0].toUpperCase()}${view.loser.slice(1)} lost most at corner ${top.number}.` : ''}`;
  $('context').textContent = `${view.context} Corners are counted from the start line, and only where the cars slow down, so they may not match the official numbers.`;
  $('warning').textContent = view.warning;
  $('warning').hidden = !view.warning;
  $('place').max = grid.length - 1;
  cursor = top?.slowest ?? 0;
  drawTimes();
  drawMap();
  drawTable();
  look(null);
}

const FACTS = [ // name, digits, unit
  ['arrival', 'Speed on arrival', 0, 'km/h'], ['brakePoint', 'Braking starts', 0, 'm before'],
  ['brakePeak', 'Hardest braking', 0, '%'], ['abs', 'ABS working', 2, 's'], ['lowest', 'Slowest speed', 0, 'km/h'],
  ['fullThrottle', 'Full throttle', 0, 'm after'], ['exit', 'Speed at the end', 0, 'km/h']];
const value = (v, digits) => v === undefined ? '–' : v.toFixed(digits).replace('-', MINUS);

// Lap and sector times, as a timing screen shows them: the quicker of the two in purple.
function drawTimes() {
  const { fast, slow, gap } = view, sectors = fast.sectors && slow.sectors, head = make('tr');
  head.append(...['Driver', ...(sectors ? ['Sector 1', 'Sector 2', 'Sector 3'] : []), 'Lap', 'Gap'].map((text, i) => make('th', i ? 'num' : '', text)));
  $('times').tHead.replaceChildren(head);
  $('times').tBodies[0].replaceChildren(...[[fast, slow, 'fast'], [slow, fast, 'slow']].map(([lap, other, cls]) => {
    const row = make('tr'), name = make('td');
    name.append(make('i', `swatch ${cls}`), lap.name);
    row.append(name, ...(sectors ? lap.sectors.map((s, i) => make('td', `num${s < other.sectors[i] ? ' fastest' : ''}`, s.toFixed(3))) : []),
      make('td', 'num', lapTime(lap.time.at(-1))), make('td', 'num', cls === 'slow' ? signed(gap) : ''));
    return row;
  }));
}

// What each lap did through the chosen corner.
function drawFacts(c) {
  $('facts').hidden = !c;
  if (!c) return;
  const table = make('table'), head = make('tr'), notes = [];
  head.append(make('th', '', `Corner ${c.number}`), make('th', 'num', view.fast.name), make('th', 'num', view.slow.name));
  table.append(head);
  for (const [key, label, digits, unit] of FACTS) {
    if (c.fast[key] === undefined && c.slow[key] === undefined) continue;
    const row = make('tr');
    row.append(make('td', '', `${label}, ${unit}`), make('td', 'num', value(c.fast[key], digits)), make('td', 'num', value(c.slow[key], digits)));
    table.append(row);
  }
  if (Math.abs(c.lost) <= view.error) notes.push('This difference is too small to be sure about.');
  else if (c.slow.brakePoint !== undefined || c.fast.brakePoint !== undefined) {
    const word = v => `${Math.abs(v).toFixed(3)} s ${v < 0 ? 'gained' : 'lost'}`;
    notes.push(`${word(c.before)} before the slowest point, ${word(c.lost - c.before)} after it.`);
  }
  if (c.slow.off || c.fast.off) notes.push(`The ${c.slow.off ? 'slower' : 'faster'} lap left the track here.`);
  $('facts').replaceChildren(table, ...notes.map(text => make('p', '', text)));
}

const line = points => `M${points.map(p => p.map(v => v.toFixed(1)).join(' ')).join('L')}`;
const clear = svg => [...svg.children].forEach(e => e.tagName !== 'title' && e.remove());

function drawMap() {
  const svg = $('map');
  clear(svg);
  svg.toggleAttribute('hidden', !view.shape);
  if (!view.shape) return;
  const xs = view.shape.map(p => p[0]), ys = view.shape.map(p => p[1]);
  const [x, y] = [Math.min(...xs), Math.min(...ys)], [w, h] = [Math.max(...xs) - x, Math.max(...ys) - y], size = Math.max(w, h), edge = 0.15 * size;
  svg.setAttribute('viewBox', [x - edge, y - edge, w + 2 * edge, h + 2 * edge].join(' '));
  draw('path', { d: `${line(view.shape)}Z` }, svg);
  for (const c of view.worst) draw('path', { class: 'lossy', d: line(view.shape.slice(c.start, c.end + 1)) }, svg);
  for (const c of view.worst) {
    // Beside the track, on the outside, so the moving dot does not cover it.
    const at = i => view.shape[Math.min(Math.max(i, 0), view.shape.length - 1)], [px, py] = at(c.slowest);
    const [ax, ay] = at(c.slowest - 5), [bx, by] = at(c.slowest + 5), long = Math.hypot(bx - ax, by - ay) || 1;
    const nx = (by - ay) / long, ny = (ax - bx) / long, side = nx * (px - x - w / 2) + ny * (py - y - h / 2) < 0 ? -1 : 1;
    const cx = px + 0.085 * size * side * nx, cy = py + 0.085 * size * side * ny;
    draw('circle', { class: 'badge', cx, cy, r: 0.05 * size }, svg);
    draw('text', { x: cx, y: cy, 'font-size': 0.065 * size }, svg).textContent = c.number;
  }
  dot = draw('circle', { class: 'here', r: 0.024 * size }, svg);
}

function drawTable() {
  const facts = FACTS.filter(([key]) => key === 'lowest' || key === 'brakePoint' && view.fast.steering);
  const heads = make('tr');
  heads.append(...['Corner', 'Distance', 'Time lost', ...facts.flatMap(([, label, , unit]) => [view.fast, view.slow].map(l => `${label}, ${unit}: ${l.name}`))]
    .map((t, i) => make('th', i ? 'num' : '', t)));
  $('heads').replaceChildren(heads);
  $('corners').replaceChildren(...view.corners.map(c => {
    const row = make('tr', c.rank ? 'top' : '');
    const name = make('td'), button = make('button', 'pick-corner', `Corner ${c.number}`);
    button.type = 'button';
    button.addEventListener('click', () => { look(c); $('answer').scrollIntoView({ block: 'start' }); });
    name.append(button);
    row.append(name, make('td', 'num', km(c.slowest)), make('td', `num ${Math.abs(c.lost) <= view.error ? '' : c.lost > 0 ? 'time-lost' : 'time-gained'}`, `${signed(c.lost, view.error ? 2 : 3)} s`),
      ...facts.flatMap(([key, , digits]) => [c.fast, c.slow].map(l => make('td', 'num', value(l[key], digits)))));
    return row;
  }));
  $('tablenote').textContent = `Time lost by the slower lap from the braking zone of each corner to the next one, so it includes the straight that follows. These add up to the full gap. A minus means the slower lap gained time.${view.error ? ` Each could be out by about ${view.error.toFixed(2)} s.` : ''}`;
}

function look(corner) {
  const n = view.grid.length - 1;
  lens = corner ? [corner.start, corner.end] : [0, n];
  if (corner) cursor = corner.slowest;
  const button = (c, ...cells) => {
    const b = make('button', 'part-of-lap');
    b.type = 'button';
    b.append(...cells);
    b.setAttribute('aria-pressed', c === corner);
    b.addEventListener('click', () => look(c));
    return b;
  };
  const listed = corner && !view.worst.includes(corner) ? [...view.worst, corner] : view.worst;
  $('lens').replaceChildren(button(null, make('span', '', 'Whole lap')), ...listed.map(c => button(c, make('span', '', `Corner ${c.number}`), make('span', '', km(c.slowest)),
    make('b', Math.abs(c.lost) <= view.error ? '' : c.lost > 0 ? 'time-lost' : 'time-gained', `${signed(c.lost, view.error ? 2 : 3)} s`))));
  drawFacts(corner);
  $('place').min = lens[0];
  $('place').max = lens[1];
  drawCharts();
  for (const { svg } of charts) drawIn(svg);
}

function drawCharts() {
  const both = channel => [[view.fast[channel], 'fast'], [view.slow[channel], 'slow']];
  const whole = lens[0] === 0 && lens[1] === view.grid.length - 1;
  const moving = [view.fast, view.slow].flatMap(l => l.speed.slice(lens[0], lens[1] + 1)).map(v => 3.6 * v);
  const bottom = whole ? 0 : Math.floor(Math.min(...moving) / 50) * 50, top = Math.ceil(Math.max(...moving) / 50) * 50;
  const seen = view.delta.slice(lens[0], lens[1] + 1), base = lens[0] ? view.delta[lens[0]] : 0;
  const reach = [Math.min(0, ...seen.map(v => v - base)), Math.max(0.01, ...seen.map(v => v - base))];
  const every = [0.01, 0.02, 0.05, 0.1, 0.2, 0.5, 1, 2, 5, 10].find(s => (reach[1] - reach[0]) / s <= 4) ?? 20;
  const pedal = { low: 0, high: 1, ticks: [[0, '0'], [1, '100%']], height: 96, words: v => `${Math.round(100 * v)}%` };
  const ticks = [];
  for (let v = Math.floor(reach[0] / every + 1e-9); v * every < reach[1] + every - 1e-9; v++) ticks.push([v * every, signed(v * every, every < 0.1 ? 2 : 1)]);
  const speeds = [];
  for (let v = bottom; v <= top; v += top - bottom > 200 ? 100 : 50) speeds.push([v, v]);
  const analogue = !!view.fast.steering;
  const plans = [
    { name: 'Speed, km/h', series: both('speed'), scale: 3.6, low: bottom, high: top, ticks: speeds, height: 230, words: v => `${Math.round(3.6 * v)}` },
    { name: `Time lost by ${view.loser}${whole ? '' : ' in this corner'}, s`, series: [[view.delta.map(v => v - base), 'gap']], scale: 1,
      low: ticks[0][0], high: ticks.at(-1)[0], ticks, height: 150, words: v => `${signed(v, view.error ? 2 : 3)}` },
    { name: 'Throttle', series: both('throttle'), scale: 1, ...pedal },
    { name: analogue ? 'Brake' : 'Brake, on or off', series: both('brake'), scale: 1, ...pedal,
      ...(analogue ? {} : { ticks: [[0, 'Off'], [1, 'On']], words: v => v >= 0.5 ? 'On' : 'Off' }) },
  ];
  $('charts').replaceChildren();
  charts = plans.map((plan, order) => {
    const last = order === plans.length - 1;
    if (last) plan.height += AXIS;
    const box = make('div', 'chart'), head = make('header'), out = make('output');
    head.append(make('span', '', plan.name), out);
    const svg = draw('svg', { 'aria-hidden': 'true', height: plan.height });
    svg.style.height = `${plan.height}px`;
    box.append(head, svg);
    $('charts').append(box);
    const width = svg.clientWidth || 800;
    svg.setAttribute('viewBox', `0 0 ${width} ${plan.height}`);
    const x = i => PAD.left + (i - lens[0]) / (lens[1] - lens[0]) * (width - PAD.left - PAD.right);
    const floor = plan.height - (last ? AXIS : 0), y = v => floor - PAD.bottom - (v - plan.low) / (plan.high - plan.low) * (floor - PAD.top - PAD.bottom);
    for (const c of whole ? view.worst : []) {
      const [a, b] = [c.start, c.end];
      draw('rect', { class: 'band', x: x(a) + 1, y: 0, width: x(b) - x(a) - 2, height: floor }, svg);
      if (plan === plans[0]) draw('text', { class: 'number', x: (x(a) + x(b)) / 2, y: plan.height - 14 }, svg).textContent = `C${c.number}`;
    }
    for (const [v, text] of plan.ticks) {
      draw('line', { class: v === 0 && plan === plans[1] ? 'zero' : 'grid', x1: PAD.left, x2: width - PAD.right, y1: y(v), y2: y(v) }, svg);
      draw('text', { x: PAD.left - 6, y: Math.min(Math.max(y(v) + 4, 12), plan.height - 2), 'text-anchor': 'end' }, svg).textContent = text;
    }
    if (last) {
      const from = view.grid[lens[0]] / 1000, to = view.grid[lens[1]] / 1000, step = [0.05, 0.1, 0.2, 0.5, 1, 2].find(s => (to - from) / s <= width / 90) ?? 5;
      for (let d = Math.ceil(from / step - 1e-9) * step; d <= to; d += step) {
        const px = PAD.left + (d - from) / (to - from) * (width - PAD.left - PAD.right);
        draw('text', { x: px, y: plan.height - 4, 'text-anchor': px > width - 30 ? 'end' : px < PAD.left + 20 ? 'start' : 'middle' }, svg).textContent = `${d.toFixed(step < 0.1 ? 2 : step < 1 ? 1 : 0)} km`;
      }
    }
    for (const [values, cls] of plan.series) {
      const points = [];
      for (let i = lens[0]; i <= lens[1]; i++) points.push([x(i), y(plan.scale * values[i])]);
      if (cls === 'gap') { // filled to the level line: red while time is being lost, green while ahead
        const shade = (keep, name) => draw('path', { class: name, d: `${line(points.map(([px], k) => [px, y(keep(values[lens[0] + k], 0))]))}L${x(lens[1]).toFixed(1)} ${y(0).toFixed(1)}L${x(lens[0]).toFixed(1)} ${y(0).toFixed(1)}Z` }, svg);
        shade(Math.max, 'lost');
        shade(Math.min, 'won');
      }
      draw('path', { class: `line ${cls}`, d: line(points) }, svg);
    }
    const now = draw('line', { class: 'now', y1: 0, y2: floor }, svg);
    const follow = e => {
      const at = lens[0] + (e.clientX - svg.getBoundingClientRect().left - PAD.left) / (width - PAD.left - PAD.right) * (lens[1] - lens[0]);
      cursor = Math.round(Math.min(Math.max(at, lens[0]), lens[1]));
      point();
    };
    svg.addEventListener('pointermove', follow);
    svg.addEventListener('pointerdown', follow);
    return { plan, out, now, x, svg };
  });
  point();
}

function point() {
  for (const { plan, out, now, x } of charts) {
    now.setAttribute('x1', x(cursor));
    now.setAttribute('x2', x(cursor));
    out.replaceChildren(...plan.series.map(([values, cls]) => make('span', cls, plan.words(values[cursor]))));
  }
  if (view.shape) {
    dot.setAttribute('cx', view.shape[cursor][0]);
    dot.setAttribute('cy', view.shape[cursor][1]);
  }
  $('place').value = cursor;
  $('place').setAttribute('aria-valuetext', `${km(cursor)}: ${charts.map(c => `${c.plan.name} ${[...c.out.children].map(e => e.textContent).join(' and ')}`).join(', ')}`);
}

// Controls

function listCircuits(year, key) {
  $('race').replaceChildren(...sessions.filter(s => s.year === +year).map(s => option(s.key, s.name)));
  if (key) $('race').value = key;
}

function source() {
  const mine = document.querySelector('[name=source]:checked').value === 'own';
  $('own').hidden = !mine;
  $('f1').hidden = mine;
  if (mine) return compareOwn();
  if (session) return compareDrivers();
  const linked = location.hash.slice(1).split('-').map(Number), known = sessions.some(s => s.key === linked[0]);
  return known ? chooseSession(...linked) : chooseSession(...FIRST);
}

document.querySelectorAll('[name=source]').forEach(e => e.addEventListener('change', source));
$('year').addEventListener('change', () => { listCircuits($('year').value); chooseSession(+$('race').value); });
$('race').addEventListener('change', () => chooseSession(+$('race').value));
$('one').addEventListener('change', compareDrivers);
$('two').addEventListener('change', compareDrivers);
$('lapone').addEventListener('change', () => compareOwn());
$('laptwo').addEventListener('change', () => compareOwn());
$('files').addEventListener('change', e => { addFiles([...e.target.files]).then(() => { e.target.value = ''; }); });
for (const type of ['dragover', 'dragleave', 'drop']) {
  $('drop').addEventListener(type, e => {
    e.preventDefault();
    $('drop').classList.toggle('over', type === 'dragover');
    if (type === 'drop') addFiles([...e.dataTransfer.files]);
  });
}
$('place').addEventListener('input', e => { cursor = +e.target.value; point(); });
let width = innerWidth;
addEventListener('resize', () => { if (view && !$('result').hidden && innerWidth !== width) { width = innerWidth; drawCharts(); } });

try {
  sessions = await file('index');
  const errors = sessions.map(s => s.error).sort((a, b) => a - b);
  $('trust').textContent = `The time lost at each corner is typically out by ${errors[0].toFixed(2)} to ${errors.at(-1).toFixed(2)} s, depending on the session.`;
  $('year').replaceChildren(...[...new Set(sessions.map(s => s.year))].sort((a, b) => b - a).map(y => option(y, y)));
  await source();
} catch {
  say('The list of circuits could not be loaded. Check your connection and reload the page. You can still open your own laps.');
}
