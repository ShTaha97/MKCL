// Phase 12 screens: the GeoSystem trial tools behind `lab.geo_tools.use`: the menu group, the
// USCS classifier, the sieve sheet with its PSD print page, and the boring log with its
// TEST BORING LOG print page. Data stays in this browser.
import { fireEvent, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

import App from '@/App';
import { setLanguage } from '@/i18n';
import { FakeApi, goto, json, user } from '@/test/fakeApi';
import { renderApp } from '@/test/render';

import { SIEVE_SET } from './sieve';
import { LOG_KEY, SIEVE_KEY } from './storage';

const HOLDER = ['lab.access', 'lab.geo_tools.use'];
const PASSING = [100, 100, 100, 100, 97, 85, 70, 55, 42, 30, 20, 12, 8];

let api: FakeApi;

function signIn(permissions: string[] = HOLDER) {
  sessionStorage.setItem('mkcl.section', 'lab');
  api.signedIn(user({ id: 1, username: 'geo', display_name: 'موظف تجريبي', permissions }));
}

beforeEach(() => {
  api = new FakeApi();
  api.install();
  api.on('GET /api/v1/lab/today/', () =>
    json(200, { alerts: [], my_tasks: [], team_tasks: null, cards: [] }),
  );
  api.on('GET /api/v1/ai/status/', () => json(200, { configured: true }));
});

afterEach(async () => {
  vi.unstubAllGlobals();
  sessionStorage.clear();
  localStorage.clear();
  await setLanguage('ar');
});

function open(path: string, permissions: string[] = HOLDER) {
  signIn(permissions);
  goto(path);
  renderApp(<App />);
}

describe('GeoSystem tools: access', () => {
  it('shows the trial group to a holder of the right', async () => {
    open('/');
    const group = await screen.findByRole('group', { name: 'أدوات GeoSystem (تجريبي)' });
    expect(within(group).getByRole('link', { name: 'تصنيف USCS' })).toHaveAttribute(
      'href',
      '/lab/geo/uscs',
    );
    expect(within(group).getByRole('link', { name: 'المناخل والتدرّج' })).toBeInTheDocument();
    expect(within(group).getByRole('link', { name: 'سجل الجسة' })).toBeInTheDocument();
  });

  it('hides the group and refuses the screens without it', async () => {
    open('/lab/geo/uscs', ['lab.access']);
    expect(await screen.findByText('ليست لديك صلاحية لفتح هذه الشاشة.')).toBeInTheDocument();
    expect(screen.queryByRole('group', { name: 'أدوات GeoSystem (تجريبي)' })).toBeNull();
    expect(screen.queryByLabelText('% المار من منخل #200 (0.075 مم)')).toBeNull();
  });
});

describe('USCS classifier', () => {
  it('asks for what is missing, then classifies as typed', async () => {
    open('/lab/geo/uscs');
    const result = await screen.findByRole('status');
    expect(result).toHaveTextContent('أدخل نسبة المار من منخل 200 على الأقل');

    fireEvent.change(screen.getByLabelText('% المار من منخل #200 (0.075 مم)'), {
      target: { value: '65' },
    });
    expect(result).toHaveTextContent('أدخل حدّي السيولة واللدونة (LL/PL) لتصنيف الناعم');

    fireEvent.change(screen.getByLabelText('% المار من منخل #4 (4.75 مم)'), {
      target: { value: '95' },
    });
    fireEvent.change(screen.getByLabelText('حد السيولة LL'), { target: { value: '45' } });
    fireEvent.change(screen.getByLabelText('حد اللدونة PL'), { target: { value: '20' } });
    expect(result).toHaveTextContent('CL');
    expect(result).toHaveTextContent('طين قليل اللدونة (طين هزيل) رملي');
    expect(result).toHaveTextContent('مؤشر اللدونة PI = 25');
    expect(result).toHaveTextContent('حصى 5% · رمل 30% · ناعم 65%');

    await userEvent.setup().click(screen.getByLabelText('تربة عضوية'));
    expect(result).toHaveTextContent('OL');
  });

  it('names the class in English', async () => {
    await setLanguage('en');
    open('/lab/geo/uscs');
    fireEvent.change(await screen.findByLabelText('% passing the #200 sieve (0.075 mm)'), {
      target: { value: '65' },
    });
    fireEvent.change(screen.getByLabelText('% passing the #4 sieve (4.75 mm)'), {
      target: { value: '95' },
    });
    fireEvent.change(screen.getByLabelText('Liquid limit LL'), { target: { value: '45' } });
    fireEvent.change(screen.getByLabelText('Plastic limit PL'), { target: { value: '20' } });
    expect(screen.getByRole('status')).toHaveTextContent('Sandy lean clay');
  });
});

describe('sieve sheet', () => {
  it('works out D10/D30/D60, Cu, Cc and the class, draws the curve, and keeps the sample', async () => {
    open('/lab/geo/sieve');
    await screen.findByLabelText('% المار من منخل #200');
    SIEVE_SET.forEach((sieve, index) => {
      fireEvent.change(screen.getByLabelText(`% المار من منخل ${sieve.label}`), {
        target: { value: String(PASSING[index]) },
      });
    });
    fireEvent.change(screen.getByLabelText('حد السيولة LL'), { target: { value: '30' } });
    fireEvent.change(screen.getByLabelText('حد اللدونة PL'), { target: { value: '22' } });

    expect(screen.getByText('25.16')).toBeInTheDocument();
    expect(screen.getByText('0.64')).toBeInTheDocument();
    expect(screen.getByText('0.106 mm')).toBeInTheDocument();
    expect(screen.getByText('30.0%')).toBeInTheDocument();
    expect(screen.getByText('SP-SC')).toBeInTheDocument();
    expect(screen.getByText(/رمل رديء التدرّج مع طين مع حصى/)).toBeInTheDocument();
    const chart = screen.getByRole('img', { name: 'منحنى توزيع الحبيبات' });
    expect(chart.querySelectorAll('circle')).toHaveLength(13);

    const stored = JSON.parse(localStorage.getItem(SIEVE_KEY) ?? '{}') as {
      items: { ll: string; pass: Record<string, string> }[];
    };
    expect(stored.items[0]?.ll).toBe('30');
    expect(stored.items[0]?.pass['0.075']).toBe('8');

    await userEvent.setup().click(screen.getByRole('button', { name: 'عيّنة جديدة' }));
    expect(screen.getByLabelText('المعرّف')).toHaveValue('S-2');
    expect(screen.getByLabelText('% المار من منخل #200')).toHaveValue('');
  });

  it('prints the PSD report of the open sample', async () => {
    localStorage.setItem(
      SIEVE_KEY,
      JSON.stringify({
        cur: 0,
        items: [
          {
            id: 'S-9',
            boring: 'B-1',
            depth: '1.5',
            snum: 'SS-1',
            ll: '30',
            pl: '22',
            pass: Object.fromEntries(
              SIEVE_SET.map(({ mm }, i) => [String(mm), String(PASSING[i])]),
            ),
          },
        ],
      }),
    );
    open('/lab/geo/sieve/print');
    const sheet = await screen.findByRole('region', { name: 'PSD report' });
    expect(
      within(sheet).getByRole('heading', { name: 'PARTICLE SIZE DISTRIBUTION REPORT' }),
    ).toBeInTheDocument();
    expect(within(sheet).getByText('ASTM D422 / D2487')).toBeInTheDocument();
    expect(within(sheet).getByText('S-9')).toBeInTheDocument();
    expect(within(sheet).getByText('8.0')).toBeInTheDocument();
    expect(
      within(sheet).getByText('SP-SC — Poorly graded sand with clay and gravel'),
    ).toBeInTheDocument();
    expect(within(sheet).getByRole('img', { name: 'Grain size distribution' })).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'طباعة / حفظ PDF' })).toBeEnabled();
  });
});

describe('boring log', () => {
  it('edits a boring, fills layers from the helpers and keeps them', async () => {
    open('/lab/geo/log');
    const u = userEvent.setup();
    fireEvent.change(await screen.findByLabelText('الموقع'), {
      target: { value: 'موقع تجريبي' },
    });
    fireEvent.change(screen.getByLabelText('الطبقة 1: العمق (م)'), { target: { value: '0' } });

    await u.click(screen.getByRole('button', { name: 'تدرّج / USCS للطبقة 1' }));
    const grain = await screen.findByRole('dialog', { name: 'التدرّج وتصنيف USCS' });
    const apply = within(grain).getByRole('button', { name: 'تطبيق على الطبقة' });
    expect(apply).toBeDisabled();
    fireEvent.change(within(grain).getByLabelText(/% المار من منخل #4/), {
      target: { value: '40' },
    });
    fireEvent.change(within(grain).getByLabelText(/% المار من منخل #200/), {
      target: { value: '3' },
    });
    fireEvent.change(within(grain).getByLabelText('معامل الانتظام Cu'), {
      target: { value: '5' },
    });
    fireEvent.change(within(grain).getByLabelText('معامل التقوّس Cc'), {
      target: { value: '2' },
    });
    expect(within(grain).getByRole('status')).toHaveTextContent('GW');
    await u.click(apply);
    await waitFor(() => expect(screen.queryByRole('dialog')).toBeNull());
    expect(screen.getByLabelText('الطبقة 1: USCS')).toHaveValue('GW');
    expect(screen.getByLabelText('الطبقة 1: الوصف')).toHaveValue('حصى جيد التدرّج مع رمل');

    await u.click(screen.getByRole('button', { name: 'إضافة طبقة' }));
    fireEvent.change(screen.getByLabelText('الطبقة 2: العمق (م)'), { target: { value: '1.5' } });
    await u.selectOptions(screen.getByLabelText('الطبقة 2: USCS'), 'CL');
    await u.click(screen.getByRole('button', { name: 'حدود أتربرغ للطبقة 2' }));
    const atterberg = await screen.findByRole('dialog', { name: 'حدود أتربرغ' });
    fireEvent.change(within(atterberg).getByLabelText(/حد السيولة LL/), {
      target: { value: '40' },
    });
    fireEvent.change(within(atterberg).getByLabelText(/حد اللدونة PL/), {
      target: { value: '22' },
    });
    await u.click(within(atterberg).getByRole('button', { name: 'تطبيق على الطبقة' }));
    await waitFor(() => expect(screen.queryByRole('dialog')).toBeNull());
    expect(screen.getByLabelText('الطبقة 2: LL %')).toHaveValue('40');
    expect(screen.getByLabelText('الطبقة 2: PI %')).toHaveValue('18.0');

    const stored = JSON.parse(localStorage.getItem(LOG_KEY) ?? '{}') as {
      items: { h: { location: string }; layers: { uscs: string }[] }[];
    };
    expect(stored.items[0]?.h.location).toBe('موقع تجريبي');
    expect(stored.items[0]?.layers.map((layer) => layer.uscs)).toEqual(['GW', 'CL']);

    await u.click(screen.getByRole('button', { name: 'جسة جديدة' }));
    expect(screen.getByLabelText('رقم الجسة')).toHaveValue('B-2');
  });

  it('prints every boring on its own TEST BORING LOG page', async () => {
    localStorage.setItem(
      LOG_KEY,
      JSON.stringify({
        cur: 0,
        items: [
          {
            h: { boring: 'B-1', location: 'Test site' },
            p: { project: 'TEST project' },
            layers: [
              { depth: '1.5', uscs: 'CL', desc: 'Lean clay', nval: '22', snum: 'SS-2', stype: 'S' },
              { depth: '0', uscs: 'GC', desc: 'Clayey gravel' },
            ],
          },
          { h: { boring: 'B-2' }, p: {}, layers: [] },
        ],
      }),
    );
    open('/lab/geo/log/print');
    const first = await screen.findByRole('region', { name: 'TEST BORING LOG B-1' });
    expect(within(first).getByText('BORING NO.: B-1')).toBeInTheDocument();
    expect(within(first).getByText('TEST project')).toBeInTheDocument();
    expect(within(first).getByText('PAGE 1 of 2')).toBeInTheDocument();
    // By depth: the gravel at 0 m comes first; the last layer ends 1.2 m below its top.
    const descriptions = within(first)
      .getAllByText(/Clayey gravel|Lean clay/)
      .map((node) => node.textContent);
    expect(descriptions).toEqual(['Clayey gravel', 'Lean clay']);
    expect(within(first).getByText('2.7')).toBeInTheDocument();
    expect(first.querySelector('[data-strata="gravel"]')).not.toBeNull();
    expect(first.querySelector('[data-strata="clay"]')).not.toBeNull();

    const second = screen.getByRole('region', { name: 'TEST BORING LOG B-2' });
    expect(within(second).getByText('PAGE 2 of 2')).toBeInTheDocument();
    expect(within(second).getByText('No layers')).toBeInTheDocument();
  });
});
