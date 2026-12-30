// P5-T05: lab settings (stamp, letters, receipts), templates and trial records (D-126).
import { fireEvent, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

import App from '@/App';
import { setLanguage } from '@/i18n';
import { FakeApi, goto, json } from '@/test/fakeApi';
import { renderApp } from '@/test/render';

import { labApi, MANAGER, SETTINGS, TEMPLATE } from './labFixtures';

vi.setConfig({ testTimeout: 20_000 });

let api: FakeApi;

beforeEach(() => {
  api = new FakeApi();
  api.install();
  api.on('GET /api/v1/lab/settings/', () => json(200, SETTINGS));
  api.on('GET /api/v1/lab/templates/', () => json(200, [TEMPLATE]));
});

afterEach(async () => {
  vi.unstubAllGlobals();
  sessionStorage.clear();
  await setLanguage('ar');
});

async function openSettings(permissions?: string[]) {
  labApi(api, permissions);
  goto('/lab/settings');
  renderApp(<App />);
  await screen.findByRole('textbox', { name: 'مسمى مدير المختبر' });
  return userEvent.setup();
}

describe('lab settings', () => {
  it('sends only the changed values', async () => {
    api.on('PATCH /api/v1/lab/settings/', () => json(200, SETTINGS));
    const u = await openSettings();
    const save = screen.getByRole('button', { name: 'حفظ الإعدادات' });
    expect(save).toBeDisabled();
    const title = screen.getByRole('textbox', { name: 'مسمى مدير المختبر' });
    await u.clear(title);
    await u.type(title, 'مدير المختبر التجريبي');
    await u.click(screen.getByRole('switch', { name: 'تخطي يوم الجمعة' }));
    const size = screen.getByRole('textbox', { name: 'حجم الختم (نقطة)' });
    await u.clear(size);
    await u.type(size, '72');
    await u.click(screen.getByRole('combobox', { name: 'صفحات الختم' }));
    await u.click(await screen.findByRole('option', { name: 'كل الصفحات' }));
    await u.click(save);
    expect(await screen.findByText('حُفظت الإعدادات.')).toBeInTheDocument();
    expect(api.called('PATCH /api/v1/lab/settings/')[0]?.body).toEqual({
      values: {
        'letters.manager_title': 'مدير المختبر التجريبي',
        'receipts.skip_friday': false,
        'stamp.size_pt': 72,
        'stamp.pages': 'all',
      },
    });
  });

  it('shows the server reason under the field', async () => {
    api.on('PATCH /api/v1/lab/settings/', () =>
      json(400, {
        code: 'validation_error',
        detail: 'Invalid input.',
        fields: { 'receipts.tolerance_m': [{ code: 'out_of_range', message: '' }] },
      }),
    );
    const u = await openSettings();
    const tolerance = screen.getByRole('textbox', { name: 'السماحية (م)' });
    await u.clear(tolerance);
    await u.type(tolerance, '0.5');
    await u.click(screen.getByRole('button', { name: 'حفظ الإعدادات' }));
    expect(await screen.findByText('القيمة خارج الحدود المسموحة.')).toBeInTheDocument();
  });

  it('is read-only without the settings permission', async () => {
    await openSettings(['lab.access']);
    expect(screen.getByRole('textbox', { name: 'مسمى مدير المختبر' })).toBeDisabled();
    expect(screen.queryByRole('button', { name: 'حفظ الإعدادات' })).toBeNull();
    expect(screen.queryByRole('region', { name: 'القوالب' })).toBeNull();
  });
});

describe('templates', () => {
  it('lists, uploads and deletes templates', async () => {
    api.on('POST /api/v1/uploads/', () =>
      json(201, { id: 'u-1', part_size: 1024, part_count: 1, expires_at: '' }),
    );
    api.on('PUT /api/v1/uploads/u-1/parts/0/', () => json(200, { received: 1 }));
    api.on('POST /api/v1/uploads/u-1/complete/', () => json(201, { file: { id: 'f-9' } }));
    api.on('POST /api/v1/lab/templates/', () => json(201, { ...TEMPLATE, id: 62 }));
    api.on('DELETE /api/v1/lab/templates/61/', () => json(204));
    const u = await openSettings();
    const templates = screen.getByRole('region', { name: 'القوالب' });
    expect(await within(templates).findByRole('link', { name: 'settlement.xlsx' })).toHaveAttribute(
      'href',
      '/api/v1/lab/templates/61/download/',
    );
    await u.type(within(templates).getByLabelText('اسم القالب'), 'قالب خطاب تجريبي');
    const input = document.querySelector<HTMLInputElement>('input[type="file"]');
    expect(input).not.toBeNull();
    fireEvent.change(input as HTMLInputElement, {
      target: { files: [new File(['%PDF-1.7'], 'letter.pdf', { type: 'application/pdf' })] },
    });
    expect(await screen.findByText('أُضيف القالب.')).toBeInTheDocument();
    expect(api.called('POST /api/v1/uploads/')[0]?.body).toMatchObject({ kind: 'pdf' });
    expect(api.called('POST /api/v1/lab/templates/')[0]?.body).toEqual({
      name: 'قالب خطاب تجريبي',
      file: 'f-9',
    });
    await u.click(within(templates).getByRole('button', { name: 'حذف' }));
    expect(await screen.findByText('حُذف القالب.')).toBeInTheDocument();
  });

  it('explains a file it cannot use', async () => {
    api.on('GET /api/v1/lab/templates/', () => json(200, []));
    api.on('POST /api/v1/uploads/', () =>
      json(400, { code: 'file_not_usable', detail: 'Not usable.' }),
    );
    await openSettings();
    expect(await screen.findByText('لا توجد قوالب بعد.')).toBeInTheDocument();
    const input = document.querySelector<HTMLInputElement>('input[type="file"]');
    fireEvent.change(input as HTMLInputElement, {
      target: { files: [new File(['PK'], 'calc.xlsx')] },
    });
    await waitFor(() => expect(api.called('POST /api/v1/uploads/')).toHaveLength(1));
    expect(api.called('POST /api/v1/uploads/')[0]?.body).toMatchObject({ kind: 'xlsx' });
    expect(
      await screen.findByText('تعذّرت قراءة الملف. ارفع ملفًا سليمًا من جديد.'),
    ).toBeInTheDocument();
  });
});

describe('trial records', () => {
  function counts(total: number) {
    api.on('GET /api/v1/lab/trial/', () => json(200, { counts: { 'lab.inboxitem': total } }));
  }

  it('deletes trial records after the confirm word', async () => {
    counts(3);
    api.on('POST /api/v1/lab/trial/', () => {
      counts(0);
      return json(200, { deleted: { 'lab.inboxitem': 3 } });
    });
    labApi(api, [...MANAGER, 'admin.trial.delete']);
    goto('/admin/trial');
    renderApp(<App />);
    const u = userEvent.setup();
    expect(await screen.findByText('رسائل الواتساب')).toBeInTheDocument();
    const remove = screen.getByRole('button', { name: 'حذف التجريبي' });
    expect(remove).toBeDisabled();
    await u.type(screen.getByLabelText('اكتب كلمة «حذف» للتأكيد'), 'حذف');
    await u.click(remove);
    expect(await screen.findByText('حُذفت السجلات التجريبية (3).')).toBeInTheDocument();
    expect(api.called('POST /api/v1/lab/trial/')[0]?.body).toEqual({ confirm: 'حذف' });
  });

  it('shows the server refusal', async () => {
    counts(1);
    api.on('POST /api/v1/lab/trial/', () => json(403, { code: 'forbidden', detail: 'No.' }));
    labApi(api, [...MANAGER, 'admin.trial.delete']);
    goto('/admin/trial');
    renderApp(<App />);
    const u = userEvent.setup();
    await u.type(await screen.findByLabelText('اكتب كلمة «حذف» للتأكيد'), 'حذف');
    await u.click(screen.getByRole('button', { name: 'حذف التجريبي' }));
    expect(await screen.findByRole('alert')).toBeInTheDocument();
  });
});
