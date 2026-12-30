// Checks the page's opener on a file sealed here with a made-up answer. Run with: node --test

import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { test } from 'node:test';
import { createCipheriv, pbkdf2Sync } from 'node:crypto';
import { open, shift, tidy } from '../../docs/ctf/seal.js';

function seal(answer, title, name, data) {
  const head = Buffer.from(JSON.stringify({ title, files: [[name, data.length]] })), size = Buffer.alloc(4);
  size.writeUInt32BE(head.length);
  const salt = Buffer.alloc(16, 7), iv = Buffer.alloc(12, 9), magic = Buffer.from('LKS1');
  const cipher = createCipheriv('aes-256-gcm', pbkdf2Sync(answer, salt, 600000, 32, 'sha256'), iv).setAAD(magic);
  return Buffer.concat([magic, salt, iv, cipher.update(Buffer.concat([size, head, data])), cipher.final(), cipher.getAuthTag()]);
}

test('only the right answer opens a file', async () => {
  const sealed = seal('made up', 'Example', 'a.txt', Buffer.from('hello'));
  const stage = await open(sealed, ' made up ');
  assert.equal(stage.title, 'Example');
  assert.equal(new TextDecoder().decode(stage.files[0].data), 'hello');
  assert.equal(await open(sealed, 'made uq'), null);
});

test('hexadecimal answers can be typed in any style, and flags are left alone', () => {
  const hex = '00112233445566778899aabbccddeeff';
  for (const typed of [hex, hex.toUpperCase(), `0x${hex}`, hex.replace(/(..)/g, '$1 '), hex.replace(/(..)(?=.)/g, '$1:')]) assert.equal(tidy(typed), hex);
  assert.equal(tidy(' flag{Aa_1} '), 'flag{Aa_1}');
});

test('the warm-up can be solved', () => {
  const page = readFileSync(new URL('../../docs/ctf/index.html', import.meta.url), 'utf8');
  assert.match(shift(page.match(/data-text="([^"]+)"/)[1], -3), /^flag\{/);
});
