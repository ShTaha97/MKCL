// Regenerating the API schema and client, and the read-only drift check.
import { existsSync, mkdirSync, readdirSync, readFileSync, rmSync, writeFileSync } from 'node:fs';
import { dirname, join, relative } from 'node:path';

import { ROOT, TaskError } from './lib.mjs';
import { frontend } from './steps.mjs';

const OUTPUT_DIRS = ['frontend/openapi', 'frontend/src/api/generated'];

export const regenerate = () => frontend('api');

/** Contents of every generated file, keyed by its path from the repository root. */
function snapshot() {
  const files = new Map();
  for (const dir of OUTPUT_DIRS) {
    const base = join(ROOT, dir);
    if (!existsSync(base)) continue;
    for (const entry of readdirSync(base, { recursive: true, withFileTypes: true })) {
      if (!entry.isFile()) continue;
      const path = join(entry.parentPath, entry.name);
      files.set(relative(ROOT, path).replaceAll('\\', '/'), readFileSync(path));
    }
  }
  return files;
}

function restore(before) {
  for (const path of snapshot().keys()) {
    if (!before.has(path)) rmSync(join(ROOT, path));
  }
  for (const [path, content] of before) {
    mkdirSync(dirname(join(ROOT, path)), { recursive: true });
    writeFileSync(join(ROOT, path), content);
  }
}

/**
 * Fails when regenerating would change, add or remove a generated file, then puts the files
 * back. It compares with the working tree, not with git, so that a hand edit is caught and
 * a correct but not yet committed client passes.
 */
export async function checkDrift() {
  const before = snapshot();
  let changed;
  try {
    await regenerate();
    const after = snapshot();
    changed = [...new Set([...before.keys(), ...after.keys()])].filter(
      (path) => !before.has(path) || !after.has(path) || !before.get(path).equals(after.get(path)),
    );
  } finally {
    restore(before);
  }
  if (changed.length > 0) {
    throw new TaskError(
      [
        'The API schema or client is out of date (or was edited by hand):',
        ...changed.sort().map((path) => `  ${path}`),
        'Run `pnpm api` and commit the result.',
      ].join('\n'),
    );
  }
  console.log('The API schema and client are up to date.');
}
