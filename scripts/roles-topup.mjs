// Adds the default roles' missing permission codes to the built-in roles (D-143 #8).
// Add-only; run it once before go-live and after upgrades. `--dry-run` shows the changes.
import { main, run, scriptArgs } from './lib.mjs';
import { requireDocker } from './steps.mjs';

await main(async () => {
  requireDocker();
  await run('docker', [
    ...['compose', 'exec', '-T', 'backend'],
    ...['python', 'manage.py', 'roles_topup', ...scriptArgs()],
  ]);
});
