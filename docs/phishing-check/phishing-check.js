import { broken, judge } from './engine.js';
import { MODEL } from './model.js';

const $ = id => document.getElementById(id);
const EXAMPLES = {
  'A fake account warning': 'Important: verify your account\n\nDear customer,\n\nWe noticed unusual activity and your account will be suspended within 24 hours. Kindly click below to confirm your password and payment details.\n\nhttps://microsoft.account-check.example/login\n\nRegards,\nSecurity Department',
  'A real password reset (it gets this wrong)': 'Reset your password\n\nHi Sam,\n\nWe received a request to reset the password for your library account. Click the link below to continue. If you did not ask for this, you can ignore this email.\n\nhttps://www.citylibrary.example/reset\n\nCity Library',
  'A friend making plans': 'Saturday\n\nHey, are you still coming to the track on Saturday? I think we should leave about seven, because the traffic was awful last time. Bring your helmet and I will sort out lunch.\n\nSee you then',
  'A casual note with a bad link': 'Photos from the weekend\n\nHey, it was great to see everyone at the barbecue. I finally put the photos up, and the one of you and the dog is the best thing I have seen all year. Have a look when you get home:\n\nhttp://192.0.2.44/photos',
};
const VERDICTS = {
  alarm: ['This reads like phishing', 'The wording is much closer to phishing than to everyday mail. Genuine account notices can read this way too, so check before you decide.',
    'Don\'t use its links, attachments or phone numbers. If it might be real, open the company\'s site or app yourself, the way you usually do, and look there.'],
  careful: ['Be careful with this one', '', 'Ask the sender in a way you already trust, such as a number you have used before, and leave the links alone until you have.'],
  clear: ['Nothing stood out', 'The wording is close to everyday mail and no link has a strong warning sign. That doesn\'t prove it is safe.',
    'Still stop if it asks for money, gift cards, a password or a code. Careful scams read like normal messages.'],
  short: ['Too short to judge', 'There aren\'t enough words here that the model knows, so it won\'t guess from the wording. It reads English only.',
    'If you weren\'t expecting it, check with the sender in a way you already trust.'],
};
let anchors = [];

function make(tag, name, text) {
  const e = document.createElement(tag);
  if (name) e.className = name;
  if (text !== undefined) e.textContent = text;
  return e;
}

function mark(text, reasons) {
  const points = new Map(reasons.map(r => [r.word, r.points])), out = document.createDocumentFragment(), least = .15;
  for (const piece of text.split(/((?:https?:\/\/|hxxps?:\/\/|www\.)[^\s<>"']+|\S+@\S+)/gi)) {
    if (/^(?:https?:|hxxps?:|www\.)|@/i.test(piece)) { out.append(broken(piece)); continue; }
    for (const bit of piece.split(/([a-z][a-z'’]*)/gi)) {
      const p = points.get(bit.toLowerCase().replace(/['’]/g, '')) ?? 0;
      out.append(Math.abs(p) < least ? bit : make('mark', p > 0 ? 'hot' : 'cool', bit));
    }
  }
  $('marked').replaceChildren(out);
}

function bars(id, list, most) {
  $(id).replaceChildren(...list.map(({ word, points }) => {
    const item = make('li'), bar = make('i');
    bar.style.width = `${Math.max(3, 100 * Math.abs(points) / most)}%`;
    item.append(make('span', '', word), bar);
    return item;
  }));
  if (!list.length) $(id).append(make('li', '', 'None'));
}

function show(move) {
  const text = $('message').value;
  if (!text.trim()) { $('result').hidden = true; $('message').focus(); return; }
  const kept = anchors.filter(a => text.includes(a.text.trim()) || !a.text.trim());
  const { verdict, wording, links, strong } = judge(MODEL, text, kept);
  const [headline, meaning, advice] = VERDICTS[verdict];
  $('result').className = `panel ${verdict}`;
  $('headline').textContent = headline;
  $('meaning').textContent = meaning || (strong && wording.total <= MODEL.careful ? 'The wording is ordinary, but a link has a strong warning sign.'
    : strong ? 'Some of the wording is common in phishing, and a link has a strong warning sign.' : 'Some of the wording is common in phishing, but not enough to be sure.');
  $('advice').textContent = advice;

  const LOW = -12, HIGH = 12, at = v => 100 * (Math.min(Math.max(v, LOW), HIGH) - LOW) / (HIGH - LOW), [calm, wary, loud] = document.querySelectorAll('.zone');
  $('scale').hidden = $('scale-words').hidden = verdict === 'short';
  calm.style.width = `${at(MODEL.careful)}%`; wary.style.width = `${at(MODEL.alarm) - at(MODEL.careful)}%`; loud.style.width = `${100 - at(MODEL.alarm)}%`;
  $('marker').style.left = `${at(wording.total)}%`;
  $('scale').setAttribute('aria-label', `The wording is in the ${wording.total > MODEL.alarm ? 'phishing' : wording.total > MODEL.careful ? 'unsure' : 'everyday'} part of the scale`);

  $('links-title').textContent = links.length === 1 ? 'The link' : 'The links';
  $('found-links').replaceChildren(...links.slice(0, 20).map(({ host, signs }) => {
    const item = make('li');
    item.append(make('code', '', broken(host)));
    if (signs.length) { const list = make('ul'); list.append(...signs.map(s => make('li', '', s.text))); item.append(list); } else item.append(' No warning sign in the address itself.');
    return item;
  }));
  if (!links.length) $('found-links').append(make('li', '', 'None found. Buttons in the original message can hide links that don\'t copy across.'));
  if (links.length > 20) $('found-links').append(make('li', '', `And ${links.length - 20} more.`));

  const { reasons } = wording, most = Math.max(...reasons.map(r => Math.abs(r.points)), .01);
  bars('towards', reasons.filter(r => r.points > 0).slice(0, 6), most);
  bars('away', reasons.filter(r => r.points < 0).slice(-6).reverse(), most);
  mark(text, reasons);
  $('result').hidden = false;
  if (move) { $('headline').focus({ preventScroll: true }); $('result').scrollIntoView({ block: 'start' }); }
}

// A formatted message hides link addresses behind its words. A parsed document is inert: it loads and runs nothing.
$('message').addEventListener('paste', event => {
  const html = event.clipboardData?.getData('text/html');
  if (!html) return;
  anchors = [...anchors, ...[...new DOMParser().parseFromString(html, 'text/html').querySelectorAll('a[href]')]
    .map(a => ({ href: a.getAttribute('href'), text: a.textContent }))].slice(-200);
});
$('message').addEventListener('input', () => { if (!$('message').value) anchors = []; });
$('check').addEventListener('click', () => show(true));
$('clear').addEventListener('click', () => { anchors = []; $('message').value = ''; show(); });
for (const [name, text] of Object.entries(EXAMPLES)) {
  const button = make('button', '', name);
  button.type = 'button';
  button.addEventListener('click', () => { anchors = []; $('message').value = text; show(true); });
  $('examples').append(button);
}
