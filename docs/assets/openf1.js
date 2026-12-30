// Loads races from OpenF1 for the interactive pages, within its limit of three requests a second.
import { buildRace } from '../pit-wall/engine.js';

const API = 'https://api.openf1.org/v1/', SPACING = 350;
const wait = ms => new Promise(done => setTimeout(done, ms));
const sessions = {}, races = {};
let free = 0;

export async function get(path) {
  for (let attempt = 0; ; attempt++) {
    const start = Math.max(Date.now(), free);
    free = start + SPACING;
    await wait(start - Date.now());
    const response = await fetch(API + path);
    if (response.ok) return response.json();
    if (response.status !== 429 || attempt === 3) throw new Error(`OpenF1 answered ${response.status}`);
    await wait(4000 * (attempt + 1));
  }
}

export async function listRaces(year) {
  const all = sessions[year] ??= await get(`sessions?year=${year}&session_name=Race`);
  return all.filter(s => !s.is_cancelled && Date.parse(s.date_end) < Date.now());
}

export async function loadRace(key) {
  if (races[key]) return races[key];
  const [laps, stints, drivers, pits, messages] = await Promise.all(
    ['laps', 'stints', 'drivers', 'pit', 'race_control'].map(e => get(`${e}?session_key=${key}`)));
  return races[key] = buildRace({ laps, stints, drivers, pits, messages });
}

export const CLOSED = 'The data could not be loaded. OpenF1 is closed to free users while an F1 session is running, so it may work later.';
export const fullName = car => (car?.full ?? car?.name ?? '').replace(/\p{Lu}{2,}/gu, w => w[0] + w.slice(1).toLowerCase());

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
