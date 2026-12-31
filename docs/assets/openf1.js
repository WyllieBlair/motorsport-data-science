// Loads races from OpenF1 for the interactive pages, within its limit of three requests a second.
// While OpenF1 is closed, a race kept on this site (scripts/fetch_saved_race.py) takes its place.
import { buildRace } from '../pit-wall/engine.js';

const API = 'https://api.openf1.org/v1/', SPACING = 350, FILES = new URL('saved/', import.meta.url);
const wait = ms => new Promise(done => setTimeout(done, ms));
const sessions = {}, races = {};
let free = 0, notice;

async function live(path, missing) {
  for (let attempt = 0; ; attempt++) {
    const start = Math.max(Date.now(), free);
    free = start + SPACING;
    await wait(start - Date.now());
    const response = await fetch(API + path);
    if (response.ok) return response.json();
    if (response.status === 404 && missing) return missing;
    if (response.status !== 429 || attempt === 3) throw new Error(`OpenF1 answered ${response.status}`);
    await wait(4000 * (attempt + 1));
  }
}

// The same rows from the saved files, picked by the fields in the query. Dates are left out: each file
// already holds only the part that the pages ask for.
async function fromFile(path) {
  const [endpoint, query] = path.split('?'), { session_key: key, ...rest } = Object.fromEntries(new URLSearchParams(query));
  const response = await fetch(new URL(`${endpoint}${key ? `-${key}` : ''}.json`, FILES));
  if (!response.ok) throw new Error('That is not saved');
  const { fields, rows } = await response.json(), wanted = Object.entries(rest).filter(([k]) => fields.includes(k));
  const found = rows.map(row => Object.fromEntries(fields.map((k, i) => [k, row[i]]))).filter(r => wanted.every(([k, v]) => String(r[k]) === v));
  return Object.assign(found, { saved: true });
}

function tell(using, what) {
  if (!notice) {
    if (!using) return;
    notice = make('p', 'saved-note');
    notice.setAttribute('role', 'status');
    document.querySelector('main .title').append(notice);
  }
  notice.hidden = !using;
  if (using) notice.textContent = `Live timing isn't available right now, most often because an F1 session is running. This page is using ${what} instead.`;
}

// `missing` is what to return when OpenF1 has nothing recorded, and `what` names the saved data.
export async function get(path, { missing, what = 'a saved race, Yas Marina 2026,' } = {}) {
  try {
    const rows = await live(path, missing);
    tell(false);
    return rows;
  } catch (error) {
    const rows = await fromFile(path).catch(() => { throw error; });
    tell(true, what);
    return rows;
  }
}

export async function listRaces(year) {
  let all = sessions[year] ?? await get(`sessions?year=${year}&session_name=Race`);
  if (!all.saved) sessions[year] = all;
  else if (!all.length) all = await fromFile('sessions'); // the saved race is from another season
  return all.filter(s => !s.is_cancelled && Date.parse(s.date_end) < Date.now());
}

export async function loadRace(key) {
  if (races[key]) return races[key];
  const [laps, stints, drivers, pits, messages] = await Promise.all(
    ['laps', 'stints', 'drivers', 'pit', 'race_control'].map(e => get(`${e}?session_key=${key}`)));
  return races[key] = buildRace({ laps, stints, drivers, pits, messages });
}

export const CLOSED = 'The data could not be loaded. OpenF1 is closed to free users while an F1 session is running, so it may work later. Reload the page to use a saved race.';
export const fullName = car => (car?.full ?? car?.name ?? '').replace(/\p{Lu}{2,}/gu, w => w[0] + w.slice(1).toLowerCase());
// The surname, which the source writes in capitals: "Max VERSTAPPEN" gives Verstappen.
export const surname = car => fullName({ full: car?.full?.match(/\p{Lu}{2,}.*/u)?.[0] ?? car?.name });

// Small helpers for building pages without markup in strings.
export const make = (tag, cls, text) => {
  const e = document.createElement(tag);
  if (cls) e.className = cls;
  if (text !== undefined) e.textContent = text;
  return e;
};
export const option = (value, text) => { const o = make('option', '', text); o.value = value; return o; };

// Clears an SVG, keeping its title, and returns its width and a function that adds shapes.
export function canvas(svg, height) {
  const width = svg.clientWidth || 600;
  svg.setAttribute('viewBox', `0 0 ${width} ${height}`);
  svg.replaceChildren(svg.querySelector('title'));
  const add = (tag, attrs, text) => {
    const e = document.createElementNS('http://www.w3.org/2000/svg', tag);
    for (const [k, v] of Object.entries(attrs)) e.setAttribute(k, v);
    if (text !== undefined) e.textContent = text;
    svg.append(e);
    return e;
  };
  return { width, add };
}
