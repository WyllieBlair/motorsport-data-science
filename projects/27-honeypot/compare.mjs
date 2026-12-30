// Reads lines typed at the pretend shell as JSON and prints what the page answers, for tests/test_honeypot.py.
import { readFileSync } from 'node:fs';
import { goals, LET_IN_AFTER, Shell } from '../../docs/honeypot/engine.js';

const page = name => JSON.parse(readFileSync(new URL(`../../docs/honeypot/${name}.json`, import.meta.url)));
const shell = new Shell(page('machine')), list = page('goals');
console.log(JSON.stringify({ letInAfter: LET_IN_AFTER,
  answers: JSON.parse(readFileSync(0)).map(line => [shell.answer(line), shell.folder, goals(line, list), shell.closed = false]) }));
