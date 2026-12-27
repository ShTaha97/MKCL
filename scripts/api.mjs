// `pnpm api` regenerates the schema and client; `pnpm api --check` only reports drift.
import { checkDrift, regenerate } from './api-client.mjs';
import { runSteps, scriptArgs } from './lib.mjs';
import { requireDocker } from './steps.mjs';

const args = scriptArgs();
const check = args.includes('--check');

const unknown = args.filter((arg) => arg !== '--check');

if (unknown.length > 0) {
  console.error(`Unknown argument: ${unknown.join(' ')}. Usage: pnpm api [--check]`);
  process.exitCode = 1;
} else {
  await runSteps([
    ['Docker is running', requireDocker],
    check ? ['API drift check', checkDrift] : ['regenerate the API client', regenerate],
  ]);
}
