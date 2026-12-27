// The one value in .env that is generated rather than copied (D-053).
import { randomBytes } from 'node:crypto';
import { readFileSync, writeFileSync } from 'node:fs';

const LINE = /^MKCL_SECRETS_KEY=(.*)$/m;

export function hasSecretsKey(path) {
  const value = LINE.exec(readFileSync(path, 'utf8'))?.[1] ?? '';
  return value.replace(/["'\s,]/g, '') !== '';
}

/** Writes a new key when there is none. Returns true if it did. Never prints it. */
export function ensureSecretsKey(path) {
  if (hasSecretsKey(path)) return false;
  // A Fernet key: 32 random bytes, URL-safe base64 with its padding.
  const line = `MKCL_SECRETS_KEY=${randomBytes(32).toString('base64url')}=`;
  const text = readFileSync(path, 'utf8');
  const end = text === '' || text.endsWith('\n') ? '' : '\n';
  writeFileSync(path, LINE.test(text) ? text.replace(LINE, line) : `${text}${end}${line}\n`);
  return true;
}
