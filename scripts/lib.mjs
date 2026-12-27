// Shared helpers for the root tasks (D-036). Node built-ins only.
import { spawn, spawnSync } from 'node:child_process';
import { existsSync } from 'node:fs';
import { delimiter, join } from 'node:path';
import { fileURLToPath } from 'node:url';

/** Repository root. Every command runs from here, whatever the caller's directory. */
export const ROOT = fileURLToPath(new URL('../', import.meta.url));
export const HEALTH_URL = 'http://127.0.0.1:8000/api/v1/health/';

const useColor =
  !process.env.NO_COLOR && (Boolean(process.env.FORCE_COLOR) || process.stdout.isTTY);
const paint = (code) => (text) => (useColor ? `\x1b[${code}m${text}\x1b[0m` : text);
export const bold = paint(1);
export const red = paint(31);
export const green = paint(32);
export const yellow = paint(33);
export const cyan = paint(36);
export const dim = paint(2);

/** An expected failure: the message is shown without a stack trace. */
export class TaskError extends Error {
  constructor(message, exitCode = 1) {
    super(message);
    this.exitCode = exitCode;
  }
}

/** Arguments given to the script, without the optional `--` separator. */
export function scriptArgs() {
  const args = process.argv.slice(2);
  return args[0] === '--' ? args.slice(1) : args;
}

function findOnPath(names) {
  for (const dir of (process.env.PATH ?? '').split(delimiter).filter(Boolean)) {
    for (const name of names) {
      const file = join(dir, name);
      if (existsSync(file)) return file;
    }
  }
  return undefined;
}

const quoteForCmd = (arg) => (/^[\w.:=/\\@-]+$/.test(arg) ? arg : `"${arg.replaceAll('"', '""')}"`);

// How to start pnpm: a native pnpm.exe or a JS entry point can be spawned directly; a Windows
// `.cmd` shim needs a shell.
function pnpmCommand(args) {
  const own = process.env.npm_execpath;
  if (own && /pnpm[^\\/]*$/i.test(own)) {
    if (/\.[cm]?js$/i.test(own)) return { file: process.execPath, args: [own, ...args] };
    if (!/\.(cmd|bat)$/i.test(own)) return { file: own, args };
  }
  if (process.platform !== 'win32') return { file: 'pnpm', args };

  const found = findOnPath(['pnpm.exe', 'pnpm.cmd']);
  if (!found) throw new TaskError('pnpm was not found on PATH. Run `corepack enable`.');
  if (found.endsWith('.exe')) return { file: found, args };
  // One command string: Node deprecates passing an argument array together with `shell`.
  return { file: [`"${found}"`, ...args.map(quoteForCmd)].join(' '), args: [], shell: true };
}

function resolveCommand(command, args) {
  return command === 'pnpm' ? pnpmCommand(args) : { file: command, args };
}

/** Runs a command and captures its output. Never throws on a non-zero exit. */
export function capture(command, args) {
  const { file, args: argv, shell } = resolveCommand(command, args);
  const result = spawnSync(file, argv, { cwd: ROOT, shell, encoding: 'utf8' });
  return {
    ok: !result.error && result.status === 0,
    stdout: result.stdout?.trim() ?? '',
    stderr: (result.error?.message ?? result.stderr ?? '').trim(),
  };
}

/**
 * Runs a command with inherited stdio and throws a TaskError when it fails.
 * Ctrl+C reaches the child directly; this process waits for it to exit, so that cleanup
 * code still runs. With `interruptOk`, Ctrl+C is a normal way to end the command.
 */
export function run(command, args, { interruptOk = false } = {}) {
  const { file, args: argv, shell } = resolveCommand(command, args);
  const shown = [command, ...args].join(' ');
  console.log(dim(`$ ${shown}`));

  return new Promise((resolve, reject) => {
    let interrupted = false;
    const onSignal = () => {
      interrupted = true;
    };
    process.on('SIGINT', onSignal);
    const done = (error) => {
      process.off('SIGINT', onSignal);
      if (error) reject(error);
      else resolve();
    };

    const child = spawn(file, argv, { cwd: ROOT, shell, stdio: 'inherit' });
    child.on('error', (error) => done(new TaskError(`Cannot start ${command}: ${error.message}`)));
    child.on('exit', (code, signal) => {
      if (interrupted) done(interruptOk ? undefined : new TaskError('Interrupted.', 130));
      else if (code === 0) done();
      else
        done(new TaskError(`\`${shown}\` failed (${signal ?? `exit code ${code}`}).`, code || 1));
    });
  });
}

function duration(ms) {
  const seconds = ms / 1000;
  if (seconds < 60) return `${seconds.toFixed(1)} s`;
  return `${Math.floor(seconds / 60)} min ${Math.round(seconds % 60)} s`;
}

function report(error) {
  console.error(red(error instanceof TaskError ? error.message : (error.stack ?? String(error))));
  process.exitCode = error.exitCode ?? 1;
}

/** Runs one task without a summary (long-running or pass-through commands). */
export async function main(task) {
  try {
    await task();
  } catch (error) {
    report(error);
  }
}

/**
 * Runs `[name, task]` steps in order, stops at the first failure and prints a summary.
 * Returns true when every step passed.
 */
export async function runSteps(steps) {
  const results = [];
  let failure;
  for (const [name, task] of steps) {
    if (failure) {
      results.push({ name, mark: dim('-'), time: 'not run' });
      continue;
    }
    console.log(`\n${bold(cyan(`▶ ${name}`))}`);
    const start = performance.now();
    try {
      await task();
      results.push({ name, mark: green('✓'), time: duration(performance.now() - start) });
    } catch (error) {
      failure = { name, error };
      results.push({ name, mark: red('✗'), time: duration(performance.now() - start) });
    }
  }

  const width = Math.max(...results.map((r) => r.name.length));
  console.log(`\n${bold('Summary')}`);
  for (const { name, mark, time } of results) {
    console.log(`  ${mark} ${name.padEnd(width)}  ${time}`);
  }
  if (failure) {
    console.log('');
    console.error(red(`✗ Failed at step "${failure.name}".`));
    report(failure.error);
    return false;
  }
  console.log(green('\n✓ All steps passed.'));
  return true;
}
