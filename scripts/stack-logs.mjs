// Follows the logs. Extra arguments go to `docker compose logs`, e.g. a service name.
import { main, run, scriptArgs } from './lib.mjs';
import { requireDocker } from './steps.mjs';

await main(async () => {
  requireDocker();
  await run('docker', ['compose', 'logs', '-f', '--tail', '100', ...scriptArgs()], {
    interruptOk: true,
  });
});
