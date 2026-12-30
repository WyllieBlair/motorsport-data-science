// Scores a message and checks its links. Nothing here opens, looks up or sends anything.
// words() and score() copy src/racelab/phishing.py, and a test compares the two.

const LINK = /(?:https?:\/\/|hxxps?:\/\/|www\.)[^\s<>"']+/gi;
const LEFT_OUT = new Set(('http https www com net org html htm php edu gov cgi asp nbsp font td tr br href img src re fw fwd cc bcc '
  + 'subject sent wrote mailto utf iso ascii mime charset plain pgp sha '
  + 'jose nazario monkey james john robert michael david william richard joseph thomas chris christopher charles daniel '
  + 'matthew anthony steven steve paul andrew andy joshua kenneth ken kevin brian george edward ron ronald tim timothy jason '
  + 'jeff jeffrey ryan gary eric stephen larry justin scott brandon ben benjamin samuel sam gregory greg patrick jack peter '
  + 'henry adam nathan mike dave jim joe bob tom dan matt alex martin simon mary patricia jennifer linda elizabeth barbara '
  + 'susan jessica sarah karen lisa nancy betty sandra ashley emily kim donna michelle carol amanda melissa deborah stephanie '
  + 'rebecca laura helen anna maria jane julie robin kate vince kaminski').split(' '));

export function words(text) {
  text = text.split(/-{2,} ?(?:original message|forwarded by)/i)[0];
  text = text.split('\n').filter(line => !/^[ \t]*>/.test(line)).join('\n');
  text = text.replace(LINK, ' ').replace(/\S+@\S+/g, ' ').toLowerCase().replace(/[’']/g, '');
  return (text.match(/[a-z]{3,20}/g) ?? []).filter(w => !LEFT_OUT.has(w));
}

/** The message's score, and how much each word it knows added or took away. */
export function score(model, text) {
  const known = [...new Set(words(text))].filter(w => Object.hasOwn(model.weights, w));
  const share = 1 / Math.sqrt(Math.max(known.length, 1));
  const reasons = known.map(word => ({ word, points: model.weights[word] * share })).sort((a, b) => b.points - a.points);
  return { total: model.start + reasons.reduce((sum, r) => sum + r.points, 0), reasons };
}

// Endings such as .com.au, where the name that was bought is one step further left.
const SECOND = new Set('co com org net gov edu ac or ne go gob gouv nom web in id'.split(' '));
export function split(host) {
  const parts = host.replace(/^www\./, '').split('.');
  const size = parts.length > 2 && SECOND.has(parts.at(-2)) && parts.at(-1).length === 2 ? 3 : 2;
  return { owner: parts.slice(-size).join('.'), name: parts.slice(-size)[0], before: parts.slice(0, -size) };
}

// Names often copied in phishing, with the other addresses each company really uses.
const BRANDS = {
  paypal: ['paypalobjects.com', 'paypal-communication.com'], microsoft: ['microsoftonline.com', 'microsoftonline-p.com', 'microsoftstore.com'],
  outlook: [], office365: [], onedrive: [], sharepoint: [], netflix: [], amazon: ['amazonaws.com', 'amazonses.com', 'amazonpay.com', 'amazontrust.com'],
  apple: [], icloud: ['icloud-content.com'], google: ['googleapis.com', 'googleusercontent.com', 'googleblog.com', 'googlegroups.com'], facebook: ['facebookmail.com'],
  instagram: [], whatsapp: [], linkedin: [], dropbox: ['dropboxusercontent.com'], docusign: [], adobe: ['adobelogin.com'], coinbase: [], binance: [], metamask: [],
  americanexpress: [], wellsfargo: [], barclays: [], santander: [], citibank: [], hsbc: [], commbank: [], westpac: ['westpacgroup.com.au'], nab: [],
  auspost: [], mygov: [], fedex: [], dhl: [], ups: [], usps: [], steam: ['steampowered.com', 'steamcommunity.com', 'steamstatic.com'], spotify: ['scdn.co'],
};
const SHORTENERS = new Set('bit.ly tinyurl.com t.co goo.gl ow.ly is.gd buff.ly cutt.ly rebrand.ly rb.gy t.ly shorturl.at tiny.cc s.id qr.ae lnkd.in'.split(' '));
// Services where anyone can put up a page in minutes. Plenty of honest pages live there too.
const FREE = ['weebly.com', 'wixsite.com', 'web.app', 'firebaseapp.com', 'pages.dev', 'workers.dev', 'r2.dev', 'netlify.app', 'vercel.app', 'blogspot.com',
  'godaddysites.com', 'github.io', 'glitch.me', 'webflow.io', 'square.site', 'ipfs.io', 'dweb.link', 'repl.co', 'surge.sh', '000webhostapp.com', 'sites.google.com', 'forms.gle'];
const plain = text => text.replace(/rn/g, 'm').replace(/vv/g, 'w').replace(/[015347@$]/g, c => ({ 0: 'o', 1: 'l', 5: 's', 3: 'e', 4: 'a', 7: 't', '@': 'a', $: 's' })[c]);

/** The company a link's address borrows the name of, if it isn't that company's own address. */
function borrowed(host) {
  const { owner, name } = split(host), ownerWords = new Set(host.split(/[.-]/));
  if (Object.keys(BRANDS).some(b => name === b || BRANDS[b].includes(owner))) return null;
  for (const brand of Object.keys(BRANDS)) {
    if (ownerWords.has(brand) || (brand.length > 5 && host.includes(brand))) return { brand, disguised: false };
    if (brand.length > 4 && [...ownerWords].some(w => w !== brand && plain(w) === plain(brand))) return { brand, disguised: true };
  }
  return null;
}

/** An address that can be read but not opened by accident. */
export const broken = text => text.replace(/^http/i, 'hxxp').replaceAll('.', '[.]');

/** Everything worth knowing about one address, from its text alone. Strong signs are rare in honest links. */
export function check(address, shown = '') {
  let url;
  try { url = new URL(address.replace(/^hxxp/i, 'http').replace(/\[\.\]|\(\.\)/g, '.').replace(/^(?!https?:)/i, 'http://').replace(/[).,;:!?\]]+$/, '')); } catch { return null; }
  const host = url.hostname.replace(/\.$/, ''), signs = [], { owner, before } = split(host);
  const add = (id, strong, text) => signs.push({ id, strong, text });
  const number = /^[\d.]+$/.test(host) || host.startsWith('['), name = !number && borrowed(host);
  if (number) add('number', true, 'It goes to a bare number instead of a name. Real companies almost never do this.');
  if (url.username) add('at', true, `Everything before the @ is decoration. The link really goes to ${broken(host)}.`);
  if (host.split('.').some(p => p.startsWith('xn--'))) add('letters', true, 'It uses letters from another alphabet, which can look just like ordinary ones.');
  if (name) add('brand', true, name.disguised ? `It is spelled to look like "${name.brand}", but isn't.` : `It uses the name "${name.brand}", but the address belongs to ${broken(owner)}.`);
  const said = shown.trim().match(/^(?:https?:\/\/)?((?:[a-z\d-]+\.)+[a-z]{2,})(?:[/?#]|$)/i);
  if (said && split(said[1].toLowerCase()).owner !== owner) add('mismatch', false, `The message shows ${broken(said[1].toLowerCase())}, but the link goes to ${broken(owner)}. Newsletters do this to count clicks, and so do phishers.`);
  if (SHORTENERS.has(owner)) add('short', false, 'It is a shortened link, so you can\'t see where it ends up.');
  if (FREE.some(f => host === f || host.endsWith(`.${f}`))) add('free', false, 'It is on a free service where anyone can put up a page.');
  if (before.length > 2) add('deep', false, `It has a long string of names in front. The part that matters is ${broken(owner)}.`);
  if (url.protocol === 'http:' && /^h/i.test(address)) add('open', false, 'It isn\'t encrypted (http, not https).');
  return { host, owner: number ? host : owner, signs };
}

/** Links typed in the text, plus any hidden behind words when the message was pasted with its formatting. */
export function links(text, anchors = []) {
  const found = new Map();
  for (const { href, text: shown } of anchors) if (/^https?:/i.test(href)) found.set(href, check(href, shown));
  for (const address of text.match(LINK) ?? []) if (![...found.keys()].some(k => k.startsWith(address.replace(/[).,;:!?\]]+$/, '')))) found.set(address, check(address));
  return [...found.values()].filter(Boolean);
}

/** alarm, careful, clear or short. The wording sets the alarm. A strong sign in a link is enough for careful. */
export function judge(model, text, anchors = []) {
  const wording = score(model, text), found = links(text, anchors);
  const strong = found.some(l => l.signs.some(s => s.strong)), enough = wording.reasons.length >= model.least;
  const verdict = enough && wording.total > model.alarm ? 'alarm' : strong || (enough && wording.total > model.careful) ? 'careful' : enough ? 'clear' : 'short';
  return { verdict, wording, links: found, strong };
}
