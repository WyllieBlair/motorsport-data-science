// Opens the sealed stage files. The key comes from the previous answer, so this code can be public.

const MAGIC = 'LKS1', ROUNDS = 600000;

// Answers are flags, kept as typed, or hexadecimal, where spaces, capitals and 0x don't matter.
export function tidy(answer) {
  const text = answer.trim(), hex = text.replace(/^0x/i, '').replace(/[\s:]/g, '').toLowerCase();
  return /^[0-9a-f]{32,}$/.test(hex) ? hex : text;
}

// Layout: magic 4 | salt 16 | iv 12 | AES-256-GCM of (length 4 | description | files).
// Returns null when the answer is wrong: only the right one passes the cipher's own check.
export async function open(sealed, answer) {
  const bytes = new Uint8Array(sealed), magic = bytes.slice(0, 4);
  if (new TextDecoder().decode(magic) !== MAGIC) throw new Error('This is not a stage file.');
  const secret = await crypto.subtle.importKey('raw', new TextEncoder().encode(tidy(answer)), 'PBKDF2', false, ['deriveKey']);
  const key = await crypto.subtle.deriveKey({ name: 'PBKDF2', hash: 'SHA-256', salt: bytes.slice(4, 20), iterations: ROUNDS },
    secret, { name: 'AES-GCM', length: 256 }, false, ['decrypt']);
  let body;
  try {
    body = await crypto.subtle.decrypt({ name: 'AES-GCM', iv: bytes.slice(20, 32), additionalData: magic }, key, bytes.slice(32));
  } catch {
    return null;
  }
  const size = new DataView(body).getUint32(0), stage = JSON.parse(new TextDecoder().decode(body.slice(4, 4 + size)));
  let at = 4 + size;
  stage.files = stage.files.map(([name, length]) => ({ name, data: body.slice(at, at += length) }));
  return stage;
}

// The warm-up: move each letter by the same number of places.
export const shift = (text, by) => text.replace(/[a-z]/g, c => String.fromCharCode((c.charCodeAt(0) - 97 + by + 26) % 26 + 97));
