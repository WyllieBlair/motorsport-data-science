// Prints the track and the car that the driver learns with, both taken from the page: the road as it is drawn, and the lap model's car with its starting set-up.
import { readFileSync } from 'node:fs';
import { SETUP, buildTrack, lapOf } from '../../../docs/race-engineer/engine.js';
import { surveyed } from '../../../docs/race-engineer/world.js';

const read = name => JSON.parse(readFileSync(new URL(`../../../docs/race-engineer/${name}.json`, import.meta.url), 'utf8'));
const circuit = read('circuit'), model = read('model'), { middle, low, high } = surveyed(circuit, read('survey')), track = buildTrack(circuit), { lap, air } = lapOf(model, track, SETUP, model.usual), { grip, power, traction, braking } = model.car;
console.log(JSON.stringify({ middle, low, high, slope: [...track.slope], flap: circuit.flap, start: circuit.start, lap, car: [grip, air.nose, air.tail, air.drag, air.open, power, traction, braking, circuit.density] }));
