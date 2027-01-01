import { slide } from '../assets/motion.js';
import { make, option } from '../assets/openf1.js';
import { realLineup, swap, weekends } from './engine.js';

const $ = id => document.getElementById(id);
const place = n => `${n}${n % 100 > 10 && n % 100 < 14 ? 'th' : ['th', 'st', 'nd', 'rd'][n % 10] ?? 'th'}`;
const percent = p => p < 0.01 ? 'Under 1%' : `${Math.round(100 * p)}%`;
const car = team => team.name.replace(/ F1 Team$/, '');
let model, real, lineup, before;

function draw(focus) {
  const now = weekends(model, lineup), was = Object.fromEntries(before.map((d, i) => [d.id, { ...d, rank: i + 1 }])), n = now.length;
  const rank = id => now.findIndex(d => d.id === id) + 1;
  const main = now.find(d => d.id === focus), changed = now.some(d => d.seat.id !== real[d.id]);
  $('swap').classList.toggle('changed', changed); // the comparison with the real line-up waits until there is one
  $('reset').hidden = !changed;
  if (main && main.seat.id !== real[main.id]) {
    const old = model.teams.find(t => t.id === real[main.id]), change = rank(main.id) - was[main.id].rank;
    $('headline').textContent = `${main.name} in the ${car(main.seat)}: about ${place(rank(main.id))} on race pace.`;
    $('why').textContent = `In the ${car(old)}, the model has them about ${place(was[main.id].rank)}. ${change ? `The move ${change < 0 ? 'gains' : 'costs'} ${Math.abs(change)} ${Math.abs(change) === 1 ? 'place' : 'places'}.` : 'The car change makes little difference.'}`;
  } else {
    $('headline').textContent = `${now[0].name} and the ${car(now[0].seat)} come out quickest.`;
    $('why').textContent = `They have the best race pace on ${percent(now[0].quickest).toLowerCase()} of weekends. Cars differ far more than drivers, so try a front runner in a slow car.`;
  }
  slide($('order'), () => $('order').replaceChildren(...now.map((d, i) => {
    const row = make('tr', d.seat.id === real[d.id] ? '' : 'moved'), bar = make('span', 'span'), then = make('u'), line = make('i'), dot = make('b'), cell = make('td');
    const at = p => `${100 * (p - 1) / (n - 1)}%`, moved = was[d.id].rank - rank(d.id);
    line.style.left = at(d.low); line.style.right = `calc(100% - ${at(d.high)})`; dot.style.left = at(d.mean); then.style.left = at(was[d.id].mean);
    bar.append(line, then, dot);
    cell.append(make('span', '', `${place(d.low)} to ${place(d.high)}`), bar);
    row.append(make('td', 'num', place(i + 1)), make('td', '', d.name), make('td', '', car(d.seat)), make('td', 'num', d.mean.toFixed(1)), cell,
      make('td', 'num', percent(d.quickest)), make('td', `num ${moved > 0 ? 'time-gained' : moved < 0 ? 'time-lost' : ''}`, moved ? `${moved > 0 ? 'Up' : 'Down'} ${Math.abs(moved)}` : 'Same'));
    row.dataset.key = d.id;
    return row;
  })));
}

async function start() {
  model = await (await fetch('model.json')).json();
  real = realLineup(model);
  lineup = { ...real };
  before = weekends(model, real);
  const names = model.drivers.slice().sort((a, b) => a.name.localeCompare(b.name));
  for (const id of ['driver', 'other']) $(id).replaceChildren(...names.map(d => option(d.id, d.name)));
  $('driver').value = 'max_verstappen'; $('other').value = 'bottas';
  $('message').hidden = true; $('room').hidden = false;
  draw();
}
$('pick').addEventListener('submit', e => { e.preventDefault(); lineup = swap(lineup, $('driver').value, $('other').value); draw($('driver').value); });
$('reset').addEventListener('click', () => { lineup = { ...real }; draw(); });
$('shuffle').addEventListener('click', () => {
  const seats = Object.values(real);
  for (let i = seats.length - 1; i > 0; i--) { const j = Math.floor(Math.random() * (i + 1)); [seats[i], seats[j]] = [seats[j], seats[i]]; }
  lineup = Object.fromEntries(Object.keys(real).map((d, i) => [d, seats[i]]));
  draw();
});
start().catch(() => { $('message').textContent = 'The drivers could not be loaded. Reload the page to try again.'; });
