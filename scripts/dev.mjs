// Starts the stack if needed, then Vite in the foreground. Ctrl+C stops Vite only.
import { main, run, scriptArgs } from './lib.mjs';
import { ensureStack } from './steps.mjs';

await main(async () => {
  await ensureStack();
  await run('pnpm', ['--dir', 'frontend', 'dev', ...scriptArgs()], { interruptOk: true });
});
