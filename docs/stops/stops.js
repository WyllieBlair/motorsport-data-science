import { drawIn } from '../assets/motion.js';
import { bestPlan, compare, onTheDay, quantile, raceTrace, saving, simulate, stretch, tippingPoint } from './engine.js';

const $ = id => document.getElementById(id);
const make = (tag, cls, text) => {
  const e = document.createElement(tag);
  if (cls) e.className = cls;
  if (text !== undefined) e.textContent = text;
  return e;
};
const svg = (tag, attrs, text) => {
  const e = document.createElementNS('http://www.w3.org/2000/svg', tag);
  for (const [k, v] of Object.entries(attrs)) e.setAttribute(k, v);
  if (text !== undefined) e.textContent = text;
  return e;
};
const name = tyre => tyre[0] + tyre.slice(1).toLowerCase();
const plural = (n, word) => `${n} ${word}${n === 1 ? '' : 's'}`;
const clamp = (x, low, high) => Math.min(Math.max(x, low), high);
const clock = s => {
  s = Math.round(s);
  const h = Math.floor(s / 3600), m = Math.floor(s / 60) % 60, sec = String(s % 60).padStart(2, '0');
  return h ? `${h}h ${String(m).padStart(2, '0')}m ${sec}s` : `${m}m ${sec}s`;
};
const average = v => v.reduce((a, b) => a + b, 0) / v.length;
const percent = p => p > 0.99 ? 'over 99%' : p < 0.01 ? 'under 1%' : `${Math.round(p * 100)}%`;
const COUNT = ['No stops', 'One stop', 'Two stops'];
const PACE = [[-0.5, '0.5 s faster'], [-0.25, '0.25 s faster'], [0, 'Same'], [0.25, '0.25 s slower'], [0.5, '0.5 s slower']];

let model, circuit, usual;

// Rival controls are the same for both cars.
for (const [side, gap] of [['ahead', 2], ['behind', 2]]) {
  const row = make('div', 'pair');
  row.innerHTML = `<label for="${side}-gap">Gap, seconds<input type="number" id="${side}-gap" min="0" max="60" step="0.1" value="${gap}" inputmode="decimal"></label>
<label for="${side}-pace">Lap time<select id="${side}-pace"></select></label>
<label for="${side}-tyre" class="mid">Tyre<select id="${side}-tyre"></select></label>
<label for="${side}-age" class="mid">Laps on it<input type="number" id="${side}-age" min="0" inputmode="numeric"></label>`;
  $(side).append(row);
  $(`${side}-pace`).append(...PACE.map(([v, text]) => new Option(text, v, v === 0, v === 0)));
}

const number = (id, low, high) => clamp(Number($(id).value) || 0, low, high);

function chooseCircuit() {
  circuit = model.circuits[$('circuit').value];
  const w = Object.values(circuit.wear);
  usual = w.reduce((a, b) => a + b, 0) / w.length;
  for (const id of ['tyre', 'ahead-tyre', 'behind-tyre']) {
    $(id).replaceChildren(...Object.keys(circuit.wear).map(c => new Option(name(c), c)));
  }
  $('lap').max = circuit.laps - 8;
  $('wearsets').replaceChildren(...[['Gentle', usual - model.wearSd], ['Usual', usual], ['Harsh', usual + model.wearSd]].map(([text, value]) => {
    const b = make('button', '', text);
    b.type = 'button';
    b.dataset.wear = clamp(Math.round(value * 200) / 200, 0, 0.2).toFixed(3);
    b.onclick = () => { $('wear').value = b.dataset.wear; update(); };
    return b;
  }));
  reset();
  drawIn($('trace'));
  drawIn($('curve'));
}

function reset() {
  $('lap').value = 0;
  $('wear').value = $('wearsets').children[1].dataset.wear;
  $('safety').value = 'usual';
  for (const side of ['ahead', 'behind']) { $(`${side}-gap`).value = 2; $(`${side}-pace`).value = 0; }
  setTyres();
  update();
}

// Until you say otherwise, all three cars are where the quickest one-stop plan puts them.
function setTyres() {
  const lap = Number($('lap').value), plan = bestPlan(circuit, { lap: 0, tyre: null, age: 0, free: false }, 1);
  const stopped = lap >= plan.stops[0];
  $('made').value = Number(stopped);
  for (const prefix of ['', 'ahead-', 'behind-']) {
    $(`${prefix}tyre`).value = plan.tyres[Number(stopped)];
    $(`${prefix}age`).value = stopped ? lap - plan.stops[0] : lap;
  }
}

function read() {
  const lap = Number($('lap').value), made = lap ? Number($('made').value) : 0;
  const safetyCar = $('safety').value === 'now' && lap > 0;
  const car = prefix => ({ tyre: lap ? $(`${prefix}tyre`).value : null, age: lap ? number(`${prefix}age`, 0, lap) : 0 });
  return {
    lap, made, wear: Number($('wear').value), safety: $('safety').value,
    you: { lap, safetyCar, free: made > 0, ...car('') },
    rivals: [['ahead', -1], ['behind', 1]].map(([side, sign]) => {
      const c = car(`${side}-`);
      // Tyres newer than the race is old mean the car has already stopped.
      return { side, gap: sign * number(`${side}-gap`, 0, 60), pace: Number($(`${side}-pace`).value),
        state: { lap, safetyCar, free: lap > 0 && c.age < lap, ...c } };
    }),
  };
}

const quickest = plans => plans.filter(Boolean).reduce((a, b) => b.loss < a.loss ? b : a, { loss: Infinity });

function update() {
  const at = read(), day = onTheDay(circuit, at.wear);
  $('wearname').textContent = `${at.wear.toFixed(3)} s a lap`;
  $('lapname').textContent = at.lap ? `${at.lap} of ${circuit.laps}` : 'At the start';
  $('running').hidden = !at.lap;
  document.querySelectorAll('.mid').forEach(e => { e.hidden = !at.lap; });
  $('safety').options[2].disabled = !at.lap;
  if (!at.lap && at.safety === 'now') $('safety').value = at.safety = 'usual';
  for (const b of $('wearsets').children) b.setAttribute('aria-pressed', b.dataset.wear === at.wear.toFixed(3));

  const left = [1 - at.made, 2 - at.made];
  const plans = left.map(stops => bestPlan(day, at.you, stops));
  $('tracepanel').hidden = $('wearpanel').hidden = !plans[0] || !plans[1];
  $('notes').replaceChildren();
  const note = text => $('notes').append(make('p', 'note', text));

  const rivals = at.rivals.map(r => ({ ...r, age: r.state.age, plan: quickest([0, 1, 2].map(stops => bestPlan(day, r.state, stops))) }))
    .filter(r => r.plan.tyres);
  const options = { runs: 1000, seed: 11, wearSd: model.wearSd, safetyCar: at.safety === 'usual' ? model.safetyCar : 0, safetyCarNow: at.you.safetyCar };
  const results = plans.map(plan => plan && simulate(day, at.lap, [{ gap: 0, pace: 0, age: at.you.age, plan }, ...rivals], options));

  $('plans').replaceChildren(...plans.map((plan, i) => plan ? card(plan, results[i], i, at, rivals) : missing(i)));
  verdict(at, plans, results);

  for (const [i, plan] of plans.entries()) {
    const long = plan && stretch(circuit, at.you, plan);
    if (long) note(`${COUNT[i + 1]} would need ${long.laps} laps on the ${name(long.tyre).toLowerCase()} tyre. The longest I have seen here is ${long.seen}, so its real time is likely to be worse than shown.`);
  }
  if (at.made && plans[0]) note('One stop now means staying out to the flag. The page assumes your stop so far put you on a different type of tyre, as the rules require.');
  if (!at.made && at.lap && at.you.age < at.lap) note('Your tyres are newer than the race is old. If you have already stopped, set the number of stops made.');
  if (plans[0] && plans[1]) {
    drawTrace(raceTrace(day, at.you, ...plans), plans);
    drawCurve(at, left[0]);
  }
}

// On a phone the settings fill the screen, so the answer also shows under them.
function verdict(at, plans, results) {
  answer(at, plans, results);
  $('peek').textContent = `${$('answer').textContent}. See why`;
  $('peek').hidden = false;
}

function answer(at, plans, results) {
  if (!plans[0] || !plans[1]) {
    $('answer').textContent = plans[0] ? 'There is only time for one stop' : 'There is not enough of the race left';
    $('reason').textContent = 'The page needs at least six laps for each new set of tyres.';
    return;
  }
  const { chance, mean } = compare(...results);
  // Matches the rounded times on the two cards.
  const size = Math.abs(Math.round(average(results[0].times)) - Math.round(average(results[1].times)));
  const by = size < 1 ? 'less than a second' : plural(size, 'second');
  const winner = mean > 0 ? 'Two stops' : 'One stop', odds = mean > 0 ? chance : 1 - chance;
  $('answer').textContent = odds < 0.6 ? 'Too close to call' : `${winner} looks quicker by ${by}`;
  $('reason').textContent = odds < 0.6
    ? `The two plans finish ${by} apart on average, and two stops wins ${percent(chance)} of the simulated races.`
    : `${winner} wins ${percent(odds)} of the simulated races. The gap is the average over all of them.`;
}

function card(plan, result, i, at, rivals) {
  const box = make('div', 'plan');
  box.append(make('h3', '', COUNT[i + 1]), make('strong', 'time', clock(average(result.times))));
  box.append(make('p', '', `Average ${at.lap ? 'time from now to the flag' : 'race time'}. Eight races in ten take ${clock(quantile(result.times, .1))} to ${clock(quantile(result.times, .9))}.`));
  const bar = make('div', 'stints'), edges = [at.lap, ...plan.stops, circuit.laps];
  plan.tyres.forEach((tyre, k) => {
    const laps = edges[k + 1] - edges[k], s = make('span', `stint ${tyre}`, laps / (circuit.laps - at.lap) > .22 ? name(tyre) : tyre[0]);
    s.style.flex = laps;
    s.title = `${name(tyre)}, ${plural(laps, 'lap')}`;
    bar.append(s);
  });
  const stops = plan.stops.length ? `Stop after lap ${plan.stops.join(' and lap ')}` : 'No more stops';
  box.append(bar, make('p', '', `${stops}: ${plan.tyres.map(t => name(t).toLowerCase()).join(', then ')}.`));
  const list = make('dl');
  rivals.forEach((r, k) => list.append(make('dt', '', `Finish in front of the car ${r.side === 'ahead' ? 'now ahead' : 'now behind'}`), make('dd', '', percent(result.beaten[k + 1]))));
  box.append(list);
  return box;
}

function missing(i) {
  const box = make('div', 'plan');
  box.append(make('h3', '', COUNT[i + 1]), make('p', '', 'There are not enough laps left for this plan.'));
  return box;
}

// Charts

const nice = span => [0.5, 1, 2, 5, 10, 20, 50, 100, 200].find(s => span / s <= 5) ?? 500;
const seconds = x => `${Math.abs(x) < 10 ? Math.abs(x).toFixed(1) : Math.round(Math.abs(x))} s`;

function frame(node, xs, ys, xticks, xname) {
  const W = Math.max(node.parentElement.clientWidth, 280), H = 280, m = { l: 48, r: 14, t: 30, b: 46 };
  const step = nice(ys[1] - ys[0]), low = Math.floor(ys[0] / step) * step, high = Math.ceil(ys[1] / step) * step;
  const x = v => m.l + (v - xs[0]) / (xs[1] - xs[0]) * (W - m.l - m.r), y = v => H - m.b - (v - low) / (high - low) * (H - m.t - m.b);
  node.setAttribute('viewBox', `0 0 ${W} ${H}`);
  node.replaceChildren();
  for (let v = low; v <= high + 1e-9; v += step) {
    node.append(svg('line', { class: v ? 'grid' : 'zero', x1: m.l, x2: W - m.r, y1: y(v), y2: y(v) }));
    node.append(svg('text', { x: m.l - 8, y: y(v) + 5, 'text-anchor': 'end' }, v ? `${v > 0 ? '+' : '−'}${Math.abs(v)} s` : '0'));
  }
  for (const [v, text] of xticks) node.append(svg('text', { x: x(v), y: H - m.b + 22, 'text-anchor': 'middle' }, text));
  node.append(svg('text', { x: (m.l + W - m.r) / 2, y: H - 2, 'text-anchor': 'middle' }, xname));
  if (high > 0) node.append(svg('text', { class: 'strong', x: m.l, y: 14 }, 'Two stops ahead'));
  if (low < 0) node.append(svg('text', { class: 'strong', x: W - m.r, y: H - m.b - 8, 'text-anchor': 'end' }, 'One stop ahead'));
  return { x, y, W, H, m };
}

// Pointer, touch or arrow keys move a marker along the line.
function explore(node, { x, y, H, m }, points, describe) {
  const cross = svg('line', { class: 'cross', y1: m.t, y2: H - m.b }), dot = svg('circle', { class: 'past', r: 6 });
  const marker = svg('g', { visibility: 'hidden' });
  marker.append(cross, dot);
  node.append(marker);
  let at = points.length - 1;
  const show = i => {
    at = clamp(i, 0, points.length - 1);
    const [px, py] = [x(points[at][0]), y(points[at][1])], box = node.getBoundingClientRect(), scale = box.width / node.viewBox.baseVal.width;
    cross.setAttribute('x1', px); cross.setAttribute('x2', px);
    dot.setAttribute('cx', px); dot.setAttribute('cy', py);
    marker.setAttribute('visibility', 'visible');
    const tip = $('tip');
    tip.textContent = describe(points[at]);
    tip.hidden = false;
    const half = tip.offsetWidth / 2 + 6;
    tip.style.left = `${clamp(box.left + px * scale, half, innerWidth - half)}px`;
    tip.style.top = `${box.top + py * scale}px`;
  };
  const hide = () => { marker.setAttribute('visibility', 'hidden'); $('tip').hidden = true; };
  node.onpointermove = node.onpointerdown = e => {
    const box = node.getBoundingClientRect(), px = (e.clientX - box.left) * node.viewBox.baseVal.width / box.width;
    show(points.reduce((best, p, i) => Math.abs(x(p[0]) - px) < Math.abs(x(points[best][0]) - px) ? i : best, 0));
  };
  node.onpointerleave = node.onblur = hide;
  node.onkeydown = e => {
    const move = { ArrowLeft: -1, ArrowRight: 1 }[e.key];
    if (move) { e.preventDefault(); show(at + move); }
  };
}

const path = (points, { x, y }) => points.map(([a, b], i) => `${i ? 'L' : 'M'}${x(a).toFixed(1)} ${y(b).toFixed(1)}`).join('');
const leader = v => Math.abs(v) < 0.05 ? 'level' : `${v > 0 ? 'two stops' : 'one stop'} ahead by ${seconds(v)}`;

function drawTrace(trace, plans) {
  const node = $('trace'), points = trace.map(t => [t.lap, t.ahead]), values = points.map(p => p[1]);
  const first = points[0][0], last = circuit.laps, step = last - first > 40 ? 10 : 5;
  const ticks = [];
  for (let v = Math.ceil(first / step) * step; v <= last - step / 2; v += step) ticks.push([v, v]);
  ticks.push([last, last]);
  const f = frame(node, [first, last], [Math.min(0, ...values), Math.max(0, ...values)], ticks, 'Lap');
  node.append(svg('path', { class: 'line', d: path(points, f) }));
  for (const [i, plan] of plans.entries()) for (const lap of plan.stops) {
    const at = points.find(p => p[0] === lap + 1) ?? points.find(p => p[0] === lap);
    if (at) node.append(svg('circle', { class: i ? 'two' : 'one', cx: f.x(at[0]), cy: f.y(at[1]), r: 5 }));
  }
  node.setAttribute('aria-label', `Line chart. At the flag, ${leader(values.at(-1))}. Use the left and right arrow keys to read each lap.`);
  explore(node, f, points, ([lap, v]) => `Lap ${lap}: ${leader(v)}`);
}

function drawCurve(at, stops) {
  const node = $('curve'), points = [];
  for (let w = 0; w <= 0.2001; w += 0.01) points.push([w, saving(circuit, at.you, stops, w)]);
  const values = points.map(p => p[1]), f = frame(node, [0, 0.2], [Math.min(0, ...values), Math.max(0, ...values)],
    [0, 0.05, 0.1, 0.15, 0.2].map(v => [v, v.toFixed(2)]), 'Tyre degradation, seconds a lap');
  node.append(svg('path', { class: 'line', d: path(points, f) }));
  const on = w => saving(circuit, at.you, stops, w);
  const races = circuit.races.filter(r => r.wear >= 0 && r.wear <= 0.2).sort((a, b) => a.wear - b.wear);
  let edge = -Infinity;
  for (const r of races) {
    node.append(svg('circle', { class: 'past', cx: f.x(r.wear), cy: f.y(on(r.wear)), r: 6 }));
    if (f.x(r.wear) - edge < 40) continue; // the text below lists every race
    node.append(svg('text', { x: f.x(r.wear), y: f.y(on(r.wear)) - 13, 'text-anchor': 'middle' }, r.year));
    edge = f.x(r.wear);
  }
  const now = on(at.wear);
  node.append(svg('circle', { class: 'today', cx: f.x(at.wear), cy: f.y(now), r: 7 }));
  node.append(svg('text', { class: 'strong', x: clamp(f.x(at.wear), f.m.l + 24, f.W - f.m.r - 24), y: f.y(now) + 26, 'text-anchor': 'middle' }, 'Your setting'));
  const tip = tippingPoint(circuit, at.you, stops);
  const past = circuit.races.map(r => `${r.wear.toFixed(3).replace('-', '−')} in ${r.year}`);
  $('tipping').textContent = `${tip === null ? 'In clear air, the same plan stays quicker at any degradation I tried.'
    : `In clear air, two stops becomes quicker once tyres lose more than ${tip.toFixed(3)} seconds a lap.`} ${past.length ? `Real races here measured ${past.join(', ')}.` : 'I have no usable degradation measurement from a race here, so the usual value leans on other circuits.'}`;
  node.setAttribute('aria-label', `Line chart of the time two stops saves against tyre degradation. At your setting, ${leader(now)}. Use the left and right arrow keys to read it.`);
  explore(node, f, points, ([w, v]) => `${w.toFixed(2)} s a lap: ${leader(v)}`);
  $('curvetable').replaceChildren(...points.map(([w, v]) => {
    const row = make('tr');
    row.append(make('td', '', w.toFixed(2)), make('td', '', v > 0 ? 'Two stops' : 'One stop'), make('td', '', Math.abs(v).toFixed(1)));
    return row;
  }));
}

let waiting;
const soon = () => { clearTimeout(waiting); waiting = setTimeout(update, 60); };

try {
  const answer = await fetch('model.json');
  if (!answer.ok) throw new Error(answer.status);
  model = await answer.json();
  $('circuit').append(...Object.entries(model.circuits).sort((a, b) => a[1].name.localeCompare(b[1].name)).map(([k, c]) => new Option(c.name, k)));
  $('circuit').value = 'Catalunya';
  $('inputs').addEventListener('submit', e => e.preventDefault());
  $('inputs').addEventListener('input', e => {
    if (e.target.id === 'circuit') return chooseCircuit();
    if (e.target.id === 'lap') setTyres();
    soon();
  });
  $('reset').onclick = reset;
  let width = innerWidth;
  addEventListener('resize', () => { if (innerWidth !== width) { width = innerWidth; soon(); } });
  chooseCircuit();
} catch {
  $('plans').replaceChildren();
  $('answer').textContent = 'The circuit data did not load';
  $('reason').textContent = 'Please refresh the page to try again.';
}
