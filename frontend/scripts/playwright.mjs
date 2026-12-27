// Runs the Playwright CLI with its browsers on F: (D-035), from any shell.
import { spawnSync } from 'node:child_process';
import { createRequire } from 'node:module';

// On this Windows dev machine browsers live on F: (D-035). An existing
// PLAYWRIGHT_BROWSERS_PATH (another machine, CI) always wins.
if (process.platform === 'win32') {
  process.env.PLAYWRIGHT_BROWSERS_PATH ??= 'F:\\PlaywrightBrowsers';
}

const cli = createRequire(import.meta.url).resolve('@playwright/test/cli');
const { status } = spawnSync(process.execPath, [cli, ...process.argv.slice(2)], {
  stdio: 'inherit',
});
process.exit(status ?? 1);
