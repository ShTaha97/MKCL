// P6-T02/T03: soil requests list, registration, the project page (stages, location, deed,
// plot, hold, delivery) and the inbox conversion.
import { fireEvent, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

import App from '@/App';
import { setLanguage } from '@/i18n';
import { FakeApi, goto, json } from '@/test/fakeApi';
import { renderApp } from '@/test/render';

import { DISPATCHER, page, REGISTRAR, soilApi, soilProject } from './soilFixtures';

vi.setConfig({ testTimeout: 30_000 });

let api: FakeApi;

beforeEach(() => {
  api = new FakeApi();
  api.install();
  api.on('GET /api/v1/master/customers/', () =>
    json(200, page([{ id: 7, code: 'ABCDE1234', name: 'سالم التجريبي' }])),
  );
  api.on('GET /api/v1/master/offices/', () => json(200, page([])));
});

afterEach(async () => {
  vi.unstubAllGlobals();
  sessionStorage.clear();
  await setLanguage('ar');
});

function detail(overrides: Record<string, unknown> = {}) {
  const body = soilProject(overrides);
  api.on('GET /api/v1/soil/projects/5/', () => json(200, body));
  return body;
}

async function openProject(permissions = REGISTRAR, overrides: Record<string, unknown> = {}) {
  soilApi(api, permissions);
  detail(overrides);
  goto('/soil/projects/5');
  renderApp(<App />);
  const u = userEvent.setup();
  await screen.findByRole('heading', { name: 'مراحل المشروع' });
  return u;
}

describe('soil requests list', () => {
  it('lists requests with their stage and trial badge, and filters', async () => {
    soilApi(api);
    api.on('GET /api/v1/soil/projects/', (call) =>
      json(
        200,
        page(call.query.get('q') === 'لا شيء' ? [] : [soilProject({ priority: 'urgent' })]),
      ),
    );
    goto('/soil/projects');
    renderApp(<App />);
    const u = userEvent.setup();
    expect(await screen.findByRole('link', { name: 'TEST-001' })).toBeInTheDocument();
    expect(screen.getAllByText('2. التسجيل وفتح الملف').length).toBeGreaterThan(0);
    expect(screen.getAllByText('تجريبي').length).toBeGreaterThan(0);
    expect(screen.getByText('مستعجل')).toBeInTheDocument();
    // The menu has the soil group.
    expect(screen.getByRole('group', { name: 'التربة' })).toBeInTheDocument();

    await u.click(screen.getByRole('combobox', { name: 'المرحلة' }));
    await u.click(await screen.findByRole('option', { name: '4. التنفيذ في الموقع' }));
    await waitFor(() =>
      expect(api.called('GET /api/v1/soil/projects/').at(-1)?.query.get('stage')).toBe('4'),
    );
    await u.type(screen.getByRole('searchbox'), 'لا شيء');
    expect(
      await screen.findByText('لا توجد نتائج مطابقة.', {}, { timeout: 3000 }),
    ).toBeInTheDocument();
  });

  it('invites to register when empty', async () => {
    soilApi(api);
    api.on('GET /api/v1/soil/projects/', () => json(200, page([])));
    goto('/soil/projects');
    renderApp(<App />);
    expect(await screen.findByText('لا توجد طلبات تربة بعد.')).toBeInTheDocument();
  });

  it('registers a request once, with a new customer and an idempotency key', async () => {
    soilApi(api);
    api.on('GET /api/v1/soil/projects/', () => json(200, page([])));
    api.on('POST /api/v1/soil/projects/', () => json(201, soilProject()));
    detail();
    goto('/soil/projects');
    renderApp(<App />);
    const u = userEvent.setup();
    await u.click(await screen.findByRole('button', { name: 'تسجيل طلب تربة' }));
    const dialog = await screen.findByRole('dialog');
    await u.click(within(dialog).getByRole('radio', { name: 'عميل جديد' }));
    await u.type(within(dialog).getByRole('textbox', { name: 'اسم العميل' }), 'سالم التجريبي');
    await u.type(within(dialog).getByRole('textbox', { name: 'الجوال' }), '0550000000');
    await u.type(within(dialog).getByRole('textbox', { name: 'الحي' }), 'العزيزية');
    await u.type(within(dialog).getByRole('textbox', { name: 'السعر' }), '3000');
    await u.click(within(dialog).getByRole('checkbox', { name: /سجل تجريبي/ }));
    await u.click(within(dialog).getByRole('checkbox', { name: /مشروع كبير/ }));
    await u.click(within(dialog).getByRole('button', { name: 'تسجيل وإصدار رقم MG' }));
    expect(await screen.findByRole('heading', { name: 'مراحل المشروع' })).toBeInTheDocument();
    const [call] = api.called('POST /api/v1/soil/projects/');
    expect(call?.headers.get('Idempotency-Key')).toMatch(/^[0-9a-f-]{36}$/);
    expect(call?.body).toMatchObject({
      new_customer: { kind: 'individual', name: 'سالم التجريبي', mobile: '0550000000' },
      district: 'العزيزية',
      price: '3000',
      is_trial: true,
      is_big: true,
      boreholes: 1,
    });
  });

  it('shows the server field errors under the fields', async () => {
    soilApi(api, ['lab.access', 'lab.soil.view', 'lab.soil.register']);
    api.on('GET /api/v1/soil/projects/', () => json(200, page([])));
    api.on('POST /api/v1/soil/projects/', () =>
      json(400, {
        code: 'invalid',
        detail: 'x',
        fields: {
          customer: [{ code: 'required', message: 'x' }],
          location: [{ code: 'location_not_found', message: 'x' }],
        },
      }),
    );
    goto('/soil/projects');
    renderApp(<App />);
    const u = userEvent.setup();
    await u.click(await screen.findByRole('button', { name: 'تسجيل طلب تربة' }));
    const dialog = await screen.findByRole('dialog');
    // No customer-adding permission: only the picker, and no money fields.
    expect(within(dialog).queryByRole('radio', { name: 'عميل جديد' })).not.toBeInTheDocument();
    expect(within(dialog).queryByRole('textbox', { name: 'السعر' })).not.toBeInTheDocument();
    await u.type(within(dialog).getByRole('textbox', { name: 'الموقع' }), 'نص بلا إحداثيات');
    await u.click(within(dialog).getByRole('button', { name: 'تسجيل وإصدار رقم MG' }));
    expect(await within(dialog).findByText('هذا الحقل مطلوب.')).toBeInTheDocument();
    expect(
      within(dialog).getByText('لم أجد إحداثيات داخل المملكة في هذا النص.'),
    ).toBeInTheDocument();
  });
});

describe('soil project page', () => {
  it('shows the facts, history and moves the stage forward with the expected stage', async () => {
    const u = await openProject();
    expect(screen.getByRole('heading', { name: 'سالم التجريبي' })).toBeInTheDocument();
    expect(screen.getByText('سُجّل الطلب التجريبي')).toBeInTheDocument();
    expect(screen.getByText('3000.00')).toBeInTheDocument();
    const current = screen.getByRole('listitem', { current: 'step' });
    expect(current).toHaveTextContent('التسجيل وفتح الملف');
    api.on('POST /api/v1/soil/projects/5/stage/', () => json(200, soilProject({ stage: 3 })));
    await u.click(screen.getByRole('button', { name: 'فتح الملف — إلى الجدولة' }));
    expect(await screen.findByText('نُقل المشروع إلى المرحلة التالية.')).toBeInTheDocument();
    expect(api.called('POST /api/v1/soil/projects/5/stage/')[0]?.body).toEqual({
      to: 3,
      expected: 2,
    });
  });

  it('names the real next action of an office stage and keeps the send-back with its reason', async () => {
    const u = await openProject(REGISTRAR, {
      stage: 6,
      moves: [{ to: 5, action: 'returned_to_description', needs_note: true }],
      stamps: [{ stage: 5, by: 'مراجع تجريبي', at: '2026-12-28T10:00:00+03:00' }],
    });
    expect(screen.getByText('مراجع تجريبي')).toBeInTheDocument();
    // Stages 5–9 have no forward button any more (D-139 #2): the bar names the action.
    expect(
      screen.getByText('حساب الهبوط (أو رفع ملف الإكسل) ثم توجيه كتابة التقرير.'),
    ).toBeInTheDocument();
    expect(screen.getByRole('link', { name: 'انتقل إليها' })).toHaveAttribute(
      'href',
      '#soil-settlement',
    );
    expect(screen.queryByRole('button', { name: /إلى الكتابة/ })).not.toBeInTheDocument();
    let first = true;
    api.on('POST /api/v1/soil/projects/5/stage/', () => {
      if (first) {
        first = false;
        return json(409, { code: 'stage_changed', detail: 'x' });
      }
      return json(200, soilProject({ stage: 5 }));
    });
    await u.click(screen.getByRole('button', { name: 'إرجاع إلى التوصيف' }));
    const dialog = await screen.findByRole('dialog');
    await u.type(within(dialog).getByRole('textbox', { name: 'سبب الإرجاع' }), 'الوصف ناقص');
    await u.click(within(dialog).getByRole('button', { name: 'إرجاع' }));
    expect(
      await within(dialog).findByText(
        'تغيرت مرحلة المشروع في هذه الأثناء. حدّث الصفحة وأعد المحاولة.',
      ),
    ).toBeInTheDocument();
    await u.click(within(dialog).getByRole('button', { name: 'إرجاع' }));
    await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument());
    expect(api.called('POST /api/v1/soil/projects/5/stage/').at(-1)?.body).toEqual({
      to: 5,
      expected: 6,
      note: 'الوصف ناقص',
    });
  });

  it('leaves the report send-backs to the report panel', async () => {
    await openProject(REGISTRAR, {
      stage: 8,
      moves: [{ to: 7, action: 'returned_to_writer', needs_note: true }],
    });
    expect(screen.getByText('مراجعة التقرير: اعتماده أو إرجاعه لمعد التقرير.')).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: 'إرجاع إلى الكاتب' })).not.toBeInTheDocument();
  });

  it('delivers a project at stage 10', async () => {
    const u = await openProject([...REGISTRAR, 'lab.soil.deliver'], { stage: 10, moves: [] });
    api.on('POST /api/v1/soil/projects/5/deliver/', () =>
      json(200, soilProject({ stage: 10, delivered_at: '2026-12-29' })),
    );
    await u.click(screen.getByRole('button', { name: 'أرشفة وتسليم للعميل' }));
    expect(await screen.findByText('سُلّم المشروع وأُرشف.')).toBeInTheDocument();
  });

  it('converts a location to UTM and saves it', async () => {
    const u = await openProject();
    expect(screen.getByText('لم يُحدد الموقع بعد.')).toBeInTheDocument();
    api.on('POST /api/v1/soil/geo/convert/', () =>
      json(200, {
        lat: 24.4672,
        lng: 39.6111,
        approximate: true,
        easting: 561930.12,
        northing: 2706090.5,
      }),
    );
    api.on('POST /api/v1/soil/projects/5/location/', () =>
      json(
        200,
        soilProject({
          lat: '24.467200',
          lng: '39.611100',
          utm: [561930.12, 2706090.5],
          location_approximate: true,
        }),
      ),
    );
    await u.click(screen.getByRole('radio', { name: 'UTM' }));
    await u.type(screen.getByRole('textbox', { name: /Easting/ }), '561930');
    await u.type(screen.getByRole('textbox', { name: /Northing/ }), '2706090');
    await u.click(screen.getByRole('button', { name: 'تحويل وعرض' }));
    expect(await screen.findByText('E 561930.12 · N 2706090.5')).toBeInTheDocument();
    expect(api.called('POST /api/v1/soil/geo/convert/')[0]?.body).toEqual({
      easting: 561930,
      northing: 2706090,
    });
    detail({
      lat: '24.467200',
      lng: '39.611100',
      utm: [561930.12, 2706090.5],
      location_approximate: true,
    });
    await u.click(screen.getByRole('button', { name: 'حفظ الموقع' }));
    expect(await screen.findByText('حُفظ الموقع.')).toBeInTheDocument();
    expect(await screen.findByRole('link', { name: 'فتح في الخريطة' })).toHaveAttribute(
      'href',
      'https://www.google.com/maps?q=24.467200,39.611100',
    );
    expect(screen.getAllByText(/الموقع تقريبي/).length).toBeGreaterThan(0);
  });

  it('shows a location the server could not read under the field', async () => {
    const u = await openProject();
    api.on('POST /api/v1/soil/projects/5/location/', () =>
      json(400, {
        code: 'invalid',
        detail: 'x',
        fields: { location: [{ code: 'outside_ksa', message: 'x' }] },
      }),
    );
    await u.type(screen.getByRole('textbox', { name: 'رابط الخريطة أو الإحداثيات' }), '1, 1');
    await u.click(screen.getByRole('button', { name: 'حفظ الموقع' }));
    expect(
      await screen.findByText('الإحداثيات خارج المملكة العربية السعودية.'),
    ).toBeInTheDocument();
  });

  it('uploads a deed, reads it with AI as a marked suggestion, and confirms it', async () => {
    const u = await openProject();
    api.on('POST /api/v1/uploads/', () =>
      json(201, { id: 'u-1', part_size: 1024, part_count: 1, expires_at: '' }),
    );
    api.on('PUT /api/v1/uploads/u-1/parts/0/', () => json(200, { received: 1 }));
    api.on('POST /api/v1/uploads/u-1/complete/', () => json(201, { file: { id: 'f-9' } }));
    api.on('POST /api/v1/soil/projects/5/deed/', () =>
      json(200, soilProject({ deed_file: 'f-9' })),
    );
    const input = document.querySelector<HTMLInputElement>('input[type="file"]');
    detail({ deed_file: 'f-9' });
    fireEvent.change(input as HTMLInputElement, {
      target: { files: [new File(['%PDF-1.7'], 'صك.pdf', { type: 'application/pdf' })] },
    });
    expect(await screen.findByText('أُرفق الصك.')).toBeInTheDocument();
    expect(api.called('POST /api/v1/soil/projects/5/deed/')[0]?.body).toEqual({ file: 'f-9' });

    const reading = {
      deed_number: '410000000001',
      owner: 'مالك تجريبي',
      plan: '1234',
      plot: '56',
      area: '600',
    };
    api.on('POST /api/v1/soil/projects/5/deed/read/', () =>
      json(200, soilProject({ deed_file: 'f-9', deed_reading: reading })),
    );
    detail({ deed_file: 'f-9', deed_reading: reading });
    await u.click(await screen.findByRole('button', { name: 'قراءة الصك بالذكاء الاصطناعي' }));
    expect(await screen.findByText('اقتراح من الذكاء الاصطناعي')).toBeInTheDocument();
    expect(await screen.findByDisplayValue('مالك تجريبي')).toBeInTheDocument();
    const owner = screen.getByRole('textbox', { name: 'المالك' });
    await u.clear(owner);
    await u.type(owner, 'مالك مصحح');
    api.on('POST /api/v1/soil/projects/5/deed/confirm/', () => json(200, soilProject()));
    await u.click(screen.getByRole('button', { name: 'اعتماد بيانات الصك' }));
    expect(await screen.findByText('اعتُمدت بيانات الصك.')).toBeInTheDocument();
    const values = (
      api.called('POST /api/v1/soil/projects/5/deed/confirm/')[0]?.body as {
        values: Record<string, string>;
      }
    ).values;
    expect(values.owner).toBe('مالك مصحح');
    expect(values.deed_number).toBe('410000000001');
  });

  it('links the plot', async () => {
    const u = await openProject();
    api.on('POST /api/v1/soil/projects/5/plot/link/', () => json(200, soilProject()));
    await u.click(screen.getByRole('button', { name: 'ربط القطعة / تسجيلها' }));
    expect(await screen.findByText('رُبطت القطعة؛ وصل طلب اعتماد الحدود.')).toBeInTheDocument();
  });

  it('approves the boundary, returns it with a reason, and resolves a hold', async () => {
    const plotInfo = {
      id: 3,
      key: '1234#56',
      city: 'المدينة المنورة',
      approved: false,
      approved_at: null,
    };
    const u = await openProject([...DISPATCHER, 'lab.soil.register'], {
      stage: 4,
      has_log: true,
      log_id: 31,
      log_status: 'hold',
      plot: 3,
      plot_info: plotInfo,
      moves: [],
    });
    expect(screen.getByText('بانتظار اعتماد الحدود')).toBeInTheDocument();
    api.on('POST /api/v1/soil/projects/5/plot/approve/', () => json(200, soilProject()));
    await u.click(screen.getByRole('button', { name: 'اعتماد الحدود' }));
    expect(await screen.findByText('اعتُمدت حدود القطعة وحُفظت في سجل القطع.')).toBeInTheDocument();

    api.on('POST /api/v1/soil/projects/5/plot/return/', () => json(200, soilProject()));
    await u.click(screen.getByRole('button', { name: 'رجّعها للتصحيح' }));
    let dialog = await screen.findByRole('dialog');
    await u.type(within(dialog).getByRole('textbox'), 'الحدود لا تطابق الصك');
    await u.click(within(dialog).getByRole('button', { name: 'إرجاع للتصحيح' }));
    expect(await screen.findByText('أُرجعت للتسجيل للتصحيح.')).toBeInTheDocument();
    expect(api.called('POST /api/v1/soil/projects/5/plot/return/')[0]?.body).toEqual({
      reason: 'الحدود لا تطابق الصك',
    });

    api.on('POST /api/v1/soil/projects/5/hold/resolve/', () =>
      json(409, { code: 'not_on_hold', detail: 'x' }),
    );
    await u.click(screen.getByRole('button', { name: 'حلت المشكلة — إرجاعه إلى التوزيع' }));
    dialog = await screen.findByRole('dialog');
    await u.click(within(dialog).getByRole('button', { name: 'إرجاعه إلى التوزيع' }));
    expect(await within(dialog).findByText('هذا الموقع غير معلّق.')).toBeInTheDocument();
    api.on('POST /api/v1/soil/projects/5/hold/resolve/', () => json(200, soilProject()));
    await u.type(within(dialog).getByRole('textbox'), 'حضر المالك');
    await u.click(within(dialog).getByRole('button', { name: 'إرجاعه إلى التوزيع' }));
    expect(await screen.findByText('حُلّت المشكلة وأعيد المشروع إلى التوزيع.')).toBeInTheDocument();
    expect(api.called('POST /api/v1/soil/projects/5/hold/resolve/').at(-1)?.body).toEqual({
      note: 'حضر المالك',
    });
  });

  it('offers to resolve a hold only while the log is on hold', async () => {
    await openProject([...DISPATCHER, 'lab.soil.register'], {
      stage: 4,
      has_log: true,
      log_id: 31,
      log_status: 'work',
      moves: [],
    });
    expect(
      screen.queryByRole('button', { name: 'حلت المشكلة — إرجاعه إلى التوزيع' }),
    ).not.toBeInTheDocument();
  });

  it('edits the request, sending what changed', async () => {
    const u = await openProject();
    api.on('PATCH /api/v1/soil/projects/5/', () => json(200, soilProject({ district: 'قباء' })));
    await u.click(screen.getByRole('button', { name: 'تعديل' }));
    const dialog = await screen.findByRole('dialog');
    const district = within(dialog).getByRole('textbox', { name: 'الحي' });
    await u.clear(district);
    await u.type(district, 'قباء');
    await u.click(within(dialog).getByRole('button', { name: 'حفظ' }));
    expect(await screen.findByText('تم الحفظ.')).toBeInTheDocument();
    const body = api.called('PATCH /api/v1/soil/projects/5/')[0]?.body as Record<string, unknown>;
    expect(body.district).toBe('قباء');
    expect(body).not.toHaveProperty('plan');
    expect(body).not.toHaveProperty('new_customer');
  });

  it('works in English', async () => {
    await setLanguage('en');
    await openProject(['lab.access', 'lab.soil.view']).catch(() => undefined);
    expect(await screen.findByRole('heading', { name: 'Project stages' })).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: 'Edit' })).not.toBeInTheDocument();
  });
});

describe('inbox conversion', () => {
  it('opens a soil request from a WhatsApp message', async () => {
    soilApi(api);
    const item = {
      id: 3,
      text: 'أبغى فحص تربة تجريبي',
      sender_name: 'سالم التجريبي',
      sender_phone: '0550000000',
      status: 'new',
      is_trial: true,
      suggestion: {
        customer_name: 'سالم التجريبي',
        mobile: '0550000000',
        city: '',
        district: 'العزيزية',
        plan: '1234',
        plot: '56',
        service: 'فحص تربة',
        notes: '',
      },
      suggested_by_ai: false,
      created_at: '2026-12-28T08:00:00+03:00',
      customer: null,
      handled_by: null,
      handled_at: null,
    };
    api.on('GET /api/v1/lab/inbox/', () => json(200, page([item])));
    api.on('POST /api/v1/soil/inbox/3/convert/', () => json(201, soilProject()));
    detail();
    goto('/lab/inbox');
    renderApp(<App />);
    const u = userEvent.setup();
    await u.click(await screen.findByRole('button', { name: 'اعتماد وفتح الملف (طلب تربة)' }));
    const dialog = await screen.findByRole('dialog');
    expect(within(dialog).getByRole('textbox', { name: 'اسم العميل' })).toHaveValue(
      'سالم التجريبي',
    );
    expect(within(dialog).getByRole('textbox', { name: 'رقم القطعة' })).toHaveValue('56');
    await u.click(within(dialog).getByRole('button', { name: 'اعتماد وفتح الملف' }));
    expect(await screen.findByRole('heading', { name: 'مراحل المشروع' })).toBeInTheDocument();
    expect(api.called('POST /api/v1/soil/inbox/3/convert/')[0]?.body).toMatchObject({
      new_customer: { name: 'سالم التجريبي', mobile: '0550000000' },
      district: 'العزيزية',
      plan: '1234',
      plot_number: '56',
      is_trial: true,
    });
  });
});
