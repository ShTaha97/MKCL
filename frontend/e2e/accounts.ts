// The e2e accounts (D-078), written by global-setup from `manage.py e2e_seed`.
import { readFileSync } from 'node:fs';
import { fileURLToPath } from 'node:url';

export interface Account {
  username: string;
  password: string;
}

export type AccountName = 'admin' | 'barcode' | 'engineer' | 'final' | 'lab' | 'labfinal' | 'tech';

export const ACCOUNTS_FILE = fileURLToPath(new URL('./.auth/accounts.json', import.meta.url));

export function account(name: AccountName): Account {
  const all = JSON.parse(readFileSync(ACCOUNTS_FILE, 'utf8')) as Record<AccountName, Account>;
  return all[name];
}
