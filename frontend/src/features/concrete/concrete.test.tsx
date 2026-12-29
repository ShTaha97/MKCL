// P11: the concrete screens: the pours list and menu, distribution, coding with its checks,
// the crush entry with the live result, the age report steps and the tank board.
import { screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

import App from '@/App';
import { setLanguage } from '@/i18n';
import { FakeApi, goto, json } from '@/test/fakeApi';
import { renderApp } from '@/test/render';

import { crush } from './calc';
import {
  age,
  concreteApi,
  EXECUTIVE,
  OFFICER,
  page,
  pour,
  report,
  specimen,
} from './concreteFixtures';

vi.mock('@/lib/upload', () => ({
  uploadFile: vi.fn((file: File) => Promise.resolve(`file-${file.name}`)),
}));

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

function photo(name = 'p.png') {
  return new File(['x'], name, { type: 'image/png' });
}

describe('crush calculation', () => {
  it('matches the server on the golden specimen', () => {
    expect(crush({ weight: '12500', diameter: '150', length: '300', load: '600' })).toEqual({
      area: '17671.5',
      mpa: '34.0',
      kgf: '346.3',
      density: 2360,
    });
    expect(crush({ weight: '', diameter: '150', length: '300', load: '600' })).toBeNull();
    expect(crush({ weight: '١٢٥٠٠', diameter: '150', length: '300', load: '600' })?.mpa).toBe(
      '34.0',
    );
  });
});

describe('pours', () => {
  it('lists the pours, with the menu group and the new request button', async () => {
    concreteApi(api);
    api.on('GET /api/v1/concrete/pours/', () => json(200, page([pour({ code: 'CN26004782' })])));
    goto('/concrete');
    renderApp(<App />);
    const link = await screen.findByRole('link', { name: 'P-2026-0001' });
    expect(link).toHaveAttribute('href', '/concrete/5');
    expect(screen.getByRole('link', { name: 'طلب صبّة جديد' })).toBeInTheDocument();
    const group = screen.getByRole('group', { name: 'الخرسانة' });
    expect(within(group).getByRole('link', { name: 'لوحة الحوض' })).toBeInTheDocument();
  });

  it('distributes a new pour to a technician', async () => {
    concreteApi(api);
    api.on('GET /api/v1/concrete/pours/5/', () => json(200, pour()));
    api.on('POST /api/v1/concrete/pours/5/distribute/', () =>
      json(200, pour({ state: 'distributed' })),
    );
    goto('/concrete/5');
    renderApp(<App />);
    const user = userEvent.setup();
    const panel = await screen.findByRole('region', { name: 'توزيع واعتماد الموعد' });
    await user.click(within(panel).getByRole('combobox', { name: 'فني الصب' }));
    await user.click(await screen.findByRole('option', { name: 'فني تجريبي' }));
    await user.click(within(panel).getByRole('button', { name: 'توزيع واعتماد' }));
    await waitFor(() =>
      expect(api.called('POST /api/v1/concrete/pours/5/distribute/')).toHaveLength(1),
    );
    expect(api.called('POST /api/v1/concrete/pours/5/distribute/')[0]?.body).toMatchObject({
      technician: 7,
      planned_count: 6,
    });
  });

  it('codes only after both checks and a photo, sending a submission id', async () => {
    concreteApi(api);
    api.on('GET /api/v1/concrete/pours/5/', () => json(200, pour({ state: 'delivered' })));
    api.on('POST /api/v1/concrete/pours/5/code/', () => json(200, pour({ state: 'coded' })));
    goto('/concrete/5');
    renderApp(<App />);
    const user = userEvent.setup();
    const panel = await screen.findByRole('region', { name: 'مطابقة العينات والتكويد' });
    const submit = within(panel).getByRole('button', { name: 'اعتماد التكويد' });
    expect(submit).toBeDisabled();
    await user.click(within(panel).getByRole('checkbox', { name: 'البطاقات مطابقة لنموذج الصب' }));
    await user.click(within(panel).getByRole('checkbox', { name: 'العينات سليمة وكافية' }));
    await user.upload(within(panel).getByLabelText('صورة التكويد'), photo('code.png'));
    await user.click(submit);
    await waitFor(() => expect(api.called('POST /api/v1/concrete/pours/5/code/')).toHaveLength(1));
    const [call] = api.called('POST /api/v1/concrete/pours/5/code/');
    expect(call?.body).toMatchObject({
      count: 2,
      path: 'cc',
      labels_match: true,
      intact: true,
      photos: ['file-code.png'],
    });
    expect(call?.headers.get('Idempotency-Key')).toBeTruthy();
  });

  it('shows the age groups of a pour in the tank, with early opening', async () => {
    concreteApi(api);
    api.on('GET /api/v1/concrete/pours/5/', () =>
      json(
        200,
        pour({
          state: 'tank',
          code: 'CN26004782',
          specimens: [specimen({ in_tank: true, extracted: false })],
          reports: [age(), age({ age: 28, crush_date: '2027-01-26' })],
        }),
      ),
    );
    api.on('POST /api/v1/concrete/pours/5/ages/7/early/', () => json(200, pour()));
    goto('/concrete/5');
    renderApp(<App />);
    const user = userEvent.setup();
    const seven = await screen.findByRole('listitem', { name: 'عينات 7 يوم' });
    await user.click(within(seven).getByRole('button', { name: 'فتح مبكر' }));
    const dialog = await screen.findByRole('dialog');
    await user.type(within(dialog).getByRole('textbox'), 'طلب العميل');
    await user.click(within(dialog).getByRole('button', { name: 'فتح مبكر' }));
    await waitFor(() =>
      expect(api.called('POST /api/v1/concrete/pours/5/ages/7/early/')[0]?.body).toEqual({
        reason: 'طلب العميل',
      }),
    );
  });
});

describe('crushing', () => {
  it('computes the result as you type and saves with the 3 photos', async () => {
    concreteApi(api);
    const detail = pour({
      state: 'tank',
      code: 'CN26004782',
      specimens: [specimen()],
      reports: [age({ extracted_at: '2026-12-29T09:00:00Z', due: true })],
    });
    api.on('GET /api/v1/concrete/pours/5/', () => json(200, detail));
    api.on('POST /api/v1/concrete/pours/5/ages/7/results/', () =>
      json(200, { missing: [], pour: detail }),
    );
    goto('/concrete/5/ages/7/crush');
    renderApp(<App />);
    const user = userEvent.setup();
    await user.type(await screen.findByRole('textbox', { name: 'الوزن (غ)' }), '12500');
    await user.type(screen.getByRole('textbox', { name: 'متوسط القطر (مم)' }), '150');
    await user.type(screen.getByRole('textbox', { name: 'متوسط الطول (مم)' }), '300');
    await user.type(screen.getByRole('textbox', { name: 'الحمل (كن)' }), '600');
    expect(screen.getByTestId('calc-S1')).toHaveTextContent('34.0 MPa');
    expect(screen.getByTestId('calc-S1')).toHaveTextContent('2360');
    await user.click(screen.getByRole('combobox', { name: 'نوع الكسر' }));
    await user.click(await screen.findByRole('option', { name: 'النوع 3' }));
    await user.upload(screen.getByLabelText('قراءة الماكينة'), photo('m.png'));
    await user.upload(screen.getByLabelText('الوزن'), photo('w.png'));
    await user.upload(screen.getByLabelText('الأبعاد'), photo('s.png'));
    await user.click(screen.getByRole('button', { name: 'حفظ النتائج' }));
    expect(await screen.findByText('حُفظت النتائج.')).toBeInTheDocument();
    expect(api.called('POST /api/v1/concrete/pours/5/ages/7/results/')[0]?.body).toEqual({
      rows: [
        {
          sid: 'S1',
          weight: '12500',
          diameter: '150',
          length: '300',
          load: '600',
          fracture: 3,
          photos: { machine: 'file-m.png', weight: 'file-w.png', size: 'file-s.png' },
        },
      ],
    });
  });

  it('locks the results once the report is sent', async () => {
    concreteApi(api);
    api.on('GET /api/v1/concrete/pours/5/', () =>
      json(
        200,
        pour({
          state: 'tank',
          specimens: [specimen({ crushed: true, weight: '12500.0' })],
          reports: [age({ status: 'review', extracted_at: '2026-12-29T09:00:00Z' })],
        }),
      ),
    );
    goto('/concrete/5/ages/7/crush');
    renderApp(<App />);
    expect(
      await screen.findByText('أُرسل التقرير، فالنتائج مقفلة. أرجِعه للتعديل لتغييرها.'),
    ).toBeInTheDocument();
    expect(screen.getByRole('textbox', { name: 'الوزن (غ)' })).toBeDisabled();
    expect(screen.queryByRole('button', { name: 'حفظ النتائج' })).not.toBeInTheDocument();
  });
});

describe('age report', () => {
  it('prints the C39 sheet and sends the draft to review', async () => {
    concreteApi(api);
    api.on('GET /api/v1/concrete/pours/5/ages/7/report/', () => json(200, report()));
    api.on('POST /api/v1/concrete/pours/5/ages/7/send/', () => json(200, pour()));
    goto('/concrete/5/ages/7/report');
    renderApp(<App />);
    const user = userEvent.setup();
    expect(await screen.findByTestId('avg-mpa')).toHaveTextContent('34.0');
    expect(screen.getByText('DRAFT — مسودة')).toBeInTheDocument();
    await user.click(screen.getByRole('button', { name: 'إرسال تقرير 7 يوم للمراجعة' }));
    await waitFor(() =>
      expect(api.called('POST /api/v1/concrete/pours/5/ages/7/send/')).toHaveLength(1),
    );
  });

  it('gives the final approval to the executive, who can also send it back', async () => {
    concreteApi(api, EXECUTIVE);
    api.on('GET /api/v1/concrete/pours/5/ages/7/report/', () =>
      json(200, report({ report: age({ status: 'final' }) })),
    );
    api.on('POST /api/v1/concrete/pours/5/ages/7/final/', () => json(200, pour()));
    goto('/concrete/5/ages/7/report');
    renderApp(<App />);
    const user = userEvent.setup();
    expect(await screen.findByRole('button', { name: 'إرجاع للتعديل' })).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: 'اعتماد المراجعة' })).not.toBeInTheDocument();
    await user.click(screen.getByRole('button', { name: 'الاعتماد النهائي وإصدار رقم التقرير' }));
    await waitFor(() =>
      expect(api.called('POST /api/v1/concrete/pours/5/ages/7/final/')).toHaveLength(1),
    );
  });

  it('sends a report back with a reason', async () => {
    concreteApi(api, OFFICER);
    api.on('GET /api/v1/concrete/pours/5/ages/7/report/', () =>
      json(200, report({ report: age({ status: 'review' }) })),
    );
    api.on('POST /api/v1/concrete/pours/5/ages/7/return/', () => json(200, pour()));
    goto('/concrete/5/ages/7/report');
    renderApp(<App />);
    const user = userEvent.setup();
    await user.click(await screen.findByRole('button', { name: 'إرجاع للتعديل' }));
    const dialog = await screen.findByRole('dialog');
    await user.type(within(dialog).getByRole('textbox'), 'قراءة غير واضحة');
    await user.click(within(dialog).getByRole('button', { name: 'إرجاع للتعديل' }));
    await waitFor(() =>
      expect(api.called('POST /api/v1/concrete/pours/5/ages/7/return/')[0]?.body).toEqual({
        reason: 'قراءة غير واضحة',
      }),
    );
  });
});

describe('tank board', () => {
  it('shows the due and coming age groups', async () => {
    concreteApi(api);
    const item = {
      pour: 5,
      ref: 'P-2026-0001',
      code: 'CN26004782',
      customer_name: 'مقاول تجريبي',
      project_text: 'عمارة تجريبية',
      is_trial: false,
      age: 7,
      crush_date: '2026-12-28',
      status: 'draft',
      early: false,
      extracted_at: null,
      overdue: true,
      count: 1,
      crushed: 0,
    };
    api.on('GET /api/v1/concrete/tank-board/', () =>
      json(200, { due: [item], upcoming: [{ ...item, age: 28, overdue: false }] }),
    );
    goto('/concrete/tank');
    renderApp(<App />);
    const due = await screen.findByRole('region', { name: /مستحقة اليوم/ });
    expect(within(due).getByText('متأخرة')).toBeInTheDocument();
    const coming = screen.getByRole('region', { name: 'القادمة' });
    expect(within(coming).getByText('عينات 28 يوم')).toBeInTheDocument();
  });
});

describe('new pour and execution', () => {
  it('registers a pour request with its texts, cement and shape', async () => {
    concreteApi(api);
    api.on('GET /api/v1/master/customers/', () =>
      json(200, {
        count: 1,
        next: null,
        previous: null,
        results: [{ id: 3, name: 'عميل تجريبي', code: 'C-0001' }],
      }),
    );
    api.on('POST /api/v1/concrete/pours/', () => json(201, pour()));
    api.on('GET /api/v1/concrete/pours/5/', () => json(200, pour()));
    goto('/concrete/new');
    renderApp(<App />);
    const user = userEvent.setup();
    const save = await screen.findByRole('button', { name: 'حفظ الطلب' });
    expect(save).toBeDisabled();
    await user.click(screen.getByRole('combobox', { name: 'العميل' }));
    await user.click(await screen.findByRole('option', { name: 'عميل تجريبي (C-0001)' }));
    await user.type(screen.getByLabelText('المشروع'), 'برج تجريبي');
    await user.type(screen.getByLabelText('موقع الصب'), 'سقف أول');
    await user.click(screen.getByRole('combobox', { name: 'نوع الإسمنت' }));
    await user.click(await screen.findByRole('option', { name: 'SRC' }));
    await user.click(screen.getByRole('combobox', { name: 'نوع العينة' }));
    await user.click(await screen.findByRole('option', { name: 'مكعب' }));
    await user.type(screen.getByLabelText('موعد الصب المطلوب'), '2027-01-02T08:30');
    await user.click(screen.getByLabelText('سجل تجريبي (أرقام تجريبية)'));
    await user.click(save);
    await waitFor(() => expect(api.called('POST /api/v1/concrete/pours/')).toHaveLength(1));
    const [call] = api.called('POST /api/v1/concrete/pours/');
    expect(call?.body).toMatchObject({
      customer: 3,
      project_text: 'برج تجريبي',
      pour_location: 'سقف أول',
      cement_type: 'SRC',
      shape: 'cube',
      is_trial: true,
    });
    expect((call?.body as { appointment: string }).appointment).toMatch(/^2027-01-0/);
    expect(call?.headers.get('Idempotency-Key')).toBeTruthy();
  });

  it('shows the server error when a pour cannot be saved', async () => {
    concreteApi(api);
    api.on('GET /api/v1/master/customers/', () =>
      json(200, {
        count: 1,
        next: null,
        previous: null,
        results: [{ id: 3, name: 'عميل تجريبي', code: 'C-0001' }],
      }),
    );
    api.on('POST /api/v1/concrete/pours/', () =>
      json(403, { code: 'permission_denied', detail: 'x' }),
    );
    goto('/concrete/new');
    renderApp(<App />);
    const user = userEvent.setup();
    await user.click(await screen.findByRole('combobox', { name: 'العميل' }));
    await user.click(await screen.findByRole('option', { name: 'عميل تجريبي (C-0001)' }));
    await user.click(screen.getByRole('button', { name: 'حفظ الطلب' }));
    expect(await screen.findByRole('alert')).toBeInTheDocument();
    expect(api.called('POST /api/v1/concrete/pours/')[0]?.body).toMatchObject({
      appointment: null,
      cement_type: 'OPC',
      shape: 'cylinder',
    });
  });

  it('records two batches and the site photos, then finishes the pour', async () => {
    concreteApi(api);
    api.on('GET /api/v1/concrete/pours/5/', () => json(200, pour({ state: 'distributed' })));
    api.on('POST /api/v1/concrete/pours/5/execute/', () => json(200, pour({ state: 'executed' })));
    goto('/concrete/5/execute');
    renderApp(<App />);
    const user = userEvent.setup();
    const finish = await screen.findByRole('button', { name: 'إنهاء الصب' });
    expect(finish).toBeDisabled();
    await user.type(screen.getByLabelText('رقم الخلاطة'), 'M-1');
    await user.type(screen.getByLabelText('الكمية م³'), '8');
    await user.click(screen.getByRole('button', { name: 'إضافة دفعة' }));
    const second = screen.getByRole('group', { name: 'الدفعة 2' });
    await user.type(within(second).getByLabelText('رقم الخلاطة'), 'M-2');
    await user.upload(screen.getByLabelText('صور الموقع'), [photo('a.png'), photo('b.png')]);
    expect(screen.getByText('صور مختارة: 2')).toBeInTheDocument();
    await user.click(finish);
    await waitFor(() =>
      expect(api.called('POST /api/v1/concrete/pours/5/execute/')).toHaveLength(1),
    );
    const [call] = api.called('POST /api/v1/concrete/pours/5/execute/');
    const body = call?.body as { loads: Record<string, string>[]; photos: string[] };
    expect(body.loads).toHaveLength(2);
    expect(body.loads[0]).toMatchObject({ mixer: 'M-1', qty: '8' });
    expect(body.loads[1]).toMatchObject({ mixer: 'M-2' });
    expect(body.photos).toEqual(['file-a.png', 'file-b.png']);
    expect(call?.headers.get('Idempotency-Key')).toBeTruthy();
  });

  it('shows why a pour could not be finished', async () => {
    concreteApi(api);
    api.on('GET /api/v1/concrete/pours/5/', () => json(200, pour({ state: 'distributed' })));
    api.on('POST /api/v1/concrete/pours/5/execute/', () =>
      json(409, { code: 'pour_wrong_state', detail: 'x' }),
    );
    goto('/concrete/5/execute');
    renderApp(<App />);
    const user = userEvent.setup();
    await user.upload(await screen.findByLabelText('صور الموقع'), photo());
    await user.click(screen.getByRole('button', { name: 'إنهاء الصب' }));
    expect(await screen.findByRole('alert')).toBeInTheDocument();
  });
});
