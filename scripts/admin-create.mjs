// Creates an administrator (D-038). Arguments go to `manage.py create_admin`.
import { main, run, scriptArgs } from './lib.mjs';
import { requireDocker } from './steps.mjs';

await main(async () => {
  requireDocker();
  // The exec keeps the terminal, so the password prompts work. For `--no-input`, `-e NAME`
  // without a value forwards the variable without putting the password on a command line.
  const env = process.env.MKCL_ADMIN_PASSWORD ? ['-e', 'MKCL_ADMIN_PASSWORD'] : [];
  const tty = process.stdin.isTTY ? [] : ['-T'];
  await run('docker', [
    ...['compose', 'exec', ...tty, ...env, 'backend'],
    ...['python', 'manage.py', 'create_admin', ...scriptArgs()],
  ]);
});
