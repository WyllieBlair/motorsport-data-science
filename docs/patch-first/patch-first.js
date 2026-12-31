import { PICKS, fixesAt, hits, picksOf, shareAt } from './engine.js';

const $ = id => document.getElementById(id), whole = n => Math.round(n).toLocaleString('en-AU');
const NAMES = { 'Random order': 'Random order', 'Severity score': 'Severity score', "CISA's three questions": "CISA's three questions", 'EPSS': 'EPSS', 'Regression': 'My model' };
const TOP = 10000, score = {}, widths = {}, still = matchMedia('(prefers-reduced-motion:reduce)').matches;
let data, plain, at = 0, over = false;

function make(tag, name, text) {
  const node = document.createElement(tag);
  if (name) node.className = name;
  if (text !== undefined) node.textContent = text; // records are written by strangers, so never as HTML
  return node;
}
const day = text => new Date(`${text}T00:00:00Z`).toLocaleDateString('en-AU', { day: 'numeric', month: 'long', timeZone: 'UTC' });
const chosen = () => [...$('holes').querySelectorAll('input')].flatMap((box, i) => (box.checked ? [i] : []));

function hole(item, i) {
  const row = make('li'), label = make('label'), box = make('input'), facts = make('p', 'facts');
  box.type = 'checkbox';
  box.addEventListener('change', choose);
  facts.append(make('span', '', `Severity ${item.severity.toFixed(1)} of 10`), make('span', '', `${item.days === 1 ? '1 day' : `${item.days} days`} old`));
  if (item.exploit) facts.append(make('span', '', item.exploit === 'none' ? 'No exploit code seen' : item.exploit === 'active' ? 'Signs of attacks already' : 'Exploit code is public'));
  if (item.automatable) facts.append(make('span', '', item.automatable === 'yes' ? 'Can be automated' : "Can't be automated"));
  if (item.impact) facts.append(make('span', '', item.impact === 'total' ? 'Gives full control' : 'Gives partial control'));
  const record = make('details'), full = make('summary', '', 'Official record');
  record.append(full, make('p', '', item.text));
  label.append(box, make('b', '', item.name), make('p', 'plainly', plain[item.cve] ?? ''), facts, record);
  row.append(label);
  return row;
}

function deal() {
  const round = data.rounds[at];
  over = false;
  $('holes').className = '';
  $('holes').replaceChildren(...round.items.map(hole));
  $('headline').textContent = `It's 1 ${round.month}. Which three will you fix?`;
  $('why').textContent = 'Everything below is what was public that morning.';
  $('fix').hidden = false; $('next').hidden = true;
  choose();
}

function choose() {
  const picked = chosen().length;
  for (const box of $('holes').querySelectorAll('input')) box.disabled = over || (!box.checked && picked === PICKS);
  $('fix').disabled = picked !== PICKS;
  $('fix').textContent = picked === PICKS ? 'Fix these three' : `Choose ${PICKS - picked} more`;
}

function reveal() {
  const round = data.rounds[at], mine = chosen(), picks = { You: mine };
  for (const method of data.players) picks[NAMES[method]] = picksOf(round, method);
  over = true;
  choose();
  $('holes').className = 'over';
  [...$('holes').children].forEach((row, i) => {
    const item = round.items[i], label = row.firstChild, outcome = make('p', 'outcome');
    label.classList.toggle('hit', item.attacked);
    outcome.append(make('strong', '', item.attacked ? `Attacked. On the list from ${day(item.attacked)}.` : 'Not on the list that month.'),
      `Real place in the queue: ${data.players.map(m => `${whole(item.places[m])} by ${m === 'Regression' ? 'my model' : m.toLowerCase().replace('epss', 'EPSS').replace('cisa', 'CISA')}`).join(', ')}.`);
    label.append(outcome, make('p', '', item.cve));
  });
  for (const [name, choice] of Object.entries(picks)) score[name] = (score[name] ?? 0) + hits(round, choice);
  const line = Object.entries(picks).slice(1).map(([name, choice], i) => `${name}${i ? '' : ' stopped'} ${hits(round, choice)}`).join(', ');
  $('headline').textContent = `You stopped ${hits(round, mine)} of 3 attacks.`;
  $('why').textContent = `With three fixes each: ${line}.`;
  $('tally').hidden = false;
  $('tally').textContent = `After ${at + 1 === 1 ? '1 month' : `${at + 1} months`}: ${Object.entries(score).map(([name, n]) => `${name} ${n}`).join(', ')}, out of ${3 * (at + 1)}.`;
  $('fix').hidden = true;
  $('next').hidden = false;
  $('next').textContent = at + 1 === data.rounds.length ? 'Start again' : 'Next month';
  $('headline').focus({ preventScroll: true });
  $('game').scrollIntoView({ block: 'start' });
}

function next() {
  at = (at + 1) % data.rounds.length;
  if (!at) { for (const name in score) delete score[name]; $('tally').hidden = true; }
  deal();
  $('headline').focus({ preventScroll: true });
  $('game').scrollIntoView({ block: 'start' });
}

function slide() {
  const fixes = fixesAt(+$('fixes').value, TOP), methods = Object.keys(data.curve.methods);
  $('fixes-text').textContent = `${whole(fixes)} fixes a month`;
  $('fixes').setAttribute('aria-valuetext', $('fixes-text').textContent);
  $('bars').replaceChildren(...methods.flatMap(method => {
    const share = shareAt(data.curve, method, fixes), kind = method === 'Regression' ? 'best' : '', value = make('dd', kind), bar = make('i');
    const width = `${share * 85}%`;
    if (!still) bar.animate({ width: [widths[method] ?? '0%', width] }, { duration: 400, easing: 'cubic-bezier(.2,.8,.2,1)' });
    bar.style.width = widths[method] = width;
    value.append(bar, make('span', '', `${Math.round(share * 100)}%`));
    return [make('dt', kind, NAMES[method]), value];
  }));
}

try {
  [data, plain] = await Promise.all(['holes.json', 'plain.json'].map(async file => {
    const answer = await fetch(file);
    if (!answer.ok) throw new Error(`${file}: ${answer.status}`);
    return answer.json();
  }));
  $('queue').textContent = whole(data.queue);
  $('bars-note').textContent = `Share of the ${data.attacked} holes attacked from ${data.from} to ${data.to} that each ranking reached in time.`;
  $('fix').addEventListener('click', reveal);
  $('next').addEventListener('click', next);
  $('fixes').addEventListener('input', slide);
  $('team').addEventListener('submit', event => event.preventDefault());
  $('message').hidden = true; $('room').hidden = false;
  deal(); slide();
} catch (error) {
  $('message').textContent = 'The security holes could not be loaded. Please reload the page to try again.';
  console.error(error);
}
