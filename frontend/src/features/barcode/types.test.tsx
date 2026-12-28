// P3-T07: the report types screen (D-114).
import { screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

import App from '@/App';
import { setLanguage } from '@/i18n';
import { FakeApi, goto, json } from '@/test/fakeApi';
import { renderApp } from '@/test/render';

import { barcodeApi, ENGINEER, TYPE } from './barcodeFixtures';

vi.setConfig({ testTimeout: 20_000 });

let api: FakeApi;

beforeEach(() => {
  api = barcodeApi(new FakeApi());
  api.install();
});

afterEach(async () => {
  vi.unstubAllGlobals();
  sessionStorage.clear();
  await setLanguage('ar');
});

async function open() {
  goto('/barcode/types');
  renderApp(<App />);
  await screen.findByText(TYPE.name);
  return userEvent.setup();
}

describe('report types', () => {
  it('lists types with their prefix and responsible users', async () => {
    await open();
    const table = within(screen.getByRole('table'));
    expect(table.getByText('MGFD')).toBeInTheDocument();
    expect(table.getByText('موظف تجريبي')).toBeInTheDocument();
  });

  it('adds a type', async () => {
    api.on('POST /api/v1/barcode/types/', () => json(201, { ...TYPE, id: 6 }));
    const u = await open();
    await u.click(screen.getByRole('button', { name: 'نوع جديد' }));
    const dialog = await screen.findByRole('dialog');
    await u.type(within(dialog).getByLabelText('اسم النوع'), 'تقرير دمك تجريبي');
    await u.type(within(dialog).getByLabelText('بادئة الرقم'), 'MGQO');
    await u.click(within(dialog).getByRole('combobox', { name: 'المسؤولون' }));
    await u.click(await screen.findByRole('option', { name: 'مشرف تجريبي' }));
    await u.click(within(dialog).getByRole('button', { name: 'إضافة النوع' }));
    await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument());
    expect(api.called('POST /api/v1/barcode/types/')[0]?.body).toEqual({
      name: 'تقرير دمك تجريبي',
      code: 'MGQO',
      responsible_users: [2],
    });
  });

  it('shows invalid_code under the prefix', async () => {
    api.on('PATCH /api/v1/barcode/types/5/', () =>
      json(400, {
        code: 'invalid',
        detail: '',
        fields: { code: [{ code: 'invalid_code', message: '' }] },
      }),
    );
    const u = await open();
    await u.click(screen.getByRole('button', { name: 'تعديل' }));
    const dialog = await screen.findByRole('dialog');
    expect(within(dialog).getByLabelText('اسم النوع')).toHaveValue(TYPE.name);
    await u.type(within(dialog).getByLabelText('بادئة الرقم'), 'ب');
    await u.click(within(dialog).getByRole('button', { name: 'حفظ التغييرات' }));
    expect(
      await within(dialog).findByText('استخدم حروفًا إنجليزية وأرقامًا، مثل MGFD.'),
    ).toBeInTheDocument();
    expect(api.called('PATCH /api/v1/barcode/types/5/')[0]?.body).toEqual({
      name: TYPE.name,
      code: 'MGFDب',
      responsible_users: [1],
    });
  });

  it('archives a type in use instead of deleting it', async () => {
    api.on('DELETE /api/v1/barcode/types/5/', () => json(409, { code: 'in_use', detail: '' }));
    api.on('PATCH /api/v1/barcode/types/5/', () => json(200, { ...TYPE, is_archived: true }));
    const u = await open();
    await u.click(screen.getByRole('button', { name: 'حذف' }));
    const dialog = await screen.findByRole('dialog');
    await u.click(within(dialog).getByRole('button', { name: 'حذف' }));
    await u.click(await within(dialog).findByRole('button', { name: 'أرشفة بدلًا من ذلك' }));
    expect(await screen.findByText('تمت الأرشفة.')).toBeInTheDocument();
    expect(api.called('PATCH /api/v1/barcode/types/5/')[0]?.body).toEqual({ is_archived: true });
  });

  it('is closed to people without barcode.type.manage', async () => {
    api = barcodeApi(new FakeApi(), ENGINEER);
    api.install();
    goto('/barcode/types');
    renderApp(<App />);
    expect(await screen.findByText('ليست لديك صلاحية لفتح هذه الشاشة.')).toBeInTheDocument();
  });

  it('says when there are no types', async () => {
    api.on('GET /api/v1/barcode/types/', () => json(200, []));
    goto('/barcode/types');
    renderApp(<App />);
    expect(await screen.findByText('لا توجد أنواع بعد.')).toBeInTheDocument();
  });
});
