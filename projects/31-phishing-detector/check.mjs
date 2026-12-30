// Runs the page's own checks on JSON from standard input, for run.py and the tests.
// {"messages": [{text, anchors}]} gives verdicts and {"hosts": [...]} gives the signs found in each address.
import { readFileSync } from 'node:fs';
import { check, judge } from '../../docs/phishing-check/engine.js';
import { MODEL } from '../../docs/phishing-check/model.js';

const { messages = [], hosts = [] } = JSON.parse(readFileSync(0, 'utf8'));
console.log(JSON.stringify({
  messages: messages.map(({ text, anchors }) => {
    const { verdict, wording, links } = judge(MODEL, text, anchors);
    return { verdict, total: wording.total, signs: links.flatMap(l => l.signs.map(s => s.id)) };
  }),
  hosts: hosts.map(host => check(`https://${host}/`)?.signs.map(s => s.id) ?? []),
}));
