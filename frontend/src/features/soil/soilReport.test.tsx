// P7-T02/T03: the settlement set on the project, the report panel (writer, upload with the 9
// checks, review with the 10 or a send-back, versions, working files) and final approval.
import { fireEvent, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

import App from '@/App';
import { setLanguage } from '@/i18n';
import { FakeApi, goto, json } from '@/test/fakeApi';
import { renderApp } from '@/test/render';

import {
  calcSet,
  description,
  FINAL,
  finalCard,
  footing,
  recommendations,
  report,
  REVIEWER,
  version,
  WRITER,
  WRITER_CHECKS,
} from './office/officeFixtures';
import { page, soilApi, soilProject } from './soilFixtures';

vi.setConfig({ testTimeout: 30_000 });

let api: FakeApi;

beforeEach(() => {
  api = new FakeApi();
  api.install();
  api.on('POST /api/v1/uploads/', () =>
    json(201, { id: 'u-1', part_size: 1024, part_count: 1, expires_at: '' }),
  );
  api.on('PUT /api/v1/uploads/u-1/parts/0/', () => json(200, { received: 1 }));
  api.on('POST /api/v1/uploads/u-1/complete/', () => json(201, { file: { id: 'f-9' } }));
});

afterEach(async () => {
  vi.unstubAllGlobals();
  sessionStorage.clear();
  await setLanguage('ar');
});

function project(overrides: Record<string, unknown> = {}) {
  return soilProject({
    stage: 6,
    has_log: true,
    log_status: 'review',
    recommendations: recommendations(),
    ...overrides,
  });
}

function open(
  permissions: string[],
  overrides: Record<string, unknown> = {},
  set: Record<string, unknown> | null = {},
  me = 1,
) {
  soilApi(api, permissions);
  if (me !== 1) {
    api.on('GET /api/v1/auth/me/', () =>
      json(200, {
        id: me,
        username: 'writer',
        display_name: 'كاتب تجريبي',
        email: '',
        is_admin: false,
        must_change_password: false,
        permissions,
      }),
    );
  }
  api.on('GET /api/v1/soil/projects/5/', () => json(200, project(overrides)));
  api.on('GET /api/v1/soil/projects/5/description/', () => json(200, description()));
  api.on('GET /api/v1/settlement/sets/', (call) => {
    expect(call.query.get('reference')).toBe('TEST-001');
    return json(200, page(set ? [{ id: 51, reference: 'TEST-001' }] : []));
  });
  api.on('GET /api/v1/settlement/sets/51/', () => json(200, calcSet(set ?? {})));
  goto('/soil/projects/5');
  renderApp(<App />);
  return userEvent.setup();
}

function chooseFile(container: HTMLElement, file: File) {
  const input = container.querySelector<HTMLInputElement>('input[type="file"]');
  expect(input).not.toBeNull();
  fireEvent.change(input as HTMLInputElement, { target: { files: [file] } });
}

const pdf = () => new File(['%PDF-1.7'], 'تقرير.pdf', { type: 'application/pdf' });

describe('settlement on the project', () => {
  it('shows the inputs, footings and results, and keeps the header English', async () => {
    const u = open(REVIEWER);
    const section = await screen.findByRole('region', { name: 'حسابات الهبوط' });
    expect(await within(section).findByText('18.40 mm')).toBeInTheDocument();
    expect(within(section).getByText('Spread + water')).toBeInTheDocument();
    expect(
      within(section).getByText('في الترويسة كتابة عربية: اكتبها بالإنجليزية قبل تنزيل الملفات.'),
    ).toBeInTheDocument();
    // No workbook download while the header has Arabic.
    expect(
      within(section).queryByRole('link', { name: /تنزيل ملف الإكسل/ }),
    ).not.toBeInTheDocument();

    await u.click(within(section).getByRole('button', { name: 'تعديل الترويسة' }));
    let dialog = await screen.findByRole('dialog');
    await u.click(within(dialog).getByRole('button', { name: 'حفظ التغييرات' }));
    expect(await within(dialog).findByText('اكتبها بالإنجليزية فقط.')).toBeInTheDocument();
    expect(api.called('PATCH /api/v1/settlement/sets/51/')).toHaveLength(0);
    const district = within(dialog).getByRole('textbox', { name: 'District' });
    await u.clear(district);
    await u.type(district, 'Al Aziziyah');
    api.on('PATCH /api/v1/settlement/sets/51/', () => json(200, calcSet({ header_english: true })));
    await u.click(within(dialog).getByRole('button', { name: 'حفظ التغييرات' }));
    expect(await screen.findByText('حُفظت الحسابات.')).toBeInTheDocument();
    expect(api.called('PATCH /api/v1/settlement/sets/51/')[0]?.body).toEqual({
      header_project: 'Soil investigation TEST-001',
      header_district: 'Al Aziziyah',
      header_client: 'Test client',
      header_date: '2026-12-29',
    });

    api.on('POST /api/v1/settlement/sets/51/footings/', () =>
      json(201, footing({ id: 62, width: 1.5, length: 2 })),
    );
    await u.click(within(section).getByRole('button', { name: 'إضافة قاعدة' }));
    dialog = await screen.findByRole('dialog');
    await u.type(within(dialog).getByRole('textbox', { name: 'العرض B (م)' }), '1.5');
    await u.type(within(dialog).getByRole('textbox', { name: 'الطول L (م)' }), '2');
    await u.click(within(dialog).getByRole('button', { name: 'إضافة' }));
    await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument());
    expect(api.called('POST /api/v1/settlement/sets/51/footings/')[0]?.body).toEqual({
      width: 1.5,
      length: 2,
    });

    api.on('PATCH /api/v1/settlement/sets/51/footings/61/', () => json(200, footing()));
    await u.click(within(section).getByRole('button', { name: 'تعديل القاعدة 2 × 2 m' }));
    dialog = await screen.findByRole('dialog');
    const width = within(dialog).getByRole('textbox', { name: 'العرض B (م)' });
    await u.clear(width);
    await u.type(width, '2.5');
    await u.click(within(dialog).getByRole('button', { name: 'حفظ التغييرات' }));
    await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument());
    expect(api.called('PATCH /api/v1/settlement/sets/51/footings/61/')[0]?.body).toEqual({
      width: 2.5,
      length: 2,
    });

    api.on('DELETE /api/v1/settlement/sets/51/footings/61/', () => json(204));
    await u.click(within(section).getByRole('button', { name: 'حذف القاعدة 2 × 2 m' }));
    dialog = await screen.findByRole('dialog');
    await u.click(within(dialog).getByRole('button', { name: 'حذف' }));
    expect(await screen.findByText('حُذف.')).toBeInTheDocument();
  });

  it('edits the inputs, uploads and lists files, and downloads workbooks once English', async () => {
    const u = open(
      REVIEWER,
      {},
      {
        header_english: true,
        header_district: 'Al Aziziyah',
        files: [
          {
            id: 71,
            name: 'TEST-001.xlsx',
            size: 900,
            uploaded_by: 1,
            uploaded_at: '2026-12-29T16:00:00+03:00',
          },
        ],
      },
    );
    const section = await screen.findByRole('region', { name: 'حسابات الهبوط' });
    expect(
      await within(section).findByRole('link', { name: 'تنزيل ملف الإكسل للقاعدة 2 × 2 m' }),
    ).toHaveAttribute('href', '/api/v1/settlement/sets/51/footings/61/workbook/');
    expect(within(section).getByRole('link', { name: 'تنزيل' })).toHaveAttribute(
      'href',
      '/api/v1/settlement/sets/51/files/71/',
    );

    api.on('PATCH /api/v1/settlement/sets/51/', () => json(200, calcSet()));
    await u.click(within(section).getByRole('button', { name: 'تعديل المدخلات' }));
    const dialog = await screen.findByRole('dialog');
    await u.type(within(dialog).getByRole('textbox', { name: 'معامل المرونة Es (kPa)' }), '8000');
    await u.click(within(dialog).getByRole('button', { name: 'حفظ التغييرات' }));
    await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument());
    expect(api.called('PATCH /api/v1/settlement/sets/51/')[0]?.body).toEqual({
      kind: 'spread',
      mode: 'auto',
      bearing: 2,
      es: 8000,
      depth: 1.5,
      thickness: null,
      water_depth: 3.2,
    });

    api.on('POST /api/v1/settlement/sets/51/files/', () => json(200, calcSet()));
    chooseFile(
      section,
      new File(['x'], 'calc.xlsx', {
        type: 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
      }),
    );
    expect(await screen.findByText('رُفع الملف.')).toBeInTheDocument();
    expect(api.called('POST /api/v1/settlement/sets/51/files/')[0]?.body).toEqual({ file: 'f-9' });

    api.on('DELETE /api/v1/settlement/sets/51/files/71/', () => json(204));
    await u.click(within(section).getByRole('button', { name: 'حذف TEST-001.xlsx' }));
    await u.click(within(await screen.findByRole('dialog')).getByRole('button', { name: 'حذف' }));
    expect(await screen.findByText('حُذف.')).toBeInTheDocument();
  });

  it('shows rock results, a failed footing, and nothing to change without the permission', async () => {
    open(
      ['lab.access', 'lab.soil.view'],
      {},
      {
        kind: 'rock',
        case: 'Rock',
        footings: [
          footing({
            result: { ...footing().result, em: 1200, ratio: 1, cd: 0.95 },
            file_name: null,
          }),
          footing({ id: 63, settlement: null, error_code: 'water_required' }),
        ],
      },
    );
    const section = await screen.findByRole('region', { name: 'حسابات الهبوط' });
    expect(await within(section).findByText('Em 1200 MPa · L/B 1 · Cd 0.95')).toBeInTheDocument();
    expect(within(section).getByText('هذا النموذج يحتاج منسوب المياه.')).toBeInTheDocument();
    expect(
      within(section).getByText('الصخر ليس له ملف إكسل من النظام: ارفع ملف الحسابات.'),
    ).toBeInTheDocument();
    expect(within(section).queryByRole('button', { name: 'إضافة قاعدة' })).not.toBeInTheDocument();
  });
});

describe('report panel', () => {
  it('assigns the writer with a due date, and shows the calculation refusal', async () => {
    const u = open(REVIEWER);
    api.on('GET /api/v1/soil/writers/', () => json(200, [{ id: 4, name: 'كاتب تجريبي' }]));
    const section = await screen.findByRole('region', { name: 'التقرير' });
    expect(
      within(section).getByText('أدخل حساب هبوط واحد على الأقل أو ارفع ملف الإكسل أولًا.'),
    ).toBeInTheDocument();
    await u.click(within(section).getByRole('button', { name: 'توجيه كتابة التقرير' }));
    const dialog = await screen.findByRole('dialog');
    await u.click(within(dialog).getByRole('combobox', { name: 'معد التقرير' }));
    await u.click(await screen.findByRole('option', { name: 'كاتب تجريبي' }));
    fireEvent.change(within(dialog).getByLabelText('موعد التسليم'), {
      target: { value: '2026-12-31' },
    });
    api.on('POST /api/v1/soil/projects/5/report/assign/', () =>
      json(409, { code: 'calculation_required', detail: 'x' }),
    );
    await u.click(within(dialog).getByRole('button', { name: 'توجيه' }));
    expect(
      await within(dialog).findByText('أدخل حساب هبوط واحد على الأقل أو ارفع ملف الإكسل أولًا.'),
    ).toBeInTheDocument();
    api.on('POST /api/v1/soil/projects/5/report/assign/', () =>
      json(200, project({ stage: 7, report: report() })),
    );
    await u.click(within(dialog).getByRole('button', { name: 'توجيه' }));
    expect(await screen.findByText('وُجّه التقرير لمعده.')).toBeInTheDocument();
    expect(api.called('POST /api/v1/soil/projects/5/report/assign/').at(-1)?.body).toEqual({
      writer: 4,
      due: '2026-12-31',
      note: '',
      expected: 6,
    });
  });

  it('says a rock foundation needs its file', () => {
    open(REVIEWER, { recommendations: recommendations({ base: 'rock' }) });
    return expect(
      screen.findByText('التأسيس على صخر يحتاج رفع ملف الحسابات.'),
    ).resolves.toBeInTheDocument();
  });

  it('lets the writer upload the PDF with all 9 checks', async () => {
    const u = open(
      WRITER,
      { stage: 7, report: report({ returns: 1, return_note: 'الصور ناقصة' }) },
      {},
      4,
    );
    const section = await screen.findByRole('region', { name: 'التقرير' });
    expect(within(section).getByText('أُرجع 1 مرة')).toBeInTheDocument();
    expect(within(section).getByText(/الصور ناقصة/)).toBeInTheDocument();
    await u.click(await within(section).findByRole('button', { name: 'رفع التقرير' }));
    const dialog = await screen.findByRole('dialog');
    await u.click(within(dialog).getByRole('button', { name: 'رفع وإرسال للمراجعة' }));
    expect(await within(dialog).findByText('هذا الحقل مطلوب.')).toBeInTheDocument();
    chooseFile(dialog, pdf());
    for (const item of WRITER_CHECKS) {
      await u.click(within(dialog).getByRole('checkbox', { name: item }));
    }
    api.on('POST /api/v1/soil/projects/5/report/upload/', () =>
      json(200, project({ stage: 8, report: report() })),
    );
    await u.click(within(dialog).getByRole('button', { name: 'رفع وإرسال للمراجعة' }));
    expect(await screen.findByText('رُفع التقرير وأُرسل للمراجعة.')).toBeInTheDocument();
    expect(api.called('POST /api/v1/soil/projects/5/report/upload/')[0]?.body).toEqual({
      file: 'f-9',
      checks: WRITER_CHECKS.map(() => true),
      expected: 7,
    });
  });

  it('tells another writer the upload is not theirs', async () => {
    open(WRITER, { stage: 7, report: report() }, {}, 9);
    const section = await screen.findByRole('region', { name: 'التقرير' });
    expect(
      await within(section).findByText('رفع التقرير لمعد التقرير الموجّه إليه فقط.'),
    ).toBeInTheDocument();
    expect(within(section).queryByRole('button', { name: 'رفع التقرير' })).not.toBeInTheDocument();
  });

  it('reviews with the 10 checks or sends back, and lists versions and working files', async () => {
    const u = open(REVIEWER, {
      stage: 8,
      report: report({
        current_number: 2,
        returns: 1,
        final_reject_reason: 'الختم ناقص',
        working_since: '2026-12-28T10:00:00+03:00',
        working_needed: true,
        working_red: true,
        working_files: [
          {
            id: 81,
            name: 'work.xlsx',
            uploaded_by_name: 'كاتب تجريبي',
            uploaded_at: '2026-12-29T10:00:00+03:00',
          },
        ],
        versions: [version(1), version(2)],
      }),
    });
    const section = await screen.findByRole('region', { name: 'التقرير' });
    expect(within(section).getByText('ملف العمل متأخر أكثر من 24 ساعة')).toBeInTheDocument();
    expect(within(section).getByText(/الختم ناقص/)).toBeInTheDocument();
    expect(within(section).getByRole('link', { name: 'تنزيل أصل النسخة 2' })).toHaveAttribute(
      'href',
      '/api/v1/soil/projects/5/report/versions/2/',
    );
    expect(within(section).getByRole('link', { name: 'تنزيل' })).toHaveAttribute(
      'href',
      '/api/v1/soil/projects/5/report/working-files/81/',
    );

    api.on('POST /api/v1/soil/projects/5/report/working-files/', () => json(200, project()));
    chooseFile(section, new File(['x'], 'notes.png', { type: 'image/png' }));
    expect(await screen.findByText('رُفع ملف العمل.')).toBeInTheDocument();
    chooseFile(section, new File(['x'], 'notes.docx', { type: 'application/msword' }));
    expect(await within(section).findByRole('alert')).toBeInTheDocument();

    await u.click(within(section).getByRole('button', { name: 'إرجاع لمعد التقرير' }));
    let dialog = await screen.findByRole('dialog');
    api.on('POST /api/v1/soil/projects/5/report/return/', () => json(200, project({ stage: 7 })));
    await u.type(within(dialog).getByRole('textbox', { name: 'ملاحظات الإرجاع' }), 'راجع الصور');
    await u.click(within(dialog).getByRole('button', { name: 'إرجاع' }));
    expect(await screen.findByText('أُرجع التقرير لمعده.')).toBeInTheDocument();
    expect(api.called('POST /api/v1/soil/projects/5/report/return/')[0]?.body).toEqual({
      note: 'راجع الصور',
      expected: 8,
    });

    await u.click(within(section).getByRole('button', { name: 'اعتماد التقرير' }));
    dialog = await screen.findByRole('dialog');
    expect(within(dialog).getAllByRole('checkbox')).toHaveLength(10);
    for (const box of within(dialog).getAllByRole('checkbox')) await u.click(box);
    api.on('POST /api/v1/soil/projects/5/report/approve/', () => json(200, project({ stage: 9 })));
    await u.click(within(dialog).getByRole('button', { name: 'اعتماد — إلى الاعتماد النهائي' }));
    expect(await screen.findByText('اعتُمد التقرير وأُرسل للاعتماد النهائي.')).toBeInTheDocument();
    expect(api.called('POST /api/v1/soil/projects/5/report/approve/')[0]?.body).toEqual({
      checks: Array.from({ length: 10 }, () => true),
      expected: 8,
    });
  });

  it('issues a corrected copy after issue, and links the stamped versions', async () => {
    const u = open(FINAL, {
      stage: 10,
      pay_status: 'paid',
      report: report({
        issued_at: '2027-01-02T10:00:00+03:00',
        current_number: 1,
        served_number: 1,
        verify_url: 'https://lab.example/mkcl-lab/v.php?n=abc',
        versions: [
          version(1, {
            has_stamped: true,
            approved_at: '2027-01-02T10:00:00+03:00',
            approved_by_name: 'معتمد تجريبي',
          }),
        ],
      }),
    });
    const section = await screen.findByRole('region', { name: 'التقرير' });
    expect(within(section).getByRole('link', { name: 'تنزيل النسخة المختومة 1' })).toHaveAttribute(
      'href',
      '/api/v1/soil/projects/5/report/versions/1/?stamped=1',
    );
    expect(
      within(section).getByText('https://lab.example/mkcl-lab/v.php?n=abc'),
    ).toBeInTheDocument();
    await u.click(within(section).getByRole('button', { name: 'إصدار نسخة مصححة' }));
    const dialog = await screen.findByRole('dialog');
    await u.click(within(dialog).getByRole('button', { name: 'إصدار النسخة المصححة' }));
    expect(await within(dialog).findAllByText('هذا الحقل مطلوب.')).toHaveLength(2);
    chooseFile(dialog, pdf());
    await u.type(within(dialog).getByRole('textbox', { name: 'السبب' }), 'خطأ في رقم القطعة');
    api.on('POST /api/v1/soil/projects/5/final/correct/', () => json(200, project({ stage: 10 })));
    await u.click(within(dialog).getByRole('button', { name: 'إصدار النسخة المصححة' }));
    expect(await screen.findByText('صدرت نسخة مصححة من TEST-001.')).toBeInTheDocument();
    expect(api.called('POST /api/v1/soil/projects/5/final/correct/')[0]?.body).toEqual({
      file: 'f-9',
      reason: 'خطأ في رقم القطعة',
    });
  });
});

describe('final approval screen', () => {
  function queue(cards: Record<string, Record<string, unknown>[]>) {
    soilApi(api, FINAL);
    api.on('GET /api/v1/soil/final/', (call) =>
      json(
        200,
        (cards[call.query.get('state') ?? 'wait'] ?? []).map((card) => finalCard(card)),
      ),
    );
    goto('/soil/final');
    renderApp(<App />);
    return userEvent.setup();
  }

  it('shows the cards and approves an unpaid report only with a reason', async () => {
    const u = queue({ wait: [{}] });
    const card = await screen.findByRole('article', { name: 'TEST-001' });
    expect(within(card).getByText('غير مسدد')).toBeInTheDocument();
    expect(within(card).getByText('في الموعد')).toBeInTheDocument();
    expect(within(card).getByText('الإرجاعات: 1')).toBeInTheDocument();
    expect(within(card).getByText(/2 ساعة/)).toBeInTheDocument();
    expect(within(card).getByText('1 يوم')).toBeInTheDocument();
    expect(within(card).getByText('كاتب تجريبي')).toBeInTheDocument();
    expect(screen.getByRole('link', { name: 'الاعتماد النهائي' })).toBeInTheDocument();

    await u.click(within(card).getByRole('button', { name: 'اعتماد وإصدار' }));
    const dialog = await screen.findByRole('dialog');
    expect(
      within(dialog).getByText('المشروع غير مسدد: الاعتماد قبل السداد يحتاج سببًا مكتوبًا يُسجّل.'),
    ).toBeInTheDocument();
    await u.click(within(dialog).getByRole('button', { name: 'اعتماد وإصدار بالباركود' }));
    expect(await within(dialog).findByText('هذا الحقل مطلوب.')).toBeInTheDocument();
    await u.type(
      within(dialog).getByRole('textbox', { name: 'سبب الاعتماد قبل السداد' }),
      'جهة حكومية',
    );
    api.on('POST /api/v1/soil/projects/5/final/approve/', () =>
      json(422, { code: 'pdf_unreadable', detail: 'x' }),
    );
    await u.click(within(dialog).getByRole('button', { name: 'اعتماد وإصدار بالباركود' }));
    // A PDF that cannot be stamped blocks the approval (D-141 #2).
    expect(await within(dialog).findByText('ملف PDF تالف أو تتعذّر قراءته.')).toBeInTheDocument();
    api.on('POST /api/v1/soil/projects/5/final/approve/', () =>
      json(200, soilProject({ stage: 10 })),
    );
    await u.click(within(dialog).getByRole('button', { name: 'اعتماد وإصدار بالباركود' }));
    expect(await screen.findByText('اعتُمد TEST-001 وصدر بالباركود.')).toBeInTheDocument();
    expect(api.called('POST /api/v1/soil/projects/5/final/approve/').at(-1)?.body).toEqual({
      reason: 'جهة حكومية',
      expected: 9,
    });
  });

  it('rejects with a reason, lists the sent-back ones, and downloads an issued stamped copy', async () => {
    const u = queue({
      wait: [{ paid: true, pay_status: 'paid', late: true }],
      rejected: [
        { id: 6, mg: 'TEST-002', state: 'rejected', stage: 8, final_reject_reason: 'الختم ناقص' },
      ],
      issued: [
        {
          id: 7,
          mg: 'TEST-003',
          state: 'issued',
          stage: 10,
          issued_at: '2027-01-02T10:00:00+03:00',
          served_number: 2,
          unpaid_reason: 'جهة حكومية',
          writing_seconds: 3 * 86400,
        },
      ],
    });
    const card = await screen.findByRole('article', { name: 'TEST-001' });
    expect(within(card).getByText('متأخر')).toBeInTheDocument();
    await u.click(within(card).getByRole('button', { name: 'لا أعتمد' }));
    const dialog = await screen.findByRole('dialog');
    api.on('POST /api/v1/soil/projects/5/final/reject/', () =>
      json(200, soilProject({ stage: 8 })),
    );
    await u.type(within(dialog).getByRole('textbox', { name: 'السبب' }), 'الختم ناقص');
    await u.click(within(dialog).getByRole('button', { name: 'إرجاع للمراجع' }));
    expect(await screen.findByText('أُرجع TEST-001 للمراجع.')).toBeInTheDocument();
    expect(api.called('POST /api/v1/soil/projects/5/final/reject/')[0]?.body).toEqual({
      reason: 'الختم ناقص',
      expected: 9,
    });

    await u.click(screen.getByRole('radio', { name: 'لم تُعتمد' }));
    const rejected = await screen.findByRole('article', { name: 'TEST-002' });
    expect(within(rejected).getByText(/الختم ناقص/)).toBeInTheDocument();
    expect(
      within(rejected).queryByRole('button', { name: 'اعتماد وإصدار' }),
    ).not.toBeInTheDocument();

    await u.click(screen.getByRole('radio', { name: 'صدرت' }));
    const issued = await screen.findByRole('article', { name: 'TEST-003' });
    expect(within(issued).getByText(/3 يوم/)).toBeInTheDocument();
    expect(within(issued).getByText(/جهة حكومية/)).toBeInTheDocument();
    // The card carries the version the QR opens: no extra request.
    expect(
      within(issued).getByRole('link', { name: 'تنزيل النسخة المختومة TEST-003' }),
    ).toHaveAttribute('href', '/api/v1/soil/projects/7/report/versions/2/?stamped=1');
    expect(within(issued).getByRole('button', { name: 'إصدار نسخة مصححة' })).toBeInTheDocument();
  });

  it('says when a queue is empty', async () => {
    queue({});
    expect(await screen.findByText('لا تقارير بانتظار الاعتماد النهائي.')).toBeInTheDocument();
  });

  it('works in English', async () => {
    await setLanguage('en');
    queue({ wait: [{}] });
    const card = await screen.findByRole('article', { name: 'TEST-001' });
    expect(within(card).getByRole('button', { name: 'Approve and issue' })).toBeInTheDocument();
    expect(within(card).getByText('Send-backs: 1')).toBeInTheDocument();
    expect(screen.getByRole('radio', { name: 'Issued' })).toBeInTheDocument();
  });
});
