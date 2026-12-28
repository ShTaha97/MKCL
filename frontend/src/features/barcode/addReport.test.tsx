// P3-T07: adding a report: the suggested number, the customer's only project picked for
// you, the office from the project, the people, and the master forms reused.
import { screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

import App from '@/App';
import { setLanguage } from '@/i18n';
import { FakeApi, goto, json } from '@/test/fakeApi';
import { renderApp } from '@/test/render';

import { barcodeApi, ENGINEER, page, report } from './barcodeFixtures';
import { customer, OFFICE, project } from '../master/masterFixtures';

vi.setConfig({ testTimeout: 30_000 });

let api: FakeApi;

beforeEach(() => {
  api = barcodeApi(new FakeApi());
  api.on('GET /api/v1/barcode/reports/next-number/', () =>
    json(200, { next: 'MGFD-17957', last: 'MGFD-17956' }),
  );
  api.on('GET /api/v1/master/customers/', () => json(200, page([customer()])));
  api.on('GET /api/v1/master/offices/', () => json(200, page([OFFICE])));
  api.on('GET /api/v1/master/projects/', () => json(200, page([project()])));
  api.on('POST /api/v1/barcode/reports/', () => json(201, report({ status: 1 })));
  api.on('GET /api/v1/barcode/reports/21/', () => json(200, report({ status: 1 })));
  api.on('GET /api/v1/barcode/reports/21/history/', () => json(200, []));
  api.install();
});

afterEach(async () => {
  vi.unstubAllGlobals();
  sessionStorage.clear();
  await setLanguage('ar');
});

async function open() {
  goto('/barcode/reports/new');
  renderApp(<App />);
  await screen.findByRole('button', { name: 'إضافة التقرير' });
  return userEvent.setup();
}

async function pick(u: ReturnType<typeof userEvent.setup>, box: string, option: string) {
  await u.click(screen.getByRole('combobox', { name: box }));
  await u.click(await screen.findByRole('option', { name: option }));
}

describe('add report', () => {
  it('suggests the next number, picks the only project and its office, and saves', async () => {
    const u = await open();
    await pick(u, 'نوع التقرير', 'تقرير فحص التربة التجريبي (MGFD)');
    await waitFor(() => expect(screen.getByLabelText('رقم التقرير')).toHaveValue('MGFD-17957'));
    expect(api.called('GET /api/v1/barcode/reports/next-number/').at(-1)?.query.get('type')).toBe(
      '5',
    );

    await pick(u, 'العميل', 'سالم التجريبي (ABCDE1234)');
    await waitFor(() =>
      expect(screen.getByRole('combobox', { name: 'المشروع' })).toHaveValue('فيلا سكنية تجريبية'),
    );
    expect(
      api.called('GET /api/v1/master/projects/').some((c) => c.query.get('customer') === '7'),
    ).toBe(true);
    expect(screen.getByRole('combobox', { name: 'المكتب الهندسي' })).toHaveValue(OFFICE.name);

    await pick(u, 'الموظف المسؤول', 'موظف تجريبي');
    await pick(u, 'المشرف', 'مشرف تجريبي');
    await u.click(screen.getByRole('button', { name: 'إضافة التقرير' }));

    await waitFor(() => expect(window.location.pathname).toBe('/barcode/reports/21'));
    expect(api.called('POST /api/v1/barcode/reports/')[0]?.body).toEqual({
      number: 'MGFD-17957',
      type: 5,
      project: 11,
      office: OFFICE.id,
      responsible: 1,
      approver: 2,
    });
  });

  it('keeps a number the person typed', async () => {
    const u = await open();
    await u.type(screen.getByLabelText('رقم التقرير'), 'MGFD-1');
    await pick(u, 'نوع التقرير', 'تقرير فحص التربة التجريبي (MGFD)');
    await waitFor(() =>
      expect(api.called('GET /api/v1/barcode/reports/next-number/')).toHaveLength(1),
    );
    // Choosing the type takes the suggestion again, until the person types.
    await waitFor(() => expect(screen.getByLabelText('رقم التقرير')).toHaveValue('MGFD-17957'));
    await u.clear(screen.getByLabelText('رقم التقرير'));
    await u.type(screen.getByLabelText('رقم التقرير'), 'MGFD-20000');
    expect(screen.getByLabelText('رقم التقرير')).toHaveValue('MGFD-20000');
  });

  it('says when a type has no number to follow', async () => {
    api.on('GET /api/v1/barcode/reports/next-number/', () => json(200, { next: '', last: '' }));
    const u = await open();
    await pick(u, 'نوع التقرير', 'تقرير فحص التربة التجريبي (MGFD)');
    expect(await screen.findByText(/لا توجد تقارير سابقة من هذا النوع/)).toBeInTheDocument();
  });

  it('shows the server field errors', async () => {
    api.on('POST /api/v1/barcode/reports/', () =>
      json(400, {
        code: 'invalid',
        detail: '',
        fields: {
          number: [{ code: 'invalid_number', message: '' }],
          project: [{ code: 'null', message: '' }],
          non_field_errors: [{ code: 'permission_denied', message: '' }],
        },
      }),
    );
    const u = await open();
    await u.click(screen.getByRole('button', { name: 'إضافة التقرير' }));
    expect(
      await screen.findByText('اكتب رقم التقرير بحروف إنجليزية وأرقام، مثل MGFD-17956.'),
    ).toBeInTheDocument();
    expect(screen.getByText('هذا الحقل مطلوب.')).toBeInTheDocument();
    expect(screen.getByText('ليست لديك صلاحية لهذا الإجراء.')).toBeInTheDocument();
  });

  it('adds a customer with the master form and keeps it chosen', async () => {
    api.on('GET /api/v1/master/customers/duplicates/', () => json(200, []));
    api.on('POST /api/v1/master/customers/', () =>
      json(201, customer({ id: 8, name: 'عميل تجريبي جديد', code: 'ZZZZZ0001' })),
    );
    api.on('GET /api/v1/master/projects/', () => json(200, page([])));
    const u = await open();
    await u.click(screen.getByRole('button', { name: 'عميل جديد' }));
    const dialog = await screen.findByRole('dialog');
    await u.type(within(dialog).getByLabelText('الاسم'), 'عميل تجريبي جديد');
    await u.click(within(dialog).getByRole('button', { name: 'إضافة العميل' }));
    await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument());
    expect(screen.getByRole('combobox', { name: 'العميل' })).toHaveValue(
      'عميل تجريبي جديد (ZZZZZ0001)',
    );
    expect(window.location.pathname).toBe('/barcode/reports/new');
  });

  it('adds a project for the chosen customer and picks it', async () => {
    api.on('GET /api/v1/master/projects/', () => json(200, page([])));
    api.on('POST /api/v1/master/projects/', () =>
      json(201, project({ id: 12, name: 'مشروع تجريبي جديد' })),
    );
    const u = await open();
    await u.click(screen.getByRole('button', { name: 'مشروع جديد' }));
    const dialog = await screen.findByRole('dialog');
    await u.type(within(dialog).getByLabelText('اسم المشروع'), 'مشروع تجريبي جديد');
    await u.click(within(dialog).getByRole('button', { name: 'إضافة المشروع' }));
    await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument());
    expect(screen.getByRole('combobox', { name: 'المشروع' })).toHaveValue('مشروع تجريبي جديد');
    expect(screen.getByRole('combobox', { name: 'العميل' })).toHaveValue(
      'سالم التجريبي (ABCDE1234)',
    );
  });

  it('does not offer a new customer without master.customer.create', async () => {
    api = barcodeApi(new FakeApi(), ENGINEER);
    api.on('GET /api/v1/master/customers/', () => json(200, page([])));
    api.on('GET /api/v1/master/projects/', () => json(200, page([])));
    api.on('GET /api/v1/master/offices/', () => json(200, page([])));
    api.install();
    await open();
    expect(screen.queryByRole('button', { name: 'عميل جديد' })).not.toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'مشروع جديد' })).toBeInTheDocument();
  });
});
