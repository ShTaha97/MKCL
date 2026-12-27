// Fails the whole run at once, with a useful message, when the backend is not up.
// Then seeds the e2e accounts (D-078) and keeps their passwords in a git-ignored file.
import { execFileSync } from 'node:child_process';
import { mkdirSync, writeFileSync } from 'node:fs';
import { dirname } from 'node:path';
import { fileURLToPath } from 'node:url';

import { ACCOUNTS_FILE } from './accounts.ts';

const HEALTH_URL = 'http://127.0.0.1:8000/api/v1/health/';

const START_COMMAND = 'pnpm stack:up   (from the repository root)';
const REPO_ROOT = fileURLToPath(new URL('../../', import.meta.url));

async function requireHealthyBackend(): Promise<void> {
  let problem: string;
  try {
    const response = await fetch(HEALTH_URL, { signal: AbortSignal.timeout(10_000) });
    const body = await response.text();
    if (response.status === 200 && (JSON.parse(body) as { status?: unknown }).status === 'ok') {
      return;
    }
    problem = `HTTP ${String(response.status)}: ${body.slice(0, 300)}`;
  } catch (error) {
    problem = error instanceof Error ? error.message : String(error);
  }

  throw new Error(
    [
      `The backend is not healthy at ${HEALTH_URL} (${problem}).`,
      'Start the Docker stack from the repository root (see README, "Backend (Django)"):',
      `  ${START_COMMAND}`,
    ].join('\n'),
  );
}

function seedAccounts(): void {
  const output = execFileSync(
    'docker',
    ['compose', 'exec', '-T', 'backend', 'python', 'manage.py', 'e2e_seed'],
    { cwd: REPO_ROOT, encoding: 'utf8', stdio: ['ignore', 'pipe', 'inherit'] },
  );
  JSON.parse(output); // fail here, not in every test, if the command printed anything else
  mkdirSync(dirname(ACCOUNTS_FILE), { recursive: true });
  writeFileSync(ACCOUNTS_FILE, output);
}

export default async function globalSetup(): Promise<void> {
  await requireHealthyBackend();
  seedAccounts();
}
