// The honeypot's pretend shell, copied from projects/27-honeypot/decoy_shell.py. A test compares the two.
export const LET_IN_AFTER = 3;
const MAX_LINE = 4096, MAX_PARTS = 40, MAX_MADE = 20, MAX_FILE = 2000;

export function split(line) {
  const parts = [];
  let word = '', quote = '', joiner = ';', i = 0;
  while (i < line.length) {
    let c = line[i];
    const two = line.slice(i, i + 2);
    if (quote) quote = c === quote ? '' : quote;
    else if (c === '\\') { word += c; i++; c = line[i] ?? ''; }
    else if (c === "'" || c === '"') quote = c;
    else if (two === '&&' || two === '||' || ';|\n'.includes(c) || (c === '&' && line[i - 1] !== '>' && line[i + 1] !== '>')) {
      parts.push([joiner, word.trim()]);
      joiner = two === '&&' || two === '||' ? two : c === '|' ? '|' : ';';
      word = '';
      i += joiner.length;
      continue;
    }
    word += c;
    i++;
  }
  parts.push([joiner, word.trim()]);
  return parts.filter(p => p[1]).slice(0, MAX_PARTS);
}

const words = command => (command.match(/(?:[^\s"']|"[^"]*"?|'[^']*'?)+/g) ?? []).map(w => w.replace(/(["'])([^]*?)(\1|$)/g, '$2'));

const unescape = text => text.replace(/\\(?:x([0-9a-fA-F]{1,2})|0?([0-7]{1,3})|([ntr\\]))/g, (_, hex, octal, letter) =>
  hex ? String.fromCharCode(parseInt(hex, 16)) : octal ? String.fromCharCode(parseInt(octal, 8) & 255) : { n: '\n', t: '\t', r: '\r', '\\': '\\' }[letter]);

const lines = text => text.match(/[^\n]*\n|[^\n]+$/g) ?? [];

const parent = name => name.slice(0, name.lastIndexOf('/')) || '/';

export class Shell {
  constructor(machine) { this.machine = machine; this.folder = '/root'; this.closed = false; this.files = new Map(Object.entries(machine.files)); this.folders = new Map(Object.entries(machine.folders)); this.room = this.files.size + this.folders.size + MAX_MADE; }

  get prompt() { return `root@${this.machine.host}:${this.folder === '/root' ? '~' : this.folder}# `; }

  path(name) {
    name = name.replace(/^~/, '/root');
    const steps = [];
    for (const step of (name.startsWith('/') ? name : `${this.folder}/${name}`).split('/')) {
      if (step === '..') steps.pop();
      else if (step && step !== '.') steps.push(step);
    }
    return '/' + steps.join('/');
  }

  answer(line) {
    let shown = '', last = '', worked = true;
    line = line.slice(0, MAX_LINE).replace(/\$\(which (\w+)\)|`which (\w+)`/g, (_, a, b) => `/usr/bin/${a ?? b}`);
    for (const [joiner, command] of split(line)) {
      if (this.closed) break;
      if ((joiner === '&&' && !worked) || (joiner === '||' && worked)) continue;
      if (joiner === '|') { const [bare, targets] = this.sent(command); last = this.save(targets, this.filter(bare, last))[0]; }
      else { shown += last; [last, worked] = this.one(command); }
    }
    return shown + last;
  }

  hasRoom() { return this.files.size + this.folders.size < this.room; }

  sent(command) {
    const targets = [];
    return [command.replace(/"[^"]*"|'[^']*'|([\d&])?(>>?)\s*("[^"]*"|'[^']*'|[^\s"'<>]*)/g, (all, from, arrow, file) => {
      if (!arrow) return all;
      if (from !== '2' && file && !file.startsWith('&')) targets.push([file.replace(/^["']+|["']+$/g, ''), arrow === '>>']);
      return ' ';
    }), targets];
  }

  save(targets, text) {
    for (const [typed, more] of targets) {
      const name = this.path(typed), folder = parent(name);
      if (this.folders.has(name) || !this.folders.has(folder)) {
        return [`-bash: ${typed}: ${this.folders.has(name) ? 'Is a directory' : 'No such file or directory'}\n`, false];
      }
      if (folder !== '/dev' && (this.files.has(name) || this.hasRoom())) this.files.set(name, ((more ? this.files.get(name) ?? '' : '') + text).slice(0, MAX_FILE));
    }
    return [targets.length ? '' : text, true];
  }

  inside(folder) {
    const made = [...this.files.keys(), ...this.folders.keys()].filter(x => x !== '/' && parent(x) === folder).map(x => x.slice(x.lastIndexOf('/') + 1));
    return [...new Set([...this.folders.get(folder).split(' ').filter(Boolean), ...made])].sort();
  }

  filter(command, text) {
    const [name = '', ...rest] = words(command), all = lines(text), plain = rest.filter(w => !w.startsWith('-'));
    if (name === 'grep' || name === 'egrep') {
      const wanted = (plain[0] ?? '').toLowerCase(), hits = all.filter(x => x.toLowerCase().includes(wanted) !== rest.includes('-v'));
      return rest.includes('-c') ? `${hits.length}\n` : hits.join('');
    }
    if (name === 'wc') {
      const counts = [all.length, (text.match(/\S+/g) ?? []).length, text.length];
      return rest.includes('-l') ? `${all.length}\n` : counts.map(n => String(n).padStart(7)).join(' ') + '\n';
    }
    if (name === 'head' || name === 'tail') {
      const count = rest.join(' ').match(/\d+/), n = count ? Math.min(+count[0].slice(0, 4), 1000) : 10;
      return (name === 'head' ? all.slice(0, n) : n ? all.slice(-n) : []).join('');
    }
    if (['sh', 'bash', 'tee', 'xargs', 'passwd', 'chpasswd', 'base64'].includes(name)) return '';
    const picked = name === 'awk' && (plain[0] ?? '').match(/^\{\s*print\s+([$\d, ]+);?\s*\}$/);
    if (!picked) return text;
    const columns = [...picked[1].matchAll(/\$(\d+)/g)].map(m => +m[1].slice(0, 3));
    return all.map(row => { const cells = [row.replace(/^\n+|\n+$/g, ''), ...row.match(/\S+/g) ?? []]; return columns.map(n => cells[n] ?? '').join(' ') + '\n'; }).join('');
  }

  one(command) {
    const [bare, targets] = this.sent(command);
    let args = words(bare).filter(w => !w.startsWith('<'));
    while (args.length && /^\w+=/.test(args[0])) args.shift();
    if (['sudo', 'busybox', 'nohup', 'exec'].includes(args[0]) && args.length > 1) args = args.slice(1);
    if (!args.length) return this.save(targets, '');
    const [text, worked] = this.reply(args[0].split('/').pop() || args[0], args[0], args.slice(1), args.slice(1).filter(w => !w.startsWith('-')));
    const [shown, saved] = this.save(targets, text);
    return [shown, worked && saved];
  }

  reply(name, typed, rest, plain) {
    const { files, programs, uname, fixed, quiet, fetch } = this.machine;
    const has = (list, key) => Object.hasOwn(list, key);
    if (name === 'exit' || name === 'logout') { this.closed = true; return ['', true]; }
    if (quiet.includes(name)) return ['', true];
    if (name === 'echo') {
      const flags = /^-[neE]+$/.test(rest[0] ?? '') ? rest[0] : '', text = (flags ? rest.slice(1) : rest).join(' ');
      return [(flags.includes('e') ? unescape(text) : text) + (flags.includes('n') ? '' : '\n'), true];
    }
    if (name === 'uname') {
      let letters = rest.filter(w => /^-[a-z]+$/.test(w)).map(w => w.slice(1)).join('') || 's';
      if (letters.includes('a')) letters = 'snrvmpio';
      return [[...'snrvmpio'].filter(x => letters.includes(x)).map(x => uname[x]).join(' ') + '\n', true];
    }
    if (name === 'whoami') return ['root\n', true];
    if (name === 'pwd') return [this.folder + '\n', true];
    if (name === 'cd') {
      const target = this.path(plain[0] ?? '~');
      if (!this.folders.has(target)) return [`-bash: cd: ${plain[0]}: No such file or directory\n`, false];
      this.folder = target;
      return ['', true];
    }
    if (name === 'mkdir') {
      for (const target of plain.map(w => this.path(w))) {
        if (this.hasRoom() && this.folders.has(parent(target)) && !this.files.has(target) && !this.folders.has(target)) this.folders.set(target, '');
      }
      return ['', true];
    }
    if (name === 'rm') {
      for (const target of plain.map(w => this.path(w))) {
        for (const made of [...this.files.keys()]) if ((made === target || made.startsWith(target + '/')) && !has(files, made)) this.files.delete(made);
      }
      return ['', true];
    }
    if (name === 'ls') {
      const target = this.path(plain[0] ?? '.');
      if (this.files.has(target) || programs.includes(target)) {
        return [`${rest.some(w => w.startsWith('-') && w.includes('l')) ? '-rwxr-xr-x 1 root root 136K Apr  5  2024 ' : ''}${plain[0]}\n`, true];
      }
      if (!this.folders.has(target)) return [`ls: cannot access '${plain[0]}': No such file or directory\n`, false];
      const all = rest.some(w => /^-[a-zA-Z]*[aA]/.test(w));
      return [this.inside(target).filter(x => all || !x.startsWith('.')).map(x => x + '\n').join(''), true];
    }
    if (['cat', 'head', 'tail', 'more', 'less'].includes(name)) {
      const names = plain.filter(w => !/^\d+$/.test(w)), found = w => this.files.has(this.path(w));
      return [names.map(w => found(w) ? this.files.get(this.path(w)) : `${name}: ${w}: No such file or directory\n`).join(''), names.every(found)];
    }
    if (['which', 'type', 'command'].includes(name)) {
      return [plain.filter(w => programs.includes(`/usr/bin/${w}`)).map(w => `/usr/bin/${w}\n`).join(''), true];
    }
    if (name === 'crontab') return rest.includes('-l') ? ['no crontab for root\n', false] : ['', true];
    if (name === 'free' && rest.includes('-m')) return [fixed['free -m'], true];
    if (fetch.includes(name)) {
      const place = (plain[0] ?? '').replace(/^\w+:\/\//, '').split('/')[0];
      if (!place) return [`${name}: missing URL\n`, false];
      if (/^[0-9.:]+$/.test(place)) {
        return [name === 'curl' ? `curl: (28) Failed to connect to ${place}: Connection timed out\n` : `${name}: can't connect to remote host (${place}): Connection timed out\n`, false];
      }
      return [name === 'curl' ? `curl: (6) Could not resolve host: ${place}\n` : `${name}: unable to resolve host address '${place}'\n`, false];
    }
    if (name === 'passwd' || name === 'chpasswd') return [`${name}: password updated successfully\n`, true];
    if (has(fixed, name)) return [fixed[name], true];
    return [`-bash: ${typed}: ${typed.includes('/') ? 'No such file or directory' : 'command not found'}\n`, false];
  }
}

export const goals = (command, list) => list.filter(goal => new RegExp(goal.signs.join('|')).test(command)).map(goal => goal.name);
