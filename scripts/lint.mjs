import { runSteps } from './lib.mjs';
import { lintSteps, requireDocker } from './steps.mjs';

await runSteps([['Docker is running', requireDocker], ...lintSteps]);
