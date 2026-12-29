// «عينة جديدة» (old #sampnew + sampForm): pick the type, then the form with that type's
// default tests ticked. The server takes the code, request and report numbers.
import {
  Alert,
  Button,
  Checkbox,
  Group,
  SegmentedControl,
  Select,
  Stack,
  Text,
  TextInput,
  Title,
} from '@mantine/core';
import { useMutation } from '@tanstack/react-query';
import { useState } from 'react';
import { useTranslation } from 'react-i18next';
import { Link, useNavigate, useSearchParams } from 'react-router';

import type { SampleCreateRequest } from '@/api/generated/model';
import { samplesCreate, useSamplesCatalogue } from '@/api/generated/samples/samples';
import adminClasses from '@/features/admin/admin.module.css';
import { QueryPending } from '@/features/admin/QueryPending';
import { RecordPicker, type PickedRecord } from '@/features/master/RecordPicker';
import { useCan } from '@/features/master/shared';
import { IDEMPOTENCY_HEADER } from '@/features/offline/resendQueue';
import { errorMessage, fieldErrors } from '@/i18n/errors';

import classes from './samples.module.css';
import {
  isSampleType,
  MONEY,
  newSamplePath,
  PAY,
  SAMPLE_ROUTES,
  SAMPLE_TYPES,
  samplePath,
  useRefreshSamples,
  type SampleTypeKey,
} from './shared';

const TEXTS = ['project_text', 'material', 'quantity', 'location', 'transport', 'phone'] as const;
type TextName = (typeof TEXTS)[number];

export function NewPage() {
  const { t } = useTranslation();
  const [params] = useSearchParams();
  const type = params.get('type');
  const label = (name: string) => t(`samples.new.${name}`);
  return (
    <div className={classes.page}>
      <Link to={SAMPLE_ROUTES.list} className={adminClasses.link}>
        {t('samples.back')}
      </Link>
      {isSampleType(type) ? (
        <SampleForm key={type} type={type} />
      ) : (
        <>
          <Title order={2}>{label('chooseType')}</Title>
          <div className={classes.types}>
            {SAMPLE_TYPES.map((value) => (
              <Link key={value} to={newSamplePath(value)} className={classes.type}>
                <Text fw={700}>{t(`samples.types.${value}`)}</Text>
                <Text size="sm" c="dimmed">
                  {t(`samples.typeHints.${value}`)}
                </Text>
              </Link>
            ))}
          </div>
        </>
      )}
    </div>
  );
}

function SampleForm({ type }: { type: SampleTypeKey }) {
  const { t } = useTranslation();
  const can = useCan();
  const navigate = useNavigate();
  const refresh = useRefreshSamples();
  const catalogue = useSamplesCatalogue();
  const kind = catalogue.data?.types.find((item) => item.key === type);
  const [tests, setTests] = useState<string[] | null>(null);
  const [customer, setCustomer] = useState<PickedRecord | null>(null);
  const [texts, setTexts] = useState<Record<TextName, string>>({
    project_text: '',
    material: '',
    quantity: '1 عينة',
    location: '',
    transport: '',
    phone: '',
  });
  const [delivery, setDelivery] = useState<'sent' | 'taken'>('sent');
  const [sentBy, setSentBy] = useState<string | null>('owner');
  const [sampledBy, setSampledBy] = useState('');
  const [source, setSource] = useState<'excavated' | 'supplied'>('excavated');
  const [sampledAt, setSampledAt] = useState('');
  const [pay, setPay] = useState<string>('unpaid');
  const [trial, setTrial] = useState(false);
  const [key] = useState(() => crypto.randomUUID());
  const chosen = tests ?? kind?.default ?? [];
  const label = (name: string) => t(`samples.new.${name}`);

  const save = useMutation({
    mutationFn: () => {
      const body: SampleCreateRequest = {
        sample_type: type,
        customer: customer?.id ?? 0,
        tests: chosen,
        delivery,
        material_source: source,
        is_trial: trial,
        ...(delivery === 'sent' && sentBy ? { sent_by: sentBy as 'owner' | 'contractor' } : {}),
        ...(delivery === 'taken' ? { sampled_by: sampledBy.trim() } : {}),
        ...(sampledAt ? { sampled_at: new Date(sampledAt).toISOString() } : {}),
        ...(can(MONEY) ? { pay_status: pay as SampleCreateRequest['pay_status'] } : {}),
        ...Object.fromEntries(TEXTS.map((name) => [name, texts[name].trim()])),
      };
      return samplesCreate(body, { headers: { [IDEMPOTENCY_HEADER]: key } });
    },
    onSuccess: async (sample) => {
      await refresh();
      void navigate(samplePath(sample.id));
    },
  });
  const errors = fieldErrors(save.error);
  const error = (name: string) => errors[name]?.join(' ');
  const shown = new Set(['customer', 'tests', ...TEXTS]);
  const elsewhere = Object.entries(errors)
    .filter(([name]) => !shown.has(name))
    .flatMap(([, list]) => list);

  if (!catalogue.data) return <QueryPending error={catalogue.error} />;
  const names = new Map(catalogue.data.tests.map((item) => [item.key, item]));
  const offered = [...(kind?.default ?? []), ...(kind?.optional ?? [])];

  return (
    <form
      className={adminClasses.sheet}
      noValidate
      aria-labelledby="sample-new"
      onSubmit={(event) => {
        event.preventDefault();
        save.mutate();
      }}
    >
      <Stack p="lg" gap="md">
        <Title order={2} id="sample-new">
          {label('title')} — {t(`samples.types.${type}`)}
        </Title>
        <div className={classes.grid}>
          <RecordPicker
            kind="customers"
            label={label('customer')}
            value={customer}
            onChange={setCustomer}
            error={error('customer')}
            required
          />
          {TEXTS.map((name) => (
            <TextInput
              key={name}
              label={label(name)}
              dir={name === 'phone' ? 'ltr' : undefined}
              value={texts[name]}
              error={error(name)}
              onChange={(event) => {
                const { value } = event.currentTarget;
                setTexts((old) => ({ ...old, [name]: value }));
              }}
            />
          ))}
          <TextInput
            type="datetime-local"
            dir="ltr"
            label={label('sampled_at')}
            value={sampledAt}
            onChange={(event) => setSampledAt(event.currentTarget.value)}
          />
        </div>
        <Group gap="lg" align="flex-end">
          <Stack gap={4}>
            <Text size="sm" fw={500}>
              {label('material_source')}
            </Text>
            <SegmentedControl
              aria-label={label('material_source')}
              value={source}
              onChange={(value) => setSource(value === 'supplied' ? 'supplied' : 'excavated')}
              data={(['excavated', 'supplied'] as const).map((value) => ({
                value,
                label: t(`samples.sources.${value}`),
              }))}
            />
          </Stack>
          <Stack gap={4}>
            <Text size="sm" fw={500}>
              {label('delivery')}
            </Text>
            <SegmentedControl
              aria-label={label('delivery')}
              value={delivery}
              onChange={(value) => setDelivery(value === 'taken' ? 'taken' : 'sent')}
              data={(['sent', 'taken'] as const).map((value) => ({
                value,
                label: t(`samples.deliveries.${value}`),
              }))}
            />
          </Stack>
          {delivery === 'sent' ? (
            <Select
              label={label('sent_by')}
              value={sentBy}
              onChange={setSentBy}
              data={(['owner', 'contractor'] as const).map((value) => ({
                value,
                label: t(`samples.senders.${value}`),
              }))}
              comboboxProps={{ hideDetached: false }}
            />
          ) : (
            <TextInput
              label={label('sampled_by')}
              value={sampledBy}
              onChange={(event) => setSampledBy(event.currentTarget.value)}
            />
          )}
          {can(MONEY) && (
            <Select
              label={label('pay_status')}
              value={pay}
              onChange={(value) => setPay(value ?? 'unpaid')}
              data={PAY.map((value) => ({ value, label: t(`samples.pay.${value}`) }))}
              comboboxProps={{ hideDetached: false }}
            />
          )}
        </Group>
        <Checkbox.Group
          label={label('tests')}
          value={chosen}
          onChange={setTests}
          error={error('tests')}
        >
          <Stack gap={6} mt={6}>
            {offered.map((test) => (
              <Checkbox
                key={test}
                value={test}
                label={`${names.get(test)?.name ?? test} — ${names.get(test)?.standard ?? ''}`}
              />
            ))}
          </Stack>
        </Checkbox.Group>
        <Checkbox
          label={label('trial')}
          checked={trial}
          onChange={(event) => setTrial(event.currentTarget.checked)}
        />
        {(elsewhere.length > 0 || (save.error && Object.keys(errors).length === 0)) && (
          <Alert color="clay" variant="light">
            {elsewhere.length > 0 ? elsewhere.join(' ') : errorMessage(save.error)}
          </Alert>
        )}
        <Group>
          <Button type="submit" loading={save.isPending} mih={44}>
            {label('save')}
          </Button>
          <Button component={Link} to={SAMPLE_ROUTES.new} variant="subtle" mih={44}>
            {label('otherType')}
          </Button>
        </Group>
      </Stack>
    </form>
  );
}
