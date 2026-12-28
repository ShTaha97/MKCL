// P3-T07: one report: flags show and hide actions, reject needs a reason, uploads,
// downloads and the in-page view, previous versions, the edit panel, history and notes.
import { fireEvent, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

import App from '@/App';
import { setLanguage } from '@/i18n';
import { FakeApi, goto, json } from '@/test/fakeApi';
import { renderApp } from '@/test/render';

import { barcodeApi, page, PEOPLE, report } from './barcodeFixtures';

vi.setConfig({ testTimeout: 20_000 });

const ALL_FLAGS = {
  edit: true,
  editppl: true,
  upload: true,
  send: true,
  reject: true,
  final: true,
  reup: true,
  restamp: true,
  delete: true,
  vdel: true,
  versions: true,
  note: true,
};

const HISTORY = [
  {
    id: 1,
    kind: 'history',
    action: 'status',
    text: 'تم تغيير الحالة من قيد التنفيذ إلى تم رفع التقرير.',
    at: '2026-12-21T09:00:00+03:00',
    author: PEOPLE[0],
    author_label: 'موظف تجريبي',
  },
  {
    id: 2,
    kind: 'note',
    action: '',
    text: 'ملاحظة تجريبية',
    at: '2026-12-21T10:00:00+03:00',
    author: null,
    author_label: 'مستخدم قديم',
  },
];

function version(number: number, overrides: Record<string, unknown> = {}) {
  return {
    number,
    original_name: `نسخة-${String(number)}.pdf`,
    uploaded_by: PEOPLE[0],
    uploaded_at: '2026-12-21T09:00:00+03:00',
    confirmed_by: null,
    confirmed_at: null,
    has_original: true,
    has_stamped: false,
    is_current: false,
    is_live: false,
    ...overrides,
  };
}

let api: FakeApi;

function show(overrides: Record<string, unknown> = {}) {
  api.on('GET /api/v1/barcode/reports/21/', () => json(200, report(overrides)));
}

beforeEach(() => {
  api = barcodeApi(new FakeApi());
  show();
  api.on('GET /api/v1/barcode/reports/21/history/', () => json(200, HISTORY));
  api.on('GET /api/v1/barcode/reports/21/versions/', () =>
    json(200, [
      version(3, { is_current: true }),
      version(2, {
        is_live: true,
        has_stamped: true,
        confirmed_at: '2026-12-22T10:00:00+03:00',
      }),
      version(1),
    ]),
  );
  api.on('GET /api/v1/barcode/reports/', () => json(200, page([])));
  api.on('GET /api/v1/master/projects/', () => json(200, page([])));
  api.on('GET /api/v1/master/offices/', () => json(200, page([])));
  api.install();
});

afterEach(async () => {
  vi.unstubAllGlobals();
  sessionStorage.clear();
  await setLanguage('ar');
});

async function open() {
  goto('/barcode/reports/21');
  renderApp(<App />);
  await screen.findByRole('heading', { name: 'MGFD-17956' });
  return userEvent.setup();
}

describe('report page', () => {
  it('shows the details and the history', async () => {
    await open();
    expect(screen.getAllByText('بانتظار الموافقة النهائية').length).toBeGreaterThan(0);
    expect(screen.getByRole('link', { name: 'فيلا سكنية تجريبية' })).toHaveAttribute(
      'href',
      '/master/projects/11',
    );
    expect(screen.getByText('مشرف تجريبي')).toBeInTheDocument();
    expect(await screen.findByText(/تم تغيير الحالة من قيد التنفيذ/)).toBeInTheDocument();
    expect(screen.getByText('ملاحظة تجريبية')).toBeInTheDocument();
    expect(screen.getByText(/مستخدم قديم/)).toBeInTheDocument();
  });

  it('hides every action whose flag is off', async () => {
    await open();
    for (const name of [
      'تعديل',
      'تغيير المسؤول والمشرف',
      'رفع التقرير',
      'رفع نسخة جديدة',
      'إرسال للاعتماد النهائي',
      'اعتماد نهائي',
      'رفض التقرير',
      'إعادة الختم',
      'حذف التقرير',
    ]) {
      expect(screen.queryByRole('button', { name })).not.toBeInTheDocument();
    }
    expect(screen.queryByRole('heading', { name: 'النسخ السابقة' })).not.toBeInTheDocument();
    // Notes stay open to anyone who sees the report.
    expect(screen.getByLabelText('ملاحظة جديدة')).toBeInTheDocument();
  });

  it('shows the actions whose flags are on', async () => {
    show({ flags: ALL_FLAGS });
    await open();
    for (const name of [
      'تعديل',
      'تغيير المسؤول والمشرف',
      'استبدال الملف',
      'رفع نسخة جديدة',
      'إرسال للاعتماد النهائي',
      'اعتماد نهائي',
      'رفض التقرير',
      'إعادة الختم',
      'حذف التقرير',
    ]) {
      expect(screen.getByRole('button', { name })).toBeInTheDocument();
    }
    expect(await screen.findByRole('heading', { name: 'النسخ السابقة' })).toBeInTheDocument();
  });

  it('needs a reason to reject', async () => {
    show({ flags: { reject: true } });
    api.on('POST /api/v1/barcode/reports/21/reject/', () =>
      json(200, report({ status: 4, flags: {} })),
    );
    const u = await open();
    await u.click(screen.getByRole('button', { name: 'رفض التقرير' }));
    const dialog = await screen.findByRole('dialog');
    await u.click(within(dialog).getByRole('button', { name: 'رفض التقرير' }));
    expect(within(dialog).getByText('اكتب سبب الرفض.')).toBeInTheDocument();
    expect(api.called('POST /api/v1/barcode/reports/21/reject/')).toHaveLength(0);

    await u.type(within(dialog).getByLabelText('سبب الرفض'), 'الختم غير واضح');
    await u.click(within(dialog).getByRole('button', { name: 'رفض التقرير' }));
    expect(await screen.findByText('رُفض التقرير.')).toBeInTheDocument();
    expect(api.called('POST /api/v1/barcode/reports/21/reject/')[0]?.body).toEqual({
      reason: 'الختم غير واضح',
    });
    // The page now shows the report the server answered with.
    expect(screen.getAllByText('تم رفض التقرير').length).toBeGreaterThan(0);
    expect(screen.queryByRole('button', { name: 'رفض التقرير' })).not.toBeInTheDocument();
  });

  it('shows the server reason error under the field', async () => {
    show({ flags: { reject: true } });
    api.on('POST /api/v1/barcode/reports/21/reject/', () =>
      json(400, {
        code: 'invalid',
        detail: '',
        fields: { reason: [{ code: 'reason_required', message: '' }] },
      }),
    );
    const u = await open();
    await u.click(screen.getByRole('button', { name: 'رفض التقرير' }));
    const dialog = await screen.findByRole('dialog');
    await u.type(within(dialog).getByLabelText('سبب الرفض'), '   x');
    await u.click(within(dialog).getByRole('button', { name: 'رفض التقرير' }));
    expect(await within(dialog).findByText('اكتب سبب الرفض.')).toBeInTheDocument();
  });

  it.each([
    ['send', 'إرسال للاعتماد النهائي', 'أُرسل التقرير للاعتماد النهائي.', 'send'],
    ['final', 'اعتماد نهائي', 'اعتُمد التقرير وخُتم.', 'final-approve'],
    ['restamp', 'إعادة الختم', 'أُعيد ختم التقرير.', 'restamp'],
  ])('runs %s after a confirmation', async (flag, button, done, path) => {
    show({ flags: { [flag]: true } });
    api.on(`POST /api/v1/barcode/reports/21/${path}/`, () => json(200, report({ status: 5 })));
    const u = await open();
    await u.click(screen.getByRole('button', { name: button }));
    const dialog = await screen.findByRole('dialog');
    await u.click(within(dialog).getByRole('button', { name: button }));
    expect(await screen.findByText(done)).toBeInTheDocument();
    expect(api.called(`POST /api/v1/barcode/reports/21/${path}/`)).toHaveLength(1);
  });

  it('explains a stamping error', async () => {
    show({ flags: { final: true } });
    api.on('POST /api/v1/barcode/reports/21/final-approve/', () =>
      json(422, { code: 'pdf_encrypted', detail: '' }),
    );
    const u = await open();
    await u.click(screen.getByRole('button', { name: 'اعتماد نهائي' }));
    const dialog = await screen.findByRole('dialog');
    await u.click(within(dialog).getByRole('button', { name: 'اعتماد نهائي' }));
    expect(await within(dialog).findByText('التقرير محمي بكلمة مرور')).toBeInTheDocument();
    await u.click(within(dialog).getByRole('button', { name: 'إلغاء' }));
    await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument());
  });

  it('deletes the report and returns to the list', async () => {
    show({ flags: { delete: true } });
    api.on('DELETE /api/v1/barcode/reports/21/', () => json(204));
    const u = await open();
    await u.click(screen.getByRole('button', { name: 'حذف التقرير' }));
    const dialog = await screen.findByRole('dialog');
    expect(within(dialog).getByText(/ولا تُمسح ملفاته/)).toBeInTheDocument();
    await u.click(within(dialog).getByRole('button', { name: 'حذف التقرير' }));
    await waitFor(() => expect(window.location.pathname).toBe('/barcode/reports'));
  });

  it('uploads the PDF in parts, then attaches it', async () => {
    show({ flags: { upload: true }, has_file: false, current_version: null, status: 1 });
    api.on('POST /api/v1/uploads/', () =>
      json(201, { id: 'u-1', part_size: 1024, part_count: 1, expires_at: '' }),
    );
    api.on('PUT /api/v1/uploads/u-1/parts/0/', () => json(200, { received: 1 }));
    api.on('POST /api/v1/uploads/u-1/complete/', () => json(201, { file: { id: 'f-9' } }));
    api.on('POST /api/v1/barcode/reports/21/upload/', () => json(200, report({ status: 3 })));
    await open();
    expect(screen.getByText('لم يُرفع ملف بعد.')).toBeInTheDocument();
    const input = document.querySelector<HTMLInputElement>('input[type="file"]');
    expect(input).not.toBeNull();
    fireEvent.change(input as HTMLInputElement, {
      target: { files: [new File(['%PDF-1.7'], 'تقرير.pdf', { type: 'application/pdf' })] },
    });
    expect(await screen.findByText('رُفع الملف.')).toBeInTheDocument();
    expect(api.called('POST /api/v1/barcode/reports/21/upload/')[0]?.body).toEqual({
      file: 'f-9',
    });
  });

  it('explains a file the report cannot use', async () => {
    show({ flags: { reup: true }, status: 5 });
    api.on('POST /api/v1/uploads/', () =>
      json(201, { id: 'u-1', part_size: 1024, part_count: 1, expires_at: '' }),
    );
    api.on('PUT /api/v1/uploads/u-1/parts/0/', () => json(200, { received: 1 }));
    api.on('POST /api/v1/uploads/u-1/complete/', () => json(201, { file: { id: 'f-9' } }));
    api.on('POST /api/v1/barcode/reports/21/reupload/', () =>
      json(400, {
        code: 'invalid',
        detail: '',
        fields: { file: [{ code: 'file_not_usable', message: '' }] },
      }),
    );
    await open();
    const input = document.querySelector<HTMLInputElement>('input[type="file"]');
    fireEvent.change(input as HTMLInputElement, {
      target: { files: [new File(['%PDF-1.7'], 'a.pdf', { type: 'application/pdf' })] },
    });
    expect(
      await screen.findByText('تعذّرت قراءة الملف. ارفع ملفًا سليمًا من جديد.'),
    ).toBeInTheDocument();
  });
});

describe('files and versions', () => {
  it('offers the stamped copy only, to people who may not open originals', async () => {
    show({ served_version: 2, may_open_original: false, status: 5 });
    await open();
    expect(screen.queryByRole('link', { name: 'تنزيل الأصل' })).not.toBeInTheDocument();
    expect(screen.getByRole('link', { name: 'تنزيل النسخة المختومة' })).toHaveAttribute(
      'href',
      '/api/v1/barcode/reports/21/download/?copy=stamped',
    );
  });

  it('offers the original to managers', async () => {
    show({ served_version: 2, status: 5 });
    await open();
    expect(screen.getByRole('link', { name: 'تنزيل الأصل' })).toHaveAttribute(
      'href',
      '/api/v1/barcode/reports/21/download/?copy=original',
    );
  });

  it('shows the file inside the page', async () => {
    const fetched: string[] = [];
    const base = globalThis.fetch;
    vi.stubGlobal('fetch', (input: RequestInfo | URL, init?: RequestInit) => {
      const href = input instanceof Request ? input.url : input.toString();
      if (href.includes('/download/')) {
        fetched.push(href);
        return Promise.resolve(new Response('%PDF-1.7', { status: 200 }));
      }
      return base(input, init);
    });
    const revoke = vi.fn();
    URL.createObjectURL = vi.fn(() => 'blob:demo');
    URL.revokeObjectURL = revoke;
    const u = await open();
    await u.click(screen.getByRole('button', { name: 'عرض الملف' }));
    const frame = await screen.findByTitle('الأصل');
    expect(frame).toHaveAttribute('src', 'blob:demo');
    expect(fetched).toEqual(['/api/v1/barcode/reports/21/download/?copy=original&inline=true']);
    await u.click(screen.getByRole('button', { name: 'إخفاء العرض' }));
    expect(revoke).toHaveBeenCalledWith('blob:demo');
  });

  it('says when the file cannot be shown', async () => {
    const base = globalThis.fetch;
    vi.stubGlobal('fetch', (input: RequestInfo | URL, init?: RequestInit) => {
      const href = input instanceof Request ? input.url : input.toString();
      if (href.includes('/download/')) return Promise.resolve(new Response('', { status: 404 }));
      return base(input, init);
    });
    const u = await open();
    await u.click(screen.getByRole('button', { name: 'عرض الملف' }));
    expect(await screen.findByText(/تعذّر عرض الملف هنا/)).toBeInTheDocument();
  });

  it('lists previous versions; the live and current ones cannot be deleted', async () => {
    show({ flags: { versions: true, vdel: true } });
    api.on('DELETE /api/v1/barcode/reports/21/versions/1/', () => json(204));
    const u = await open();
    const list = within(
      (await screen.findByRole('heading', { name: 'النسخ السابقة' })).closest(
        'section',
      ) as HTMLElement,
    );
    const items = await list.findAllByRole('listitem');
    expect(items).toHaveLength(3);
    const [current, live, old] = items.map((item) => within(item));
    expect(current?.getByText('الحالية')).toBeInTheDocument();
    expect(current?.queryByRole('button', { name: 'حذف النسخة' })).not.toBeInTheDocument();
    expect(live?.getByText('يفتحها الباركود')).toBeInTheDocument();
    expect(live?.queryByRole('button', { name: 'حذف النسخة' })).not.toBeInTheDocument();
    expect(live?.getByRole('link', { name: 'المختومة' })).toHaveAttribute(
      'href',
      '/api/v1/barcode/reports/21/download/?copy=stamped&version=2',
    );
    expect(old?.getByRole('link', { name: 'الأصل' })).toHaveAttribute(
      'href',
      '/api/v1/barcode/reports/21/download/?copy=original&version=1',
    );

    await u.click(old?.getByRole('button', { name: 'حذف النسخة' }) as HTMLElement);
    const dialog = await screen.findByRole('dialog');
    await u.click(within(dialog).getByRole('button', { name: 'حذف النسخة' }));
    expect(await screen.findByText('حُذفت النسخة.')).toBeInTheDocument();
    expect(api.called('DELETE /api/v1/barcode/reports/21/versions/1/')).toHaveLength(1);
  });

  it('explains version_live when the server refuses', async () => {
    show({ flags: { versions: true, vdel: true } });
    api.on('DELETE /api/v1/barcode/reports/21/versions/1/', () =>
      json(409, { code: 'version_live', detail: '' }),
    );
    const u = await open();
    const buttons = await screen.findAllByRole('button', { name: 'حذف النسخة' });
    await u.click(buttons[0] as HTMLElement);
    const dialog = await screen.findByRole('dialog');
    await u.click(within(dialog).getByRole('button', { name: 'حذف النسخة' }));
    expect(
      await within(dialog).findByText(/لا يمكن حذف هذه النسخة: هي الملف الحالي/),
    ).toBeInTheDocument();
  });

  it('has no delete without the flag', async () => {
    show({ flags: { versions: true } });
    await open();
    expect(await screen.findByText('نسخة-1.pdf')).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: 'حذف النسخة' })).not.toBeInTheDocument();
  });
});

describe('edit panel and notes', () => {
  it('edits the number and type, sending only what changed', async () => {
    show({ flags: { edit: true } });
    api.on('PATCH /api/v1/barcode/reports/21/', () =>
      json(200, report({ number: 'MGFD-17999', flags: { edit: true } })),
    );
    const u = await open();
    await u.click(screen.getByRole('button', { name: 'تعديل' }));
    const dialog = await screen.findByRole('dialog');
    const number = within(dialog).getByLabelText('رقم التقرير');
    await u.clear(number);
    await u.type(number, 'MGFD-17999');
    await u.click(within(dialog).getByRole('button', { name: 'حفظ التغييرات' }));
    expect(await screen.findByText('تم الحفظ.')).toBeInTheDocument();
    expect(api.called('PATCH /api/v1/barcode/reports/21/')[0]?.body).toEqual({
      number: 'MGFD-17999',
    });
    expect(screen.getByRole('heading', { name: 'MGFD-17999' })).toBeInTheDocument();
  });

  it('shows number_taken under the number', async () => {
    show({ flags: { edit: true } });
    api.on('PATCH /api/v1/barcode/reports/21/', () =>
      json(400, {
        code: 'invalid',
        detail: '',
        fields: { number: [{ code: 'number_taken', message: '' }] },
      }),
    );
    const u = await open();
    await u.click(screen.getByRole('button', { name: 'تعديل' }));
    const dialog = await screen.findByRole('dialog');
    await u.type(within(dialog).getByLabelText('رقم التقرير'), '1');
    await u.click(within(dialog).getByRole('button', { name: 'حفظ التغييرات' }));
    expect(await within(dialog).findByText('رقم التقرير هذا مستخدم من قبل.')).toBeInTheDocument();
    expect(api.called('PATCH /api/v1/barcode/reports/21/')[0]?.body).toEqual({
      number: 'MGFD-179561',
    });
  });

  it('changes the approver', async () => {
    show({ flags: { editppl: true } });
    api.on('PATCH /api/v1/barcode/reports/21/people/', () => json(200, report()));
    const u = await open();
    await u.click(screen.getByRole('button', { name: 'تغيير المسؤول والمشرف' }));
    const dialog = await screen.findByRole('dialog');
    await u.click(within(dialog).getByRole('combobox', { name: 'المشرف' }));
    await u.click(await screen.findByRole('option', { name: 'موظف تجريبي' }));
    await u.click(within(dialog).getByRole('button', { name: 'حفظ التغييرات' }));
    expect(await screen.findByText('تم الحفظ.')).toBeInTheDocument();
    expect(api.called('PATCH /api/v1/barcode/reports/21/people/')[0]?.body).toEqual({
      approver: 1,
    });
  });

  it('adds a note', async () => {
    api.on('POST /api/v1/barcode/reports/21/notes/', () =>
      json(201, { ...HISTORY[1], id: 3, text: 'ملاحظة جديدة تجريبية' }),
    );
    const u = await open();
    const box = screen.getByLabelText('ملاحظة جديدة');
    expect(screen.getByRole('button', { name: 'إضافة الملاحظة' })).toBeDisabled();
    await u.type(box, 'ملاحظة جديدة تجريبية');
    await u.click(screen.getByRole('button', { name: 'إضافة الملاحظة' }));
    await waitFor(() => expect(box).toHaveValue(''));
    expect(api.called('POST /api/v1/barcode/reports/21/notes/')[0]?.body).toEqual({
      text: 'ملاحظة جديدة تجريبية',
    });
    // The history is read again.
    await waitFor(() =>
      expect(api.called('GET /api/v1/barcode/reports/21/history/').length).toBeGreaterThan(1),
    );
  });

  it('explains a report that does not exist', async () => {
    api.on('GET /api/v1/barcode/reports/21/', () => json(404, { code: 'not_found', detail: '' }));
    goto('/barcode/reports/21');
    renderApp(<App />);
    expect(await screen.findByText('غير موجود')).toBeInTheDocument();
  });
});
