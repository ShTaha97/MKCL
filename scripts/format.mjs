// The only task that modifies source files.
import { runSteps } from './lib.mjs';
import { formatSteps, requireDocker } from './steps.mjs';

await runSteps([['Docker is running', requireDocker], ...formatSteps]);
