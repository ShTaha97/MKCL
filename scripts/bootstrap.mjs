// First-time setup. Safe to run again.
import { constants, copyFileSync, existsSync } from 'node:fs';
import { join } from 'node:path';

import { ROOT, runSteps } from './lib.mjs';
import { compose, frontend, requireDocker, stackUp } from './steps.mjs';

function createEnvFile() {
  const env = join(ROOT, '.env');
  if (existsSync(env)) {
    console.log('.env already exists: left unchanged.');
    return;
  }
  copyFileSync(join(ROOT, '.env.example'), env, constants.COPYFILE_EXCL);
  console.log('Created .env from .env.example (development values).');
}

const passed = await runSteps([
  ['.env file', createEnvFile],
  ['Docker is running', requireDocker],
  ['build the backend image', () => compose('build', 'backend')],
  ['start the stack', stackUp],
  ['frontend: install dependencies', () => frontend('install', '--frozen-lockfile')],
  ['frontend: Playwright browser', () => frontend('e2e:install')],
]);

if (passed) {
  console.log(`
  API health   http://127.0.0.1:8000/api/v1/health/
  Swagger UI   http://127.0.0.1:8000/api/docs/
  Files (S3)   http://127.0.0.1:8888
  Frontend     http://127.0.0.1:5173  (start it with: pnpm dev)`);
}
