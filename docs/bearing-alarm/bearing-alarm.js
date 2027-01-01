import { canvas, make } from '../assets/openf1.js';
import { drawIn } from '../assets/motion.js';
import { judge } from './engine.js';

const $ = id => document.getElementById(id);
const METHODS = {
  level: { name: 'Overall vibration', min: 2, max: 20, step: 0.5, unit: 'times its usual variation when new', axis: 'How far vibration is above new' },
  distance: { name: 'All measurements', min: 1, max: 8, step: 0.1, unit: 'times the usual distance from new', axis: 'How far all 57 measurements are from new' },
  rebuild: { name: 'LSTM', min: 1, max: 6, step: 0.1, unit: 'times its usual mistakes', axis: "Size of the LSTM's mistakes" },
};
const STAGES = ['New', 'A third of the way', 'Nine tenths of the way', 'The last minutes'], RATE = 12800;
const SOUND = new Set(['B03', 'B07', 'B09', 'B11', 'B13', 'B15', 'B17']);
const DEFECT = { B03: 'the inner ring', B07: 'the inner ring', B09: 'the outer ring and the balls', B11: 'both rings and the balls', B13: 'the inner ring and the balls', B15: 'the inner ring and the balls', B17: 'the balls' };
const WORDS = { useful: 'In time', early: 'Too early', late: 'Too late' };
let data, picked = 'B15', results = [], audio, playing;

const method = () => document.querySelector('[name=method]:checked').value;
const limit = () => +$('limit').value;
const label = b => `${b.rig} ${b.name.split('-').at(-1)}`;
function time(minutes) {
  const n = (v, unit) => `${v} ${unit}${v === 1 ? '' : 's'}`;
  return minutes < 90 ? n(Math.round(minutes), 'minute') : minutes < 48 * 60 ? n(Math.round(minutes / 60), 'hour') : n(Math.round(minutes / 1440), 'day');
}

function setMethod() {
  const m = METHODS[method()];
  Object.assign($('limit'), { min: m.min, max: m.max, step: m.step });
  $('limit').value = data.limits[method()];
  update(true);
}

function update(fresh) {
  const m = METHODS[method()];
  $('limit-text').textContent = `Sound the alarm at ${limit()} ${m.unit}`;
  results = judge(data.bearings, method(), limit());
  const count = v => results.filter(r => r.verdict === v).length;
  $('headline').textContent = `${count('useful')} of 18 caught in time.`;
  const none = results.filter(r => !r.found).length, early = count('early'), late = count('late');
  $('why').textContent = `${early === 1 ? '1 alarm came' : `${early || 'No'} alarms came`} too early, with more than half the life left. ${late === 1 ? '1 bearing' : late || 'No'}${late === 1 ? '' : ' bearings'} failed without enough warning${none ? `, ${none === late ? (none === 1 ? 'with no alarm at all' : 'all with no alarm at all') : `${none} of them with no alarm at all`}` : ''}.`;
  $('tested').disabled = limit() === data.limits[method()];
  for (const { b, found, verdict } of results) {
    const row = $(`life-${b.name}`), mark = row.querySelector('.mark');
    mark.hidden = !found;
    if (found) mark.style.left = `${100 * found.at / b.recordings}%`;
    row.querySelector('.said').textContent = found || verdict !== 'late' ? WORDS[verdict] : 'No alarm';
    row.querySelector('button').setAttribute('aria-pressed', b.name === picked);
  }
  closer(fresh);
}

function closer(fresh) {
  const { b, found, verdict } = results.find(r => r.b.name === picked), [low, high] = [b.speed[0], b.speed.at(-1)];
  $('chosen').textContent = `${label(b)} ran for ${time(b.hours * 60)}`;
  const turning = high - low > 50 ? `Its speed kept changing, between ${low} and ${high} turns a minute.` : `It turned at a steady ${high} turns a minute.`;
  const broke = DEFECT[b.name] ? ` When it was taken apart, the damage was in ${DEFECT[b.name]}.` : '';
  const said = found ? `The alarm sounds after ${Math.round(100 * found.at / b.recordings)}% of its life, with ${time(found.left)} left.` : 'The alarm never sounds.';
  $('story').textContent = `${said} ${turning}${broke}`;
  draw(b, found);
  if (fresh) drawIn($('trace'));
  $('listen').hidden = !SOUND.has(b.name);
}

function draw(b, found) {
  const height = 330, left = 40, bottom = 268, { width, add } = canvas($('trace'), height), m = METHODS[method()];
  $('tracename').textContent = `${m.axis}, through the life of ${label(b)}`;
  const line = b.methods[method()].line, top = Math.max(limit() * 1.6, Math.min(Math.max(...line), limit() * 4));
  const x = s => left + (width - left - 12) * s, y = v => bottom - (bottom - 34) * Math.min(Math.max(v, 0), top) / top;
  add('text', { x: 0, y: 14, class: 'tick' }, m.axis);
  const gap = [0.5, 1, 2, 5, 10, 20, 50].find(g => top / g <= 6) ?? 100;
  for (let v = 0; v <= top; v += gap) {
    add('line', { x1: left, x2: width - 12, y1: y(v), y2: y(v), stroke: 'var(--line)' });
    add('text', { x: left - 8, y: y(v) + 5, 'text-anchor': 'end', class: 'tick' }, v);
  }
  for (const s of [0, 0.25, 0.5, 0.75, 1]) add('text', { x: x(s), y: bottom + 24, 'text-anchor': s === 1 ? 'end' : 'middle', class: 'tick' }, `${s * 100}%`);
  add('text', { x: (left + width) / 2, y: bottom + 50, 'text-anchor': 'middle', class: 'tick' }, 'Share of its life used');
  add('path', { d: line.map((v, i) => `${i ? 'L' : 'M'}${x((i + 0.5) / line.length).toFixed(1)},${y(v).toFixed(1)}`).join(''), fill: 'none', stroke: 'var(--ink)', 'stroke-width': 1.75 });
  add('line', { x1: left, x2: width - 12, y1: y(limit()), y2: y(limit()), stroke: 'var(--action)', 'stroke-width': 2 });
  add('text', { x: left + 6, y: y(limit()) - 8 }, 'Your limit');
  if (found) {
    const at = x(found.at / b.recordings), end = at > width - 90;
    add('line', { x1: at, x2: at, y1: 26, y2: bottom, stroke: 'var(--loss)', 'stroke-width': 2 });
    add('text', { x: at + (end ? -8 : 8), y: 40, 'text-anchor': end ? 'end' : 'start', 'font-weight': 800 }, 'Alarm');
  }
}

const clips = {};
async function play(stage, button) {
  const name = picked, same = playing?.button === button;
  stop();
  if (same) return;
  audio ??= new AudioContext();
  audio.resume();
  button.setAttribute('aria-pressed', 'true');
  const mine = playing = { button };
  try {
    const all = new Int16Array(await (clips[name] ??= fetch(`${name}.bin`).then(r => { if (!r.ok) throw Error(r.status); return r.arrayBuffer(); })));
    if (playing !== mine) return;
    const n = all.length / STAGES.length, sound = audio.createBuffer(1, n, RATE), to = sound.getChannelData(0);
    for (let i = 0; i < n; i++) to[i] = all[stage * n + i] / 32768 * Math.min(1, i / 200, (n - i) / 200); // no click at either end
    mine.source = audio.createBufferSource();
    mine.source.buffer = sound;
    mine.source.connect(audio.destination);
    mine.source.onended = () => { if (playing === mine) stop(); };
    mine.source.start();
  } catch (error) { delete clips[name]; stop(); button.textContent = `${STAGES[stage]}: could not load`; console.error(error); }
}
function stop() {
  playing?.source?.stop();
  playing?.button.setAttribute('aria-pressed', 'false');
  playing = null;
}

function build() {
  for (const [id, m] of Object.entries(METHODS)) {
    const box = make('label'), input = make('input');
    Object.assign(input, { type: 'radio', name: 'method', value: id, checked: id === 'level' });
    input.addEventListener('change', setMethod);
    box.append(input, m.name);
    $('methods').append(box);
  }
  for (const b of data.bearings) {
    const row = make('li'), button = make('button'), bar = make('span', 'life'), mark = make('i', 'mark');
    row.id = `life-${b.name}`;
    button.type = 'button';
    bar.append(mark);
    button.append(make('span', 'who', label(b)), bar, make('span', 'said'));
    button.addEventListener('click', () => { stop(); picked = b.name; update(true); });
    row.append(button);
    $('lives').append(row);
  }
  STAGES.forEach((name, i) => {
    const button = make('button', 'button plain', name);
    button.type = 'button';
    button.setAttribute('aria-pressed', 'false');
    button.addEventListener('click', () => play(i, button));
    $('clips').append(button);
  });
  $('dials').addEventListener('submit', e => e.preventDefault());
  $('limit').addEventListener('input', () => update(false));
  $('tested').addEventListener('click', () => { $('limit').value = data.limits[method()]; update(false); });
  addEventListener('resize', () => update(false));
}

try {
  const reply = await fetch('bearings.json');
  if (!reply.ok) throw Error(reply.status);
  data = await reply.json();
  $('message').hidden = true;
  $('room').hidden = false;
  build();
  setMethod();
} catch (error) {
  $('message').textContent = 'The bearings could not be loaded. Please reload the page to try again.';
  console.error(error);
}
