import { drawIn } from '../assets/motion.js';
import { canvas, make } from '../assets/openf1.js';
import { attack, detect, hex, unpack } from './engine.js';

const $ = id => document.getElementById(id), START = 8, still = matchMedia('(prefers-reduced-motion:reduce)');
const LIES = {
  reverse: { name: 'The reverse light is on', id: 0x0d0, byte: 2, change: d => { d[2] |= 8; } },
  speed: { name: 'It is at top speed', id: 0x0d0, byte: 5, change: d => { d[5] = 255; } },
  wheels: { name: 'The wheels turn at odd speeds', id: 0x6e0, byte: 0, change: d => { d.set([0x59, 0x59, 0x45, 0x45, 0, 0, 255, 255]); } },
  heat: { name: 'The engine is overheating', id: 0x4e7, byte: 5, change: d => { d[5] = 255; } },
  noise: { name: 'Anything: send random noise', random: true },
};
const WAYS = {
  beside: { name: 'Send a fake after every real message', every: 1 },
  some: { name: 'After every second one', every: 2 },
  trickle: { name: 'After every tenth one', every: 10 },
  replace: { name: 'Silence the real sender and take over', replace: true },
};
const QUIET = {
  Timing: 'Every sender was heard about as often as usual.',
  Range: 'Every value was one the car normally sends.',
  Agreement: 'Nothing disagreed with the rest of the car for long enough.',
};
let real, learned, last, frame;
const tried = new Map();

const chosen = name => $(name).value;
const time = s => s < 1 ? `${s.toFixed(2)} seconds` : `${s.toFixed(1)} seconds`;

function reason(check, { id, why }) {
  if (why === 'new sender') return `Sender ${hex(id)} has never been heard on this car.`;
  if (check === 'Timing') return `Sender ${hex(id)} is being heard too often.`;
  const [, byte, , , , witness] = why.split(' ');
  if (check === 'Range') return `Byte ${+byte + 1} from sender ${hex(id)} is outside anything it normally sends.`;
  return `What sender ${hex(id)} says doesn't fit what sender ${witness} says.`;
}

function launch() {
  cancelAnimationFrame(frame);
  const lie = LIES[chosen('lie')], way = WAYS[chosen('way')];
  const messages = attack(real, { ...lie, ...way, replace: way.replace && !lie.random }, START, Infinity), found = detect(messages, learned);
  const first = Object.fromEntries(Object.entries(found).map(([check, list]) => [check, list.find(a => a.time >= START)]));
  const caught = Object.entries(first).filter(([, a]) => a).sort((a, b) => a[1].time - b[1].time);
  last = { lie, messages, first, sent: true };
  drawLog();
  const verdict = caught.length ? `Caught after ${time(caught[0][1].time - START)}.` : 'You got past all three checks.';
  const done = () => {
    draw(Infinity);
    $('verdict').textContent = verdict;
    tried.set(`${lie.name}. ${way.name}.`, verdict);
    $('tries').replaceChildren(...[...tried].reverse().map(([plan, result]) => {
      const item = make('li'), end = make('b', '', result);
      item.append(`${plan} `, end);
      return item;
    }));
  };
  if (still.matches) return done();
  $('verdict').textContent = 'Your messages are going out…';
  const from = performance.now(), length = 2200, end = real.at(-1).time;
  const step = now => {
    const t = START - 3 + (end - START + 3) * Math.min(Math.max((now - from) / length, 0), 1);
    if (t < end) { draw(t); frame = requestAnimationFrame(step); } else done();
  };
  frame = requestAnimationFrame(step);
}

// The messages themselves, as a CAN logger prints them: time, sender, then eight bytes. Fakes carry the same sender as
// the real thing, which is the whole problem.
function drawLog() {
  const { lie, messages, sent } = last, first = sent ? messages.findIndex(m => m.fake) : messages.findIndex(m => m.time >= START), own = [];
  for (let i = Math.max(0, first - 40); i < messages.length && own.length < 40; i++) if (lie.random || messages[i].id === lie.id) own.push(messages[i]);
  const from = lie.random ? own.findIndex(m => m.fake || !sent && m.time >= START) : Math.max(own.findIndex(m => m.fake || !sent && m.time >= START), 0);
  const rows = own.slice(Math.max(0, from - 3), Math.max(0, from - 3) + 9);
  $('log').replaceChildren(...rows.map((m, n) => {
    const row = make('tr', m.fake ? 'fake' : ''), before = rows.slice(0, n).findLast(o => o.id === m.id && !o.fake);
    row.append(make('td', '', m.time.toFixed(3)), make('td', '', hex(m.id)));
    m.data.forEach((v, i) => row.append(make('td', m.fake && (lie.random || before && before.data[i] !== v) ? 'lied' : '', v.toString(16).toUpperCase().padStart(2, '0'))));
    row.append(make('td', '', m.fake ? 'You' : 'Car'));
    return row;
  }));
}

// Before anything is sent, the chart shows what this sender normally says.
function preview() {
  cancelAnimationFrame(frame);
  last = { lie: LIES[chosen('lie')], messages: real, first: {} };
  drawLog();
  $('verdict').textContent = 'Nothing sent yet';
  draw(Infinity);
  drawIn($('wire'));
}

function draw(upTo) {
  const { lie, messages, first, sent } = last, height = 240, left = 52, bottom = 204, end = real.at(-1).time, from = START - 3;
  $('checks').replaceChildren(...Object.entries(first).map(([check, alarm]) => {
    const sounding = alarm && alarm.time <= upTo, item = make('li', sounding ? 'sounding' : '');
    item.append(make('b', '', check), make('strong', '', sounding ? `Alarm after ${time(alarm.time - START)}` : 'Quiet'),
      sounding ? reason(check, alarm) : upTo === Infinity ? QUIET[check] : '');
    return item;
  }));
  const { width, add } = canvas($('wire'), height), value = m => lie.random ? m.id : m.data[lie.byte];
  const near = messages.filter(m => m.time >= from && (lie.random ? m.fake || m.time * 1e4 % 40 < 1 : m.id === lie.id));
  const values = near.map(value), low = Math.min(...values), high = Math.max(...values, low + 1);
  const x = t => left + (width - left - 12) * (t - from) / (end - from), y = v => bottom - 14 - (bottom - 44) * (v - low) / (high - low);
  for (const v of [low, high]) {
    add('line', { x1: left, x2: width - 12, y1: y(v), y2: y(v), stroke: 'var(--line)' });
    add('text', { x: left - 8, y: y(v) + 5, 'text-anchor': 'end', class: 'tick' }, lie.random ? hex(v) : v);
  }
  for (let t = 0; t <= end - START; t += 5) add('text', { x: x(START + t), y: bottom + 22, 'text-anchor': 'middle', class: 'tick' }, t ? `${t} s` : '0');
  for (const fake of [false, true]) {
    const dots = near.filter(m => Boolean(m.fake) === fake && m.time <= upTo).map(m => `M${x(m.time).toFixed(1)},${y(value(m)).toFixed(1)}h0`).join('');
    add('path', { d: dots || 'M0,0', fill: 'none', stroke: fake ? 'var(--cmp)' : 'var(--ink)', 'stroke-width': fake ? 6 : 4, 'stroke-linecap': 'round' });
  }
  if (sent) add('line', { x1: x(START), x2: x(START), y1: 8, y2: bottom, stroke: 'var(--muted)', 'stroke-width': 2, 'stroke-dasharray': '5 5' });
  $('caption').textContent = lie.random ? 'Each dot is a message, placed by its sender\'s number. Only some of the real ones are drawn.'
    : `Each dot is a message from sender ${hex(lie.id)}. Its height is the value of byte ${lie.byte + 1}, the part you are faking${lie.byte ? '' : ', together with seven others'}.`;
  if (!sent) $('caption').textContent = `This is normal traffic, before you send anything. ${$('caption').textContent}`;
}

for (const [id, options] of [['lie', LIES], ['way', WAYS]]) $(id).replaceChildren(...Object.entries(options).map(([value, { name }]) => new Option(name, value)));
$('lie').addEventListener('change', () => {
  const takeover = $('way').querySelector('[value=replace]');
  takeover.disabled = !!LIES[chosen('lie')].random; // noise has no real sender to silence
  if (takeover.disabled && takeover.selected) $('way').value = 'beside';
  preview();
});
$('way').addEventListener('change', preview);
$('plan').addEventListener('submit', e => e.preventDefault());
$('launch').addEventListener('click', launch);
addEventListener('resize', () => { if (last) { cancelAnimationFrame(frame); draw(Infinity); } });

try {
  const [model, traffic] = await Promise.all(['learned.json', 'traffic.bin'].map(async file => {
    const answer = await fetch(file);
    if (!answer.ok) throw new Error(`${file}: ${answer.status}`);
    return file.endsWith('json') ? answer.json() : answer.arrayBuffer();
  }));
  learned = model; real = unpack(traffic, model.senders);
  $('message').hidden = true; $('room').hidden = false;
  preview();
} catch (error) {
  $('message').textContent = 'The traffic could not be loaded. Please check your connection and reload the page.';
  console.error(error);
}
