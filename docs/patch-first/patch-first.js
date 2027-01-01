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
  const seen = [item.exploit && { none: 'No exploit code seen', active: 'Signs of attacks already' }[item.exploit] || item.exploit && 'Exploit code is public',
    item.automatable && (item.automatable === 'yes' ? 'can be automated' : "can't be automated"),
    item.impact && (item.impact === 'total' ? 'gives full control' : 'gives partial control')].filter(Boolean).join(', ');
  facts.append(make('strong', '', `CVSS ${item.severity.toFixed(1)}`), make('span', '', `${item.cve}, ${item.days === 1 ? '1 day' : `${item.days} days`} old`));
  const record = make('details'), full = make('summary', '', 'Official record');
  record.append(full, make('p', '', item.text));
  label.append(box, make('b', '', item.name), facts, make('p', 'plainly', plain[item.cve] ?? ''));
  if (seen) label.append(make('p', 'seen', `${seen[0].toUpperCase()}${seen.slice(1)}.`));
  label.append(record);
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
    outcome.append(make('strong', '', item.attacked ? `Attacked. On the KEV list from ${day(item.attacked)}.` : 'Not on the KEV list that month.'));
    const places = make('dl', 'places');
    for (const m of data.players) { const one = make('div'); one.append(make('dt', '', NAMES[m]), make('dd', '', whole(item.places[m]))); places.append(one); }
    label.append(outcome, make('p', 'seen', `Place in the real queue of about ${whole(data.queue)}:`), places);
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
