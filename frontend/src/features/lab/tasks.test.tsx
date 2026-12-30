// P5-T01: the tasks screen and «توجيه مهمة» (D-123).
import { screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

import App from '@/App';
import { setLanguage } from '@/i18n';
import { FakeApi, goto, json } from '@/test/fakeApi';
import { renderApp } from '@/test/render';

import { labApi, page, REGISTRAR, task } from './labFixtures';

vi.setConfig({ testTimeout: 20_000 });

let api: FakeApi;

beforeEach(() => {
  api = new FakeApi();
  api.install();
});

afterEach(async () => {
  vi.unstubAllGlobals();
  sessionStorage.clear();
  await setLanguage('ar');
});

function listing() {
  api.on('GET /api/v1/lab/tasks/', (call) => {
    const scope = call.query.get('scope');
    if (scope === 'done') {
      return json(
        200,
        page([task({ id: 33, done_at: '2026-12-27T12:00:00+03:00', closed_automatically: true })]),
      );
    }
    if (scope === 'team') return json(200, page([]));
    return json(200, page([task()]));
  });
}

describe('tasks', () => {
  it('switches between mine, the team and finished tasks', async () => {
    labApi(api);
    listing();
    goto('/lab/tasks');
    renderApp(<App />);
    const u = userEvent.setup();
    expect(await screen.findByText('مراجعة طلب تجريبي')).toBeInTheDocument();
    await u.click(screen.getByRole('radio', { name: 'مهام الفريق' }));
    expect(await screen.findByText('لا توجد مهام مفتوحة للفريق.')).toBeInTheDocument();
    await u.click(screen.getByRole('radio', { name: 'المنجزة' }));
    expect(await screen.findByText(/أُغلقت تلقائيًا/)).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: 'تم الإنجاز' })).not.toBeInTheDocument();
    expect(api.called('GET /api/v1/lab/tasks/').map((call) => call.query.get('scope'))).toEqual([
      'mine',
      'team',
      'done',
    ]);
  });

  it('assigns a task to a lab member', async () => {
    labApi(api);
    listing();
    api.on('POST /api/v1/lab/tasks/', () => json(201, task({ id: 34 })));
    goto('/lab/tasks');
    renderApp(<App />);
    const u = userEvent.setup();
    await u.click(await screen.findByRole('button', { name: 'توجيه مهمة' }));
    const dialog = await screen.findByRole('dialog');
    await u.click(within(dialog).getByRole('combobox', { name: 'إلى' }));
    await u.click(await screen.findByRole('option', { name: 'مسجل تجريبي' }));
    await u.type(within(dialog).getByLabelText(/المهمة/), 'اتصل بالعميل التجريبي');
    await u.click(within(dialog).getByRole('button', { name: 'توجيه المهمة' }));
    await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument());
    expect(screen.getByText('وُجّهت المهمة.')).toBeInTheDocument();
    expect(api.called('POST /api/v1/lab/tasks/')[0]?.body).toEqual({
      assignee: 2,
      text: 'اتصل بالعميل التجريبي',
      due: null,
    });
  });

  it('shows the field error from the server', async () => {
    labApi(api);
    listing();
    api.on('POST /api/v1/lab/tasks/', () =>
      json(400, {
        code: 'validation_error',
        detail: 'Invalid input.',
        fields: { assignee: [{ code: 'not_lab_member', message: 'x' }] },
      }),
    );
    goto('/lab/tasks');
    renderApp(<App />);
    const u = userEvent.setup();
    await u.click(await screen.findByRole('button', { name: 'توجيه مهمة' }));
    const dialog = await screen.findByRole('dialog');
    await u.type(within(dialog).getByLabelText(/المهمة/), 'مهمة تجريبية');
    await u.click(within(dialog).getByRole('button', { name: 'توجيه المهمة' }));
    expect(await within(dialog).findByText('اختر موظفًا نشطًا في المختبر.')).toBeInTheDocument();
  });

  it('offers neither team tasks nor assigning to others', async () => {
    labApi(api, REGISTRAR);
    listing();
    goto('/lab/tasks');
    renderApp(<App />);
    expect(await screen.findByText('مراجعة طلب تجريبي')).toBeInTheDocument();
    expect(screen.queryByRole('radio', { name: 'مهام الفريق' })).not.toBeInTheDocument();
    expect(screen.queryByRole('button', { name: 'توجيه مهمة' })).not.toBeInTheDocument();
  });
});
