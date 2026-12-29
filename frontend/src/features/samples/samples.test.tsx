// P9: the samples list with its tabs, the type picker and form, and the detail actions.
import { screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

import App from '@/App';
import { setLanguage } from '@/i18n';
import { FakeApi, goto, json, user } from '@/test/fakeApi';
import { renderApp } from '@/test/render';

import { minPhotos, newSamplePath, samplePath } from './shared';

vi.setConfig({ testTimeout: 30_000 });

const ENGINEER = ['lab.access', 'lab.samples.manage', 'lab.samples.approve'];
const TECHNICIAN = ['lab.access', 'lab.samples.manage'];

const CATALOGUE = {
  tests: [
    { key: 'sieve', name: 'Sieve Analysis — غربلة', standard: 'ASTM D6913' },
    { key: 'atter', name: 'Atterberg Limits — حدود أتربرج', standard: 'ASTM D4318-26' },
    { key: 'proctor', name: 'Modified Proctor — بروكتور معدّل', standard: 'ASTM D1557-12(2021)' },
    { key: 'cbr', name: 'C.B.R', standard: 'ASTM D1883' },
    { key: 'chem', name: 'Chemical (Chloride + PH) — كيميائي', standard: '—' },
  ],
  types: [
    {
      key: 'soil',
      title: 'تربة',
      prefix: 'SL',
      default: ['sieve', 'atter', 'proctor'],
      optional: ['cbr', 'chem'],
    },
  ],
};

function row(overrides: Record<string, unknown> = {}) {
  return {
    id: 5,
    code: 'SL26002835',
    sample_type: 'soil',
    type_label: 'تربة',
    state: 'new',
    state_label: 'جديد — بانتظار الاستلام',
    customer: 3,
    customer_name: 'عميل تجريبي',
    project_text: 'قطعة 12',
    is_trial: false,
    created_at: '2026-12-29T08:00:00+03:00',
    tests_total: 3,
    tests_done: 0,
    ...overrides,
  };
}

function test(id: number, key: string, overrides: Record<string, unknown> = {}) {
  return {
    id,
    key,
    name: CATALOGUE.tests.find((item) => item.key === key)?.name ?? key,
    standard: 'ASTM',
    assignee: null,
    assignee_name: '',
    done: false,
    done_at: null,
    result_name: '',
    added: false,
    reason: '',
    ...overrides,
  };
}

function detail(overrides: Record<string, unknown> = {}) {
  return {
    ...row(),
    project: null,
    material: 'SOIL',
    material_source: 'excavated',
    delivery: 'sent',
    sent_by: 'owner',
    quantity: '1 عينة',
    sampled_by: '',
    sampled_at: null,
    location: '',
    transport: '',
    phone: '',
    request_no: '9051',
    report_no: 'MKCL-14510',
    origin: 'request',
    origin_ref: '',
    received_mode: '',
    received_on: null,
    received_by_name: '',
    issued_at: null,
    issued_by_name: '',
    created_by_name: 'مهندس تجريبي',
    department: 'تربة',
    dispose_on: 'الاستلام + 15 يوم',
    can_approve: true,
    extra_choices: ['cbr', 'chem'],
    tests: [test(11, 'sieve'), test(12, 'atter'), test(13, 'proctor')],
    extra_requests: [],
    photos: [],
    ...overrides,
  };
}

let api: FakeApi;

function signIn(permissions: string[]) {
  sessionStorage.setItem('mkcl.section', 'lab');
  api.signedIn(user({ id: 1, username: 'eng', display_name: 'مهندس تجريبي', permissions }));
  api.on('GET /api/v1/lab/today/', () =>
    json(200, { alerts: [], my_tasks: [], team_tasks: null, cards: [] }),
  );
  api.on('GET /api/v1/samples/catalogue/', () => json(200, CATALOGUE));
  api.on('GET /api/v1/samples/testers/', () => json(200, [{ id: 7, name: 'فني تجريبي' }]));
}

beforeEach(() => {
  api = new FakeApi();
  api.install();
});

afterEach(async () => {
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
  sessionStorage.clear();
  await setLanguage('ar');
});

describe('helpers', () => {
  it('needs 1 photo from the client and 2 from the technician', () => {
    expect(minPhotos('client')).toBe(1);
    expect(minPhotos('tech')).toBe(2);
    expect(samplePath(4)).toBe('/samples/4');
    expect(newSamplePath('soil')).toBe('/samples/new?type=soil');
  });
});

describe('samples list', () => {
  it('lists samples and switches to the inbox and my tests', async () => {
    signIn(ENGINEER);
    api.on('GET /api/v1/samples/', () =>
      json(200, { count: 1, next: null, previous: null, results: [row()] }),
    );
    goto('/samples');
    renderApp(<App />);
    const u = userEvent.setup();
    const link = await screen.findByRole('link', { name: 'SL26002835' });
    const line = link.closest('tr') as HTMLElement;
    expect(within(line).getByText('جديد — بانتظار الاستلام')).toBeInTheDocument();
    expect(within(line).getByText('0/3')).toBeInTheDocument();
    expect(screen.getByRole('link', { name: 'العينات' })).toBeInTheDocument();
    await u.click(screen.getByRole('tab', { name: 'اختباراتي' }));
    await waitFor(() => {
      const last = api.called('GET /api/v1/samples/').at(-1);
      expect(last?.query.get('tab')).toBe('mine');
    });
    await u.click(screen.getByRole('tab', { name: 'بانتظار الاستلام' }));
    await waitFor(() => {
      const last = api.called('GET /api/v1/samples/').at(-1);
      expect(last?.query.get('tab')).toBe('inbox');
    });
  });

  it('is closed to someone without the samples rights', async () => {
    signIn(['lab.access']);
    goto('/samples');
    renderApp(<App />);
    expect(await screen.findByText(/صلاحية|permission/i)).toBeInTheDocument();
    expect(api.called('GET /api/v1/samples/')).toHaveLength(0);
  });
});

describe('new sample', () => {
  it('picks the type and ticks its default tests', async () => {
    signIn(TECHNICIAN);
    api.on('POST /api/v1/samples/', () => json(201, detail()));
    api.on('GET /api/v1/samples/5/', () => json(200, detail()));
    api.on('GET /api/v1/master/customers/', () =>
      json(200, { count: 1, next: null, previous: null, results: [] }),
    );
    goto('/samples/new');
    renderApp(<App />);
    const u = userEvent.setup();
    await u.click(await screen.findByRole('link', { name: /^تربة/ }));
    expect(await screen.findByRole('checkbox', { name: /Sieve Analysis/ })).toBeChecked();
    expect(screen.getByRole('checkbox', { name: /Atterberg/ })).toBeChecked();
    expect(screen.getByRole('checkbox', { name: /C\.B\.R/ })).not.toBeChecked();
    await u.click(screen.getByRole('checkbox', { name: /C\.B\.R/ }));
    await u.click(screen.getByRole('button', { name: 'حفظ العينة' }));
    await waitFor(() => expect(api.called('POST /api/v1/samples/')).toHaveLength(1));
    const body = api.called('POST /api/v1/samples/')[0]?.body as Record<string, unknown>;
    expect(body.sample_type).toBe('soil');
    expect(body.tests).toEqual(['sieve', 'atter', 'proctor', 'cbr']);
    expect(body).not.toHaveProperty('pay_status');
    expect(await screen.findByTestId('sample-code')).toHaveTextContent('SL26002835');
  });
});

describe('sample detail', () => {
  it('waits for the receipt photos before receiving', async () => {
    signIn(TECHNICIAN);
    api.on('GET /api/v1/samples/5/', () => json(200, detail({ can_approve: false })));
    goto('/samples/5');
    renderApp(<App />);
    const confirm = await screen.findByRole('button', { name: 'تأكيد الاستلام' });
    expect(confirm).toBeDisabled();
    expect(screen.getByText('صورة واحدة على الأقل')).toBeInTheDocument();
    expect(screen.queryByRole('textbox', { name: /توجيه/ })).not.toBeInTheDocument();
  });

  it('lets the engineer assign, decide extra tests and issue', async () => {
    signIn(ENGINEER);
    let current = detail({
      state: 'checking',
      received_on: '2026-12-29',
      tests: [test(11, 'sieve', { done: true, result_name: 'sieve.pdf' })],
      extra_requests: [
        {
          id: 3,
          key: 'cbr',
          name: 'C.B.R',
          reason: 'طلب العميل',
          state: 'pending',
          requested_by_name: 'فني تجريبي',
          requested_at: '2026-12-29T09:00:00+03:00',
        },
      ],
    });
    api.on('GET /api/v1/samples/5/', () => json(200, current));
    api.on('POST /api/v1/samples/5/extra/3/decide/', () => {
      current = { ...current, extra_requests: [] };
      return json(200, current);
    });
    api.on('POST /api/v1/samples/5/issue/', () => {
      current = { ...current, state: 'issued' };
      return json(200, current);
    });
    goto('/samples/5');
    renderApp(<App />);
    const u = userEvent.setup();
    const extra = await screen.findByRole('heading', { name: 'اختبارات إضافية' });
    const section = extra.closest('section') as HTMLElement;
    await u.click(within(section).getByRole('button', { name: 'اعتماد' }));
    await waitFor(() =>
      expect(api.called('POST /api/v1/samples/5/extra/3/decide/')[0]?.body).toEqual({
        approve: true,
      }),
    );
    expect(screen.getByRole('link', { name: 'sieve.pdf' })).toHaveAttribute(
      'href',
      '/api/v1/samples/5/tests/11/result/',
    );
    await u.click(await screen.findByRole('button', { name: 'صدر' }));
    await waitFor(() => expect(api.called('POST /api/v1/samples/5/issue/')).toHaveLength(1));
    expect(await screen.findAllByText('صدر')).not.toHaveLength(0);
  });
});
