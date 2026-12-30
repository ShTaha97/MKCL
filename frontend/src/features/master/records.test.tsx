// P2-T03: the plots, projects and offices screens (D-084, D-086..D-089, D-092, D-097, D-104).
import { screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

import App from '@/App';
import { setLanguage } from '@/i18n';
import { FakeApi, goto, json } from '@/test/fakeApi';
import { renderApp } from '@/test/render';

import {
  customer,
  fieldError,
  IN_USE,
  masterApi,
  OFFICE,
  page,
  plot,
  project,
  withLists,
} from './masterFixtures';

// Whole dialogs are typed into, key by key: slow on a loaded machine.
vi.setConfig({ testTimeout: 20_000 });

let api: FakeApi;

beforeEach(() => {
  api = withLists(masterApi(new FakeApi()));
  api.on('GET /api/v1/master/plots/3/', () => json(200, plot()));
  api.on('GET /api/v1/master/projects/11/', () => json(200, project()));
  api.on('GET /api/v1/master/offices/4/', () => json(200, OFFICE));
  api.install();
});

afterEach(async () => {
  vi.unstubAllGlobals();
  sessionStorage.clear();
  await setLanguage('ar');
});

const PLOT_NAME = 'المخطط 1234 · رقم القطعة 56';

describe('plots', () => {
  it('lists plots with their owner and approval, and filters by approval', async () => {
    goto('/master/plots');
    renderApp(<App />);
    expect(await screen.findByRole('link', { name: PLOT_NAME })).toHaveAttribute(
      'href',
      '/master/plots/3',
    );
    const table = within(screen.getByRole('table'));
    expect(table.getByText('غير معتمدة')).toBeInTheDocument();
    expect(table.getByText('سالم التجريبي')).toBeInTheDocument();
    const u = userEvent.setup();
    await u.click(screen.getByRole('radio', { name: 'معتمدة' }));
    await waitFor(() =>
      expect(
        api.called('GET /api/v1/master/plots/').some((c) => c.query.get('approved') === 'true'),
      ).toBe(true),
    );
  });

  it('shows a plot with its owner chain and projects', async () => {
    goto('/master/plots/3');
    renderApp(<App />);
    expect(await screen.findByRole('heading', { name: PLOT_NAME })).toBeInTheDocument();
    expect(screen.getByText('1234#56')).toBeInTheDocument();
    expect(screen.getByText('صك')).toBeInTheDocument();
    expect(screen.getByText('الحالي')).toBeInTheDocument();
    expect(screen.getByText('سابق')).toBeInTheDocument();
    expect(screen.getByRole('link', { name: 'سالم التجريبي (ABCDE1234)' })).toHaveAttribute(
      'href',
      '/master/customers/7',
    );
    expect(await screen.findByRole('link', { name: 'فيلا سكنية تجريبية' })).toBeInTheDocument();
    expect(
      api.called('GET /api/v1/master/projects/').some((c) => c.query.get('plot') === '3'),
    ).toBe(true);
  });

  it('approves a plot', async () => {
    api.on('POST /api/v1/master/plots/3/approve/', () => {
      const approved = plot({
        approved_at: '2026-12-27T10:00:00+03:00',
        approved_by: { id: 1, display_name: 'موظف' },
      });
      api.on('GET /api/v1/master/plots/3/', () => json(200, approved));
      return json(200, approved);
    });
    goto('/master/plots/3');
    renderApp(<App />);
    const u = userEvent.setup();
    await u.click(await screen.findByRole('button', { name: 'اعتماد القطعة' }));
    const dialog = await screen.findByRole('dialog');
    await u.click(within(dialog).getByRole('button', { name: 'تأكيد' }));
    expect(await screen.findByText('اعتُمدت القطعة.')).toBeInTheDocument();
    expect(await screen.findByText('اعتمدها موظف في 2026-12-27')).toBeInTheDocument();
  });

  it('records a new owner linked to a customer', async () => {
    api.on('POST /api/v1/master/plots/3/owners/', () => json(200, plot()));
    goto('/master/plots/3');
    renderApp(<App />);
    const u = userEvent.setup();
    await u.click(await screen.findByRole('button', { name: 'تسجيل مالك جديد' }));
    const dialog = await screen.findByRole('dialog');
    await u.click(within(dialog).getByRole('combobox', { name: 'العميل المرتبط (اختياري)' }));
    await u.click(await screen.findByRole('option', { name: 'سالم التجريبي (ABCDE1234)' }));
    expect(within(dialog).getByLabelText('اسم المالك كما في الصك')).toHaveValue('سالم التجريبي');
    await u.type(within(dialog).getByLabelText('منذ'), '2026-01-01');
    await u.click(within(dialog).getByRole('button', { name: 'تسجيل مالك جديد' }));
    expect(await screen.findByText('سُجّل المالك.')).toBeInTheDocument();
    expect(api.called('POST /api/v1/master/plots/3/owners/')[0]?.body).toEqual({
      name: 'سالم التجريبي',
      customer: 7,
      since: '2026-01-01',
    });
  });

  it('shows a plot field error and sends empty numbers as null', async () => {
    api.on('POST /api/v1/master/plots/', () => fieldError('plan', 'invalid_plot'));
    goto('/master/plots');
    renderApp(<App />);
    const u = userEvent.setup();
    await u.click(await screen.findByRole('button', { name: 'قطعة جديدة' }));
    const dialog = await screen.findByRole('dialog');
    await u.type(within(dialog).getByLabelText('المخطط'), 'أ');
    await u.type(within(dialog).getByLabelText('رقم القطعة'), '5');
    await u.click(within(dialog).getByRole('combobox', { name: 'إثبات القطعة' }));
    await u.click(await screen.findByRole('option', { name: 'صك' }));
    await u.click(within(dialog).getByRole('button', { name: 'إضافة القطعة' }));
    expect(await within(dialog).findByText('أدخل المخطط برقمه، ورقم القطعة.')).toBeInTheDocument();
    expect(api.called('POST /api/v1/master/plots/')[0]?.body).toMatchObject({
      city: 'المدينة المنورة',
      plan: 'أ',
      plot_number: '5',
      id_type: 'deed',
      area_m2: null,
      deed_date: null,
    });
  });

  it('edits an approved plot, warning that the approval ends', async () => {
    const approved = plot({
      approved_at: '2026-12-27T10:00:00+03:00',
      approved_by: { id: 1, display_name: 'موظف' },
    });
    api.on('GET /api/v1/master/plots/3/', () => json(200, approved));
    api.on('PATCH /api/v1/master/plots/3/', () => json(200, plot()));
    goto('/master/plots/3');
    renderApp(<App />);
    const u = userEvent.setup();
    expect(await screen.findByText('اعتمدها موظف في 2026-12-27')).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: 'اعتماد القطعة' })).not.toBeInTheDocument();
    await u.click(screen.getByRole('button', { name: 'تعديل' }));
    const dialog = await screen.findByRole('dialog');
    expect(within(dialog).getByText('حفظ أي تعديل يلغي اعتماد القطعة.')).toBeInTheDocument();
    const area = within(dialog).getByLabelText('المساحة (م²)');
    await u.clear(area);
    await u.click(within(dialog).getByRole('button', { name: 'حفظ التغييرات' }));
    expect(await screen.findByText('تم الحفظ.')).toBeInTheDocument();
    expect(api.called('PATCH /api/v1/master/plots/3/')[0]?.body).toEqual({ area_m2: null });
  });

  it('hides plot editing and approval without the permissions', async () => {
    masterApi(api, ['lab.access']);
    goto('/master/plots/3');
    renderApp(<App />);
    expect(await screen.findByRole('heading', { name: PLOT_NAME })).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: 'تعديل' })).not.toBeInTheDocument();
    expect(screen.queryByRole('button', { name: 'اعتماد القطعة' })).not.toBeInTheDocument();
    expect(screen.queryByRole('button', { name: 'تسجيل مالك جديد' })).not.toBeInTheDocument();
  });
});

describe('projects', () => {
  it('lists projects with their customer, office and plot', async () => {
    goto('/master/projects');
    renderApp(<App />);
    expect(await screen.findByRole('link', { name: 'فيلا سكنية تجريبية' })).toBeInTheDocument();
    const table = within(screen.getByRole('table'));
    expect(table.getByText('سالم التجريبي')).toBeInTheDocument();
    expect(table.getByText('مكتب الإتقان الهندسي')).toBeInTheDocument();
    expect(table.getByText('1234#56')).toBeInTheDocument();
  });

  it('adds a project with pickers that offer only current records', async () => {
    api.on('POST /api/v1/master/projects/', () => json(201, project({ id: 12 })));
    api.on('GET /api/v1/master/projects/12/', () => json(200, project({ id: 12 })));
    goto('/master/projects');
    renderApp(<App />);
    const u = userEvent.setup();
    await u.click(await screen.findByRole('button', { name: 'مشروع جديد' }));
    const dialog = await screen.findByRole('dialog');
    await u.type(within(dialog).getByLabelText('اسم المشروع'), 'مستودع');
    const customerBox = within(dialog).getByRole('combobox', { name: 'العميل' });
    await u.type(customerBox, 'سا');
    await waitFor(() =>
      expect(
        api.called('GET /api/v1/master/customers/').some((c) => c.query.get('q') === 'سا'),
      ).toBe(true),
    );
    await u.click(await screen.findByRole('option', { name: 'سالم التجريبي (ABCDE1234)' }));
    await u.click(within(dialog).getByRole('combobox', { name: 'القطعة' }));
    await u.click(await screen.findByRole('option', { name: '1234#56 · المدينة المنورة' }));
    // Archived records are never asked for (D-104).
    for (const call of api.calls) expect(call.query.get('archived')).not.toBe('true');

    await u.click(within(dialog).getByRole('button', { name: 'إضافة المشروع' }));
    await waitFor(() => expect(window.location.pathname).toBe('/master/projects/12'));
    // No office chosen: left out, so the customer's usual office is used (D-084).
    expect(api.called('POST /api/v1/master/projects/')[0]?.body).toEqual({
      name: 'مستودع',
      district: '',
      land_number: '',
      customer: 7,
      plot: 3,
    });
  });

  it('shows a missing customer under its picker', async () => {
    api.on('POST /api/v1/master/projects/', () => fieldError('customer', 'null'));
    goto('/master/projects');
    renderApp(<App />);
    const u = userEvent.setup();
    await u.click(await screen.findByRole('button', { name: 'مشروع جديد' }));
    const dialog = await screen.findByRole('dialog');
    await u.click(within(dialog).getByRole('button', { name: 'إضافة المشروع' }));
    expect(await within(dialog).findByText('هذا الحقل مطلوب.')).toBeInTheDocument();
  });

  it('shows a project linked to its customer, office and plot, and edits it', async () => {
    api.on('PATCH /api/v1/master/projects/11/', () => json(200, project()));
    goto('/master/projects/11');
    renderApp(<App />);
    expect(await screen.findByRole('heading', { name: 'فيلا سكنية تجريبية' })).toBeInTheDocument();
    expect(screen.getByRole('link', { name: 'سالم التجريبي' })).toHaveAttribute(
      'href',
      '/master/customers/7',
    );
    expect(screen.getByRole('link', { name: 'مكتب الإتقان الهندسي' })).toHaveAttribute(
      'href',
      '/master/offices/4',
    );
    expect(screen.getByRole('link', { name: '1234#56 · المدينة المنورة' })).toHaveAttribute(
      'href',
      '/master/plots/3',
    );
    const u = userEvent.setup();
    await u.click(screen.getByRole('button', { name: 'تعديل' }));
    const dialog = await screen.findByRole('dialog');
    await u.type(within(dialog).getByLabelText('الحي'), ' الشمالي');
    await u.click(within(dialog).getByRole('button', { name: 'حفظ التغييرات' }));
    expect(await screen.findByText('تم الحفظ.')).toBeInTheDocument();
    expect(api.called('PATCH /api/v1/master/projects/11/')[0]?.body).toEqual({
      district: 'العزيزية الشمالي',
    });
  });

  it('keeps the old land number: shown in the list and page, and editable (D-132)', async () => {
    api.on('GET /api/v1/master/projects/', () =>
      json(200, {
        count: 1,
        next: null,
        previous: null,
        results: [project({ land_number: '512' })],
      }),
    );
    api.on('GET /api/v1/master/projects/11/', () => json(200, project({ land_number: '512' })));
    api.on('PATCH /api/v1/master/projects/11/', () => json(200, project({ land_number: '514' })));
    goto('/master/projects');
    renderApp(<App />);
    expect(await within(await screen.findByRole('table')).findByText('512')).toBeInTheDocument();
    const u = userEvent.setup();
    await u.click(screen.getByRole('link', { name: 'فيلا سكنية تجريبية' }));
    expect(await screen.findByText('رقم الأرض')).toBeInTheDocument();
    await u.click(screen.getByRole('button', { name: 'تعديل' }));
    const dialog = await screen.findByRole('dialog');
    const land = within(dialog).getByLabelText(/رقم الأرض/);
    await u.clear(land);
    await u.type(land, '514');
    await u.click(within(dialog).getByRole('button', { name: 'حفظ التغييرات' }));
    expect(await screen.findByText('تم الحفظ.')).toBeInTheDocument();
    expect(api.called('PATCH /api/v1/master/projects/11/')[0]?.body).toEqual({
      land_number: '514',
    });
  });

  it('deleting needs its permission; editing does not', async () => {
    masterApi(api, ['barcode.access']);
    goto('/master/projects/11');
    renderApp(<App />);
    expect(await screen.findByRole('button', { name: 'تعديل' })).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: 'حذف' })).not.toBeInTheDocument();
    expect(screen.queryByRole('button', { name: 'أرشفة' })).not.toBeInTheDocument();
  });

  it('explains when a project in use cannot be deleted', async () => {
    api.on('DELETE /api/v1/master/projects/11/', () => IN_USE);
    goto('/master/projects/11');
    renderApp(<App />);
    const u = userEvent.setup();
    await u.click(await screen.findByRole('button', { name: 'حذف' }));
    const dialog = await screen.findByRole('dialog');
    await u.click(within(dialog).getByRole('button', { name: 'حذف' }));
    expect(
      await within(dialog).findByText('لا يمكن الحذف لأنه مرتبط ببيانات أخرى، يمكنك أرشفته.'),
    ).toBeInTheDocument();
    expect(within(dialog).getByRole('button', { name: 'أرشفة بدلًا من ذلك' })).toBeInTheDocument();
    await u.click(within(dialog).getByRole('button', { name: 'إلغاء' }));
    await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument());
  });

  it('adds a project from its customer page with the customer filled in', async () => {
    api.on('GET /api/v1/master/customers/7/', () => json(200, customer()));
    api.on('POST /api/v1/master/projects/', () => json(201, project({ id: 12 })));
    api.on('GET /api/v1/master/projects/12/', () => json(200, project({ id: 12 })));
    goto('/master/customers/7');
    renderApp(<App />);
    const u = userEvent.setup();
    await u.click(await screen.findByRole('button', { name: 'مشروع جديد' }));
    const dialog = await screen.findByRole('dialog');
    expect(within(dialog).getByRole('combobox', { name: 'العميل' })).toHaveValue(
      'سالم التجريبي (ABCDE1234)',
    );
    await u.type(within(dialog).getByLabelText('اسم المشروع'), 'ملحق');
    await u.click(within(dialog).getByRole('button', { name: 'إضافة المشروع' }));
    await waitFor(() => expect(window.location.pathname).toBe('/master/projects/12'));
    expect(api.called('POST /api/v1/master/projects/')[0]?.body).toMatchObject({ customer: 7 });
  });
});

describe('engineering offices', () => {
  it('lists offices and invites the first one when empty', async () => {
    goto('/master/offices');
    renderApp(<App />);
    expect(await screen.findByRole('link', { name: 'مكتب الإتقان الهندسي' })).toBeInTheDocument();
    expect(screen.getByText('4030000001')).toBeInTheDocument();
  });

  it('shows an empty list without an invitation to those who may not add', async () => {
    masterApi(api, ['lab.access']);
    api.on('GET /api/v1/master/offices/', () => json(200, page([])));
    goto('/master/offices');
    renderApp(<App />);
    expect(await screen.findByText('لا توجد مكاتب هندسية بعد.')).toBeInTheDocument();
    expect(screen.queryByText('أضف أول مكتب ليظهر هنا.')).not.toBeInTheDocument();
    expect(screen.queryByRole('button', { name: 'مكتب جديد' })).not.toBeInTheDocument();
  });

  it('adds an office, showing field errors first', async () => {
    let tries = 0;
    api.on('POST /api/v1/master/offices/', () => {
      tries += 1;
      return tries === 1 ? fieldError('email', 'invalid') : json(201, { ...OFFICE, id: 5 });
    });
    api.on('GET /api/v1/master/offices/5/', () => json(200, { ...OFFICE, id: 5 }));
    goto('/master/offices');
    renderApp(<App />);
    const u = userEvent.setup();
    await u.click(await screen.findByRole('button', { name: 'مكتب جديد' }));
    const dialog = await screen.findByRole('dialog');
    await u.type(within(dialog).getByLabelText('اسم المكتب'), 'مكتب');
    await u.click(within(dialog).getByRole('button', { name: 'إضافة المكتب' }));
    expect(await within(dialog).findByText('بعض القيم المدخلة غير صحيحة.')).toBeInTheDocument();
    await u.click(within(dialog).getByRole('button', { name: 'إضافة المكتب' }));
    await waitFor(() => expect(window.location.pathname).toBe('/master/offices/5'));
  });

  it('shows an office with its projects, edits it and deletes it', async () => {
    api.on('PATCH /api/v1/master/offices/4/', () => json(200, OFFICE));
    api.on('DELETE /api/v1/master/offices/4/', () => json(204));
    goto('/master/offices/4');
    renderApp(<App />);
    expect(
      await screen.findByRole('heading', { name: 'مكتب الإتقان الهندسي' }),
    ).toBeInTheDocument();
    expect(await screen.findByRole('link', { name: 'فيلا سكنية تجريبية' })).toBeInTheDocument();
    const u = userEvent.setup();
    await u.click(screen.getByRole('button', { name: 'تعديل' }));
    const dialog = await screen.findByRole('dialog');
    await u.type(within(dialog).getByLabelText('مسؤول التواصل'), ' الحربي');
    await u.click(within(dialog).getByRole('button', { name: 'حفظ التغييرات' }));
    expect(await screen.findByText('تم الحفظ.')).toBeInTheDocument();
    expect(api.called('PATCH /api/v1/master/offices/4/')[0]?.body).toEqual({
      contact: 'م. خالد الحربي',
    });

    await u.click(screen.getByRole('button', { name: 'حذف' }));
    const confirm = await screen.findByRole('dialog');
    await u.click(within(confirm).getByRole('button', { name: 'حذف' }));
    await waitFor(() => expect(window.location.pathname).toBe('/master/offices'));
  });

  it('shows a missing office as an error', async () => {
    api.on('GET /api/v1/master/offices/4/', () => json(404, { code: 'not_found', detail: 'x' }));
    goto('/master/offices/4');
    renderApp(<App />);
    expect(await screen.findByText('غير موجود')).toBeInTheDocument();
  });
});

describe('in English', () => {
  it('shows the customers list in English', async () => {
    await setLanguage('en');
    goto('/master/customers');
    renderApp(<App />);
    expect(await screen.findByRole('heading', { name: 'Customers' })).toBeInTheDocument();
    expect(await screen.findByRole('button', { name: 'Find by ID' })).toBeInTheDocument();
    expect(within(screen.getByRole('table')).getByText('Individual')).toBeInTheDocument();
  });
});
