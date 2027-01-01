// Lap times for many racing lines in the race engineer's own car. line.py starts this and sends it lines: a count, then that many lists of offsets in metres.
import { readFileSync, readSync, writeSync } from 'node:fs';
import { SETUP, buildTrack, lapOf } from '../../docs/race-engineer/engine.js';

const read = name => JSON.parse(readFileSync(new URL(`../../docs/race-engineer/${name}`, import.meta.url), 'utf8')), circuit = read('circuit.json'), model = read('model.json'), n = circuit.middle.length;
function fill(bytes) {
  for (let at = 0; at < bytes.length;) {
    try { const got = readSync(0, bytes, at, bytes.length - at); if (!got) process.exit(); at += got; } catch (e) { if (e.code !== 'EAGAIN') throw e; }
  }
  return bytes;
}
for (;;) {
  const count = fill(Buffer.alloc(4)).readInt32LE(0), lines = new Float64Array(new Uint8Array(fill(Buffer.alloc(8 * n * count))).buffer);
  const laps = Float64Array.from({ length: count }, (_, j) => lapOf(model, buildTrack({ ...circuit, line: Array.from(lines.subarray(j * n, j * n + n)) }), SETUP, model.usual).lap);
  writeSync(1, Buffer.from(laps.buffer));
}
