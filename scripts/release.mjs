// `pnpm release`: builds the one zip a deployer uploads to the cPanel host (D-149).
//
// The zip holds the backend's committed files (no tests, no development-only
// commands), the built web pages in `frontend_dist/`, an up-to-date
// `requirements.txt`, DEPLOY.md and RELEASE.txt. It never holds a `.env` file,
// keys or customer data: only files Git tracks are taken from `backend/`, and
// the tree must be clean so the zip matches one commit. Guide: DEPLOY.md.
import { mkdirSync, readFileSync, readdirSync, statSync, writeFileSync } from 'node:fs';
import { join, relative, sep } from 'node:path';
import { crc32, deflateRawSync } from 'node:zlib';
import { ROOT, TaskError, bold, capture, green, main, run, scriptArgs } from './lib.mjs';
import { compose, frontend, requireDocker } from './steps.mjs';

const allowDirty = scriptArgs().includes('--allow-dirty');

// Backend files a server never needs, or must never have.
const LEFT_OUT = [
  /(^|\/)tests\//,
  /(^|\/)conftest\.py$/,
  /^Dockerfile$/,
  /^uv\.lock$/,
  // Resets test accounts' passwords: development only.
  /^apps\/accounts\/management\/commands\/e2e_seed\.py$/,
];
// A last guard: nothing that looks like a secret or a local database.
const FORBIDDEN = [/(^|\/)\.env(\.(?!cpanel\.example$)[^/]*)?$/, /\.(pem|key|sqlite3|db)$/i];

function git(args) {
  const result = capture('git', args);
  if (!result.ok) throw new TaskError(`git ${args.join(' ')} failed: ${result.stderr}`);
  return result.stdout;
}

function requireCleanTree(what) {
  const changes = git(['status', '--porcelain', '--untracked-files=no']);
  if (changes && !allowDirty) {
    throw new TaskError(
      `${what}\n${changes}\nCommit first, so the zip matches one commit ` +
        '(or run `pnpm release -- --allow-dirty` for a test zip that is never deployed).',
    );
  }
}

function filesUnder(dir) {
  return readdirSync(dir, { recursive: true })
    .map((name) => join(dir, name))
    .filter((path) => statSync(path).isFile());
}

// Zip format (PKWARE APPNOTE), deflate only: Node has no zip writer of its own.
function dosDateTime(date) {
  const time = (date.getHours() << 11) | (date.getMinutes() << 5) | (date.getSeconds() >> 1);
  const day = ((date.getFullYear() - 1980) << 9) | ((date.getMonth() + 1) << 5) | date.getDate();
  return { time, day };
}

function zip(entries, date) {
  const { time, day } = dosDateTime(date);
  const locals = [];
  const centrals = [];
  let offset = 0;
  for (const { name, data } of entries) {
    const nameBytes = Buffer.from(name, 'utf8');
    const packed = deflateRawSync(data, { level: 9 });
    const crc = crc32(data);
    const local = Buffer.alloc(30);
    local.writeUInt32LE(0x04034b50, 0);
    local.writeUInt16LE(20, 4); // version needed
    local.writeUInt16LE(0x0800, 6); // UTF-8 names
    local.writeUInt16LE(8, 8); // deflate
    local.writeUInt16LE(time, 10);
    local.writeUInt16LE(day, 12);
    local.writeUInt32LE(crc, 14);
    local.writeUInt32LE(packed.length, 18);
    local.writeUInt32LE(data.length, 22);
    local.writeUInt16LE(nameBytes.length, 26);
    locals.push(local, nameBytes, packed);

    const central = Buffer.alloc(46);
    central.writeUInt32LE(0x02014b50, 0);
    central.writeUInt16LE((3 << 8) | 20, 4); // made on Unix, so permissions apply
    central.writeUInt16LE(20, 6);
    central.writeUInt16LE(0x0800, 8);
    central.writeUInt16LE(8, 10);
    central.writeUInt16LE(time, 12);
    central.writeUInt16LE(day, 14);
    central.writeUInt32LE(crc, 16);
    central.writeUInt32LE(packed.length, 20);
    central.writeUInt32LE(data.length, 24);
    central.writeUInt16LE(nameBytes.length, 28);
    central.writeUInt32LE((0o100644 << 16) >>> 0, 38); // a regular file, rw-r--r--
    central.writeUInt32LE(offset, 42);
    centrals.push(central, nameBytes);
    offset += local.length + nameBytes.length + packed.length;
  }
  const directory = Buffer.concat(centrals);
  const end = Buffer.alloc(22);
  end.writeUInt32LE(0x06054b50, 0);
  end.writeUInt16LE(entries.length, 8);
  end.writeUInt16LE(entries.length, 10);
  end.writeUInt32LE(directory.length, 12);
  end.writeUInt32LE(offset, 16);
  return Buffer.concat([...locals, directory, end]);
}

await main(async () => {
  requireCleanTree('The working tree has uncommitted changes:');
  const commit = git(['rev-parse', '--short=10', 'HEAD']);
  const committed = new Date(git(['show', '-s', '--format=%cI', 'HEAD']));

  console.log(bold('\n▶ requirements.txt from uv.lock'));
  requireDocker();
  const tty = process.stdin.isTTY ? [] : ['-T'];
  await compose(
    ...['run', '--rm', ...tty, '--no-deps', 'backend', 'uv', 'export', '--frozen', '--quiet'],
    ...['--no-dev', '--no-hashes', '--no-emit-project', '--output-file', 'requirements.txt'],
  );
  requireCleanTree('requirements.txt was out of date and has been rewritten:');

  console.log(bold('\n▶ build the web pages'));
  await frontend('build');

  const entries = [];
  const backendFiles = git(['ls-files', '-z', '--', 'backend'])
    .split('\0')
    .filter(Boolean)
    .map((path) => path.slice('backend/'.length))
    .filter((path) => !LEFT_OUT.some((pattern) => pattern.test(path)));
  for (const path of backendFiles) {
    entries.push({ name: path, data: readFileSync(join(ROOT, 'backend', path)) });
  }
  const dist = join(ROOT, 'frontend', 'dist');
  const pages = filesUnder(dist);
  if (!pages.some((path) => relative(dist, path) === 'index.html')) {
    throw new TaskError('frontend/dist/index.html is missing after the build.');
  }
  for (const path of pages) {
    const name = `frontend_dist/${relative(dist, path).split(sep).join('/')}`;
    entries.push({ name, data: readFileSync(path) });
  }
  entries.push({ name: 'DEPLOY.md', data: readFileSync(join(ROOT, 'DEPLOY.md')) });
  entries.push({
    name: 'RELEASE.txt',
    data: Buffer.from(
      [
        'MKCL release',
        `Commit: ${commit}`,
        `Committed: ${committed.toISOString()}`,
        `Built: ${new Date().toISOString()}`,
        '',
        'Extract into the application folder on the host. Follow DEPLOY.md.',
        'This zip holds no .env file, no keys and no customer data.',
        '',
      ].join('\n'),
      'utf8',
    ),
  });

  for (const required of ['manage.py', 'passenger_wsgi.py', 'requirements.txt']) {
    if (!entries.some((entry) => entry.name === required)) {
      throw new TaskError(`${required} is missing from the release.`);
    }
  }
  const forbidden = entries.filter((entry) => FORBIDDEN.some((p) => p.test(entry.name)));
  if (forbidden.length) {
    throw new TaskError(`Refusing to pack: ${forbidden.map((entry) => entry.name).join(', ')}`);
  }

  const stamp = committed.toISOString().slice(0, 10).replaceAll('-', '');
  const outDir = join(ROOT, 'release');
  mkdirSync(outDir, { recursive: true });
  const outFile = join(outDir, `mkcl-${stamp}-${commit}${allowDirty ? '-dirty' : ''}.zip`);
  const archive = zip(entries, committed);
  writeFileSync(outFile, archive);

  const megabytes = (archive.length / 1024 / 1024).toFixed(1);
  console.log(
    green(`\n✓ ${relative(ROOT, outFile)}: ${entries.length} files, ${megabytes} MB`) +
      `\n  ${backendFiles.length} server files, ${pages.length} page files.` +
      '\n  Hand this file and DEPLOY.md to the deployer. Never put the zip in Git.',
  );
  if (allowDirty) console.log(bold('  Test zip from uncommitted work: do not deploy it.'));
  await run('git', ['--no-pager', 'log', '-1', '--format=  Commit %h: %s']);
});
