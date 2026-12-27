// Exports the OpenAPI schema from Django (running in Docker) to openapi/schema.json.
// A Node script rather than a shell redirect, so it behaves the same in Git Bash and PowerShell.
import { spawnSync } from 'node:child_process';
import { mkdirSync, writeFileSync } from 'node:fs';
import { fileURLToPath } from 'node:url';

const composeFile = fileURLToPath(new URL('../../docker-compose.yml', import.meta.url));
const outFile = fileURLToPath(new URL('../openapi/schema.json', import.meta.url));

const args = ['compose', '-f', composeFile, 'run', '--rm', '-T', '--no-deps', 'backend'];
args.push('python', 'manage.py', 'spectacular', '--format', 'openapi-json', '--validate');

const result = spawnSync('docker', args, {
  encoding: 'utf8',
  stdio: ['ignore', 'pipe', 'inherit'],
  maxBuffer: 64 * 1024 * 1024,
});

if (result.error || result.status !== 0) {
  console.error('Schema export failed:', result.error?.message ?? `exit code ${result.status}`);
  process.exit(1);
}

// Drop anything printed around the JSON document.
const json = /^\{[\s\S]*^\}/m.exec(result.stdout.replaceAll('\r\n', '\n'))?.[0];
if (!json) {
  console.error('Schema export failed: no JSON document in the output.');
  process.exit(1);
}

mkdirSync(new URL('../openapi/', import.meta.url), { recursive: true });
writeFileSync(outFile, `${JSON.stringify(JSON.parse(json), null, 2)}\n`);
console.log(`Wrote ${outFile}`);
