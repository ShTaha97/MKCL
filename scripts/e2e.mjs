// Playwright. Extra arguments are passed through, e.g. --project=ar-rtl.
import { main, scriptArgs } from './lib.mjs';
import { frontend } from './steps.mjs';

await main(() => frontend('e2e', ...scriptArgs()));
