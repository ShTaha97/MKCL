// Fails the whole run at once, with a useful message, when the backend is not up.
const HEALTH_URL = 'http://127.0.0.1:8000/api/v1/health/';

const START_COMMAND =
  'docker compose up -d --wait db redis s3 && docker compose up s3-init && docker compose up -d --wait backend worker beat';

export default async function globalSetup(): Promise<void> {
  let problem: string;
  try {
    const response = await fetch(HEALTH_URL, { signal: AbortSignal.timeout(10_000) });
    const body = await response.text();
    if (response.status === 200 && (JSON.parse(body) as { status?: unknown }).status === 'ok') {
      return;
    }
    problem = `HTTP ${String(response.status)}: ${body.slice(0, 300)}`;
  } catch (error) {
    problem = error instanceof Error ? error.message : String(error);
  }

  throw new Error(
    [
      `The backend is not healthy at ${HEALTH_URL} (${problem}).`,
      'Start the Docker stack from the repository root (see README, "Backend (Django)"):',
      `  ${START_COMMAND}`,
    ].join('\n'),
  );
}
