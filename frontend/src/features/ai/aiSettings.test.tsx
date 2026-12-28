// P5-T03: the Claude settings screen (D-011, D-124). The key is never shown back.
import { screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

import App from '@/App';
import { labApi, MANAGER } from '@/features/lab/labFixtures';
import { setLanguage } from '@/i18n';
import { FakeApi, goto, json } from '@/test/fakeApi';
import { renderApp } from '@/test/render';

vi.setConfig({ testTimeout: 20_000 });

let api: FakeApi;
let settings: { has_key: boolean; model: string; default_model: string; updated_at: string | null };

beforeEach(() => {
  settings = {
    has_key: false,
    model: 'claude-sonnet-5-5',
    default_model: 'claude-sonnet-5-5',
    updated_at: null,
  };
  api = new FakeApi();
  api.install();
  labApi(api, [...MANAGER, 'admin.settings.manage']);
  api.on('GET /api/v1/ai/settings/', () => json(200, settings));
});

afterEach(async () => {
  vi.unstubAllGlobals();
  sessionStorage.clear();
  await setLanguage('ar');
});

async function open() {
  goto('/admin/ai');
  renderApp(<App />);
  await screen.findByRole('textbox', { name: /النموذج/ });
  return userEvent.setup();
}

describe('AI settings', () => {
  it('saves a key and a model without showing the key again', async () => {
    api.on('PATCH /api/v1/ai/settings/', () => {
      settings = { ...settings, has_key: true, model: 'claude-opus-5-6', updated_at: 'now' };
      return json(200, settings);
    });
    const u = await open();
    expect(screen.getByText('غير محفوظ')).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'اختبار الاتصال' })).toBeDisabled();
    await u.type(screen.getByLabelText(/^المفتاح/), 'sk-ant-test-fake');
    const model = screen.getByRole('textbox', { name: /النموذج/ });
    await u.clear(model);
    await u.type(model, 'claude-opus-5-6');
    await u.click(screen.getByRole('button', { name: 'حفظ' }));
    expect(await screen.findByText('محفوظ')).toBeInTheDocument();
    expect(screen.getByLabelText(/مفتاح جديد/)).toHaveValue('');
    expect(api.called('PATCH /api/v1/ai/settings/')[0]?.body).toEqual({
      model: 'claude-opus-5-6',
      api_key: 'sk-ant-test-fake',
    });
  });

  it('tests the connection and explains a refused key', async () => {
    settings.has_key = true;
    let ok = true;
    api.on('POST /api/v1/ai/settings/test/', () =>
      ok
        ? json(200, { model: 'claude-sonnet-5-5' })
        : json(502, { code: 'ai_key_invalid', detail: 'Refused.' }),
    );
    const u = await open();
    await u.click(screen.getByRole('button', { name: 'اختبار الاتصال' }));
    expect(
      await screen.findByText('الاتصال يعمل. النموذج claude-sonnet-5-5 متاح.'),
    ).toBeInTheDocument();
    ok = false;
    await u.click(screen.getByRole('button', { name: 'اختبار الاتصال' }));
    expect(
      await screen.findByText('رفض Claude المفتاح. راجعه في إعدادات الذكاء الاصطناعي.'),
    ).toBeInTheDocument();
  });

  it('deletes the key after confirming', async () => {
    settings.has_key = true;
    api.on('DELETE /api/v1/ai/settings/key/', () => {
      settings = { ...settings, has_key: false, updated_at: 'later' };
      return json(204);
    });
    const u = await open();
    await u.click(screen.getByRole('button', { name: 'حذف المفتاح' }));
    const dialog = await screen.findByRole('dialog');
    await u.click(within(dialog).getByRole('button', { name: 'حذف المفتاح' }));
    await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument());
    expect(await screen.findByText('غير محفوظ')).toBeInTheDocument();
    expect(api.called('DELETE /api/v1/ai/settings/key/')).toHaveLength(1);
  });

  it('can cancel deleting the key', async () => {
    settings.has_key = true;
    const u = await open();
    await u.click(screen.getByRole('button', { name: 'حذف المفتاح' }));
    const dialog = await screen.findByRole('dialog');
    await u.click(within(dialog).getByRole('button', { name: 'إلغاء' }));
    await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument());
  });
});
