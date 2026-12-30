// `pnpm requirements`: rewrites backend/requirements.txt from uv.lock, for pip on cPanel.
import { main } from './lib.mjs';
import { compose, requireDocker } from './steps.mjs';

await main(async () => {
  requireDocker();
  const tty = process.stdin.isTTY ? [] : ['-T'];
  await compose(
    ...['run', '--rm', ...tty, '--no-deps', 'backend', 'uv', 'export', '--frozen', '--quiet'],
    ...['--no-dev', '--no-hashes', '--no-emit-project', '--output-file', 'requirements.txt'],
  );
});
