// Prepares the two laps drawn at the top of the motorsport homepage from the laps saved on this site.
// Run it again after changing docs/lap-comparison/ or the saved laps: node scripts/home_lap.mjs
import { readFileSync, writeFileSync } from 'node:fs';
import { compare } from '../docs/lap-comparison/engine.js';
import { readFeed, rebuild, shared } from '../docs/lap-comparison/openf1.js';

const SESSION = 11276, DRIVERS = [12, 3], EVERY = 8; // grid points between the ones drawn
const read = path => JSON.parse(readFileSync(new URL(path, import.meta.url), 'utf8'));
const table = name => {
  const { fields, rows } = read(`../docs/assets/saved/${name}-${SESSION}.json`);
  return rows.map(row => Object.fromEntries(fields.map((f, i) => [f, row[i]])));
};
const round = (v, digits) => +v.toFixed(digits);

const session = read('../docs/lap-comparison/circuits/index.json').find(s => s.key === SESSION);
const reference = read(`../docs/lap-comparison/circuits/${SESSION}.json`);
const drivers = table('drivers'), car = table('car_data'), place = table('location');
const [{ part, pair }] = shared(table('session_result'), table('laps'), ...DRIVERS);
const laps = pair.map(lap => {
  const mine = rows => rows.filter(r => r.driver_number === lap.number);
  const built = rebuild(readFeed(lap, mine(car), mine(place)), reference);
  return { ...built, name: drivers.find(d => d.driver_number === lap.number).name_acronym, lines: lap.lines };
});
const view = compare(...laps, laps[0].grid);
const kept = view.grid.map((_, i) => i).filter(i => i % EVERY === 0 || i === view.grid.length - 1 || view.worst.some(c => c.slowest === i));
const card = lap => ({
  name: lap.name, time: round(lap.lines[3], 3), sectors: [1, 2, 3].map(i => round(lap.lines[i] - lap.lines[i - 1], 3)),
  speed: kept.map(i => Math.round(3.6 * lap.speed[i])),
});
writeFileSync(new URL('templates/home-lap.json', import.meta.url), `${JSON.stringify({
  session: `${session.name} ${session.year}`, part, link: `lap-comparison/#${SESSION}-${DRIVERS.join('-')}`,
  km: kept.map(i => round(view.grid[i] / 1000, 3)), fast: card(view.fast), slow: card(view.slow),
  delta: kept.map(i => round(view.delta[i], 3)),
  corners: view.worst.map(c => ({ number: c.number, km: round(view.grid[c.slowest] / 1000, 3), lost: round(c.lost, 2) })),
})}\n`);
