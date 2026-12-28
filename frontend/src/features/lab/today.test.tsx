// P5-T01: «لوحة اليوم», the lab section's home (D-123), and the lab menu (spec §5.3).
import { screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

import App from '@/App';
import { setLanguage } from '@/i18n';
import { FakeApi, goto, json } from '@/test/fakeApi';
import { renderApp } from '@/test/render';

import { alert, labApi, MANAGER, REGISTRAR, task } from './labFixtures';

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

describe('today board', () => {
  it('shows alerts, my tasks and the team tasks for a manager', async () => {
    labApi(api).on('GET /api/v1/lab/today/', () =>
      json(200, {
        alerts: [alert(), alert({ id: 42, text: 'تأخر تقرير تجريبي', level: 'bad', red: true })],
        my_tasks: [task({ overdue: true })],
        team_tasks: [
          task({ id: 32, text: 'مهمة فريق تجريبية', assignee: null, audience: 'lab.access' }),
        ],
        cards: [{ kind: 'unknown.card', data: {} }],
      }),
    );
    goto('/');
    renderApp(<App />);

    const alerts = await screen.findByRole('region', { name: 'تنبيهاتي' });
    expect(within(alerts).getByText('عينة تجريبية تنتظر الفحص')).toBeInTheDocument();
    expect(within(alerts).getByText('تنبيه')).toBeInTheDocument();
    expect(within(alerts).getAllByText(/دراسات التربة/)).toHaveLength(2);
    expect(within(alerts).getByText('متأخر')).toBeInTheDocument();
    const mine = screen.getByRole('region', { name: 'مهامي المفتوحة' });
    expect(within(mine).getByText('مراجعة طلب تجريبي')).toBeInTheDocument();
    expect(within(mine).getByText('متأخرة')).toBeInTheDocument();
    const team = screen.getByRole('region', { name: 'مهام الفريق' });
    expect(within(team).getByText(/كل من لديه الصلاحية lab.access/)).toBeInTheDocument();
  });

  it('says when there is nothing, and hides team tasks from others', async () => {
    labApi(api, REGISTRAR);
    goto('/');
    renderApp(<App />);
    expect(await screen.findByText('لا توجد تنبيهات.')).toBeInTheDocument();
    expect(screen.getByText('لا توجد مهام مفتوحة لك.')).toBeInTheDocument();
    expect(screen.queryByRole('region', { name: 'مهام الفريق' })).not.toBeInTheDocument();
  });

  it('marks a task done and reads the board again', async () => {
    labApi(api).on('GET /api/v1/lab/today/', () =>
      json(200, { alerts: [], my_tasks: [task()], team_tasks: [], cards: [] }),
    );
    api.on('POST /api/v1/lab/tasks/31/done/', () =>
      json(200, task({ done_at: '2026-12-28T10:00:00+03:00' })),
    );
    goto('/');
    renderApp(<App />);
    const u = userEvent.setup();
    await u.click(await screen.findByRole('button', { name: 'تم الإنجاز' }));
    expect(await screen.findByText('أُنجزت المهمة.')).toBeInTheDocument();
    await waitFor(() => expect(api.called('GET /api/v1/lab/today/').length).toBeGreaterThan(1));
  });

  it('explains a task that is no longer open', async () => {
    labApi(api).on('GET /api/v1/lab/today/', () =>
      json(200, { alerts: [], my_tasks: [task()], team_tasks: null, cards: [] }),
    );
    api.on('POST /api/v1/lab/tasks/31/done/', () =>
      json(409, { code: 'already_closed', detail: 'Already closed.' }),
    );
    goto('/');
    renderApp(<App />);
    const u = userEvent.setup();
    await u.click(await screen.findByRole('button', { name: 'تم الإنجاز' }));
    expect(await screen.findByText('أُغلق هذا من قبل.')).toBeInTheDocument();
  });
});

describe('lab menu', () => {
  it('links the lab screens a manager may open', async () => {
    labApi(api, [...MANAGER, 'admin.settings.manage', 'admin.trial.delete']);
    goto('/');
    renderApp(<App />);
    const rail = await screen.findByRole('navigation', { name: 'القائمة الرئيسية' });
    for (const name of [
      'المهام',
      'طلبات الواتساب',
      'إعدادات المختبر',
      'الذكاء الاصطناعي',
      'السجلات التجريبية',
    ]) {
      expect(within(rail).getByRole('link', { name })).toBeInTheDocument();
    }
  });

  it('hides what a registrar may not open', async () => {
    labApi(api, REGISTRAR);
    goto('/');
    renderApp(<App />);
    const rail = await screen.findByRole('navigation', { name: 'القائمة الرئيسية' });
    expect(within(rail).getByRole('link', { name: 'طلبات الواتساب' })).toBeInTheDocument();
    expect(within(rail).queryByRole('link', { name: 'إعدادات المختبر' })).not.toBeInTheDocument();
    expect(within(rail).queryByRole('link', { name: 'الذكاء الاصطناعي' })).not.toBeInTheDocument();
  });
});
