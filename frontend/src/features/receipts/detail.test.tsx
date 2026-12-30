// P8: one request: the summary, payment, the visit with its photos, the engineer's decision,
// final approval or return, the re-receipt, notes and the log.
import { screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

import App from '@/App';
import { setLanguage } from '@/i18n';
import { FakeApi, goto, json } from '@/test/fakeApi';
import { renderApp } from '@/test/render';

import {
  detail,
  DISTRIBUTOR,
  EXECUTIVE,
  receiptsApi,
  REGISTRAR,
  TECHNICIAN,
  visit,
} from './receiptsFixtures';

vi.setConfig({ testTimeout: 30_000 });

let api: FakeApi;

beforeEach(() => {
  vi.useFakeTimers({ toFake: ['Date'] });
  vi.setSystemTime(new Date(2026, 11, 29, 9, 0));
  api = new FakeApi();
  api.install();
});

afterEach(async () => {
  vi.useRealTimers();
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
  sessionStorage.clear();
  await setLanguage('ar');
});

const VISITED = {
  state: 'visited',
  state_label: 'بانتظار قرار المهندس',
  technician: 7,
  technician_name: 'فني تجريبي 1',
  comparison: 'shallow',
  difference: '-0.30',
  danger: true,
  wide: true,
  mismatch: 'rock',
  visit: visit({ spread: '0.15', reading_e: '1.40', reading_w: '1.55' }),
  photos: [
    { id: 1, slot: 'g_N', slot_label: 'الأرض — شمال', taken_at: '', url: '/media/p1.jpg' },
    { id: 2, slot: 'm_N', slot_label: 'المتر — شمال', taken_at: '', url: '/media/p2.jpg' },
  ],
  letter_text: 'المنسوب أقل من المطلوب.',
  generated_text: 'المنسوب أقل من المطلوب.',
};

function serve(body: Record<string, unknown>) {
  let current = detail(body);
  api.on('GET /api/v1/receipts/21/', () => json(200, current));
  return (next: Record<string, unknown>) => {
    current = detail({ ...body, ...next });
  };
}

describe('detail page', () => {
  it('shows the summary and lets the registrar change payment, addressee and the external file', async () => {
    receiptsApi(api, REGISTRAR);
    serve({
      source: 'external',
      report_ref: 'EXT-9',
      office_name: 'مكتب تجريبي',
      urgent: true,
      parent: 4,
      exception_reason: 'العميل مستعجل',
      note: 'البوابة الشمالية',
      events: [
        { id: 1, text: 'سُجّل الطلب', actor_name: 'موظف تجريبي', at: '2026-12-29T08:00:00+03:00' },
      ],
    });
    api.on('POST /api/v1/receipts/21/payment/', () => json(200, detail({ pay_status: 'paid' })));
    api.on('PATCH /api/v1/receipts/21/', () => json(200, detail()));
    api.on('POST /api/v1/uploads/', () =>
      json(201, { id: 'u-1', part_size: 1024, part_count: 1, expires_at: '' }),
    );
    api.on('PUT /api/v1/uploads/u-1/parts/0/', () => json(200, { received: 1 }));
    api.on('POST /api/v1/uploads/u-1/complete/', () => json(201, { file: { id: 'f-1' } }));
    goto('/receipts/21');
    renderApp(<App />);
    const u = userEvent.setup();
    expect(await screen.findByRole('heading', { name: 'TEST-501' })).toBeInTheDocument();
    expect(screen.getByText('السيد: سالم التجريبي')).toBeInTheDocument();
    expect(screen.getByText('قطعة 56 — مخطط 1234 — حي العزيزية')).toBeInTheDocument();
    expect(screen.getByText('EXT-9 — مكتب تجريبي — خارجي')).toBeInTheDocument();
    expect(screen.getByText('اليوم')).toBeInTheDocument();
    expect(screen.getByText('غير موزع')).toBeInTheDocument();
    expect(screen.getByText('العميل مستعجل')).toBeInTheDocument();
    expect(
      screen.getByText('منسوب التأسيس 1.50 م — التحمل 2.00 كجم/سم² — على تربة'),
    ).toBeInTheDocument();
    expect(screen.getByRole('link', { name: /فتح الطلب الأصلي/ })).toHaveAttribute(
      'href',
      '/receipts/4',
    );
    expect(screen.getByText('الخطاب يطلع مسودة حتى السداد.')).toBeInTheDocument();
    expect(screen.getByText('سُجّل الطلب')).toBeInTheDocument();
    expect(screen.getByRole('link', { name: 'معاينة الخطاب' })).toHaveAttribute(
      'href',
      '/receipts/21/letter',
    );
    // Only the distributor confirms a typed summary; the registrar sees no decide button.
    expect(screen.queryByRole('button', { name: 'القرار' })).not.toBeInTheDocument();

    await u.click(screen.getByRole('combobox', { name: 'السداد' }));
    await u.click(await screen.findByRole('option', { name: 'ضمن عقد دمك واختبارات دفان' }));
    expect(await screen.findByText('حُفظ السداد.')).toBeInTheDocument();
    expect(api.called('POST /api/v1/receipts/21/payment/')[0]?.body).toEqual({
      pay_status: 'contract',
    });

    await u.click(screen.getByRole('combobox', { name: 'اللقب' }));
    await u.click(await screen.findByRole('option', { name: 'السادة' }));
    await waitFor(() =>
      expect(api.called('PATCH /api/v1/receipts/21/')[0]?.body).toEqual({ title: 3 }),
    );
    expect(await screen.findByText('حُفظ.')).toBeInTheDocument();

    const input = document.querySelector<HTMLInputElement>('input[type="file"]');
    await u.upload(
      input as HTMLInputElement,
      new File(['%PDF'], 'r.pdf', { type: 'application/pdf' }),
    );
    await waitFor(() =>
      expect(api.called('PATCH /api/v1/receipts/21/')[1]?.body).toEqual({ external_file: 'f-1' }),
    );
  });

  it('hides the payment from those without the money right, and shows a stored file', async () => {
    receiptsApi(api, ['lab.access', 'lab.receipts.view']);
    serve({ pay_status: null, is_paid: null, external_file: 'f-2', source: 'external' });
    goto('/receipts/21');
    renderApp(<App />);
    await screen.findByRole('heading', { name: 'TEST-501' });
    expect(screen.queryByText('السداد')).not.toBeInTheDocument();
    expect(screen.queryByText('الخطاب يطلع مسودة حتى السداد.')).not.toBeInTheDocument();
    expect(screen.getByRole('link', { name: 'تقرير المكتب الآخر' })).toHaveAttribute(
      'href',
      '/api/v1/receipts/21/external/',
    );
    expect(screen.queryByRole('combobox', { name: 'اللقب' })).not.toBeInTheDocument();
  });

  it('lets the distributor confirm a typed summary', async () => {
    receiptsApi(api, DISTRIBUTOR);
    const next = serve({ summary_confirmed: false, source: 'manual' });
    api.on('POST /api/v1/receipts/21/confirm-summary/', () => {
      next({ summary_confirmed: true });
      return json(200, detail());
    });
    goto('/receipts/21');
    renderApp(<App />);
    expect(await screen.findByText('بانتظار تأكيد الملخص')).toBeInTheDocument();
    await userEvent.setup().click(screen.getByRole('button', { name: 'تأكيد الملخص' }));
    expect(await screen.findByText('أُكّد الملخص.')).toBeInTheDocument();
    await waitFor(() => expect(screen.queryByText('بانتظار تأكيد الملخص')).not.toBeInTheDocument());
  });

  it('shows the visit and takes the decision, asking for a reason and a new wording', async () => {
    receiptsApi(api, DISTRIBUTOR);
    const next = serve(VISITED);
    api.on('POST /api/v1/receipts/21/switch-base/', () => {
      next({
        kind: 'rock',
        base: 'rock',
        mismatch: '',
        letter_text: 'على صخر.',
        generated_text: 'على صخر.',
      });
      return json(200, detail());
    });
    api.on('POST /api/v1/receipts/21/decide/', () =>
      json(200, detail({ ...VISITED, state: 'decided', decision: 'no_objection' })),
    );
    goto('/receipts/21');
    renderApp(<App />);
    const u = userEvent.setup();
    const block = within(
      (await screen.findByRole('heading', { name: 'الاستلام في الموقع' })).closest(
        'section',
      ) as HTMLElement,
    );
    expect(block.getByText('1.50 م من أسفلت الشارع الشمالي')).toBeInTheDocument();
    expect(
      block.getByText('الشمال 1.50 · الجنوب 1.52 · الشرق 1.40 · الغرب 1.55'),
    ).toBeInTheDocument();
    expect(block.getByText('0.15 م')).toBeInTheDocument();
    expect(block.getByText('تربة طبيعية مطابقة للوج')).toBeInTheDocument();
    expect(block.getByText('أقل من المطلوب (−0.30 م)')).toBeInTheDocument();
    expect(block.getByText('صور الاستلام (2)')).toBeInTheDocument();
    expect(block.getByRole('img', { name: 'الأرض — شمال' })).toHaveAttribute(
      'src',
      '/media/p1.jpg',
    );

    await u.click(screen.getByRole('button', { name: 'القرار' }));
    const dialog = within(await screen.findByRole('dialog'));
    expect(dialog.getByText(/أكبر من الحد/)).toBeInTheDocument();
    expect(
      dialog.getByText(/المنسوب أقل من المطلوب — «لا مانع» هنا يحتاج سببًا/),
    ).toBeInTheDocument();
    expect(dialog.getByRole('radio', { name: 'يوجد مانع' })).toBeChecked();

    // The bottom is rock but the report says soil: switch the template first.
    await u.click(dialog.getByRole('button', { name: /اعتماد كـصخر/ }));
    expect(await screen.findByText('تبدّل التأسيس والقالب.')).toBeInTheDocument();
    const fresh = within(await screen.findByRole('dialog'));
    await waitFor(() =>
      expect(fresh.getByRole('textbox', { name: /صياغة الخطاب/ })).toHaveValue('على صخر.'),
    );

    // «لا مانع» against a short level: a reason and an edited text are required.
    await u.click(fresh.getByRole('radio', { name: 'لا مانع' }));
    expect(
      fresh.getByText(/القرار يخالف نتيجة المقارنة: عدّل صياغة الخطاب لتوافق/),
    ).toBeInTheDocument();
    await u.click(fresh.getByRole('button', { name: 'حفظ القرار وإرسال للاعتماد' }));
    expect(await fresh.findByText('اكتب السبب.')).toBeInTheDocument();
    expect(
      fresh.getByText('القرار يخالف نتيجة المقارنة: عدّل صياغة الخطاب قبل الحفظ.'),
    ).toBeInTheDocument();
    expect(api.called('POST /api/v1/receipts/21/decide/')).toHaveLength(0);

    await u.type(fresh.getByRole('textbox', { name: 'السبب' }), 'فرق بسيط مقبول');
    const text = fresh.getByRole('textbox', { name: /صياغة الخطاب/ });
    await u.clear(text);
    await u.type(text, 'لا مانع من البدء.');
    await u.click(fresh.getByRole('button', { name: 'استعادة الصياغة الأصلية' }));
    expect(text).toHaveValue('على صخر.');
    await u.clear(text);
    await u.type(text, 'لا مانع من البدء.');
    await u.click(fresh.getByRole('button', { name: 'حفظ القرار وإرسال للاعتماد' }));
    expect(await screen.findByText('حُفظ القرار على TEST-501 وأُرسل للاعتماد.')).toBeInTheDocument();
    expect(api.called('POST /api/v1/receipts/21/decide/')[0]?.body).toEqual({
      decision: 'no_objection',
      reason: 'فرق بسيط مقبول',
      letter_text: 'لا مانع من البدء.',
    });
  });

  it('shows the server refusal of a decision on its field', async () => {
    receiptsApi(api, DISTRIBUTOR);
    serve({
      ...VISITED,
      danger: false,
      wide: false,
      mismatch: '',
      comparison: 'match',
      difference: '0.00',
    });
    api.on('POST /api/v1/receipts/21/decide/', () =>
      json(400, {
        code: 'invalid',
        detail: 'x',
        fields: { letter_text: [{ code: 'required', message: 'x' }] },
      }),
    );
    goto('/receipts/21');
    renderApp(<App />);
    const u = userEvent.setup();
    await u.click(await screen.findByRole('button', { name: 'القرار' }));
    const dialog = within(await screen.findByRole('dialog'));
    expect(dialog.getByRole('radio', { name: 'لا مانع' })).toBeChecked();
    expect(dialog.queryByText(/القرار يخالف نتيجة المقارنة/)).not.toBeInTheDocument();
    await u.clear(dialog.getByRole('textbox', { name: /صياغة الخطاب/ }));
    await u.click(dialog.getByRole('button', { name: 'حفظ القرار وإرسال للاعتماد' }));
    expect(await dialog.findByText('هذا الحقل مطلوب.')).toBeInTheDocument();
  });

  it('lets the executive approve or return a decided letter', async () => {
    receiptsApi(api, EXECUTIVE);
    const decided = {
      ...VISITED,
      state: 'decided',
      decision: 'objection',
      decision_reason: 'المنسوب أقل',
      decided_by_name: 'مهندس تجريبي',
      decided_at: '2026-12-29T11:00:00+03:00',
      mismatch: '',
    };
    const next = serve(decided);
    api.on('POST /api/v1/receipts/21/approve/', () => {
      next({
        state: 'approved',
        approved_by_name: 'مدير تجريبي',
        approved_at: '2026-12-29T12:00:00+03:00',
      });
      return json(200, detail());
    });
    api.on('POST /api/v1/receipts/21/return/', () => json(200, detail()));
    goto('/receipts/21');
    renderApp(<App />);
    const u = userEvent.setup();
    expect(await screen.findByText('يوجد مانع')).toBeInTheDocument();
    expect(screen.getByText('المنسوب أقل')).toBeInTheDocument();
    expect(screen.getByText('مهندس تجريبي')).toBeInTheDocument();

    await u.click(screen.getByRole('button', { name: 'إعادة للمهندس' }));
    const dialog = within(await screen.findByRole('dialog'));
    await u.type(dialog.getByRole('textbox', { name: 'السبب' }), 'راجع الصور');
    await u.click(dialog.getByRole('button', { name: 'إعادة' }));
    expect(await screen.findByText('أُعيد TEST-501 للمهندس.')).toBeInTheDocument();
    expect(api.called('POST /api/v1/receipts/21/return/')[0]?.body).toEqual({
      reason: 'راجع الصور',
    });

    await u.click(screen.getByRole('button', { name: 'اعتماد وإصدار الخطاب' }));
    expect(await screen.findByText('اعتُمد وصدر الخطاب.')).toBeInTheDocument();
    expect(await screen.findByText(/اعتمده مدير تجريبي/)).toBeInTheDocument();
    expect(screen.getByRole('link', { name: 'الخطاب' })).toBeInTheDocument();
  });

  it('asks for a re-receipt after an objection and shows a refusal', async () => {
    receiptsApi(api, REGISTRAR);
    serve({
      ...VISITED,
      state: 'approved',
      decision: 'objection',
      may_recheck: true,
      return_reason: 'أعيد مرة',
    });
    let refuse = true;
    api.on('POST /api/v1/receipts/21/recheck/', () =>
      refuse
        ? json(409, { code: 'receipt_wrong_state', detail: 'x' })
        : json(201, detail({ id: 30, letter_number: 'TEST-530' })),
    );
    goto('/receipts/21');
    renderApp(<App />);
    const u = userEvent.setup();
    expect(await screen.findByText('أعاده المدير التنفيذي: أعيد مرة')).toBeInTheDocument();
    await u.click(screen.getByRole('button', { name: 'طلب إعادة استلام' }));
    expect(await screen.findByRole('alert')).toBeInTheDocument();
    refuse = false;
    await u.click(screen.getByRole('button', { name: 'طلب إعادة استلام' }));
    expect(await screen.findByText('سُجّلت إعادة الاستلام TEST-530.')).toBeInTheDocument();
  });

  it('gives the technician their visit button, notes and the way back to their list', async () => {
    receiptsApi(api, TECHNICIAN);
    serve({
      state: 'assigned',
      technician: 1,
      technician_name: 'موظف تجريبي',
      child: 31,
      notes: [
        {
          id: 1,
          text: 'البوابة مقفلة',
          author_name: 'موظف تجريبي',
          at: '2026-12-29T08:30:00+03:00',
        },
      ],
    });
    api.on('POST /api/v1/receipts/21/notes/', () =>
      json(201, { id: 2, text: 'وصلت', author_name: 'x', at: '' }),
    );
    goto('/receipts/21');
    renderApp(<App />);
    const u = userEvent.setup();
    expect(await screen.findByRole('link', { name: '→ رجوع لاستلاماتي' })).toHaveAttribute(
      'href',
      '/receipts/mine',
    );
    expect(await screen.findByRole('link', { name: 'تسجيل الاستلام' })).toHaveAttribute(
      'href',
      '/receipts/mine/21',
    );
    expect(screen.getByRole('link', { name: /فتح الطلب الجديد/ })).toHaveAttribute(
      'href',
      '/receipts/31',
    );
    expect(screen.queryByRole('link', { name: 'معاينة الخطاب' })).not.toBeInTheDocument();
    expect(screen.getByText('البوابة مقفلة')).toBeInTheDocument();
    const note = screen.getByRole('textbox', { name: 'ملاحظة جديدة' });
    expect(note).toHaveAttribute('placeholder', 'اكتب ما وجدته أو أي مشكلة');
    await u.type(note, ' وصلت ');
    await u.click(screen.getByRole('button', { name: 'إرسال' }));
    expect(await screen.findByText('أُرسلت الملاحظة.')).toBeInTheDocument();
    const [sent] = api.called('POST /api/v1/receipts/21/notes/');
    expect(sent?.body).toEqual({ text: 'وصلت' });
    expect(sent?.headers.get('Idempotency-Key')).toBeTruthy();
    expect(note).toHaveValue('');
  });

  it('shows the replacement visit in English', async () => {
    await setLanguage('en');
    receiptsApi(api, DISTRIBUTOR);
    serve({
      ...VISITED,
      kind: 'repl',
      mismatch: '',
      visit: visit({ pit_level: '2.00', level: '2.00', after: '1.40' }),
      notes: [],
    });
    goto('/receipts/21');
    renderApp(<App />);
    expect(
      await screen.findByText('2.00 m below the asphalt of the North street'),
    ).toBeInTheDocument();
    expect(screen.getByText('1.40 m below the asphalt of the North street')).toBeInTheDocument();
    expect(screen.getByText('No notes.')).toBeInTheDocument();
  });
});
