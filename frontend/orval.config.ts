import { defineConfig } from 'orval';

// D-017: the OpenAPI schema is the contract; this client is generated, never hand-edited.
export default defineConfig({
  mkcl: {
    input: { target: './openapi/schema.json' },
    output: {
      mode: 'tags-split',
      // Removes stale output on regeneration, keeping the hand-written note.
      clean: ['!README.md'],
      target: './src/api/generated/endpoints.ts',
      schemas: './src/api/generated/model',
      client: 'react-query',
      httpClient: 'fetch',
      override: {
        mutator: { path: './src/api/http.ts', name: 'apiFetch' },
        fetch: { includeHttpResponseReturnType: false },
      },
    },
  },
});
