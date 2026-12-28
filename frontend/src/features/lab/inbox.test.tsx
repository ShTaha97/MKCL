// P5-T02: the intake inbox (pasted WhatsApp messages), with Claude's suggestion (D-011, D-124).
import { screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

import App from '@/App';
import { setLanguage } from '@/i18n';
import { FakeApi, goto, json } from '@/test/fakeApi';
import { renderApp } from '@/test/render';

import { EMPTY_SUGGESTION, inboxItem, labApi, page, REGISTRAR } from './labFixtures';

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

const SUGGESTED = {
  ...EMPTY_SUGGESTION,
  customer_name: 'سالم التجريبي',
  mobile: '0551234567',
  city: 'الرياض',
  district: 'النرجس',
  plot: '12',
  service: 'فحص تربة',
};

function items(list: ReturnType<typeof inboxItem>[] = [inboxItem()]) {
  api.on('GET /api/v1/lab/inbox/', (call) =>
    json(200, page(list.filter((item) => item.status === (call.query.get('status') ?? 'new')))),
  );
}

async function open(permissions?: string[], aiConfigured = false) {
  labApi(api, permissions);
  api.on('GET /api/v1/ai/status/', () => json(200, { configured: aiConfigured }));
  goto('/lab/inbox');
  renderApp(<App />);
  const u = userEvent.setup();
  await screen.findByRole('heading', { name: 'بيانات الطلب' });
  return u;
}

describe('intake inbox', () => {
  it('says when there are no new messages', async () => {
    labApi(api);
    items([]);
    goto('/lab/inbox');
    renderApp(<App />);
    expect(await screen.findByText('لا توجد رسائل جديدة.')).toBeInTheDocument();
  });

  it('saves a pasted message once, with an idempotency key', async () => {
    items([]);
    labApi(api);
    api.on('POST /api/v1/lab/inbox/', () => json(201, inboxItem({ is_trial: true })));
    goto('/lab/inbox');
    renderApp(<App />);
    const u = userEvent.setup();
    await u.click(await screen.findByRole('button', { name: 'لصق رسالة' }));
    const dialog = await screen.findByRole('dialog');
    await u.type(within(dialog).getByLabelText(/نص الرسالة/), 'أبغى فحص تربة تجريبي');
    await u.type(within(dialog).getByLabelText('اسم المرسل'), 'سالم التجريبي');
    await u.click(within(dialog).getByRole('checkbox', { name: /سجل تجريبي/ }));
    await u.click(within(dialog).getByRole('button', { name: 'حفظ الرسالة' }));
    await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument());
    expect(screen.getByText('حُفظت الرسالة.')).toBeInTheDocument();
    const [call] = api.called('POST /api/v1/lab/inbox/');
    expect(call?.body).toEqual({
      text: 'أبغى فحص تربة تجريبي',
      sender_name: 'سالم التجريبي',
      sender_phone: '',
      is_trial: true,
    });
    expect(call?.headers.get('Idempotency-Key')).toMatch(/^[0-9a-f-]{36}$/);
  });

  it('hides the AI button when no key is set', async () => {
    items();
    await open();
    expect(screen.queryByRole('button', { name: /استخراج بالذكاء الاصطناعي/ })).toBeNull();
  });

  it('fills the suggestion from Claude, then saves the checked fields', async () => {
    const list = [inboxItem()];
    items(list);
    api.on('POST /api/v1/lab/inbox/51/extract/', () => {
      list[0] = inboxItem({ suggestion: SUGGESTED, suggested_by_ai: true });
      return json(200, list[0]);
    });
    api.on('PATCH /api/v1/lab/inbox/51/', () => json(200, list[0]));
    const u = await open(REGISTRAR, true);
    await u.click(await screen.findByRole('button', { name: /استخراج بالذكاء الاصطناعي/ }));
    expect(await screen.findByText('اقتُرحت بيانات الطلب. راجعها.')).toBeInTheDocument();
    await waitFor(() => expect(screen.getByLabelText('الحي')).toHaveValue('النرجس'));
    expect(screen.getByText(/اقترحها الذكاء الاصطناعي/)).toBeInTheDocument();
    await u.clear(screen.getByLabelText('القطعة'));
    await u.type(screen.getByLabelText('القطعة'), '14');
    await u.click(screen.getByRole('button', { name: 'حفظ البيانات' }));
    expect(await screen.findByText('حُفظت البيانات.')).toBeInTheDocument();
    expect(api.called('PATCH /api/v1/lab/inbox/51/')[0]?.body).toEqual({
      suggestion: { ...SUGGESTED, plot: '14' },
    });
    // A registrar without customer rights does not get the create-customer button.
    expect(screen.queryByRole('button', { name: 'إنشاء عميل' })).toBeNull();
  });

  it('explains why Claude could not help', async () => {
    items();
    api.on('POST /api/v1/lab/inbox/51/extract/', () =>
      json(429, { code: 'ai_rate_limited', detail: 'Too many.' }),
    );
    const u = await open(undefined, true);
    await u.click(await screen.findByRole('button', { name: /استخراج بالذكاء الاصطناعي/ }));
    expect(await screen.findByText('طلبات ذكاء اصطناعي كثيرة. حاول بعد قليل.')).toBeInTheDocument();
  });

  it('creates the customer from the message', async () => {
    items([inboxItem({ suggestion: SUGGESTED })]);
    api.on('POST /api/v1/lab/inbox/51/customer/', () =>
      json(
        200,
        inboxItem({
          status: 'handled',
          customer: { id: 7, code: 'ABCDE1234', name: 'سالم التجريبي', mobile: '0551234567' },
        }),
      ),
    );
    const u = await open();
    await u.click(screen.getByRole('button', { name: 'إنشاء عميل' }));
    const dialog = await screen.findByRole('dialog');
    expect(within(dialog).getByLabelText(/اسم العميل/)).toHaveValue('سالم التجريبي');
    await u.click(within(dialog).getByRole('button', { name: 'إنشاء العميل' }));
    await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument());
    expect(screen.getByText('أُنشئ العميل وعُلّمت الرسالة كمعالجة.')).toBeInTheDocument();
    expect(api.called('POST /api/v1/lab/inbox/51/customer/')[0]?.body).toEqual({
      name: 'سالم التجريبي',
      mobile: '0551234567',
      notes: 'فحص تربة\nالرياض، النرجس، القطعة 12',
    });
  });

  it('marks a message handled or dismisses it', async () => {
    items([inboxItem(), inboxItem({ id: 52, text: 'رسالة تجريبية ثانية', sender_name: '' })]);
    api.on('POST /api/v1/lab/inbox/51/handled/', () => json(200, inboxItem({ status: 'handled' })));
    api.on('POST /api/v1/lab/inbox/52/dismiss/', () =>
      json(200, inboxItem({ id: 52, status: 'dismissed' })),
    );
    const u = await open();
    await u.click(screen.getByRole('button', { name: 'تمت المعالجة' }));
    expect(await screen.findByText('عُلّمت الرسالة كمعالجة.')).toBeInTheDocument();
    const list = screen.getByRole('navigation', { name: 'الرسائل' });
    await u.click(within(list).getByRole('button', { name: /رسالة تجريبية ثانية/ }));
    expect(screen.getAllByText(/مرسل غير معروف/).length).toBeGreaterThan(0);
    await u.click(screen.getByRole('button', { name: 'استبعاد' }));
    expect(await screen.findByText('استُبعدت الرسالة.')).toBeInTheDocument();
    expect(api.called('POST /api/v1/lab/inbox/52/dismiss/')).toHaveLength(1);
  });

  it('shows handled messages with their customer, and reopens dismissed ones', async () => {
    items([
      inboxItem({
        status: 'handled',
        handled_at: '2026-12-28T11:00:00+03:00',
        handled_by: { id: 2, display_name: 'مسجل تجريبي' },
        customer: { id: 7, code: 'ABCDE1234', name: 'سالم التجريبي', mobile: '0551234567' },
      }),
      inboxItem({ id: 53, status: 'dismissed', is_trial: true }),
    ]);
    api.on('POST /api/v1/lab/inbox/53/reopen/', () => json(200, inboxItem({ id: 53 })));
    labApi(api);
    goto('/lab/inbox');
    renderApp(<App />);
    const u = userEvent.setup();
    await u.click(await screen.findByRole('radio', { name: 'تمت معالجتها' }));
    expect(await screen.findByText(/عالجها مسجل تجريبي/)).toBeInTheDocument();
    expect(screen.getByRole('link', { name: /سالم التجريبي/ })).toHaveAttribute(
      'href',
      '/master/customers/7',
    );
    await u.click(screen.getByRole('radio', { name: 'مستبعدة' }));
    expect(await screen.findByText('تجريبي')).toBeInTheDocument();
    await u.click(screen.getByRole('button', { name: 'إعادة فتح الرسالة' }));
    expect(await screen.findByText('أُعيد فتح الرسالة.')).toBeInTheDocument();
  });
});
