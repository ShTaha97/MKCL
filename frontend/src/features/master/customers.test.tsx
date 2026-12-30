// P2-T03: the customers screens (D-082..D-085, D-089, D-101..D-104).
import { screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

import App from '@/App';
import { setLanguage } from '@/i18n';
import { FakeApi, goto, json } from '@/test/fakeApi';
import { renderApp } from '@/test/render';

import { customer, fieldError, IN_USE, masterApi, page, withLists } from './masterFixtures';

// Whole dialogs are typed into, key by key: slow on a loaded machine.
vi.setConfig({ testTimeout: 20_000 });

let api: FakeApi;

beforeEach(() => {
  api = withLists(masterApi(new FakeApi()));
  api.on('GET /api/v1/master/customers/7/', () => json(200, customer()));
  api.on('GET /api/v1/master/customers/duplicates/', () => json(200, []));
  api.install();
});

afterEach(async () => {
  vi.unstubAllGlobals();
  sessionStorage.clear();
  await setLanguage('ar');
});

describe('customers list', () => {
  it('lists customers and links each to its page', async () => {
    goto('/master/customers');
    renderApp(<App />);
    expect(await screen.findByRole('heading', { name: 'العملاء' })).toBeInTheDocument();
    expect(await screen.findByRole('link', { name: 'سالم التجريبي' })).toHaveAttribute(
      'href',
      '/master/customers/7',
    );
    expect(screen.getByText('ABCDE1234')).toBeInTheDocument();
    expect(within(screen.getByRole('table')).getByText('فرد')).toBeInTheDocument();
    const nav = within(screen.getByRole('group', { name: 'البيانات الأساسية' }));
    expect(nav.getByRole('link', { name: 'العملاء' })).toBeInTheDocument();
    expect(nav.getByRole('link', { name: 'قطع الأراضي' })).toBeInTheDocument();
  });

  it('searches, filters archived and by kind on the server', async () => {
    goto('/master/customers');
    renderApp(<App />);
    const u = userEvent.setup();
    await u.type(await screen.findByLabelText('بحث'), 'سالم');
    const calls = () => api.called('GET /api/v1/master/customers/');
    await waitFor(() => expect(calls().some((c) => c.query.get('q') === 'سالم')).toBe(true));
    await u.click(screen.getByRole('radio', { name: 'المؤرشفة' }));
    await waitFor(() => expect(calls().some((c) => c.query.get('archived') === 'true')).toBe(true));
    await u.click(screen.getByRole('combobox', { name: 'النوع' }));
    await u.click(await screen.findByRole('option', { name: 'شركة' }));
    await waitFor(() => expect(calls().some((c) => c.query.get('kind') === 'company')).toBe(true));
  });

  it('invites the first customer when there are none', async () => {
    api.on('GET /api/v1/master/customers/', () => json(200, page([])));
    goto('/master/customers');
    renderApp(<App />);
    expect(await screen.findByText('لا يوجد عملاء بعد.')).toBeInTheDocument();
    expect(screen.getByText('أضف أول عميل ليظهر هنا.')).toBeInTheDocument();
    expect(screen.getAllByRole('button', { name: 'عميل جديد' })).toHaveLength(2);
  });

  it('says nothing matches when a search finds nothing, and pages', async () => {
    api.on('GET /api/v1/master/customers/', (call) =>
      call.query.get('q')
        ? json(200, page([]))
        : json(200, { ...page([customer()], { next: 'x' }), count: 60 }),
    );
    goto('/master/customers');
    renderApp(<App />);
    const u = userEvent.setup();
    await u.click(await screen.findByRole('button', { name: 'التالي' }));
    await waitFor(() =>
      expect(
        api.called('GET /api/v1/master/customers/').some((c) => c.query.get('page') === '2'),
      ).toBe(true),
    );
    await u.type(screen.getByLabelText('بحث'), 'zz');
    expect(await screen.findByText('لا توجد نتائج مطابقة.')).toBeInTheDocument();
  });

  it('hides adding and find-by-ID without the permissions', async () => {
    masterApi(api, ['lab.access']);
    goto('/master/customers');
    renderApp(<App />);
    expect(await screen.findByRole('link', { name: 'سالم التجريبي' })).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: 'عميل جديد' })).not.toBeInTheDocument();
    expect(screen.queryByRole('button', { name: 'بحث برقم الهوية' })).not.toBeInTheDocument();
  });

  it('is refused outside both sections', async () => {
    masterApi(api, ['admin.audit.view']);
    sessionStorage.clear();
    goto('/master/customers');
    renderApp(<App />);
    expect(await screen.findByText('ليست لديك صلاحية لفتح هذه الشاشة.')).toBeInTheDocument();
    expect(api.called('GET /api/v1/master/customers/')).toHaveLength(0);
  });
});

describe('adding a customer', () => {
  it('warns about similar customers, archived ones marked, and still adds', async () => {
    api.on('GET /api/v1/master/customers/duplicates/', () =>
      json(200, [
        {
          id: 7,
          code: 'ABCDE1234',
          name: 'سالم التجريبي',
          mobile: '0551234567',
          is_archived: false,
        },
        { id: 8, code: 'FGHJK5678', name: 'سالم التجريبى', mobile: '', is_archived: true },
      ]),
    );
    api.on('POST /api/v1/master/customers/', () => json(201, customer({ id: 9 })));
    api.on('GET /api/v1/master/customers/9/', () => json(200, customer({ id: 9 })));
    goto('/master/customers');
    renderApp(<App />);
    const u = userEvent.setup();
    await u.click(await screen.findByRole('button', { name: 'عميل جديد' }));
    const dialog = await screen.findByRole('dialog');
    await u.type(within(dialog).getByLabelText('الاسم'), 'سالم');
    await u.type(within(dialog).getByLabelText('الجوال'), '0551234567');

    expect(await within(dialog).findByText('عملاء مشابهون')).toBeInTheDocument();
    expect(within(dialog).getByRole('link', { name: 'سالم التجريبي' })).toHaveAttribute(
      'href',
      '/master/customers/7',
    );
    expect(within(dialog).getByText('مؤرشف')).toBeInTheDocument();
    const asked = api.called('GET /api/v1/master/customers/duplicates/').at(-1);
    expect(asked?.query.get('name')).toBe('سالم');
    expect(asked?.query.get('mobile')).toBe('0551234567');

    await u.click(within(dialog).getByRole('button', { name: 'إضافة العميل' }));
    await waitFor(() => expect(window.location.pathname).toBe('/master/customers/9'));
    expect(api.called('POST /api/v1/master/customers/')[0]?.body).toMatchObject({
      name: 'سالم',
      kind: 'individual',
      mobile: '0551234567',
      usual_office: null,
    });
  });

  it('shows the server field errors under their fields', async () => {
    api.on('POST /api/v1/master/customers/', () => fieldError('id_number', 'duplicate'));
    goto('/master/customers');
    renderApp(<App />);
    const u = userEvent.setup();
    await u.click(await screen.findByRole('button', { name: 'عميل جديد' }));
    const dialog = await screen.findByRole('dialog');
    await u.type(within(dialog).getByLabelText('الاسم'), 'عميل');
    await u.type(within(dialog).getByLabelText('رقم الهوية/السجل'), '1023456789');
    await u.click(within(dialog).getByRole('button', { name: 'إضافة العميل' }));
    expect(await within(dialog).findByText('رقم الهوية/السجل مسجّل لعميل آخر.')).toBeInTheDocument();
  });

  it('shows errors of other fields at the top', async () => {
    api.on('POST /api/v1/master/customers/', () => fieldError('non_field_errors', 'invalid'));
    goto('/master/customers');
    renderApp(<App />);
    const u = userEvent.setup();
    await u.click(await screen.findByRole('button', { name: 'عميل جديد' }));
    const dialog = await screen.findByRole('dialog');
    await u.click(within(dialog).getByRole('button', { name: 'إضافة العميل' }));
    expect(await within(dialog).findByText('بعض القيم المدخلة غير صحيحة.')).toBeInTheDocument();
  });
});

describe('finding by ID', () => {
  it('posts the number and lists the matches', async () => {
    api.on('POST /api/v1/master/customers/find-by-id/', (call) =>
      (call.body as { id_number: string }).id_number === '1023456789'
        ? json(200, [customer({ is_archived: true })])
        : json(200, []),
    );
    goto('/master/customers');
    renderApp(<App />);
    const u = userEvent.setup();
    await u.click(await screen.findByRole('button', { name: 'بحث برقم الهوية' }));
    const dialog = await screen.findByRole('dialog');
    await u.type(within(dialog).getByLabelText('رقم الهوية/السجل'), '1023456789');
    await u.click(within(dialog).getByRole('button', { name: 'بحث' }));
    expect(await within(dialog).findByRole('link', { name: 'سالم التجريبي' })).toBeInTheDocument();
    expect(within(dialog).getByText('مؤرشف')).toBeInTheDocument();
    // Never in the address (D-103).
    for (const call of api.calls) expect(call.query.toString()).not.toContain('1023456789');

    await u.clear(within(dialog).getByLabelText('رقم الهوية/السجل'));
    await u.type(within(dialog).getByLabelText('رقم الهوية/السجل'), '1111111111');
    await u.click(within(dialog).getByRole('button', { name: 'بحث' }));
    expect(await within(dialog).findByText('لا يوجد عميل بهذا الرقم.')).toBeInTheDocument();
  });

  it('shows an invalid number under the field', async () => {
    api.on('POST /api/v1/master/customers/find-by-id/', () =>
      fieldError('id_number', 'invalid_id_number'),
    );
    goto('/master/customers');
    renderApp(<App />);
    const u = userEvent.setup();
    await u.click(await screen.findByRole('button', { name: 'بحث برقم الهوية' }));
    const dialog = await screen.findByRole('dialog');
    await u.type(within(dialog).getByLabelText('رقم الهوية/السجل'), '12');
    await u.click(within(dialog).getByRole('button', { name: 'بحث' }));
    expect(await within(dialog).findByText('أدخل من 5 إلى 20 رقمًا.')).toBeInTheDocument();
  });
});

describe('a customer page', () => {
  it('shows the details, the usual office and the projects', async () => {
    goto('/master/customers/7');
    renderApp(<App />);
    expect(await screen.findByRole('heading', { name: 'سالم التجريبي' })).toBeInTheDocument();
    expect(screen.getByRole('link', { name: 'مكتب الإتقان الهندسي' })).toHaveAttribute(
      'href',
      '/master/offices/4',
    );
    expect(await screen.findByRole('link', { name: 'فيلا سكنية تجريبية' })).toHaveAttribute(
      'href',
      '/master/projects/11',
    );
    expect(
      api.called('GET /api/v1/master/projects/').some((c) => c.query.get('customer') === '7'),
    ).toBe(true);
    expect(screen.getByText('عميل تجريبي')).toBeInTheDocument();
  });

  it('shows the full ID only on request', async () => {
    api.on('GET /api/v1/master/customers/7/id-number/', () =>
      json(200, { id_number: '1023456789' }),
    );
    goto('/master/customers/7');
    renderApp(<App />);
    const u = userEvent.setup();
    expect(await screen.findByText('••••••6789')).toBeInTheDocument();
    expect(api.called('GET /api/v1/master/customers/7/id-number/')).toHaveLength(0);
    await u.click(screen.getByRole('button', { name: 'إظهار الرقم' }));
    expect(await screen.findByText('1023456789')).toBeInTheDocument();
    await u.click(screen.getByRole('button', { name: 'إخفاء الرقم' }));
    expect(await screen.findByText('••••••6789')).toBeInTheDocument();
  });

  it('shows a refused reveal', async () => {
    api.on('GET /api/v1/master/customers/7/id-number/', () =>
      json(403, { code: 'permission_denied', detail: 'x' }),
    );
    goto('/master/customers/7');
    renderApp(<App />);
    const u = userEvent.setup();
    await u.click(await screen.findByRole('button', { name: 'إظهار الرقم' }));
    expect(await screen.findByRole('alert')).toHaveTextContent('ليست لديك صلاحية لهذا الإجراء.');
  });

  it('hides show-ID and the actions without the permissions', async () => {
    masterApi(api, ['barcode.access']);
    goto('/master/customers/7');
    renderApp(<App />);
    expect(await screen.findByText('••••••6789')).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: 'إظهار الرقم' })).not.toBeInTheDocument();
    expect(screen.queryByRole('button', { name: 'تعديل' })).not.toBeInTheDocument();
    expect(screen.queryByRole('button', { name: 'حذف' })).not.toBeInTheDocument();
    expect(screen.queryByRole('button', { name: 'أرشفة' })).not.toBeInTheDocument();
  });

  it('edits only what changed, checking duplicates without itself', async () => {
    api.on('PATCH /api/v1/master/customers/7/', () => json(200, customer({ name: 'سالم الجديد' })));
    goto('/master/customers/7');
    renderApp(<App />);
    const u = userEvent.setup();
    await u.click(await screen.findByRole('button', { name: 'تعديل' }));
    const dialog = await screen.findByRole('dialog');
    const name = within(dialog).getByLabelText('الاسم');
    await u.clear(name);
    await u.type(name, 'سالم الجديد');
    await waitFor(() =>
      expect(
        api
          .called('GET /api/v1/master/customers/duplicates/')
          .some((c) => c.query.get('exclude') === '7'),
      ).toBe(true),
    );
    await u.click(within(dialog).getByRole('button', { name: 'حفظ التغييرات' }));
    expect(await screen.findByText('تم الحفظ.')).toBeInTheDocument();
    expect(api.called('PATCH /api/v1/master/customers/7/')[0]?.body).toEqual({
      name: 'سالم الجديد',
    });
  });

  it('offers to archive a customer that cannot be deleted', async () => {
    api.on('DELETE /api/v1/master/customers/7/', () => IN_USE);
    api.on('POST /api/v1/master/customers/7/archive/', () =>
      json(200, customer({ is_archived: true })),
    );
    goto('/master/customers/7');
    renderApp(<App />);
    const u = userEvent.setup();
    await u.click(await screen.findByRole('button', { name: 'حذف' }));
    const dialog = await screen.findByRole('dialog');
    expect(within(dialog).getByText('يُحذف نهائيًا، ولا يمكن التراجع عن ذلك.')).toBeInTheDocument();
    await u.click(within(dialog).getByRole('button', { name: 'حذف' }));
    expect(
      await within(dialog).findByText('لا يمكن الحذف لأنه مرتبط ببيانات أخرى، يمكنك أرشفته.'),
    ).toBeInTheDocument();
    api.on('GET /api/v1/master/customers/7/', () => json(200, customer({ is_archived: true })));
    await u.click(within(dialog).getByRole('button', { name: 'أرشفة بدلًا من ذلك' }));
    expect(await screen.findByText('تمت الأرشفة.')).toBeInTheDocument();
    expect(api.called('POST /api/v1/master/customers/7/archive/')).toHaveLength(1);
    expect(await screen.findByRole('button', { name: 'استعادة' })).toBeInTheDocument();
    expect(screen.getByText('هذا السجل مؤرشف: لا يظهر في قوائم الاختيار.')).toBeInTheDocument();
  });

  it('deletes an unused customer and goes back to the list', async () => {
    api.on('DELETE /api/v1/master/customers/7/', () => json(204));
    goto('/master/customers/7');
    renderApp(<App />);
    const u = userEvent.setup();
    await u.click(await screen.findByRole('button', { name: 'حذف' }));
    const dialog = await screen.findByRole('dialog');
    await u.click(within(dialog).getByRole('button', { name: 'حذف' }));
    await waitFor(() => expect(window.location.pathname).toBe('/master/customers'));
  });

  it('restores an archived customer', async () => {
    api.on('GET /api/v1/master/customers/7/', () => json(200, customer({ is_archived: true })));
    api.on('POST /api/v1/master/customers/7/restore/', () => json(200, customer()));
    goto('/master/customers/7');
    renderApp(<App />);
    const u = userEvent.setup();
    await u.click(await screen.findByRole('button', { name: 'استعادة' }));
    const dialog = await screen.findByRole('dialog');
    await u.click(within(dialog).getByRole('button', { name: 'تأكيد' }));
    expect(await screen.findByText('تمت الاستعادة.')).toBeInTheDocument();
  });
});
