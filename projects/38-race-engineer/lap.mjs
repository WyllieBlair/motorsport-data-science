// Prints the speed (km/h) of the starting set-up at each point of the track, in air of the density given.
import { readFileSync } from 'node:fs';
import { SETUP, buildTrack, lapOf } from '../../docs/race-engineer/engine.js';

const read = name => JSON.parse(readFileSync(new URL(`../../docs/race-engineer/${name}.json`, import.meta.url), 'utf8'));
const model = read('model'), track = { ...buildTrack(read('circuit')), density: +process.argv[2] };
console.log(JSON.stringify(Array.from(lapOf(model, track, SETUP, model.usual).speed, v => +(3.6 * v).toFixed(1))));
