// Runs the page's checks on messages from standard input, for tests/test_intrusion.py.
import { readFileSync } from 'node:fs';
import { detect } from '../../docs/fool-the-car/engine.js';
const { messages, learned } = JSON.parse(readFileSync(0, 'utf8'));
console.log(JSON.stringify(detect(messages.map(([time, id, data]) => ({ time, id, data: Uint8Array.from(data) })), learned)));
