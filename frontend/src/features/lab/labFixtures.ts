// Fake lab data for the Phase 5 screen tests. Demo values only («تجريبي»).
import { json, user, type FakeApi } from '@/test/fakeApi';

export const MANAGER = [
  'lab.access',
  'lab.alerts.view_all',
  'lab.tasks.assign',
  'lab.inbox.manage',
  'lab.settings.manage',
  'master.customer.create',
];

export const REGISTRAR = ['lab.access', 'lab.inbox.manage'];

export const PEOPLE = [
  { id: 1, display_name: 'مدير تجريبي' },
  { id: 2, display_name: 'مسجل تجريبي' },
];

export function task(overrides: Record<string, unknown> = {}) {
  return {
    id: 31,
    kind: 'manual',
    text: 'مراجعة طلب تجريبي',
    assignee: PEOPLE[1],
    audience: '',
    from_label: 'مدير تجريبي',
    due: '2026-12-30',
    overdue: false,
    link_type: '',
    link_id: '',
    stage: '',
    created_at: '2026-12-27T08:00:00+03:00',
    done_at: null,
    closed_automatically: false,
    ...overrides,
  };
}

export function alert(overrides: Record<string, unknown> = {}) {
  return {
    id: 41,
    department: 'soil',
    department_label: 'التربة',
    level: 'warn',
    text: 'عينة تجريبية تنتظر الفحص',
    link: '',
    since: '2026-12-28T07:00:00+03:00',
    red: false,
    ...overrides,
  };
}

export const EMPTY_SUGGESTION = {
  customer_name: '',
  mobile: '',
  city: '',
  district: '',
  plan: '',
  plot: '',
  service: '',
  notes: '',
};

export function inboxItem(overrides: Record<string, unknown> = {}) {
  return {
    id: 51,
    text: 'السلام عليكم، أبغى فحص تربة لأرض تجريبية في حي النرجس',
    sender_name: 'سالم التجريبي',
    sender_phone: '0551234567',
    status: 'new',
    suggestion: null,
    suggested_by_ai: false,
    customer: null,
    is_trial: false,
    created_at: '2026-12-28T09:00:00+03:00',
    created_by: PEOPLE[1],
    handled_at: null,
    handled_by: null,
    ...overrides,
  };
}

export function page<T>(results: T[]) {
  return { count: results.length, next: null, previous: null, results };
}

export const SETTINGS = [
  {
    key: 'stamp.size_pt',
    kind: 'int',
    group: 'stamp',
    default: 60,
    value: 60,
    minimum: 30,
    maximum: 150,
    choices: [],
  },
  {
    key: 'stamp.pages',
    kind: 'choice',
    group: 'stamp',
    default: 'first',
    value: 'first',
    minimum: null,
    maximum: null,
    choices: ['first', 'all'],
  },
  {
    key: 'letters.manager_title',
    kind: 'text',
    group: 'letters',
    default: 'مدير المختبر',
    value: 'مدير المختبر',
    minimum: null,
    maximum: null,
    choices: [],
  },
  {
    key: 'receipts.skip_friday',
    kind: 'bool',
    group: 'receipts',
    default: true,
    value: true,
    minimum: null,
    maximum: null,
    choices: [],
  },
  {
    key: 'receipts.tolerance_m',
    kind: 'decimal',
    group: 'receipts',
    default: 0.05,
    value: 0.05,
    minimum: 0,
    maximum: 1,
    choices: [],
  },
];

export const TEMPLATE = {
  id: 61,
  name: 'قالب هبوط تجريبي',
  notes: '',
  file_name: 'settlement.xlsx',
  size: 20480,
  kind: 'xlsx',
  created_at: '2026-12-27T10:00:00+03:00',
  created_by: PEOPLE[0],
};

/** Signed in to the lab section with these permissions, nothing in the lists yet. */
export function labApi(api: FakeApi, permissions: string[] = MANAGER): FakeApi {
  sessionStorage.setItem('mkcl.section', 'lab');
  api.signedIn(user({ id: 1, username: 'manager', display_name: 'مدير تجريبي', permissions }));
  api.on('GET /api/v1/lab/today/', () =>
    json(200, { alerts: [], my_tasks: [], team_tasks: null, cards: [] }),
  );
  api.on('GET /api/v1/lab/assignees/', () => json(200, PEOPLE));
  api.on('GET /api/v1/ai/status/', () => json(200, { configured: false }));
  return api;
}
