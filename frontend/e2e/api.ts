// Sets up what a journey needs through the real API, as the signed-in page's own user:
// same cookies, CSRF token, app header and Origin as the app (D-061).
import { createHash, randomInt } from 'node:crypto';
import { execFileSync } from 'node:child_process';
import { fileURLToPath } from 'node:url';

import type { APIResponse, Page } from '@playwright/test';

import { expect, test } from './fixtures';

const REPO_ROOT = fileURLToPath(new URL('../../', import.meta.url));

export async function writeHeaders(page: Page): Promise<Record<string, string>> {
  const token = (await page.context().cookies()).find((c) => c.name === 'csrftoken')?.value ?? '';
  const origin = test.info().project.use.baseURL ?? '';
  return { 'X-CSRFToken': token, 'X-MKCL': '1', Origin: origin };
}

export async function post(page: Page, url: string, data?: unknown): Promise<APIResponse> {
  return page.request.post(url, { data, headers: await writeHeaders(page) });
}

async function made<T>(response: APIResponse): Promise<T> {
  expect(response.ok(), `${response.url()}: ${await response.text()}`).toBe(true);
  return (await response.json()) as T;
}

export async function create<T = { id: number }>(
  page: Page,
  url: string,
  data?: unknown,
): Promise<T> {
  return made<T>(await post(page, url, data));
}

/** Digits no other run or worker has used. */
export function digits(length: number): string {
  return Array.from({ length }, () => String(randomInt(10))).join('');
}

/** A clearly fake ID number: real ones start with 1 or 2. */
export function fakeIdNumber(): string {
  return `9${digits(9)}`;
}

export function fakeMobile(): string {
  return `00${digits(8)}`;
}

export interface Customer {
  id: number;
  name: string;
  code: string;
}

export async function makeCustomer(
  page: Page,
  extra: Record<string, unknown> = {},
): Promise<Customer> {
  return create<Customer>(page, '/api/v1/master/customers/', {
    name: `عميل تجريبي TEST ${digits(8)}`,
    kind: 'individual',
    ...extra,
  });
}

export async function makeProject(page: Page, customer: Customer) {
  const name = `مشروع تجريبي TEST ${digits(8)}`;
  return create<{ id: number; name: string }>(page, '/api/v1/master/projects/', {
    name,
    customer: customer.id,
  });
}

/** Needs `barcode.type.manage`: the final approver or the admin. */
export async function makeType(page: Page) {
  const code = `TST${digits(8)}`;
  return create<{ id: number; name: string; code: string }>(page, '/api/v1/barcode/types/', {
    name: `نوع تجريبي ${code}`,
    code,
  });
}

export async function memberId(page: Page, username: string): Promise<number> {
  const response = await page.request.get('/api/v1/barcode/members/');
  const members = await made<{ id: number; display_name: string }[]>(response);
  const found = members.find((member) => member.display_name === username);
  if (!found) throw new Error(`${username} is not a barcode member`);
  return found.id;
}

export interface Report {
  id: number;
  number: string;
  customer: Customer;
}

/** A new report of its own type, customer and project; the engineer is responsible. */
export async function makeReport(manager: Page, final: Page): Promise<Report> {
  const type = await makeType(final);
  const customer = await makeCustomer(manager, { mobile: fakeMobile() });
  const project = await makeProject(manager, customer);
  const number = `${type.code}-1`;
  const report = await create(manager, '/api/v1/barcode/reports/', {
    number,
    type: type.id,
    project: project.id,
    responsible: await memberId(manager, 'e2e_engineer'),
    approver: await memberId(manager, 'e2e_barcode'),
  });
  return { id: report.id, number, customer };
}

/** A one-page PDF with a correct cross-reference table. */
export function tinyPdf(text = 'TEST report'): Buffer {
  const content = `BT /F1 18 Tf 72 760 Td (${text}) Tj ET`;
  const objects = [
    '<< /Type /Catalog /Pages 2 0 R >>',
    '<< /Type /Pages /Kids [3 0 R] /Count 1 >>',
    '<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] /Contents 4 0 R ' +
      '/Resources << /Font << /F1 5 0 R >> >> >>',
    `<< /Length ${String(content.length)} >>\nstream\n${content}\nendstream`,
    '<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>',
  ];
  let body = '%PDF-1.4\n';
  const offsets = objects.map((object, index) => {
    const offset = body.length;
    body += `${String(index + 1)} 0 obj\n${object}\nendobj\n`;
    return offset;
  });
  const xref = body.length;
  const size = String(objects.length + 1);
  body += `xref\n0 ${size}\n0000000000 65535 f \n`;
  body += offsets.map((offset) => `${String(offset).padStart(10, '0')} 00000 n \n`).join('');
  body += `trailer\n<< /Size ${size} /Root 1 0 R >>\nstartxref\n${String(xref)}\n%%EOF\n`;
  return Buffer.from(body, 'latin1');
}

/** The chunked upload (D-058) of one small file, in one part: the stored file's id. */
export async function upload(
  page: Page,
  file: Buffer,
  name: string,
  kind: 'pdf' | 'image',
): Promise<string> {
  const session = await create<{ id: string }>(page, '/api/v1/uploads/', {
    name,
    size: file.length,
    sha256: createHash('sha256').update(file).digest('hex'),
    kind,
  });
  await made(
    await page.request.put(`/api/v1/uploads/${session.id}/parts/0/`, {
      data: file,
      headers: { ...(await writeHeaders(page)), 'Content-Type': 'application/octet-stream' },
    }),
  );
  const done = await create<{ file: { id: string } }>(
    page,
    `/api/v1/uploads/${session.id}/complete/`,
  );
  return done.file.id;
}

/** The chunked upload of a small PDF, then attached to the report. */
export async function uploadPdf(page: Page, report: Report): Promise<void> {
  const file = await upload(page, tinyPdf(report.number), 'test-report.pdf', 'pdf');
  await create(page, `/api/v1/barcode/reports/${String(report.id)}/upload/`, { file });
}

/** The verification token, which the API never gives out (D-013). */
export function reportToken(number: string): string {
  const output = execFileSync(
    'docker',
    ['compose', 'exec', '-T', 'backend', 'python', 'manage.py', 'e2e_seed', '--token', number],
    { cwd: REPO_ROOT, encoding: 'utf8', stdio: ['ignore', 'pipe', 'inherit'] },
  );
  return (JSON.parse(output) as { token: string }).token;
}
