import { open, shift, tidy } from './seal.js';

const $ = id => document.getElementById(id), SAVE = 'larkspur-answers';
const FILES = ['stage-2.bin', 'stage-3.bin', 'stage-4.bin', 'stage-5.bin', 'finish.bin'];
const slots = [...document.querySelectorAll('.lock-list > li')];
let answers = [];

function make(tag, text, props = {}) {
  const el = Object.assign(document.createElement(tag), props);
  if (text) el.textContent = text;
  return el;
}

function link(name, href, size) {
  const kb = size / 1024;
  return make('a', `${name} (${kb < 1000 ? `${Math.max(1, Math.round(kb))} KB` : `${(kb / 1024).toFixed(1)} MB`})`, { href, download: name, className: 'button plain' });
}

const blob = file => link(file.name, URL.createObjectURL(new Blob([file.data])), file.data.byteLength);

// One hint at a time, so nobody reads the last one by accident.
function hintList(hints) {
  const box = make('div', '', { className: 'hint-box' }), list = make('ol'), more = make('button', '', { type: 'button', className: 'button plain' });
  let shown = 0;
  const label = () => { more.textContent = shown ? `Show hint ${shown + 1} of ${hints.length}` : `Stuck? Show a hint (${hints.length} available)`; };
  more.addEventListener('click', () => {
    list.append(make('li', hints[shown++]));
    if (shown === hints.length) more.remove(); else label();
  });
  label();
  box.append(list, more);
  return box;
}

function show(i, stage, links) {
  const slot = slots[i], body = slot.querySelector('.lock-body');
  slot.className = 'is-open';
  slot.querySelector('.lock-state').textContent = i === 5 ? 'Finished' : 'Open';
  slot.querySelector('h2').textContent = i === 5 ? stage.title : `${i + 1}. ${stage.title}`;
  const files = make('p', '', { className: 'lock-files' });
  files.append(...links);
  body.replaceChildren(...stage.story.map(text => make('p', text)), files);
  if (i === 5) return;
  const facts = make('dl');
  for (const [name, text] of [['What to enter', stage.submit], ['What helps', stage.tools]]) facts.append(make('dt', name), make('dd', text));
  const form = make('form', '', { autocomplete: 'off' }), label = make('label', `Answer to stage ${i + 1}`);
  const input = make('input', '', { type: 'text', name: 'answer', spellcheck: false, required: true, autocapitalize: 'off' });
  const button = make('button', 'Try it', { className: 'button' }), result = make('p', '', { className: 'lock-result' });
  result.setAttribute('role', 'status');
  label.append(input);
  form.append(label, button);
  body.append(facts, form, result, hintList(stage.hints));
  form.addEventListener('submit', async event => {
    event.preventDefault();
    button.disabled = true;
    result.textContent = 'Trying it…';
    try {
      const opened = await unlock(i, input.value);
      result.textContent = opened ? '' : "That doesn't open it.";
      if (opened) slots[i + 1].querySelector('h2').focus();
    } catch {
      result.textContent = "The next file didn't load. Check your connection and try again.";
    }
    button.disabled = false;
  });
}

function solved(i, answer) {
  slots[i].className = 'is-solved';
  slots[i].querySelector('.lock-state').textContent = 'Solved';
  slots[i].querySelector('form').replaceWith(make('p', `Your answer: ${answer}`, { className: 'lock-answer' }));
  slots[i].querySelector('.hint-box').remove();
}

async function unlock(i, typed) {
  const reply = await fetch(`files/${FILES[i]}`);
  if (!reply.ok) throw new Error(reply.status);
  const stage = await open(await reply.arrayBuffer(), typed);
  if (!stage) return false;
  answers[i] = tidy(typed);
  try { localStorage.setItem(SAVE, JSON.stringify(answers)); } catch { /* private window: progress just isn't kept */ }
  solved(i, answers[i]);
  show(i + 1, stage, stage.files.map(blob));
  $('progress-note').textContent = i === 4 ? 'All 5 stages solved.' : `${i + 1} of 5 stages solved.`;
  $('again').hidden = false;
  return true;
}

$('dial').addEventListener('input', () => {
  const by = Number($('dial').value), text = shift($('coded').dataset.text, -by);
  $('coded').textContent = text;
  $('dial-text').textContent = `Move back ${by} ${by === 1 ? 'letter' : 'letters'}`;
  $('warm-result').textContent = text.startsWith('flag{') ? "That's a flag. Every stage hides something like this, only much deeper." : '';
});

$('again').addEventListener('click', () => {
  try { localStorage.removeItem(SAVE); } catch { /* nothing was kept */ }
  location.reload();
});

let kept = [];
try { kept = JSON.parse(localStorage.getItem(SAVE)) ?? []; } catch { /* start fresh */ }
try {
  const first = await (await fetch('files/stage-1.json')).json(), size = Number(slots[0].dataset.size);
  show(0, first, [link('stage-1.pcap', 'files/stage-1.pcap', size)]);
  for (let i = 0; i < FILES.length && kept[i]; i++) if (!await unlock(i, kept[i])) break;
} catch {
  slots[0].querySelector('.lock-body').textContent = "The first stage didn't load. Refresh the page to try again.";
}
