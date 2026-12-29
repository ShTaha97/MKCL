// P7-T01: the engineer's description (suggestions, copy, samples, missing markers), the log
// approval with the engineer's message, and the recommendations summary with its edits.
import { screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

import App from '@/App';
import { setLanguage } from '@/i18n';
import { FakeApi, goto, json } from '@/test/fakeApi';
import { renderApp } from '@/test/render';

import {
  borehole,
  DESCRIBER,
  description,
  FINAL,
  layer,
  LOG_CHECKS,
  recommendations,
  REVIEWER,
} from './office/officeFixtures';
import { page, soilApi, soilProject } from './soilFixtures';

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

async function open(
  permissions: string[],
  project: Record<string, unknown> = {},
  log: Record<string, unknown> = {},
) {
  soilApi(api, permissions);
  const body = soilProject({
    stage: 5,
    has_log: true,
    log_id: 31,
    log_status: 'review',
    ...project,
  });
  api.on('GET /api/v1/soil/projects/5/', () => json(200, body));
  api.on('GET /api/v1/soil/projects/5/description/', () => json(200, description(log)));
  goto('/soil/projects/5');
  renderApp(<App />);
  const u = userEvent.setup();
  await screen.findByRole('heading', { name: 'التوصيف' });
  return u;
}

describe('engineer description', () => {
  it('shows each layer with the driller type, the SPT and RQD suggestions, and what is missing', async () => {
    const u = await open(DESCRIBER);
    const first = await screen.findByRole('listitem', { name: /B1 — الطبقة 1/ });
    expect(within(first).getByText('رمل طيني — Clayey Sand')).toBeInTheDocument();
    expect(within(first).getByText('12, 18')).toBeInTheDocument();
    expect(within(first).getByText('Medium dense')).toBeInTheDocument();
    expect(within(first).getByText('ناقص 3')).toBeInTheDocument();
    // The rock layer's fracturing comes from its RQD.
    const rock = screen.getByRole('listitem', { name: /B1 — الطبقة 2/ });
    expect(within(rock).getByText('Highly to moderately fractured')).toBeInTheDocument();
    expect(screen.getByText('قبل الاعتماد أكمل:')).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'اعتماد اللوج والتوصيات' })).toBeDisabled();
    expect(screen.getByRole('link', { name: 'طباعة نموذج الجسات' })).toHaveAttribute(
      'href',
      '/soil/projects/5/log-sheet',
    );

    await u.click(within(first).getByRole('button', { name: 'استخدم المقترح في B1 — الطبقة 1' }));
    await u.type(within(first).getByRole('combobox', { name: 'اللون' }), 'بني');
    await u.type(within(first).getByRole('combobox', { name: 'الرطوبة' }), 'جاف');
    expect(within(first).getByText('مكتمل')).toBeInTheDocument();
    await u.click(within(rock).getByRole('button', { name: 'استخدم المقترح في B1 — الطبقة 2' }));
    expect(screen.getByText('تعديلات لم تُحفظ: احفظ التوصيف قبل الاعتماد.')).toBeInTheDocument();

    api.on('PUT /api/v1/soil/projects/5/description/', () => json(200, description()));
    await u.click(screen.getByRole('button', { name: 'حفظ التوصيف' }));
    expect(await screen.findByText('حُفظ التوصيف.')).toBeInTheDocument();
    const [call] = api.called('PUT /api/v1/soil/projects/5/description/');
    expect(call?.body).toEqual({
      boreholes: [
        {
          name: 'B1',
          layers: [
            {
              soil_type: 'رمل — Sand',
              colour: 'بني',
              moisture: 'جاف',
              density: 'Medium dense',
              weathering: '',
              fracturing: '',
            },
            {
              soil_type: 'صخر بازلت — Basalt Rock',
              colour: '',
              moisture: '',
              density: '',
              weathering: '',
              fracturing: 'Highly to moderately fractured',
            },
          ],
        },
        {
          name: 'B2',
          layers: [
            {
              soil_type: 'رمل — Sand',
              colour: 'بني',
              moisture: 'جاف',
              density: 'Dense',
              weathering: '',
              fracturing: '',
            },
          ],
        },
      ],
    });
  });

  it('shows a refused save, copies from another borehole and requests samples', async () => {
    const u = await open(DESCRIBER);
    const first = await screen.findByRole('listitem', { name: /B1 — الطبقة 1/ });
    await u.type(within(first).getByRole('combobox', { name: 'اللون' }), 'بني');
    api.on('PUT /api/v1/soil/projects/5/description/', () =>
      json(400, {
        code: 'invalid',
        detail: 'x',
        fields: { boreholes: [{ code: 'layers_mismatch', message: 'x' }] },
      }),
    );
    await u.click(screen.getByRole('button', { name: 'حفظ التوصيف' }));
    expect(await screen.findByText('صِف كل طبقات الجسة.')).toBeInTheDocument();

    api.on('POST /api/v1/soil/projects/5/description/copy/', () => json(200, description()));
    await u.click(screen.getByRole('button', { name: 'نسخ توصيف من جسة أخرى' }));
    let dialog = await screen.findByRole('dialog');
    await u.click(within(dialog).getByRole('button', { name: 'نسخ التوصيف' }));
    expect(await screen.findByText('نُسخ التوصيف.')).toBeInTheDocument();
    expect(api.called('POST /api/v1/soil/projects/5/description/copy/')[0]?.body).toEqual({
      copy_from: 'B1',
      copy_to: 'B2',
    });

    api.on('POST /api/v1/soil/projects/5/samples/request/', () =>
      json(200, description({ status: 'samples' })),
    );
    await u.click(screen.getByRole('button', { name: 'طلب عينات' }));
    dialog = await screen.findByRole('dialog');
    await u.type(within(dialog).getByRole('textbox', { name: 'العينات المطلوبة' }), 'عينة طين');
    await u.click(within(dialog).getByRole('button', { name: 'طلب العينات' }));
    expect(await screen.findByText('طُلبت العينات ووصلت المهمة للحفار.')).toBeInTheDocument();
    expect(api.called('POST /api/v1/soil/projects/5/samples/request/')[0]?.body).toMatchObject({
      what: 'عينة طين',
    });
  });

  it('waits for requested samples and records their arrival', async () => {
    const u = await open(
      DESCRIBER,
      { log_status: 'samples' },
      { status: 'samples', samples_request: 'عينة طين', samples_due: '2026-12-31' },
    );
    expect(
      await screen.findByText('بانتظار العينات: عينة طين — قبل 2026-12-31'),
    ).toBeInTheDocument();
    expect(
      screen.queryByRole('button', { name: 'اعتماد اللوج والتوصيات' }),
    ).not.toBeInTheDocument();
    // A samples hold is not a site hold: no "resolve hold" button.
    expect(screen.queryByRole('button', { name: /حلت المشكلة/ })).not.toBeInTheDocument();
    api.on('POST /api/v1/soil/projects/5/samples/arrived/', () => json(200, description()));
    await u.click(screen.getByRole('button', { name: 'وصلت العينات' }));
    expect(await screen.findByText('سُجّل وصول العينات؛ عاد اللوج للتوصيف.')).toBeInTheDocument();
  });

  it('is read-only for someone who does not describe', async () => {
    await open(['lab.access', 'lab.soil.view']);
    const first = await screen.findByRole('listitem', { name: /B1 — الطبقة 1/ });
    expect(within(first).getByRole('combobox', { name: 'اللون' })).toBeDisabled();
    expect(screen.queryByRole('button', { name: 'حفظ التوصيف' })).not.toBeInTheDocument();
  });
});

describe('log approval', () => {
  const complete = () =>
    description({
      boreholes: [
        {
          ...description().boreholes[1],
          name: 'B1',
          layers: [layer({ colour: 'بني', moisture: 'جاف', density: 'Dense' })],
        },
      ],
    });

  it('reads the engineer message, works out excavation and water, and needs all 6 checks', async () => {
    soilApi(api, DESCRIBER);
    api.on('GET /api/v1/soil/projects/5/', () =>
      json(200, soilProject({ stage: 5, has_log: true, log_status: 'review' })),
    );
    api.on('GET /api/v1/soil/projects/5/description/', () => json(200, complete()));
    goto('/soil/projects/5');
    renderApp(<App />);
    const u = userEvent.setup();
    await u.click(await screen.findByRole('button', { name: 'اعتماد اللوج والتوصيات' }));
    const dialog = await screen.findByRole('dialog');
    // The driller's water is the default.
    expect(within(dialog).getByRole('textbox', { name: 'منسوب المياه (م)' })).toHaveValue('3.20');

    api.on('POST /api/v1/soil/projects/5/log/parse-message/', () =>
      json(200, { depth: 1.5, bearing: 2, kind: 'rock' }),
    );
    await u.type(
      within(dialog).getByRole('textbox', { name: 'رسالة المهندس (واتساب)' }),
      'التأسيس 1.5 م والتحمل 2 كجم على صخر',
    );
    await u.click(within(dialog).getByRole('button', { name: 'قراءة الرسالة' }));
    expect(await within(dialog).findByText('عُبّئ 3 من الحقول من الرسالة.')).toBeInTheDocument();
    expect(within(dialog).getAllByText('من الرسالة')).toHaveLength(3);
    expect(within(dialog).getByRole('textbox', { name: /عمق التأسيس D/ })).toHaveValue('1.5');

    const fill = within(dialog).getByRole('textbox', { name: 'الردم الهندسي (سم)' });
    await u.clear(fill);
    await u.type(fill, '50');
    expect(within(dialog).getByText('2 m')).toBeInTheDocument();
    expect(within(dialog).getByText('1.7 m')).toBeInTheDocument();
    // Typing over a filled value takes its mark away.
    await u.type(within(dialog).getByRole('textbox', { name: /عمق التأسيس D/ }), '0');
    expect(within(dialog).getAllByText('من الرسالة')).toHaveLength(2);
    await u.clear(within(dialog).getByRole('textbox', { name: /عمق التأسيس D/ }));
    await u.type(within(dialog).getByRole('textbox', { name: /عمق التأسيس D/ }), '4');
    expect(within(dialog).getByText('المياه أعلى من منسوب التأسيس.')).toBeInTheDocument();

    api.on('POST /api/v1/soil/projects/5/log/approve/', () =>
      json(400, {
        code: 'invalid',
        detail: 'x',
        fields: { checks: [{ code: 'checklist_incomplete', message: 'x' }] },
      }),
    );
    await u.click(within(dialog).getByRole('button', { name: 'اعتماد اللوج والتوصيات' }));
    expect(await within(dialog).findByText('يجب تأشير كل بنود قائمة التحقق.')).toBeInTheDocument();
    for (const item of LOG_CHECKS) {
      await u.click(within(dialog).getByRole('checkbox', { name: item }));
    }
    expect(within(dialog).getByText('اكتملت قائمة التحقق.')).toBeInTheDocument();
    api.on('POST /api/v1/soil/projects/5/log/approve/', () => json(200, soilProject({ stage: 6 })));
    await u.click(within(dialog).getByRole('button', { name: 'اعتماد اللوج والتوصيات' }));
    await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument());
    expect(api.called('POST /api/v1/soil/projects/5/log/approve/').at(-1)?.body).toEqual({
      depth: '4',
      bearing: '2',
      fill_cm: '50',
      gravel_cm: '0',
      water_depth: '3.2',
      base: 'rock',
      note: '',
      checks: [true, true, true, true, true, true],
      engineer_message: 'التأسيس 1.5 م والتحمل 2 كجم على صخر',
      expected: 5,
    });
  });

  it('says when the message has nothing to read, and shows a description refusal', async () => {
    soilApi(api, DESCRIBER);
    api.on('GET /api/v1/soil/projects/5/', () =>
      json(200, soilProject({ stage: 5, has_log: true, log_status: 'review' })),
    );
    api.on('GET /api/v1/soil/projects/5/description/', () =>
      json(200, { ...complete(), water: null }),
    );
    goto('/soil/projects/5');
    renderApp(<App />);
    const u = userEvent.setup();
    await u.click(await screen.findByRole('button', { name: 'اعتماد اللوج والتوصيات' }));
    const dialog = await screen.findByRole('dialog');
    expect(within(dialog).getByText('لم يقس الحفار مياهًا. فارغ = لا مياه.')).toBeInTheDocument();
    api.on('POST /api/v1/soil/projects/5/log/parse-message/', () => json(200, {}));
    await u.type(within(dialog).getByRole('textbox', { name: 'رسالة المهندس (واتساب)' }), 'مرحبا');
    await u.click(within(dialog).getByRole('button', { name: 'قراءة الرسالة' }));
    expect(
      await within(dialog).findByText('لم يُعثر في الرسالة على قيم؛ أدخلها يدويًا.'),
    ).toBeInTheDocument();
    expect(within(dialog).getByText('لا مياه')).toBeInTheDocument();
    api.on('POST /api/v1/soil/projects/5/log/approve/', () =>
      json(409, { code: 'description_incomplete', detail: 'x' }),
    );
    await u.click(within(dialog).getByRole('button', { name: 'اعتماد اللوج والتوصيات' }));
    expect(
      await within(dialog).findByText('أكمل توصيف كل الطبقات قبل اعتماد اللوج.'),
    ).toBeInTheDocument();
  });
});

describe('recommendations summary', () => {
  function withRecs(permissions: string[], recs: Record<string, unknown> = {}) {
    soilApi(api, permissions);
    api.on('GET /api/v1/soil/projects/5/', () =>
      json(
        200,
        soilProject({
          stage: 6,
          has_log: true,
          log_status: 'review',
          recommendations: recommendations(recs),
        }),
      ),
    );
    api.on('GET /api/v1/soil/projects/5/description/', () => json(200, description()));
    api.on('GET /api/v1/settlement/sets/', () => json(200, page([])));
    goto('/soil/projects/5');
    renderApp(<App />);
    return userEvent.setup();
  }

  it('edits the values with a required reason and shows the history', async () => {
    const u = withRecs(REVIEWER, {
      edited: true,
      edits: [
        {
          reason: 'تصحيح التحمل',
          before_text: 'التحمل 1.5',
          after_text: 'التحمل 2',
          actor_name: 'مراجع تجريبي',
          at: '2026-12-29T15:00:00+03:00',
        },
      ],
    });
    expect(
      await screen.findByText('التأسيس 1.5 م — التحمل 2 كجم/سم² — على تربة — المياه 3.2 م'),
    ).toBeInTheDocument();
    expect(screen.getByText('تصحيح التحمل')).toBeInTheDocument();
    expect(screen.getByText('عُدّل بعد الاعتماد')).toBeInTheDocument();
    expect(
      await screen.findByText('لا توجد مجموعة حسابات لهذا المشروع بعد؛ تُنشأ عند اعتماد اللوج.'),
    ).toBeInTheDocument();
    await u.click(screen.getByRole('button', { name: 'تعديل التوصيات' }));
    const dialog = await screen.findByRole('dialog');
    const bearing = within(dialog).getByRole('textbox', { name: 'قوة التحمل q (كجم/سم²)' });
    await u.clear(bearing);
    await u.type(bearing, '2.5');
    api.on('PATCH /api/v1/soil/projects/5/recommendations/', () =>
      json(400, {
        code: 'invalid',
        detail: 'x',
        fields: { reason: [{ code: 'required', message: 'x' }] },
      }),
    );
    await u.click(within(dialog).getByRole('button', { name: 'حفظ التعديل' }));
    expect(await within(dialog).findByText('هذا الحقل مطلوب.')).toBeInTheDocument();
    api.on('PATCH /api/v1/soil/projects/5/recommendations/', () => json(200, recommendations()));
    await u.type(within(dialog).getByRole('textbox', { name: 'سبب التعديل' }), 'طلب المكتب');
    await u.click(within(dialog).getByRole('button', { name: 'حفظ التعديل' }));
    expect(await screen.findByText('حُفظ تعديل التوصيات.')).toBeInTheDocument();
    expect(api.called('PATCH /api/v1/soil/projects/5/recommendations/').at(-1)?.body).toEqual({
      depth: '1.5',
      bearing: '2.5',
      fill_cm: '50',
      gravel_cm: '10',
      water_depth: '3.2',
      base: 'soil',
      note: '',
      reason: 'طلب المكتب',
    });
  });

  it('is frozen after final approval', async () => {
    withRecs(FINAL, { frozen_at: '2027-01-02T10:00:00+03:00' });
    expect(await screen.findByText('مثبّت مع الاعتماد النهائي')).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: 'تعديل التوصيات' })).not.toBeInTheDocument();
  });
});

describe('log sheet print page', () => {
  it('lays out the bilingual A4 form with layers, SPT, UTM, photos and recommendations', async () => {
    soilApi(api, ['lab.access', 'lab.soil.view']);
    api.on('GET /api/v1/soil/projects/5/log-sheet/', () =>
      json(200, {
        project: {
          ...soilProject(),
          office_name: 'مكتب تجريبي',
          utm: [561930.12, 2706090.45],
        },
        log: description({
          notes: 'ملاحظة تجريبية',
          boreholes: [
            {
              ...borehole('B1', [layer({ colour: 'بني', english: 'Sand, dense, brown, dry' })]),
              spt: [
                {
                  depth_from: '1.50',
                  depth_to: '1.95',
                  n1: 5,
                  n2: 6,
                  n3: 6,
                  n: 12,
                  skip: '',
                  skip_blows: null,
                  skip_cm: null,
                  skip_text: '',
                },
                {
                  depth_from: '3.00',
                  depth_to: null,
                  n1: null,
                  n2: null,
                  n3: null,
                  n: null,
                  skip: 'ref',
                  skip_blows: 50,
                  skip_cm: 5,
                  skip_text: '50/5',
                },
              ],
            },
          ],
        }),
        site_date: '2026-12-29',
        driller_name: 'حفار تجريبي',
        photos: [
          {
            id: 1,
            slot: 'N',
            borehole_name: '',
            taken_at: '2026-12-29T08:00:00+03:00',
            url: '/api/v1/soil/field/logs/31/photos/1/',
          },
          {
            id: 2,
            slot: 'B',
            borehole_name: 'B1',
            taken_at: '2026-12-29T08:10:00+03:00',
            url: '/api/v1/soil/field/logs/31/photos/2/',
          },
        ],
        site_photo_slots: ['N', 'S', 'E', 'W'],
        recommendations: recommendations(),
      }),
    );
    const print = vi.fn();
    vi.stubGlobal('print', print);
    goto('/soil/projects/5/log-sheet');
    renderApp(<App />);
    const u = userEvent.setup();
    const first = await screen.findByRole('region', { name: 'SOIL BOREHOLES FORM IN SITE' });
    expect(within(first).getByText('نموذج الجسات في الموقع')).toBeInTheDocument();
    expect(within(first).getByText('TRIAL — not an official form')).toBeInTheDocument();
    expect(within(first).getByText('مكتب تجريبي')).toBeInTheDocument();
    expect(within(first).getByText('حفار تجريبي')).toBeInTheDocument();
    expect(within(first).getByText('5 / 6 / 6')).toBeInTheDocument();
    expect(within(first).getByText('50/5')).toBeInTheDocument();
    expect(within(first).getByText('561930.12')).toBeInTheDocument();
    // A site photo is captioned with its direction, a borehole photo with its name only.
    expect(within(first).getByRole('img', { name: 'الشمال — North' })).toHaveAttribute(
      'src',
      '/api/v1/soil/field/logs/31/photos/1/',
    );
    const captions = within(first)
      .getAllByRole('figure')
      .map((figure) => figure.querySelector('figcaption')?.textContent);
    expect(captions).toEqual(['الشمالNorth', 'B1']);
    expect(within(first).getByRole('img', { name: 'B1' })).toHaveAttribute(
      'src',
      '/api/v1/soil/field/logs/31/photos/2/',
    );
    const second = screen.getByRole('region', { name: 'SOIL DESCRIPTION AND RECOMMENDATIONS' });
    expect(within(second).getByText('Sand, dense, brown, dry')).toBeInTheDocument();
    expect(
      within(second).getByText('التأسيس 1.5 م — التحمل 2 كجم/سم² — على تربة — المياه 3.2 م'),
    ).toBeInTheDocument();
    await u.click(screen.getByRole('button', { name: 'طباعة' }));
    expect(print).toHaveBeenCalled();
    expect(screen.getByRole('link', { name: '← المشروع' })).toHaveAttribute(
      'href',
      '/soil/projects/5',
    );
  });
});
