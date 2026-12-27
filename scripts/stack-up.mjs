import { runSteps } from './lib.mjs';
import { stackUp } from './steps.mjs';

await runSteps([['start the stack', stackUp]]);
