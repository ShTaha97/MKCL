// P6-T04: the dispatch board «توزيع جسات غدًا» and the rigs admin (D-130).
import { fireEvent, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

import App from '@/App';
import { setLanguage } from '@/i18n';
import { FakeApi, goto, json } from '@/test/fakeApi';
import { renderApp } from '@/test/render';

import { board, DISPATCHER, RIG, RIG2, soilApi, stop } from './soilFixtures';

vi.setConfig({ testTimeout: 30_000 });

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

const BOARD_PATH = /^\/api\/v1\/soil\/dispatch\/\d{4}-\d{2}-\d{2}\/$/;

async function openBoard(permissions = DISPATCHER, body = board()) {
  soilApi(api, permissions);
  // The page starts on tomorrow.
  const day = new Date();
  day.setDate(day.getDate() + 1);
  const pad = (n: number) => String(n).padStart(2, '0');
  const iso = `${String(day.getFullYear())}-${pad(day.getMonth() + 1)}-${pad(day.getDate())}`;
  api.on(`GET /api/v1/soil/dispatch/${iso}/`, () => json(200, body));
  api.on('GET /api/v1/soil/engineers/', () => json(200, [{ id: 8, name: 'مهندس تجريبي' }]));
  api.on(`GET /api/v1/soil/dispatch/2027-01-05/`, () =>
    json(
      200,
      board({
        day: '2027-01-05',
        lanes: [],
        waiting: [],
        waiting_payment: [],
        unapproved_plots: [],
        changes: [],
      }),
    ),
  );
  goto('/soil/dispatch');
  renderApp(<App />);
  const u = userEvent.setup();
  await screen.findByRole('heading', { name: 'حفارة تجريبية 1' });
  return { u, iso };
}

describe('dispatch board', () => {
  it('shows one column per rig, the waiting lists and the change log', async () => {
    await openBoard();
    const lane = screen.getByRole('region', { name: 'حفارة تجريبية 1' });
    expect(within(lane).getByText('حفار تجريبي')).toBeInTheDocument();
    expect(within(lane).getByText('الحدود غير معتمدة')).toBeInTheDocument();
    expect(within(lane).getByText('مستعجل')).toBeInTheDocument();
    const second = screen.getByRole('region', { name: 'حفارة تجريبية 2' });
    expect(within(second).getByText(/لا يوجد حفار معيّن/)).toBeInTheDocument();
    expect(screen.getByText('طلب العميل التأجيل')).toBeInTheDocument();
    expect(screen.getByRole('link', { name: 'TEST-004' })).toBeInTheDocument();
    expect(screen.getByText('أضيف موعد TEST-001')).toBeInTheDocument();
    expect(screen.getByText('لم يُعتمد بعد')).toBeInTheDocument();
    expect(
      BOARD_PATH.test(api.calls.find((call) => call.path.includes('/dispatch/'))?.path ?? ''),
    ).toBe(true);
  });

  it('moves, reorders and places stops with buttons', async () => {
    const { u } = await openBoard();
    api.on('POST /api/v1/soil/dispatch/stops/11/move/', () => json(200, board()));
    api.on('POST /api/v1/soil/dispatch/stops/13/place/', () => json(200, board()));
    await u.click(screen.getByRole('button', { name: 'تأخير: TEST-001 — سالم التجريبي' }));
    await waitFor(() =>
      expect(api.called('POST /api/v1/soil/dispatch/stops/11/move/')[0]?.body).toEqual({
        lane: 21,
        position: 1,
      }),
    );
    expect(await screen.findByText('حُفظ التعديل.')).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'تقديم: TEST-001 — سالم التجريبي' })).toBeDisabled();

    await u.click(screen.getByRole('combobox', { name: 'نقل إلى…: TEST-001 — سالم التجريبي' }));
    await u.click(await screen.findByRole('option', { name: 'حفارة تجريبية 2' }));
    await waitFor(() =>
      expect(api.called('POST /api/v1/soil/dispatch/stops/11/move/').at(-1)?.body).toEqual({
        lane: 22,
      }),
    );

    await u.click(screen.getByRole('combobox', { name: 'إضافة إلى…: TEST-003' }));
    await u.click(await screen.findByRole('option', { name: 'حفارة تجريبية 1' }));
    await waitFor(() =>
      expect(api.called('POST /api/v1/soil/dispatch/stops/13/place/')[0]?.body).toEqual({
        lane: 21,
      }),
    );
  });

  it('removes a stop with a reason, swaps it, and edits it', async () => {
    const { u } = await openBoard();
    api.on('POST /api/v1/soil/dispatch/stops/11/remove/', () => json(200, board()));
    api.on('POST /api/v1/soil/dispatch/stops/11/swap/', () => json(200, board()));
    api.on('PATCH /api/v1/soil/dispatch/stops/11/', () => json(200, board()));
    const button = (name: string) =>
      screen.getByRole('button', { name: `${name}: TEST-001 — سالم التجريبي` });

    await u.click(button('حذف'));
    let dialog = await screen.findByRole('dialog');
    await u.type(within(dialog).getByRole('textbox', { name: 'السبب' }), 'المالك مسافر');
    await u.click(within(dialog).getByRole('button', { name: 'حذف مع السبب' }));
    await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument());
    expect(api.called('POST /api/v1/soil/dispatch/stops/11/remove/')[0]?.body).toEqual({
      reason: 'المالك مسافر',
    });

    await u.click(button('استبدال'));
    dialog = await screen.findByRole('dialog');
    await u.click(
      within(dialog).getByRole('combobox', { name: 'المشروع البديل من قائمة الانتظار' }),
    );
    await u.click(await screen.findByRole('option', { name: 'TEST-003 — عميل تجريبي 3' }));
    await u.type(within(dialog).getByRole('textbox', { name: 'السبب' }), 'مستعجل');
    await u.click(within(dialog).getByRole('button', { name: 'استبدال' }));
    await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument());
    expect(api.called('POST /api/v1/soil/dispatch/stops/11/swap/')[0]?.body).toEqual({
      soil_project: 7,
      reason: 'مستعجل',
    });

    await u.click(button('تعديل الموعد'));
    dialog = await screen.findByRole('dialog');
    const time = within(dialog).getByRole('textbox', { name: 'الوقت' });
    await u.clear(time);
    await u.type(time, '9:00');
    await u.click(within(dialog).getByRole('button', { name: 'حفظ التغييرات' }));
    await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument());
    expect(api.called('PATCH /api/v1/soil/dispatch/stops/11/')[0]?.body).toEqual({
      time: '9:00',
      note: '',
      engineer: null,
      engineer_check: '',
    });
  });

  it('adds a temporary appointment and turns a rig off', async () => {
    const { u } = await openBoard();
    api.on('POST /api/v1/soil/dispatch/lanes/22/stops/', () => json(201, board()));
    api.on('POST /api/v1/soil/dispatch/lanes/22/off/', () => json(200, board()));
    const second = screen.getByRole('region', { name: 'حفارة تجريبية 2' });
    await u.click(within(second).getByRole('button', { name: '+ إضافة موعد' }));
    const dialog = await screen.findByRole('dialog');
    await u.type(within(dialog).getByRole('textbox', { name: /اسم الموعد/ }), 'موعد تجريبي');
    await u.click(within(dialog).getByRole('button', { name: 'إضافة الموعد' }));
    await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument());
    expect(api.called('POST /api/v1/soil/dispatch/lanes/22/stops/')[0]?.body).toMatchObject({
      temp_name: 'موعد تجريبي',
    });
    await u.click(within(second).getByRole('switch', { name: 'الحفارة تعمل' }));
    await waitFor(() =>
      expect(api.called('POST /api/v1/soil/dispatch/lanes/22/off/')[0]?.body).toEqual({
        off: true,
      }),
    );
  });

  it('shows the unapproved plots clearly when approval is refused, then approves', async () => {
    const { u, iso } = await openBoard();
    api.on(`POST /api/v1/soil/dispatch/${iso}/approve/`, () =>
      json(409, { code: 'dispatch_plots_unapproved', detail: 'x' }),
    );
    await u.click(screen.getByRole('button', { name: 'اعتماد التوزيع' }));
    const alert = await screen.findByRole('alert');
    expect(
      within(alert).getByText('لا يمكن اعتماد التوزيع: حدود بعض القطع غير معتمدة.'),
    ).toBeInTheDocument();
    expect(within(alert).getByText('TEST-001')).toBeInTheDocument();

    const approved = board({
      approved_at: '2026-12-28T18:00:00+03:00',
      approved_by_name: 'موزع تجريبي',
      unapproved_plots: [],
    });
    api.on(`POST /api/v1/soil/dispatch/${iso}/approve/`, () => json(200, approved));
    api.on(`GET /api/v1/soil/dispatch/${iso}/`, () => json(200, approved));
    await u.click(screen.getByRole('button', { name: 'اعتماد التوزيع' }));
    expect(await screen.findByText('اعتُمد التوزيع؛ وصلت المهام للحفارين.')).toBeInTheDocument();
    expect(await screen.findByText(/اعتمده موزع تجريبي/)).toBeInTheDocument();
    expect(screen.getByText(/تعديل على مسار غدًا/)).toBeInTheDocument();
  });

  it('is read-only without the dispatch permission and changes day', async () => {
    await openBoard(['lab.access', 'lab.soil.view']);
    expect(screen.queryByRole('button', { name: 'اعتماد التوزيع' })).not.toBeInTheDocument();
    expect(screen.queryByRole('switch')).not.toBeInTheDocument();
    fireEvent.change(screen.getByLabelText('اليوم'), { target: { value: '2027-01-05' } });
    expect(await screen.findByText(/لا توجد حفارات في الخدمة/)).toBeInTheDocument();
  });

  it("shows a stop's accompanying engineer and what they check", async () => {
    const engineer = { engineer: 4, engineer_name: 'مهندس تجريبي', engineer_check: 'الردم' };
    const lanes = [{ id: 21, rig: RIG, is_off: false, stops: [stop(engineer), stop({ id: 12 })] }];
    await openBoard(DISPATCHER, board({ lanes }));
    const [card] = screen.getAllByRole('listitem', { name: 'TEST-001 — سالم التجريبي' });
    expect(within(card as HTMLElement).getByText(/المهندس المرافق/)).toHaveTextContent(
      'المهندس المرافق: مهندس تجريبي · الردم',
    );
    // A stop without an engineer says nothing about one.
    expect(
      within(screen.getByRole('region', { name: 'حفارة تجريبية 1' })).getAllByText(
        /المهندس المرافق/,
      ),
    ).toHaveLength(1);
  });

  it("chooses a stop's accompanying engineer from the soil engineers (D-140 #1)", async () => {
    api.on('PATCH /api/v1/soil/dispatch/stops/11/', () => json(200, board()));
    // The scheduling role alone: no task-assigning permission is needed.
    const { u } = await openBoard(DISPATCHER);
    await u.click(screen.getByRole('button', { name: 'تعديل الموعد: TEST-001 — سالم التجريبي' }));
    const dialog = await screen.findByRole('dialog');
    await u.click(within(dialog).getByRole('combobox', { name: 'المهندس المرافق' }));
    await u.click(await screen.findByRole('option', { name: 'مهندس تجريبي' }));
    await u.type(within(dialog).getByRole('textbox', { name: 'ما يتحقق منه المهندس' }), 'التربة');
    await u.click(within(dialog).getByRole('button', { name: 'حفظ التغييرات' }));
    await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument());
    expect(api.called('GET /api/v1/soil/engineers/').length).toBeGreaterThan(0);
    expect(api.called('PATCH /api/v1/soil/dispatch/stops/11/')[0]?.body).toEqual({
      time: '7:00',
      note: '',
      engineer: 8,
      engineer_check: 'التربة',
    });
  });

  it('keeps an engineer no longer listed, and clears the engineer', async () => {
    api.on('PATCH /api/v1/soil/dispatch/stops/11/', () => json(200, board()));
    const { u } = await openBoard(
      DISPATCHER,
      board({
        lanes: [
          {
            id: 21,
            rig: RIG,
            is_off: false,
            stops: [stop({ engineer: 5, engineer_name: 'مهندس سابق', engineer_check: 'الردم' })],
          },
        ],
      }),
    );
    await u.click(screen.getByRole('button', { name: 'تعديل الموعد: TEST-001 — سالم التجريبي' }));
    const dialog = await screen.findByRole('dialog');
    const field = within(dialog).getByRole('combobox', { name: 'المهندس المرافق' });
    expect(field).toBeEnabled();
    expect(field).toHaveValue('مهندس سابق');
    await u.click(field);
    await u.click(await screen.findByRole('option', { name: 'بدون مهندس' }));
    await u.click(within(dialog).getByRole('button', { name: 'حفظ التغييرات' }));
    await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument());
    expect(api.called('PATCH /api/v1/soil/dispatch/stops/11/')[0]?.body).toMatchObject({
      engineer: null,
      engineer_check: '',
    });
  });

  it('shows a disabled rig that still has stops', async () => {
    const body = board();
    const lanes = body.lanes.map((lane) => (lane.id === 21 ? { ...lane, is_off: true } : lane));
    await openBoard(DISPATCHER, { ...body, lanes, waiting: [stop({ id: 13, lane: null })] });
    expect(screen.getByText('الحفارة معطّلة — انقل مواقعها لحفارة ثانية')).toBeInTheDocument();
  });
});

describe('rigs', () => {
  it('lists, adds, edits and takes a rig out of service', async () => {
    // The scheduling role picks the driller without the task-assigning permission (D-138 b).
    soilApi(api, DISPATCHER);
    api.on('GET /api/v1/soil/rigs/', () => json(200, [RIG, RIG2]));
    api.on('GET /api/v1/soil/drillers/', () => json(200, [{ id: 3, name: 'حفار تجريبي' }]));
    api.on('POST /api/v1/soil/rigs/', () => json(201, { ...RIG, id: 3, name: 'حفارة 3' }));
    api.on('PATCH /api/v1/soil/rigs/2/', () => json(200, RIG2));
    goto('/soil/rigs');
    renderApp(<App />);
    const u = userEvent.setup();
    expect(await screen.findByText('حفارة تجريبية 1')).toBeInTheDocument();
    expect(screen.getByText('بدون حفار')).toBeInTheDocument();

    await u.click(screen.getByRole('button', { name: 'إضافة حفارة' }));
    let dialog = await screen.findByRole('dialog');
    await u.type(within(dialog).getByRole('textbox', { name: 'اسم الحفارة' }), 'حفارة 3');
    await u.click(within(dialog).getByRole('combobox', { name: /الحفار/ }));
    await u.click(await screen.findByRole('option', { name: 'حفار تجريبي' }));
    await u.click(within(dialog).getByRole('button', { name: 'إضافة' }));
    await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument());
    expect(api.called('POST /api/v1/soil/rigs/')[0]?.body).toEqual({
      name: 'حفارة 3',
      order: 0,
      is_active: true,
      driller: 3,
    });

    await u.click(screen.getByRole('button', { name: 'تعديل: حفارة تجريبية 2' }));
    dialog = await screen.findByRole('dialog');
    await u.click(within(dialog).getByRole('button', { name: 'حفظ التغييرات' }));
    await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument());

    await u.click(screen.getAllByRole('button', { name: 'إخراج من الخدمة' })[1] as HTMLElement);
    await waitFor(() =>
      expect(api.called('PATCH /api/v1/soil/rigs/2/').at(-1)?.body).toEqual({ is_active: false }),
    );
  });

  it('leaves the driller empty when none is picked, and shows field errors', async () => {
    soilApi(api, DISPATCHER);
    api.on('GET /api/v1/soil/rigs/', () => json(200, []));
    api.on('GET /api/v1/soil/drillers/', () => json(200, []));
    api.on('POST /api/v1/soil/rigs/', () =>
      json(400, {
        code: 'invalid',
        detail: 'x',
        fields: { name: [{ code: 'unique', message: 'x' }] },
      }),
    );
    goto('/soil/rigs');
    renderApp(<App />);
    const u = userEvent.setup();
    expect(await screen.findByText('لا توجد حفارات بعد.')).toBeInTheDocument();
    await u.click(screen.getByRole('button', { name: 'إضافة حفارة' }));
    const dialog = await screen.findByRole('dialog');
    expect(within(dialog).getByRole('combobox', { name: /الحفار/ })).toBeInTheDocument();
    await u.type(within(dialog).getByRole('textbox', { name: 'اسم الحفارة' }), 'مكررة');
    await u.click(within(dialog).getByRole('button', { name: 'إضافة' }));
    expect(await within(dialog).findByText('هذه القيمة مستخدمة من قبل.')).toBeInTheDocument();
    expect(api.called('POST /api/v1/soil/rigs/')[0]?.body).toMatchObject({ driller: null });
    expect(api.called('GET /api/v1/soil/drillers/')).toHaveLength(1);
  });
});
