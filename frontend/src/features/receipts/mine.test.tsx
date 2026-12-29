// P8: the technician's iPad: today's visits, the visit form with the live average and the
// 8 photos, sent through the resend queue with keys, and kept on the device offline (D-125).
import 'fake-indexeddb/auto';

import { screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { IDBFactory } from 'fake-indexeddb';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

import App from '@/App';
import { loadDraft, resetStores, saveDraft } from '@/features/offline/draftStore';
import { queued } from '@/features/offline/resendQueue';
import { setLanguage } from '@/i18n';
import { FakeApi, goto, json } from '@/test/fakeApi';
import { renderApp } from '@/test/render';

import { EMPTY_VISIT, takenCount, visitProblems, visitRequest } from './mine/visitDraft';
import { MINE_KEY, visitSender } from './mine/visitQueue';
import { detail, receiptsApi, TECHNICIAN } from './receiptsFixtures';
import { PHOTO_SLOTS } from './shared';

// The resend queue runs on fake IndexedDB, which is slow when the whole suite runs.
vi.setConfig({ testTimeout: 60_000 });
const SLOW = { timeout: 20_000 };

let api: FakeApi;

beforeEach(() => {
  vi.useFakeTimers({ toFake: ['Date'] });
  vi.setSystemTime(new Date(2026, 11, 29, 9, 0));
  globalThis.indexedDB = new IDBFactory();
  resetStores();
  api = new FakeApi();
  api.install();
  receiptsApi(api, TECHNICIAN);
});

afterEach(async () => {
  vi.useRealTimers();
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
  sessionStorage.clear();
  await setLanguage('ar');
});

const MINE = {
  state: 'assigned',
  technician: 1,
  technician_name: 'موظف تجريبي',
  urgent: true,
  exception_reason: 'العميل مستعجل',
  note: 'البوابة الشمالية',
  office_name: 'مكتب تجريبي',
  external_file: 'f-9',
};

function uploads() {
  api.on('POST /api/v1/uploads/', () =>
    json(201, { id: 'u-1', part_size: 1024, part_count: 1, expires_at: '' }),
  );
  api.on('PUT /api/v1/uploads/u-1/parts/0/', () => json(200, { received: 1 }));
  api.on('POST /api/v1/uploads/u-1/complete/', () => json(201, { file: { id: 'f-1' } }));
}

/** The technician's list, with the photos the server has taken so far. */
function mine(overrides: Record<string, unknown> = {}) {
  const photos: { id: number; slot: string; slot_label: string; taken_at: string; url: string }[] =
    [];
  api.on('POST /api/v1/receipts/21/photos/', (call) => {
    const { slot } = call.body as { slot: string };
    photos.push({
      id: photos.length + 1,
      slot,
      slot_label: slot,
      taken_at: '',
      url: `/m/${slot}.jpg`,
    });
    return json(201, photos.at(-1));
  });
  api.on('GET /api/v1/receipts/mine/', () =>
    json(200, [detail({ ...MINE, ...overrides, photos: [...photos] })]),
  );
  return photos;
}

async function takePhotos(u: ReturnType<typeof userEvent.setup>) {
  const inputs = document.querySelectorAll<HTMLInputElement>('input[type="file"]');
  expect(inputs).toHaveLength(8);
  for (const input of inputs) {
    await u.upload(input, new File(['jpeg'], 'p.jpg', { type: 'image/jpeg' }));
  }
}

async function fillReadings(u: ReturnType<typeof userEvent.setup>, values: string[]) {
  const sides = ['الشمال', 'الجنوب', 'الشرق', 'الغرب'];
  for (const [index, side] of sides.entries()) {
    await u.type(
      screen.getByRole('textbox', { name: `المنسوب المقاس — جهة ${side}` }),
      values[index] ?? '',
    );
  }
}

describe('technician list', () => {
  it('shows a technician only their own screen in the menu', async () => {
    api.on('GET /api/v1/receipts/mine/', () => json(200, []));
    goto('/receipts/mine');
    renderApp(<App />);
    expect(await screen.findByText('لا توجد استلامات لك اليوم.')).toBeInTheDocument();
    const group = screen.getByRole('group', { name: 'استلام المناسيب' });
    expect(
      within(group)
        .getAllByRole('link')
        .map((link) => link.textContent),
    ).toEqual(['استلاماتي اليوم']);
  });

  it('shows today’s visits with the call and report buttons, and keeps a copy on the device', async () => {
    mine();
    goto('/receipts/mine');
    renderApp(<App />);
    const card = within(await screen.findByRole('listitem', { name: 'TEST-501 — سالم التجريبي' }));
    expect(screen.getByText('اليوم عندك 1 استلام. منها 1 مستعجل.')).toBeInTheDocument();
    expect(card.getByText('استثناء')).toBeInTheDocument();
    expect(card.getByText('البوابة الشمالية')).toBeInTheDocument();
    expect(card.getByRole('link', { name: '0550000000' })).toHaveAttribute(
      'href',
      'tel:0550000000',
    );
    expect(card.getByRole('link', { name: 'تقرير المكتب الآخر' })).toHaveAttribute(
      'href',
      '/api/v1/receipts/21/external/',
    );
    expect(card.getByRole('link', { name: 'الملاحظات (0)' })).toHaveAttribute(
      'href',
      '/receipts/21',
    );
    expect(card.getByRole('link', { name: 'تسجيل الاستلام' })).toHaveAttribute(
      'href',
      '/receipts/mine/21',
    );
    await waitFor(async () => expect((await loadDraft<unknown[]>(MINE_KEY))?.data).toHaveLength(1));
  });

  it('shows the copy kept on the device when the server cannot be reached', async () => {
    await saveDraft(MINE_KEY, [detail({ ...MINE, urgent: false, visit_date: '2026-12-28' })]);
    api.on('GET /api/v1/receipts/mine/', () => json(503, { code: 'server_error', detail: 'x' }));
    goto('/receipts/mine');
    renderApp(<App />);
    expect(await screen.findByText(/غير متصل: هذه آخر نسخة من استلاماتك/)).toBeInTheDocument();
    expect(screen.getByText('متأخر')).toBeInTheDocument();
  });
});

describe('visit form', () => {
  it('records the readings and the 8 photos, then sends the visit with a key', async () => {
    uploads();
    const photos = mine();
    api.on('POST /api/v1/receipts/21/visit/', () => json(200, detail({ state: 'visited' })));
    goto('/receipts/mine/21');
    renderApp(<App />);
    const u = userEvent.setup();
    expect(await screen.findByText('المطلوب في التقرير: 1.50 م — على تربة')).toBeInTheDocument();
    expect(screen.getByText('المتوسط يُحسب بعد إدخال القراءات الأربع.')).toBeInTheDocument();
    await fillReadings(u, ['1.50', '1.52', '1.48', '1.70']);
    expect(
      screen.getByText(
        'المتوسط: 1.55 م — الفرق بين أعلى وأقل قراءة: 0.22 م — فرق كبير: يُحال لقرار المهندس',
      ),
    ).toBeInTheDocument();
    const west = screen.getByRole('textbox', { name: 'المنسوب المقاس — جهة الغرب' });
    await u.clear(west);
    await u.type(west, '١٫٥');
    expect(
      screen.getByText('المتوسط: 1.50 م — الفرق بين أعلى وأقل قراءة: 0.04 م'),
    ).toBeInTheDocument();
    await u.click(screen.getByRole('combobox', { name: 'الشارع الذي قيس منه' }));
    await u.click(await screen.findByRole('option', { name: 'الشارع الشمالي' }));
    await u.click(screen.getByRole('combobox', { name: 'نوع القاع' }));
    await u.click(await screen.findByRole('option', { name: 'تربة طبيعية مطابقة للوج' }));
    await u.type(screen.getByRole('textbox', { name: 'ملاحظة الفني' }), ' القاع نظيف ');

    // The draft is kept as typed.
    await waitFor(async () =>
      expect((await loadDraft<typeof EMPTY_VISIT>('receipt-visit:21'))?.data.street).toBe('N'),
    );

    await takePhotos(u);
    await waitFor(() => expect(photos).toHaveLength(8), SLOW);
    expect(await screen.findByText('مكتملة', {}, SLOW)).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'المتر — غرب: أُرسلت' })).toBeInTheDocument();

    await u.click(screen.getByRole('button', { name: 'تسجيل الاستلام' }));
    expect(await screen.findByText('أُرسل استلام TEST-501.', {}, SLOW)).toBeInTheDocument();
    const [sent] = api.called('POST /api/v1/receipts/21/visit/');
    expect(sent?.body).toEqual({
      readings: { N: '1.5', S: '1.52', E: '1.48', W: '1.5' },
      pit_level: null,
      street: 'N',
      bottom: 'natural',
      note: 'القاع نظيف',
    });
    expect(sent?.headers.get('Idempotency-Key')).toBeTruthy();
    expect(api.called('POST /api/v1/receipts/21/photos/')[0]?.body).toEqual({
      slot: 'g_N',
      file: 'f-1',
    });
    expect(await loadDraft('receipt-visit:21')).toBeUndefined();
  });

  it('says what is missing before sending, and shows the server’s refusal', async () => {
    mine({
      photos: PHOTO_SLOTS.map((slot, index) => ({
        id: index,
        slot,
        slot_label: slot,
        taken_at: '',
        url: '',
      })),
    });
    api.on('POST /api/v1/receipts/21/visit/', () =>
      json(400, {
        code: 'invalid',
        detail: 'x',
        fields: { readings: [{ code: 'min_value', message: 'x' }] },
      }),
    );
    goto('/receipts/mine/21');
    renderApp(<App />);
    const u = userEvent.setup();
    await u.click(await screen.findByRole('button', { name: 'تسجيل الاستلام' }));
    expect(screen.getByText('اكتب القراءات الأربع بالأرقام (أكبر من صفر).')).toBeInTheDocument();
    expect(screen.getAllByText('هذا الحقل مطلوب.')).toHaveLength(2);
    expect(screen.getByText('التقط الصور الثمانية كلها.')).toBeInTheDocument();
    expect(api.called('POST /api/v1/receipts/21/visit/')).toHaveLength(0);
  });

  it('shows a refusal and keeps the draft to correct', async () => {
    const draft = {
      ...EMPTY_VISIT,
      readings: { N: '1.5', S: '1.5', E: '1.5', W: '1.5' },
      street: 'S',
      bottom: 'rock',
    };
    await saveDraft('receipt-visit:21', draft);
    const all = PHOTO_SLOTS.map((slot, index) => ({
      id: index,
      slot,
      slot_label: slot,
      taken_at: '',
      url: `/m/${slot}.jpg`,
    }));
    api.on('GET /api/v1/receipts/mine/', () => json(200, [detail({ ...MINE, photos: all })]));
    api.on('POST /api/v1/receipts/21/visit/', () =>
      json(400, {
        code: 'invalid',
        detail: 'x',
        fields: { readings: [{ code: 'min_value', message: 'x' }] },
      }),
    );
    goto('/receipts/mine/21');
    renderApp(<App />);
    const u = userEvent.setup();
    expect(
      await screen.findByText('المتوسط: 1.50 م — الفرق بين أعلى وأقل قراءة: 0.00 م'),
    ).toBeInTheDocument();
    expect(screen.getByText('مكتملة')).toBeInTheDocument();
    await u.click(screen.getByRole('button', { name: 'تسجيل الاستلام' }));
    const alert = await screen.findByRole('alert', {}, SLOW);
    expect(alert).toHaveTextContent('رفض الخادم الاستلام');
    expect(alert).toHaveTextContent('القيمة أصغر من المسموح.');
    expect(await queued()).toEqual([]);
    expect((await loadDraft('receipt-visit:21'))?.data).toEqual(draft);
  });

  it('keeps the visit on the device when offline and shows it as waiting', async () => {
    const all = PHOTO_SLOTS.map((slot, index) => ({
      id: index,
      slot,
      slot_label: slot,
      taken_at: '',
      url: '',
    }));
    await saveDraft('receipt-visit:21', {
      ...EMPTY_VISIT,
      readings: { N: '0.2', S: '0', E: '0.1', W: '0' },
      pit_level: '1.8',
      street: 'E',
      bottom: 'natural',
    });
    api.on('GET /api/v1/receipts/mine/', () =>
      json(200, [detail({ ...MINE, kind: 'repl', photos: all })]),
    );
    // No route for the visit: the network fails and the queue keeps it.
    goto('/receipts/mine/21');
    renderApp(<App />);
    const u = userEvent.setup();
    expect(await screen.findByRole('textbox', { name: 'منسوب قاع الحفر قبل الإحلال' })).toHaveValue(
      '1.8',
    );
    expect(
      screen.getByRole('textbox', { name: 'المنسوب الحالي بعد الإحلال — جهة الشمال' }),
    ).toHaveValue('0.2');
    await u.click(screen.getByRole('button', { name: 'تسجيل الاستلام' }));
    expect(
      await screen.findByText('حُفظ على الجهاز، ويُرسل عند عودة الاتصال.', {}, SLOW),
    ).toBeInTheDocument();
    const [item] = await queued();
    expect(item?.body).toEqual({
      readings: { N: '0.2', S: '0', E: '0.1', W: '0' },
      pit_level: '1.8',
      street: 'E',
      bottom: 'natural',
      note: '',
    });
    expect(screen.getByRole('button', { name: 'تسجيل الاستلام' })).toBeDisabled();

    await u.click(screen.getByRole('link', { name: '→ رجوع لاستلاماتي' }));
    expect(await screen.findByText('بانتظار الإرسال', {}, SLOW)).toBeInTheDocument();
    expect(screen.getByRole('link', { name: 'عرض الاستلام المحفوظ' })).toBeInTheDocument();
  });

  it('says when the visit is no longer the technician’s', async () => {
    api.on('GET /api/v1/receipts/mine/', () => json(200, []));
    goto('/receipts/mine/21');
    renderApp(<App />);
    expect(await screen.findByText(/هذا الاستلام ليس في قائمتك اليوم/)).toBeInTheDocument();
  });

  it('keeps a photo on the device while offline', async () => {
    mine();
    api.on('POST /api/v1/uploads/', () => json(503, { code: 'server_error', detail: 'x' }));
    goto('/receipts/mine/21');
    renderApp(<App />);
    const u = userEvent.setup();
    await screen.findByText('0/8');
    const [input] = document.querySelectorAll<HTMLInputElement>('input[type="file"]');
    await u.upload(input as HTMLInputElement, new File(['jpeg'], 'p.jpg', { type: 'image/jpeg' }));
    expect(
      await screen.findByRole(
        'button',
        { name: 'الأرض — شمال: على الجهاز — بانتظار الإرسال' },
        SLOW,
      ),
    ).toBeInTheDocument();
    expect(screen.getByText('1/8')).toBeInTheDocument();
  });
});

describe('visit helpers', () => {
  it('checks the draft and builds the body', () => {
    expect(visitProblems(EMPTY_VISIT, true, 0)).toEqual([
      'readings',
      'pitLevel',
      'street',
      'bottom',
      'photos',
    ]);
    expect(visitRequest({ ...EMPTY_VISIT, pit_level: '2' }, false).pit_level).toBeNull();
    expect(
      takenCount(
        [{ id: 1, slot: 'g_N', slot_label: '', taken_at: '', url: '' }],
        [
          { id: 'a', slot: 'g_S', photoDraft: 'x', refused: false },
          { id: 'b', slot: 'g_E', photoDraft: 'y', refused: true },
        ],
      ),
    ).toBe(2);
  });

  it('refuses a photo whose blob is gone from the device', async () => {
    await expect(
      visitSender({
        id: 'k',
        url: '/api/v1/receipts/21/photos/',
        method: 'POST',
        body: { slot: 'g_N', photoDraft: 'missing' },
        createdAt: 0,
        attempts: 0,
      } as never),
    ).rejects.toMatchObject({ status: 400 });
  });
});
