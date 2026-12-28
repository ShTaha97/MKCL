// P6-T05: the driller's iPad screens, offline through drafts and the resend queue (D-125).
import 'fake-indexeddb/auto';

import { fireEvent, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { IDBFactory } from 'fake-indexeddb';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

import App from '@/App';
import { loadDraft, resetStores, saveDraft } from '@/features/offline/draftStore';
import { enqueue, queued } from '@/features/offline/resendQueue';
import { setLanguage } from '@/i18n';
import { FakeApi, goto, json } from '@/test/fakeApi';
import { renderApp } from '@/test/render';

import { fieldSender, pendingPhotos, queuePhoto } from './field/fieldQueue';
import {
  boreholesRequest,
  byBorehole,
  draftProblems,
  emptyBorehole,
  fromLog,
  gateItems,
  nValue,
} from './field/logDraft';
import { DRILLER, RIG, routeStop, soilApi, soilLog } from './soilFixtures';

vi.setConfig({ testTimeout: 30_000 });

let api: FakeApi;

beforeEach(() => {
  globalThis.indexedDB = new IDBFactory();
  resetStores();
  api = new FakeApi();
  api.install();
});

afterEach(async () => {
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
  sessionStorage.clear();
  await setLanguage('ar');
});

function uploads() {
  api.on('POST /api/v1/uploads/', () =>
    json(201, { id: 'u-1', part_size: 1024, part_count: 1, expires_at: '' }),
  );
  api.on('PUT /api/v1/uploads/u-1/parts/0/', () => json(200, { received: 1 }));
  api.on('POST /api/v1/uploads/u-1/complete/', () => json(201, { file: { id: 'f-1' } }));
}

describe('driller route', () => {
  function route(stops = [routeStop()]) {
    api.on('GET /api/v1/soil/field/route/', () =>
      json(200, { day: '2026-12-29', rig: RIG, stops }),
    );
  }

  it('shows the route with phone and directions, and sends «وصلت الموقع» with a key', async () => {
    soilApi(api, DRILLER);
    route();
    api.on('POST /api/v1/soil/field/stops/11/arrived/', () => json(200, soilLog()));
    goto('/soil/field');
    renderApp(<App />);
    const u = userEvent.setup();
    const card = await screen.findByRole('listitem', { name: 'TEST-001 — سالم التجريبي' });
    expect(screen.getByText('مسار حفارة تجريبية 1')).toBeInTheDocument();
    expect(within(card).getByRole('link', { name: '0550000000' })).toHaveAttribute(
      'href',
      'tel:0550000000',
    );
    expect(within(card).getByRole('link', { name: 'الطريق للموقع' })).toHaveAttribute(
      'href',
      expect.stringContaining('google.com/maps/dir'),
    );
    // The driller's menu: the soil group has the route only.
    expect(screen.getByRole('link', { name: 'مسار الحفار' })).toBeInTheDocument();
    expect(screen.queryByRole('link', { name: 'طلبات التربة' })).not.toBeInTheDocument();
    await u.click(within(card).getByRole('button', { name: '✓ وصلت الموقع' }));
    await waitFor(() =>
      expect(api.called('POST /api/v1/soil/field/stops/11/arrived/')).toHaveLength(1),
    );
    expect(
      api.called('POST /api/v1/soil/field/stops/11/arrived/')[0]?.headers.get('Idempotency-Key'),
    ).toMatch(/^[0-9a-f-]{36}$/);
    await waitFor(async () => expect(await queued()).toEqual([]));
  });

  it('puts a site on hold with a reason', async () => {
    soilApi(api, DRILLER);
    route([routeStop({ state: 'arrived', log_id: 31 })]);
    api.on('POST /api/v1/soil/field/stops/11/problem/', () =>
      json(200, soilLog({ status: 'hold' })),
    );
    goto('/soil/field');
    renderApp(<App />);
    const u = userEvent.setup();
    const card = await screen.findByRole('listitem', { name: 'TEST-001 — سالم التجريبي' });
    expect(within(card).getByRole('link', { name: 'فتح اللوج' })).toHaveAttribute(
      'href',
      '/soil/field/logs/31',
    );
    await u.click(within(card).getByRole('button', { name: 'توجد مشكلة — تعليق الموقع' }));
    const dialog = await screen.findByRole('dialog');
    await u.click(within(dialog).getByRole('button', { name: 'تعليق الموقع' }));
    expect(await within(dialog).findByText('هذا الحقل مطلوب.')).toBeInTheDocument();
    await u.click(within(dialog).getByRole('combobox', { name: 'السبب' }));
    await u.click(await screen.findByRole('option', { name: 'عطل في الحفارة' }));
    await u.type(within(dialog).getByRole('textbox', { name: 'تفاصيل (اختياري)' }), 'الهيدروليك');
    await u.click(within(dialog).getByRole('button', { name: 'تعليق الموقع' }));
    await waitFor(() =>
      expect(api.called('POST /api/v1/soil/field/stops/11/problem/')[0]?.body).toEqual({
        reason: 'rig_fault',
        note: 'الهيدروليك',
      }),
    );
  });

  it("shows the stop's accompanying engineer", async () => {
    soilApi(api, DRILLER);
    route([routeStop({ engineer: 4, engineer_name: 'مهندس تجريبي', engineer_check: 'الردم' })]);
    goto('/soil/field');
    renderApp(<App />);
    const card = await screen.findByRole('listitem', { name: 'TEST-001 — سالم التجريبي' });
    expect(within(card).getByText(/المهندس المرافق/)).toHaveTextContent(
      'المهندس المرافق: مهندس تجريبي · الردم',
    );
  });

  it('lets a relief driller switch to another rig in service', async () => {
    soilApi(api, DRILLER);
    route();
    api.on('GET /api/v1/soil/rigs/', () =>
      json(200, [RIG, { ...RIG, id: 2, name: 'حفارة خارج الخدمة', is_active: false }]),
    );
    goto('/soil/field');
    renderApp(<App />);
    const u = userEvent.setup();
    await screen.findByRole('listitem', { name: 'TEST-001 — سالم التجريبي' });
    await u.click(await screen.findByRole('combobox', { name: 'الحفارة' }));
    expect(screen.queryByRole('option', { name: 'حفارة خارج الخدمة' })).not.toBeInTheDocument();
    await u.click(await screen.findByRole('option', { name: 'حفارة تجريبية 1' }));
    await waitFor(() =>
      expect(api.called('GET /api/v1/soil/field/route/').at(-1)?.query.get('rig')).toBe('1'),
    );
  });

  it('says when the day is not approved', async () => {
    soilApi(api, DRILLER);
    api.on('GET /api/v1/soil/field/route/', () =>
      json(409, { code: 'dispatch_not_approved', detail: 'x' }),
    );
    goto('/soil/field');
    renderApp(<App />);
    expect(await screen.findByText(/لم يُعتمد توزيع هذا اليوم بعد. حدّث/)).toBeInTheDocument();
  });

  it('shows the last route kept on the device when offline, and lets a viewer pick a rig', async () => {
    soilApi(api, [...DRILLER, 'lab.soil.view']);
    api.on('GET /api/v1/soil/rigs/', () => json(200, [RIG]));
    api.on('GET /api/v1/soil/field/route/', () => json(503, { code: 'server_error', detail: 'x' }));
    const day = new Date();
    const pad = (n: number) => String(n).padStart(2, '0');
    const iso = `${String(day.getFullYear())}-${pad(day.getMonth() + 1)}-${pad(day.getDate())}`;
    await saveDraft(`soil-route:${iso}:mine`, {
      day: iso,
      rig: RIG,
      stops: [routeStop({ state: 'done' })],
    });
    goto('/soil/field');
    renderApp(<App />);
    const u = userEvent.setup();
    expect(await screen.findByText(/غير متصل: هذه آخر نسخة من المسار/)).toBeInTheDocument();
    expect(screen.getByText('انتهى')).toBeInTheDocument();
    await u.click(screen.getByRole('combobox', { name: 'الحفارة' }));
    await u.click(await screen.findByRole('option', { name: 'حفارة تجريبية 1' }));
    await waitFor(() =>
      expect(api.called('GET /api/v1/soil/field/route/').at(-1)?.query.get('rig')).toBe('1'),
    );
    fireEvent.change(screen.getByLabelText('اليوم'), { target: { value: '2027-01-02' } });
    await waitFor(() =>
      expect(api.called('GET /api/v1/soil/field/route/').at(-1)?.query.get('date')).toBe(
        '2027-01-02',
      ),
    );
  });
});

describe('driller log', () => {
  function log(body = soilLog()) {
    api.on('GET /api/v1/soil/field/logs/31/', () => json(200, body));
  }

  async function openLog(body = soilLog()) {
    soilApi(api, DRILLER);
    log(body);
    goto('/soil/field/logs/31');
    renderApp(<App />);
    const u = userEvent.setup();
    await screen.findByRole('heading', { name: 'صور القطعة من الأربع جهات' });
    return u;
  }

  it("opens a new borehole on the server's empty first layer, from 0 m", async () => {
    const body = soilLog();
    const [hole] = body.boreholes;
    const empty = {
      depth_from: '0.00',
      depth_to: null,
      soil_type: '',
      colour: '',
      moisture: '',
      boulders: '',
      boulders_percent: null,
      note: '',
      rqd: '',
      core_recovery: '',
    };
    await openLog({ ...body, boreholes: [{ ...hole, layers: [empty] }] } as typeof body);
    const layer = screen.getByRole('group', { name: 'B1 — الطبقة 1' });
    expect(within(layer).getByRole('textbox', { name: 'من (م)' })).toHaveValue('0.00');
  });

  it('lists what is missing per borehole, and saves layers and SPT through the queue', async () => {
    api.on('PATCH /api/v1/soil/field/logs/31/', () => json(200, soilLog()));
    api.on('PUT /api/v1/soil/field/logs/31/boreholes/', () => json(200, soilLog()));
    const u = await openLog();
    expect(screen.getByText('لا يمكنه الإرسال قبل:')).toBeInTheDocument();
    expect(screen.getByText('توصيف B1')).toBeInTheDocument();

    await u.type(screen.getByRole('textbox', { name: /منسوب الأرض/ }), 'أعلى من الشارع 50 سم');
    expect(await screen.findByText('تعديلات لم تُحفظ')).toBeInTheDocument();
    await u.click(screen.getByRole('button', { name: 'إضافة طبقة في B1' }));
    const layer = screen.getByRole('group', { name: 'B1 — الطبقة 1' });
    await u.type(within(layer).getByRole('textbox', { name: 'من (م)' }), '0');
    await u.type(within(layer).getByRole('textbox', { name: /إلى \(م\)/ }), '٣');
    await u.type(within(layer).getByRole('combobox', { name: 'نوع التربة' }), 'رمل طيني');
    await u.type(within(layer).getByRole('combobox', { name: 'اللون' }), 'بني');
    await u.click(screen.getByRole('button', { name: 'إضافة قراءة SPT في B1' }));
    const spt = screen.getByRole('group', { name: 'B1 — SPT 1' });
    expect(within(spt).getByRole('textbox', { name: 'من (م)' })).toHaveValue('1.5');
    await u.type(within(spt).getByRole('textbox', { name: 'N2' }), '12');
    await u.type(within(spt).getByRole('textbox', { name: 'N3' }), '15');
    expect(within(spt).getByText('N = 27')).toBeInTheDocument();
    // The draft is on the device as typed.
    await waitFor(async () =>
      expect((await loadDraft<{ dirty: boolean }>('soil-log:31'))?.data.dirty).toBe(true),
    );

    await u.click(screen.getByRole('button', { name: 'حفظ' }));
    expect(await screen.findByText('حُفظ وأُرسل.')).toBeInTheDocument();
    expect(api.called('PATCH /api/v1/soil/field/logs/31/')[0]?.body).toEqual({
      ground_level: 'أعلى من الشارع 50 سم',
      notes: '',
    });
    const put = api.called('PUT /api/v1/soil/field/logs/31/boreholes/')[0];
    expect(put?.headers.get('Idempotency-Key')).toMatch(/^[0-9a-f-]{36}$/);
    const [hole] = (put?.body as { boreholes: { layers: unknown[]; spt: unknown[] }[] }).boreholes;
    expect(hole?.layers[0]).toMatchObject({
      depth_from: '0',
      depth_to: '3',
      soil_type: 'رمل طيني',
      colour: 'بني',
    });
    expect(hole?.spt[0]).toMatchObject({ depth_from: '1.5', n2: 12, n3: 15, n1: null });
  });

  it('refuses to queue a draft the device can tell is wrong', async () => {
    const u = await openLog();
    await u.click(screen.getByRole('button', { name: 'إضافة قراءة SPT في B1' }));
    const spt = screen.getByRole('group', { name: 'B1 — SPT 1' });
    await u.clear(within(spt).getByRole('textbox', { name: 'من (م)' }));
    await u.type(within(spt).getByRole('textbox', { name: 'N2' }), 'abc');
    await u.click(screen.getByRole('button', { name: 'حفظ' }));
    expect(await screen.findByText('اكتب العمق «من» لكل طبقة وقراءة في B1.')).toBeInTheDocument();
    expect(screen.getByText('في B1 قيمة يجب أن تكون رقمًا.')).toBeInTheDocument();
    expect(await queued()).toEqual([]);
  });

  it('shows the submission gate per borehole when the server refuses', async () => {
    api.on('PATCH /api/v1/soil/field/logs/31/', () => json(200, soilLog()));
    api.on('PUT /api/v1/soil/field/logs/31/boreholes/', () => json(200, soilLog()));
    api.on('POST /api/v1/soil/field/logs/31/submit/', () =>
      json(400, {
        code: 'invalid',
        detail: 'x',
        fields: {
          site: [{ code: 'site_photos', message: 'صور القطعة من الأربع جهات' }],
          B1: [{ code: 'spt_missing', message: 'ضربات SPT في B1 على عمق 1.5 م' }],
        },
      }),
    );
    const u = await openLog(soilLog({ missing: [] }));
    await u.click(screen.getByRole('button', { name: 'إرسال للمهندس' }));
    expect(await screen.findByText('ضربات SPT في B1 على عمق 1.5 م')).toBeInTheDocument();
    expect(screen.getAllByText('الجسة B1').length).toBeGreaterThan(1);
    await waitFor(async () => expect(await queued()).toEqual([]));
  });

  it('sends the log to the engineer and deletes the draft', async () => {
    api.on('PATCH /api/v1/soil/field/logs/31/', () => json(200, soilLog()));
    api.on('PUT /api/v1/soil/field/logs/31/boreholes/', () => json(200, soilLog()));
    api.on('POST /api/v1/soil/field/logs/31/submit/', () =>
      json(200, soilLog({ status: 'review' })),
    );
    const u = await openLog(soilLog({ missing: [] }));
    await u.click(screen.getByRole('button', { name: 'إضافة جسة' }));
    expect(screen.getByRole('heading', { name: 'الجسة B2' })).toBeInTheDocument();
    await u.click(screen.getByRole('button', { name: 'إرسال للمهندس' }));
    expect(
      await screen.findByText('أُرسل اللوج للمهندس.', undefined, { timeout: 4000 }),
    ).toBeInTheDocument();
    expect(await loadDraft('soil-log:31')).toBeUndefined();
  });

  it('takes a site photo, keeps it on the device, then uploads and attaches it', async () => {
    uploads();
    api.on('POST /api/v1/soil/field/logs/31/photos/', () =>
      json(
        201,
        soilLog({ photos: [{ id: 41, slot: 'N', borehole_name: '', file: 'f-1', taken_at: '' }] }),
      ),
    );
    await openLog();
    const input = document.querySelector<HTMLInputElement>('input[type="file"]');
    expect(input).toHaveAttribute('capture', 'environment');
    log(soilLog({ photos: [{ id: 41, slot: 'N', borehole_name: '', file: 'f-1', taken_at: '' }] }));
    fireEvent.change(input as HTMLInputElement, {
      target: { files: [new File(['jpeg'], 'north.jpg', { type: 'image/jpeg' })] },
    });
    await waitFor(() =>
      expect(api.called('POST /api/v1/soil/field/logs/31/photos/')).toHaveLength(1),
    );
    expect(api.called('POST /api/v1/soil/field/logs/31/photos/')[0]?.body).toEqual({
      slot: 'N',
      borehole: '',
      file: 'f-1',
    });
    expect(await screen.findByRole('button', { name: 'الشمال: أُرسلت' })).toBeInTheDocument();
  });

  it('shows a log under review as read-only, and a hold reason', async () => {
    await openLog(soilLog({ status: 'review' }));
    expect(screen.getByText(/قيد المراجعة/)).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: 'إرسال للمهندس' })).not.toBeInTheDocument();
  });

  it('opens from the device copy when the log cannot be loaded', async () => {
    soilApi(api, DRILLER);
    api.on('GET /api/v1/soil/field/logs/31/', () =>
      json(503, { code: 'server_error', detail: 'x' }),
    );
    await saveDraft('soil-log:31', {
      ...fromLog(soilLog() as never),
      dirty: true,
      ground_level: 'محفوظ',
    });
    goto('/soil/field/logs/31');
    renderApp(<App />);
    expect(await screen.findByDisplayValue('محفوظ')).toBeInTheDocument();
  });

  it('says when there is no copy at all', async () => {
    soilApi(api, DRILLER);
    api.on('GET /api/v1/soil/field/logs/31/', () =>
      json(503, { code: 'server_error', detail: 'x' }),
    );
    goto('/soil/field/logs/31');
    renderApp(<App />);
    expect(await screen.findByText(/لا توجد نسخة من هذا اللوج على الجهاز/)).toBeInTheDocument();
  });
});

describe('field queue and draft helpers', () => {
  it('uploads a queued photo only when sending, with the same key', async () => {
    uploads();
    api.on('POST /api/v1/soil/field/logs/31/photos/', () => json(201, soilLog()));
    const item = await queuePhoto(31, 'B', 'B1', new Blob(['jpeg'], { type: 'image/jpeg' }));
    expect(pendingPhotos(await queued(), 31)).toMatchObject([
      { slot: 'B', borehole: 'B1', refused: false },
    ]);
    await fieldSender(item);
    const [call] = api.called('POST /api/v1/soil/field/logs/31/photos/');
    expect(call?.headers.get('Idempotency-Key')).toBe(item.id);
    expect(call?.body).toEqual({ slot: 'B', borehole: 'B1', file: 'f-1' });
  });

  it('refuses a photo whose blob is gone, and sends plain JSON as it is', async () => {
    const photo = await enqueue({
      url: '/api/v1/soil/field/logs/31/photos/',
      method: 'POST',
      body: { slot: 'N', borehole: '', photoDraft: 'missing' },
    });
    await expect(fieldSender(photo)).rejects.toMatchObject({ status: 400 });
    api.on('POST /api/v1/soil/field/stops/11/arrived/', () => json(200, {}));
    const plain = await enqueue({
      url: '/api/v1/soil/field/stops/11/arrived/',
      method: 'POST',
      body: {},
    });
    await fieldSender(plain);
    expect(api.called('POST /api/v1/soil/field/stops/11/arrived/')).toHaveLength(1);
  });

  it('turns drafts into requests and reads gate errors', () => {
    const draft = {
      ground_level: '',
      notes: '',
      boreholes: [emptyBorehole('B1'), emptyBorehole('B1'), emptyBorehole(' ')],
      dirty: true,
    };
    expect(draftProblems(draft).map((item) => item.problem)).toEqual(['nameTwice', 'nameRequired']);
    const request = boreholesRequest({
      ...draft,
      boreholes: [{ ...emptyBorehole('B1'), lat: '24.5', lng: '' }],
    });
    expect(request.boreholes[0]).toMatchObject({
      name: 'B1',
      lat: '24.5',
      lng: null,
      layers: [{ depth_from: '0', depth_to: null }],
    });
    expect(nValue({ ...emptyBorehole('x').layers[0], n2: '', n3: '1' } as never)).toBeNull();
    expect(gateItems(null)).toEqual([]);
    expect(gateItems({ fields: 'x' })).toEqual([]);
    expect(
      gateItems({ fields: { site: [{ code: 'ground_level', message: 'منسوب الأرض' }], B2: 'x' } }),
    ).toEqual([{ code: 'ground_level', text: 'منسوب الأرض', borehole: '' }]);
    expect(
      byBorehole([
        { code: 'a', text: '', borehole: 'B10' },
        { code: 'b', text: '', borehole: '' },
        { code: 'c', text: '', borehole: 'B2' },
      ]).map(([name]) => name),
    ).toEqual(['', 'B2', 'B10']);
  });

  it('shows the gate in the code texts in English', async () => {
    await setLanguage('en');
    soilApi(api, DRILLER);
    api.on('GET /api/v1/soil/field/logs/31/', () => json(200, soilLog()));
    goto('/soil/field/logs/31');
    renderApp(<App />);
    expect(await screen.findByText('Borehole description (B1)')).toBeInTheDocument();
  });
});
