// «طلب استلام جديد» (old rcvNew): the summary comes from a soil project (looked up by its MG
// number), a past project, an external office's report (typed, with its file) or a manual
// MG entry. Typed summaries wait «بانتظار تأكيد الملخص» unless the distributor or a final
// approver types them. The soil project page opens this form with `?mg=…&kind=…`.
import {
  Alert,
  Button,
  Checkbox,
  FileInput,
  Group,
  SegmentedControl,
  Select,
  Text,
  TextInput,
  Textarea,
} from '@mantine/core';
import { useDebouncedValue } from '@mantine/hooks';
import { useMutation } from '@tanstack/react-query';
import { useState, type ReactNode } from 'react';
import { useTranslation } from 'react-i18next';
import { Link, useNavigate, useSearchParams } from 'react-router';

import type {
  BaseEnum,
  PastSummary,
  ReceiptCreateKindEnum,
  ReceiptCreateRequest,
  ReceiptPayStatusEnum,
  ReceiptSourceEnum,
  TitleEnum,
} from '@/api/generated/model';
import {
  receiptsCreate,
  receiptsSchedule,
  receiptsUpdate,
  useReceiptsLookup,
  useReceiptsPastList,
} from '@/api/generated/receipts/receipts';
import adminClasses from '@/features/admin/admin.module.css';
import { useCan } from '@/features/master/shared';
import { RecordPicker, type PickedRecord } from '@/features/master/RecordPicker';
import { IDEMPOTENCY_HEADER } from '@/features/offline/resendQueue';
import { errorMessage, fieldErrors } from '@/i18n/errors';
import { uploadFile } from '@/lib/upload';

import classes from './receipts.module.css';
import {
  BASES,
  FINAL,
  MANAGE,
  MONEY,
  n2,
  PAY,
  RECEIPT_ROUTES,
  receiptPath,
  REQUEST_KINDS,
  SOURCES,
  TITLES,
  toNumber,
  useRefreshReceipts,
} from './shared';

const TYPED_FIELDS = [
  'client_name',
  'phone',
  'plot_number',
  'plan',
  'district',
  'depth',
  'bearing',
] as const;
type Typed = Record<(typeof TYPED_FIELDS)[number] | 'mg' | 'report_ref' | 'office_name', string>;

const EMPTY: Typed = {
  mg: '',
  report_ref: '',
  office_name: '',
  client_name: '',
  phone: '',
  plot_number: '',
  plan: '',
  district: '',
  depth: '',
  bearing: '',
};

function isSource(value: string | null): value is ReceiptSourceEnum {
  return (SOURCES as readonly string[]).includes(value ?? '');
}

function isRequestKind(value: string | null): value is ReceiptCreateKindEnum {
  return (REQUEST_KINDS as readonly string[]).includes(value ?? '');
}

/** A number for the API's decimal fields; empty stays empty so the server says "required". */
function decimal(text: string): string | null {
  const value = toNumber(text);
  return value === null ? null : String(value);
}

function SummaryLine({
  depth,
  bearing,
  base,
}: {
  depth: string | null;
  bearing: string | null;
  base: BaseEnum | null | '';
}) {
  const { t } = useTranslation();
  return (
    <p className={classes.summary}>
      {t('receipts.summaryText', {
        depth: n2(depth),
        bearing: n2(bearing),
        base: base ? t(`receipts.bases.${base}`) : '—',
      })}
    </p>
  );
}

function Facts({ rows }: { rows: [string, ReactNode][] }) {
  return (
    <dl className={adminClasses.facts}>
      {rows
        .filter(([, value]) => Boolean(value))
        .map(([name, value]) => (
          <div key={name}>
            <dt>{name}</dt>
            <dd>
              <bdi>{value}</bdi>
            </dd>
          </div>
        ))}
    </dl>
  );
}

function PastChooser({
  value,
  onChange,
}: {
  value: PastSummary | null;
  onChange: (value: PastSummary | null) => void;
}) {
  const { t } = useTranslation();
  const [search, setSearch] = useState('');
  const [q] = useDebouncedValue(search.trim(), 250);
  const { data } = useReceiptsPastList(q ? { q } : {});
  const options = [...(data?.results ?? [])];
  if (value && !options.some((row) => row.id === value.id)) options.unshift(value);

  return (
    <Select
      label={t('receipts.form.pastPick')}
      placeholder={t('receipts.form.pastSearch')}
      nothingFoundMessage={t('receipts.form.pastNone')}
      searchable
      clearable
      aria-required
      searchValue={search}
      onSearchChange={setSearch}
      filter={({ options: all }) => all}
      data={options.map((row) => ({
        value: String(row.id),
        label: `${row.mg} — ${row.client_name}`,
      }))}
      value={value ? String(value.id) : null}
      onChange={(id) => onChange(options.find((row) => String(row.id) === id) ?? null)}
      comboboxProps={{ hideDetached: false }}
    />
  );
}

export function NewPage() {
  const { t } = useTranslation();
  const can = useCan();
  const navigate = useNavigate();
  const refresh = useRefreshReceipts();
  const [params] = useSearchParams();
  const asked = params.get('source');
  const [source, setSource] = useState<ReceiptSourceEnum>(isSource(asked) ? asked : 'project');
  const askedKind = params.get('kind');
  const [kind, setKind] = useState<ReceiptCreateKindEnum>(
    isRequestKind(askedKind) ? askedKind : 'level',
  );
  const [mg, setMg] = useState(params.get('mg') ?? '');
  const [looked, setLooked] = useState(params.get('mg') ?? '');
  const [past, setPast] = useState<PastSummary | null>(null);
  const [typed, setTyped] = useState<Typed>(EMPTY);
  const [base, setBase] = useState<BaseEnum>('soil');
  const [title, setTitle] = useState<string | null>(null);
  const [pay, setPay] = useState<ReceiptPayStatusEnum>('unpaid');
  const [note, setNote] = useState('');
  const [phone, setPhone] = useState('');
  const [urgent, setUrgent] = useState(false);
  const [trial, setTrial] = useState(false);
  const [customer, setCustomer] = useState<PickedRecord | null>(null);
  const [file, setFile] = useState<File | null>(null);
  const [key] = useState(() => crypto.randomUUID());
  const lookup = useReceiptsLookup(
    { mg: looked },
    { query: { enabled: source === 'project' && looked.trim() !== '', staleTime: 0 } },
  );
  const found = source === 'project' && looked.trim() !== '' ? lookup.data : undefined;
  const label = (name: string, options: Record<string, unknown> = {}) =>
    t(`receipts.form.${name}`, options);
  const typedSource = source === 'external' || source === 'manual';
  const confirmsOwn = can(MANAGE) || can(FINAL);

  const save = useMutation({
    mutationFn: async () => {
      const body: ReceiptCreateRequest = {
        summary_source: source,
        kind,
        note: note.trim(),
        is_trial: trial,
        ...(title && { title: Number(title) as TitleEnum }),
        ...(can(MONEY) && { pay_status: pay }),
      };
      if (source === 'project') {
        Object.assign(body, { soil_project: found?.soil_project ?? null, phone: phone.trim() });
      } else if (source === 'past') {
        Object.assign(body, { past_summary: past?.id ?? null, phone: phone.trim() });
      } else {
        Object.assign(body, {
          ...(source === 'manual' ? { mg: typed.mg.trim() } : {}),
          ...(source === 'external'
            ? { report_ref: typed.report_ref.trim(), office_name: typed.office_name.trim() }
            : {}),
          client_name: typed.client_name.trim(),
          phone: typed.phone.trim(),
          plot_number: typed.plot_number.trim(),
          plan: typed.plan.trim(),
          district: typed.district.trim(),
          depth: decimal(typed.depth),
          bearing: decimal(typed.bearing),
          base,
          customer: customer?.id ?? null,
        });
      }
      const receipt = await receiptsCreate(body, { headers: { [IDEMPOTENCY_HEADER]: key } });
      if (file) {
        const stored = await uploadFile(file, {
          kind: file.type === 'application/pdf' ? 'pdf' : 'image',
        });
        await receiptsUpdate(receipt.id, { external_file: stored });
      }
      if (urgent) await receiptsSchedule(receipt.id, { urgent: true });
      return receipt;
    },
    onSuccess: async (receipt) => {
      await refresh();
      void navigate(receiptPath(receipt.id), {
        state: { message: label('registered', { number: receipt.letter_number }) },
      });
    },
  });
  const errors = fieldErrors(save.error);
  const error = (name: string) => errors[name]?.join(' ');
  const shown = new Set([
    ...TYPED_FIELDS,
    'mg',
    'report_ref',
    'office_name',
    'base',
    'title',
    'note',
    'pay_status',
    'customer',
  ]);
  const elsewhere = Object.entries(errors)
    .filter(([name]) => !shown.has(name))
    .flatMap(([, list]) => list);
  const typedInput = (name: keyof Typed, required = false, ltr = false) => (
    <TextInput
      key={name}
      label={label(name)}
      aria-required={required || undefined}
      dir={ltr ? 'ltr' : undefined}
      inputMode={name === 'depth' || name === 'bearing' ? 'decimal' : undefined}
      value={typed[name]}
      error={error(name)}
      onChange={(event) => {
        const { value } = event.currentTarget;
        setTyped((old) => ({ ...old, [name]: value }));
      }}
    />
  );

  return (
    <div className={classes.page}>
      <Link to={RECEIPT_ROUTES.list} className={adminClasses.link}>
        {t('receipts.detail.back')}
      </Link>
      <form
        className={adminClasses.sheet}
        noValidate
        aria-labelledby="receipt-new"
        onSubmit={(event) => {
          event.preventDefault();
          if (!save.isPending) save.mutate();
        }}
      >
        <div className={adminClasses.section}>
          <h2 id="receipt-new" className={adminClasses.title}>
            {label('title')}
          </h2>
          {Boolean(save.error) && (elsewhere.length > 0 || Object.keys(errors).length === 0) && (
            <Alert color="clay" variant="light" mb="sm" role="alert">
              {elsewhere.length > 0 ? elsewhere.join(' ') : errorMessage(save.error)}
            </Alert>
          )}
          <Text fw={500} mb={4}>
            {label('source')}
          </Text>
          <SegmentedControl
            className={adminClasses.segments}
            aria-label={label('source')}
            value={source}
            onChange={(value) => {
              if (isSource(value)) setSource(value);
              save.reset();
            }}
            data={SOURCES.map((value) => ({ value, label: t(`receipts.sources.${value}`) }))}
          />
          <div className={adminClasses.grid}>
            <Select
              label={label('kind')}
              allowDeselect={false}
              value={kind}
              onChange={(value) => {
                if (isRequestKind(value)) setKind(value);
              }}
              data={REQUEST_KINDS.map((value) => ({
                value,
                label: t(`receipts.requestKinds.${value}`),
              }))}
              comboboxProps={{ hideDetached: false }}
            />
            <Select
              label={label('addressee')}
              placeholder={label('addresseeAuto')}
              clearable
              value={title}
              onChange={setTitle}
              error={error('title')}
              data={TITLES.map((value) => ({
                value: String(value),
                label: t(`receipts.titles.${String(value)}`),
              }))}
              comboboxProps={{ hideDetached: false }}
            />
          </div>
        </div>

        <div className={adminClasses.section}>
          <h3 className={adminClasses.heading}>{label('summary')}</h3>
          {source === 'project' && (
            <>
              <Group align="flex-end" gap="sm">
                <TextInput
                  label={label('mg')}
                  description={label('lookupHint')}
                  dir="ltr"
                  value={mg}
                  error={error('soil_project')}
                  onChange={(event) => setMg(event.currentTarget.value)}
                  onKeyDown={(event) => {
                    if (event.key === 'Enter') {
                      event.preventDefault();
                      setLooked(mg.trim());
                    }
                  }}
                />
                <Button
                  variant="default"
                  mih={44}
                  loading={lookup.isFetching}
                  onClick={() => setLooked(mg.trim())}
                >
                  {label('lookup')}
                </Button>
              </Group>
              {found && (
                <Alert
                  mt="sm"
                  variant="light"
                  color={found.found === 'project' ? 'green' : 'sand'}
                  role="status"
                >
                  {label(`found.${found.found}`, { mg: found.mg })}
                </Alert>
              )}
              {found?.found === 'past' && (
                <Button
                  variant="subtle"
                  mih={44}
                  mt="xs"
                  onClick={() => {
                    setSource('past');
                    if (found.past_summary !== null) {
                      setPast({
                        id: found.past_summary,
                        mg: found.mg,
                        client_name: found.client_name,
                        plot_number: found.plot_number,
                        plan: found.plan,
                        district: found.district,
                        depth: found.depth ?? '',
                        bearing: found.bearing ?? '',
                        base: found.base ?? 'soil',
                        updated_at: '',
                      });
                    }
                  }}
                >
                  {label('usePast')}
                </Button>
              )}
              {(found?.found === 'none' || found?.found === 'project_no_recommendations') && (
                <Button
                  variant="subtle"
                  mih={44}
                  mt="xs"
                  onClick={() => {
                    setSource('manual');
                    setTyped((old) => ({
                      ...old,
                      mg: found.mg,
                      client_name: found.client_name || old.client_name,
                      plot_number: found.plot_number || old.plot_number,
                      plan: found.plan || old.plan,
                      district: found.district || old.district,
                    }));
                  }}
                >
                  {label('useManual')}
                </Button>
              )}
              {found?.found === 'project' && (
                <>
                  <Facts
                    rows={[
                      [label('client_name'), found.client_name],
                      [label('plot_number'), found.plot_number],
                      [label('plan'), found.plan],
                      [label('district'), found.district],
                    ]}
                  />
                  <SummaryLine depth={found.depth} bearing={found.bearing} base={found.base} />
                </>
              )}
            </>
          )}
          {source === 'past' && (
            <>
              <PastChooser value={past} onChange={setPast} />
              {error('past_summary') && (
                <Text c="clay" size="sm">
                  {error('past_summary')}
                </Text>
              )}
              {past && (
                <>
                  <Facts
                    rows={[
                      [label('client_name'), past.client_name],
                      [label('plot_number'), past.plot_number ?? ''],
                      [label('plan'), past.plan ?? ''],
                      [label('district'), past.district ?? ''],
                    ]}
                  />
                  <SummaryLine depth={past.depth} bearing={past.bearing} base={past.base ?? ''} />
                </>
              )}
            </>
          )}
          {typedSource && (
            <>
              {!confirmsOwn && (
                <Alert color="sand" variant="light" mb="sm">
                  {label('typedNotice')}
                </Alert>
              )}
              <div className={adminClasses.grid}>
                {source === 'manual' && typedInput('mg', true, true)}
                {source === 'external' && typedInput('report_ref')}
                {source === 'external' && typedInput('office_name')}
                {typedInput('client_name', true)}
                {typedInput('phone', false, true)}
                {typedInput('plot_number', true, true)}
                {typedInput('plan', false, true)}
                {typedInput('district', true)}
                {typedInput('depth', true, true)}
                {typedInput('bearing', true, true)}
                <Select
                  label={label('base')}
                  allowDeselect={false}
                  value={base}
                  onChange={(value) => {
                    if (value === 'soil' || value === 'rock') setBase(value);
                  }}
                  data={BASES.map((value) => ({ value, label: t(`receipts.bases.${value}`) }))}
                  comboboxProps={{ hideDetached: false }}
                />
                <RecordPicker
                  kind="customers"
                  label={label('customer')}
                  value={customer}
                  onChange={setCustomer}
                  error={error('customer')}
                />
              </div>
              {source === 'external' && (
                <FileInput
                  mt="sm"
                  label={label('externalFile')}
                  accept="application/pdf,image/*"
                  clearable
                  value={file}
                  onChange={setFile}
                />
              )}
            </>
          )}
        </div>

        <div className={adminClasses.section}>
          <div className={adminClasses.grid}>
            {!typedSource && (
              <TextInput
                label={label('phone')}
                dir="ltr"
                value={phone}
                error={error('phone')}
                onChange={(event) => setPhone(event.currentTarget.value)}
              />
            )}
            {can(MONEY) && (
              <Select
                label={label('pay_status')}
                allowDeselect={false}
                value={pay}
                onChange={(value) => {
                  if (value) setPay(value);
                }}
                data={PAY.map((value) => ({ value, label: t(`receipts.pay.${value}`) }))}
                comboboxProps={{ hideDetached: false }}
              />
            )}
          </div>
          <Textarea
            mt="sm"
            label={label('note')}
            autosize
            minRows={2}
            value={note}
            error={error('note')}
            onChange={(event) => setNote(event.currentTarget.value)}
          />
          <Group mt="sm" gap="lg">
            {can(MANAGE) && (
              <Checkbox
                label={label('urgent')}
                checked={urgent}
                onChange={(event) => setUrgent(event.currentTarget.checked)}
              />
            )}
            <Checkbox
              label={label('is_trial')}
              checked={trial}
              onChange={(event) => setTrial(event.currentTarget.checked)}
            />
          </Group>
          <Group mt="md">
            <Button type="submit" mih={44} loading={save.isPending}>
              {label('submit')}
            </Button>
          </Group>
        </div>
      </form>
    </div>
  );
}
