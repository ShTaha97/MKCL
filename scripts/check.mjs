// The full Definition of Done gate (D-018). Stops at the first failure.
import { checkDrift } from './api-client.mjs';
import { runSteps } from './lib.mjs';
import { ensureStack, frontend, lintSteps, migrationsStep, testSteps } from './steps.mjs';

await runSteps([
  ['stack is healthy', ensureStack],
  ...lintSteps,
  migrationsStep,
  ['API drift check', checkDrift],
  ...testSteps,
  ['frontend: build', () => frontend('build')],
  ['end-to-end tests', () => frontend('e2e')],
]);
