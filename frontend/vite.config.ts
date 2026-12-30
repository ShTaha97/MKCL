import { fileURLToPath, URL } from 'node:url';

import react from '@vitejs/plugin-react';
import { configDefaults, defineConfig } from 'vitest/config';

export default defineConfig({
  plugins: [react()],
  resolve: {
    alias: { '@': fileURLToPath(new URL('./src', import.meta.url)) },
  },
  // D-029: Vite runs on the host, the API in Docker; the proxy keeps the app same-origin (D-008).
  server: {
    host: '127.0.0.1',
    port: 5173,
    strictPort: true,
    // Keep the Host header: Django's CSRF check compares it with the browser's Origin.
    // (The string shorthand would rewrite it, and every POST would be rejected.)
    proxy: {
      '/api': { target: 'http://127.0.0.1:8000', changeOrigin: false },
      // The public verification page lives at the address printed in QR codes (D-121).
      '/mkcl-lab': { target: 'http://127.0.0.1:8000', changeOrigin: false },
    },
  },
  test: {
    environment: 'jsdom',
    setupFiles: ['./src/test/setup.ts'],
    // D-144: busy machines pushed some screen tests past the 5 s default.
    testTimeout: 15_000,
    // e2e/ belongs to Playwright.
    exclude: [...configDefaults.exclude, 'e2e/**'],
    coverage: {
      include: ['src/**/*.{ts,tsx}'],
      exclude: ['src/api/generated/**', 'src/test/**', 'src/**/*.test.{ts,tsx}'],
      // D-018: the coverage run fails below these floors.
      thresholds: { lines: 90, statements: 90, functions: 90, branches: 75 },
    },
  },
});
