// Step definitions shared by the root tasks, so that each command is written once.
import { capture, HEALTH_URL, run, TaskError } from './lib.mjs';

export const compose = (...args) => run('docker', ['compose', ...args]);
export const frontend = (...args) => run('pnpm', ['--dir', 'frontend', ...args]);

// `docker compose run` needs -T when there is no terminal (CI, redirected output).
const backend = (options, command) =>
  compose('run', '--rm', ...(process.stdin.isTTY ? [] : ['-T']), ...options, 'backend', ...command);
// Static tools need neither the database nor the other services.
const backendTool = (...command) => backend(['--no-deps'], command);

export function requireDocker() {
  if (!capture('docker', ['info', '--format', '{{.ServerVersion}}']).ok) {
    throw new TaskError('Docker is not running. Start Docker Desktop, wait for it, and try again.');
  }
}

/** The health endpoint's answer: `{ ok, text }`. */
export async function backendHealth() {
  try {
    const response = await fetch(HEALTH_URL, { signal: AbortSignal.timeout(10_000) });
    const text = await response.text();
    return { ok: response.status === 200 && JSON.parse(text).status === 'ok', text };
  } catch (error) {
    return { ok: false, text: error.cause?.message ?? error.message };
  }
}

export async function stackUp() {
  requireDocker();
  await compose('up', '-d', '--wait', 'db', 'redis', 's3');
  await compose('up', 's3-init');
  await compose('up', '-d', '--wait', 'backend', 'worker', 'beat');
}

export async function ensureStack() {
  requireDocker();
  if ((await backendHealth()).ok) {
    console.log('The backend is healthy.');
    return;
  }
  console.log('The backend is not healthy: starting the stack.');
  await stackUp();
}

export const lintSteps = [
  ['backend: ruff check', () => backendTool('ruff', 'check', '.')],
  ['backend: ruff format --check', () => backendTool('ruff', 'format', '--check', '.')],
  ['backend: mypy', () => backendTool('mypy', '.')],
  ['frontend: typecheck', () => frontend('typecheck')],
  ['frontend: eslint', () => frontend('lint')],
  ['frontend: prettier --check', () => frontend('format:check')],
];

export const formatSteps = [
  // --exit-zero: what cannot be fixed automatically is reported by `pnpm lint`.
  ['backend: ruff check --fix', () => backendTool('ruff', 'check', '--fix', '--exit-zero', '.')],
  ['backend: ruff format', () => backendTool('ruff', 'format', '.')],
  ['frontend: prettier --write', () => frontend('format')],
];

export const migrationsStep = [
  'backend: missing migrations',
  () => backend([], ['python', 'manage.py', 'makemigrations', '--check', '--dry-run']),
];

export const testSteps = [
  [
    'backend: pytest + coverage',
    () =>
      backend(
        ['-e', 'DJANGO_SETTINGS_MODULE=config.settings.test'],
        // D-018: domain code (apps/) must stay at or above 90 % coverage.
        ['pytest', '--cov=apps', '--cov-report=term-missing', '--cov-fail-under=90'],
      ),
  ],
  ['frontend: vitest + coverage', () => frontend('coverage')],
];
