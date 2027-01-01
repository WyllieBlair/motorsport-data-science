import { drawIn } from '../assets/motion.js';
import { LIMITS, between, buildLap, highlights, nearest, placeAt, shares, stateAt, stretches, timeAt } from './engine.js';

const NAMES = { NOR: 'Lando Norris', RUS: 'George Russell', SAI: 'Carlos Sainz', VER: 'Max Verstappen' };

const REACH = 8; // g from the middle to the edge of the force diagram
const TRAIL = 1.5; // seconds of force shown behind the dot
const PAD = { left: 44, right: 8, top: 10, bottom: 46 };
const SAYS = {
  Power: ['Flat out', 'The throttle is fully open, so grip is not the limit here. Only more power or less drag would make the car quicker.'],
  Brakes: ['Braking', 'The tyres are slowing the car, helped by drag. More grip or downforce would let the driver brake later.'],
  Corner: ['Waiting for grip', 'The driver is neither braking nor flat out. The tyres are busy turning the car, and more grip would allow more speed.'],
};

const $ = id => document.getElementById(id);
const draw = (tag, attributes, parent) => {
  const e = document.createElementNS('http://www.w3.org/2000/svg', tag);
  for (const [name, value] of Object.entries(attributes)) e.setAttribute(name, value);
  parent?.append(e);
  return e;
};
const path = points => `M${points.map(p => p.map(v => v.toFixed(2)).join(' ')).join('L')}`;
const clear = svg => [...svg.children].forEach(e => e.tagName !== 'title' && e.remove());
const signed = (v, up, down) => (Math.abs(v) < 0.05 ? '0.0 g' : `${Math.abs(v).toFixed(1)} g ${v > 0 ? up : down}`);

let lap, place = 0, playing = null, dot, cursor, plot, force, asked;

function drawMap() {
  const svg = $('whole'), xs = lap.line.map(p => p[0]), ys = lap.line.map(p => p[1]);
  clear(svg);
  const [x, y] = [Math.min(...xs), Math.min(...ys)], [w, h] = [Math.max(...xs) - x, Math.max(...ys) - y];
  const edge = 0.05 * Math.max(w, h);
  svg.setAttribute('viewBox', [x - edge, y - edge, w + 2 * edge, h + 2 * edge].join(' '));
  draw('path', { class: 'road', d: `${path(lap.line)}Z` }, svg);
  for (const [limit, a, b] of stretches(lap)) {
    draw('path', { class: `stretch ${limit}`, d: path([...lap.line, lap.line[0]].slice(a, b + 1)) }, svg);
  }
  dot = draw('circle', { r: 0.022 * Math.max(w, h) }, svg);
}

function drawForce() {
  const svg = $('force');
  clear(svg);
  svg.setAttribute('viewBox', `${-REACH - 0.6} ${-REACH - 0.6} ${2 * REACH + 1.2} ${2 * REACH + 1.2}`);
  force = { most: draw('circle', { class: 'most' }, svg), words: draw('text', { class: 'way' }, svg) };
  force.words.textContent = 'Most grip';
  for (let g = 2; g <= REACH; g += 2) {
    draw('circle', { class: 'ring', r: g }, svg);
    if (g < REACH) draw('text', { x: 0.12, y: g - 0.14 }, svg).textContent = `${g} g`;
  }
  draw('path', { class: 'ring', d: `M${-REACH} 0H${REACH}M0 ${-REACH}V${REACH}` }, svg);
  for (const [text, x, y, anchor] of [['Speeding up', 0, -REACH - 0.1, 'middle'], ['Slowing', 0, REACH + 0.5, 'middle'],
    ['Left', -REACH + 0.1, -0.2, 'start'], ['Right', REACH - 0.1, -0.2, 'end']]) {
    draw('text', { class: 'way', x, y, 'text-anchor': anchor }, svg).textContent = text;
  }
  force.trail = draw('path', { class: 'trail' }, svg);
  force.arrow = draw('path', { class: 'arrow' }, svg);
  force.dot = draw('circle', { class: 'now', r: 0.32 }, svg);
}

function drawSpeed() {
  const svg = $('speed'), width = svg.clientWidth || 800, height = svg.clientHeight || 260, high = 350;
  clear(svg);
  svg.setAttribute('viewBox', `0 0 ${width} ${height}`);
  plot = { x: i => PAD.left + i / lap.n * (width - PAD.left - PAD.right),
    y: v => height - PAD.bottom - v / high * (height - PAD.top - PAD.bottom), width };
  for (let v = 0; v <= high; v += 100) {
    draw('line', { class: 'grid', x1: PAD.left, x2: width - PAD.right, y1: plot.y(v), y2: plot.y(v) }, svg);
    draw('text', { x: PAD.left - 6, y: plot.y(v) + 5, 'text-anchor': 'end' }, svg).textContent = v;
  }
  for (let d = 0; d * 1000 < lap.n * lap.step; d++) {
    draw('text', { x: plot.x(d * 1000 / lap.step), y: height - PAD.bottom + 20, 'text-anchor': 'middle' }, svg).textContent = d;
  }
  draw('text', { x: (width + PAD.left) / 2, y: height - 4, 'text-anchor': 'middle' }, svg).textContent = width < 400 ? 'km/h, by km from the finish line' : 'Speed in km/h, by km from the finish line';
  const points = lap.speed.map((v, i) => [plot.x(i), plot.y(v)]);
  for (const [limit, a, b] of stretches(lap)) draw('path', { class: `stretch ${limit}`, d: path(points.slice(a, b + 1)) }, svg);
  cursor = draw('line', { class: 'cursor', y1: PAD.top, y2: height - PAD.bottom }, svg);
}

function drawKey() {
  const part = shares(lap);
  for (const name of LIMITS) $(`share-${name}`).textContent = `${Math.round(100 * part[name])}%`;
  $('jumps').replaceChildren(...highlights(lap).map(h => {
    const button = document.createElement('button'), value = document.createElement('b');
    button.type = 'button';
    value.textContent = h.value;
    button.append(value, h.name);
    button.addEventListener('click', () => { stop(); go(h.place); $('map').scrollIntoView({ block: 'start' }); });
    return button;
  }));
}

function update() {
  const now = stateAt(lap, place), [x, y] = between(lap.line, place);
  dot.setAttribute('cx', x);
  dot.setAttribute('cy', y);
  const seconds = timeAt(lap, place), tail = [];
  for (let t = Math.max(0, seconds - TRAIL); t < seconds; t += 0.05) {
    const then = stateAt(lap, placeAt(lap, t));
    tail.push([-then.side, -then.push]);
  }
  force.trail.setAttribute('d', tail.length > 1 ? path([...tail, [-now.side, -now.push]]) : '');
  force.arrow.setAttribute('d', `M0 0L${-now.side} ${-now.push}`);
  force.dot.setAttribute('cx', -now.side);
  force.dot.setAttribute('cy', -now.push);
  const most = Math.min(now.most, REACH);
  force.most.setAttribute('r', most);
  force.words.setAttribute('x', 0.6 * most + 0.2);
  force.words.setAttribute('y', -0.8 * most - 0.2);
  cursor.setAttribute('x1', plot.x(place));
  cursor.setAttribute('x2', plot.x(place));
  const [title, text] = SAYS[now.limit];
  $('limit').textContent = title;
  $('state').className = `state ${now.limit}`;
  if (!playing) $('why').textContent = text;
  $('why').hidden = Boolean(playing);
  $('v-speed').textContent = `${Math.round(now.speed)} km/h`;
  $('v-side').textContent = signed(now.side, 'left', 'right');
  $('v-ahead').textContent = signed(now.ahead, 'faster', 'slower');
  $('v-load').textContent = `${now.load.toFixed(1)} × its weight`;
  $('v-drag').textContent = `${now.drag.toFixed(1)} g`;
  $('v-throttle').value = now.throttle;
  $('v-brake').value = 100 * now.brake;
  $('where').textContent = `${seconds.toFixed(1)} s`;
  $('place').value = place;
  $('place').setAttribute('aria-valuetext', `${seconds.toFixed(1)} seconds into the lap, ${title.toLowerCase()}, ${Math.round(now.speed)} km/h`);
}

function go(to) {
  place = Math.min(Math.max(to, 0), lap.n - 0.001);
  update();
}

function stop() {
  if (playing) cancelAnimationFrame(playing.frame);
  playing = null;
  $('play').textContent = 'Play';
  if (lap) update();
}

function play() {
  if (place > lap.n - 2) place = 0;
  const from = timeAt(lap, place), began = performance.now();
  playing = {};
  $('play').textContent = 'Pause';
  const tick = now => {
    const seconds = from + Math.max(0, now - began) / 1000 * ($('slow').checked ? 0.25 : 1);
    if (seconds >= lap.time[lap.n]) { stop(); go(lap.n); return; }
    go(placeAt(lap, seconds));
    playing.frame = requestAnimationFrame(tick);
  };
  playing.frame = requestAnimationFrame(tick);
}

async function show(file) {
  stop();
  asked = file;
  try {
    const answer = await fetch(`circuits/${file}.json`);
    if (!answer.ok) throw new Error(answer.status);
    const data = await answer.json();
    if (asked !== file) return; // another circuit was picked meanwhile
    lap = buildLap(data);
  } catch {
    if (asked === file) $('message').textContent = 'This circuit could not be loaded. Please try again.';
    $('message').hidden = asked !== file;
    return;
  }
  $('message').hidden = true;
  $('map').hidden = false;
  const minutes = Math.floor(lap.seconds / 60);
  $('lap').textContent = `${NAMES[lap.driver] ?? lap.driver}, pole position in ${lap.year}, ${minutes}:${(lap.seconds - 60 * minutes).toFixed(3).padStart(6, '0')}`;
  $('place').max = lap.n - 1;
  place = 0;
  drawMap();
  drawForce();
  drawSpeed();
  drawKey();
  drawIn($('speed'));
  go(highlights(lap)[1].place);
}

$('play').addEventListener('click', () => (playing ? stop() : play()));
$('slow').addEventListener('change', () => { if (playing) { stop(); play(); } });
$('place').addEventListener('input', e => { const to = +e.target.value; stop(); go(to); }); // read first: stop() puts the slider back
$('whole').addEventListener('click', e => {
  const p = new DOMPoint(e.clientX, e.clientY).matrixTransform($('whole').getScreenCTM().inverse());
  stop();
  go(nearest(lap.line, p.x, p.y));
});
$('speed').addEventListener('click', e => {
  const box = $('speed').getBoundingClientRect(), at = (e.clientX - box.left) / box.width * plot.width;
  stop();
  go((at - PAD.left) / (plot.width - PAD.left - PAD.right) * lap.n);
});
addEventListener('resize', () => { if (lap) { drawSpeed(); update(); } });

try {
  const list = await (await fetch('circuits/index.json')).json();
  $('circuit').replaceChildren(...list.map(c => new Option(c.name, c.file)));
  const wanted = list.find(c => c.file === location.hash.slice(1)) ?? list.find(c => c.file === 'suzuka') ?? list[0];
  $('circuit').value = wanted.file;
  $('circuit').addEventListener('change', e => { history.replaceState(null, '', `#${e.target.value}`); show(e.target.value); });
  await show(wanted.file);
} catch {
  $('message').textContent = 'The circuits could not be loaded. Please try again.';
}
