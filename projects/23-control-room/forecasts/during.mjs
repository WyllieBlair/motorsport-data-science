// Forecasts one finished race at three points with both frozen versions of the control room.
// Called by forecast.py. Usage: node during.mjs <session key> <folder>

import { readFileSync, writeFileSync } from 'node:fs';
import { join } from 'node:path';
import { buildRace } from '../../../docs/pit-wall/engine.js';
import { isDry } from '../../../docs/control-room/engine.js';
import { forecasts, read, score } from '../live-race/races.mjs';

const [key, folder] = process.argv.slice(2), race = buildRace(read(`data/timing/${key}.json`));
const { year, circuit } = read('data/timing/races.json').find(r => r.session_key === Number(key));
if (!isDry(race)) { console.log(`${year} ${circuit} was not dry, so the control room has no forecast.`); process.exit(); }
const model = read('docs/control-room/model.json'), chances = read('data/timing/chances-now.json')[key];
const answer = JSON.parse(readFileSync(new URL('frozen/answer.json', import.meta.url)));
const versions = { Current: () => ({}), Joined: (_, lap) => ({ chances: chances[lap] ?? {}, answer }) };
const rows = Object.entries(versions).flatMap(([Version, more]) =>
  forecasts([{ year, circuit, key, race }], model, 1000, more).map(r => ({ Version, ...r })));
const file = join(folder, `${circuit.toLowerCase().replaceAll(' ', '-')}-during.csv`);
writeFileSync(file, [Object.keys(rows[0]).join(','), ...rows.map(r => Object.values(r).join(','))].join('\n') + '\n');
for (const name of Object.keys(versions)) console.log(name, score(rows.filter(r => r.Version === name)));
console.log(file);
