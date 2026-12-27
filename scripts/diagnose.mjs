// Read-only report on the development environment.
import { existsSync, statfsSync } from 'node:fs';
import { join } from 'node:path';

import { hasSecretsKey } from './env-file.mjs';
import { bold, capture, green, HEALTH_URL, main, red, ROOT, yellow } from './lib.mjs';
import { backendHealth } from './steps.mjs';

const MIN_FREE_GB = 5;
let warnings = 0;

const line = (mark, label, detail) => console.log(`  ${mark} ${label.padEnd(20)} ${detail}`);
const ok = (label, detail) => line(green('✓'), label, detail);
const warn = (label, detail) => {
  warnings += 1;
  line(yellow('!'), label, detail);
};
const version = (label, command, args) => {
  const result = capture(command, args);
  if (result.ok) ok(label, result.stdout.split('\n')[0]);
  else warn(label, `not available: ${result.stderr.split('\n')[0]}`);
};

await main(async () => {
  console.log(bold('Tools'));
  if (Number(process.versions.node.split('.')[0]) >= 24) ok('Node', process.version);
  else warn('Node', `${process.version} (24 or newer is required)`);
  version('pnpm', 'pnpm', ['--version']);
  version('Docker', 'docker', ['--version']);
  version('Docker Compose', 'docker', ['compose', 'version']);

  const running = capture('docker', ['info', '--format', '{{.ServerVersion}}']);
  if (running.ok) ok('Docker running', `yes (engine ${running.stdout})`);
  else warn('Docker running', 'no: start Docker Desktop');

  console.log(bold('\nProject'));
  const env = join(ROOT, '.env');
  if (existsSync(env)) {
    ok('.env', 'present');
    if (hasSecretsKey(env)) ok('MKCL_SECRETS_KEY', 'set');
    else warn('MKCL_SECRETS_KEY', 'missing: run `pnpm bootstrap`');
  } else warn('.env', 'missing: run `pnpm bootstrap`');

  if (process.platform === 'win32' || process.env.PLAYWRIGHT_BROWSERS_PATH) {
    const browsers = process.env.PLAYWRIGHT_BROWSERS_PATH ?? 'F:\\PlaywrightBrowsers';
    if (existsSync(browsers)) ok('Playwright browsers', browsers);
    else warn('Playwright browsers', `${browsers} is missing: run \`pnpm bootstrap\``);
  }

  console.log(bold('\nStack'));
  if (running.ok) {
    const ps = capture('docker', [
      'compose',
      'ps',
      '-a',
      '--format',
      'table {{.Service}}\t{{.State}}\t{{.Status}}',
    ]);
    console.log((ps.ok ? ps.stdout : red(ps.stderr)).replace(/^/gm, '  '));
  }
  const health = await backendHealth();
  if (health.ok) ok('Backend health', health.text);
  else warn('Backend health', `${HEALTH_URL}: ${health.text.slice(0, 300)}`);

  console.log(bold('\nDisk space'));
  for (const drive of process.platform === 'win32' ? ['C:\\', 'F:\\'] : ['/']) {
    try {
      const { bavail, bsize } = statfsSync(drive);
      const free = (bavail * bsize) / 1024 ** 3;
      const detail = `${free.toFixed(1)} GB free`;
      if (free >= MIN_FREE_GB) ok(drive, detail);
      else warn(drive, `${detail} (below ${MIN_FREE_GB} GB)`);
    } catch (error) {
      warn(drive, error.message);
    }
  }

  console.log(warnings ? yellow(`\n${warnings} warning(s).`) : green('\nNo problems found.'));
});
