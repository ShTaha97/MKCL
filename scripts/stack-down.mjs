// Stops the stack. The data volumes are kept.
import { runSteps } from './lib.mjs';
import { compose, requireDocker } from './steps.mjs';

await runSteps([
  [
    'stop the stack (data is kept)',
    async () => {
      requireDocker();
      await compose('down');
    },
  ],
]);
