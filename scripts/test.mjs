import { runSteps } from './lib.mjs';
import { requireDocker, testSteps } from './steps.mjs';

await runSteps([['Docker is running', requireDocker], ...testSteps]);
