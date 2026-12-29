// «طلب دمك جديد» (old dmk new-request form): the template, the client (or a contract, whose
// requests are paid «ضمن العقد»), the place, the required compaction and the template's own
// fields (permit no. for companies; road, station and width for plans and roads).
import {
  Alert,
  Button,
  Checkbox,
  Group,
  SegmentedControl,
  Select,
  Stack,
  TextInput,
  Title,
} from '@mantine/core';
import { useMutation } from '@tanstack/react-query';
import { useState, type SyntheticEvent } from 'react';
import { useTranslation } from 'react-i18next';
import { Link, useNavigate } from 'react-router';

import {
  compactionCreate,
  useCompactionContractsList,
} from '@/api/generated/compaction/compaction';
import type { CompactionRequestCreateRequest, CompactionTemplateEnum } from '@/api/generated/model';
import adminClasses from '@/features/admin/admin.module.css';
import { RecordPicker, type PickedRecord } from '@/features/master/RecordPicker';
import { errorMessage, fieldErrors } from '@/i18n/errors';

import {
  COMPACTION_ROUTES,
  REQUIRED,
  requestPath,
  TEMPLATES,
  useRefreshCompaction,
} from './shared';

const TEXT_FIELDS = [
  'project_text',
  'address',
  'plot_number',
  'permit_no',
  'road_no',
  'road_len',
  'station',
  'road_width',
  'note',
] as const;
type TextField = (typeof TEXT_FIELDS)[number];

const TEMPLATE_FIELDS: Record<CompactionTemplateEnum, readonly TextField[]> = {
  general: [],
  company: ['permit_no'],
  plan: ['road_no', 'road_len', 'station', 'road_width'],
};

export function NewPage() {
  const { t } = useTranslation();
  const navigate = useNavigate();
  const refresh = useRefreshCompaction();
  const [template, setTemplate] = useState<CompactionTemplateEnum>('general');
  const [customer, setCustomer] = useState<PickedRecord | null>(null);
  const [contract, setContract] = useState<string | null>(null);
  const [required, setRequired] = useState('95');
  const [permit, setPermit] = useState(false);
  const [urgent, setUrgent] = useState(false);
  const [trial, setTrial] = useState(false);
  const [texts, setTexts] = useState<Record<TextField, string>>(
    () => Object.fromEntries(TEXT_FIELDS.map((name) => [name, ''])) as Record<TextField, string>,
  );
  const { data: contracts } = useCompactionContractsList();
  const label = (name: string) => t(`compaction.form.${name}`);

  const create = useMutation({
    mutationFn: () => {
      const body: CompactionRequestCreateRequest = {
        template,
        required: Number(required) as CompactionRequestCreateRequest['required'],
        permit,
        urgent,
        is_trial: trial,
        ...texts,
        ...(customer && { customer: customer.id }),
        ...(contract && { contract: Number(contract) }),
      };
      return compactionCreate(body);
    },
    onSuccess: async (row) => {
      await refresh();
      void navigate(requestPath(row.id));
    },
  });
  const errors = fieldErrors(create.error);
  const error = (name: string) => errors[name]?.join(' ');

  const submit = (event: SyntheticEvent) => {
    event.preventDefault();
    create.mutate();
  };

  const textInput = (name: TextField) => (
    <TextInput
      key={name}
      label={label(name)}
      value={texts[name]}
      error={error(name)}
      onChange={(event) => {
        const value = event.currentTarget.value;
        setTexts((old) => ({ ...old, [name]: value }));
      }}
    />
  );

  return (
    <div className={adminClasses.page}>
      <Title order={2}>{t('compaction.form.title')}</Title>
      <form onSubmit={submit} noValidate>
        <Stack maw={640} gap="md">
          <SegmentedControl
            aria-label={label('template')}
            value={template}
            onChange={(value) => setTemplate(value)}
            data={TEMPLATES.map((value) => ({ value, label: t(`compaction.templates.${value}`) }))}
          />
          <Select
            label={label('contract')}
            placeholder={label('noContract')}
            clearable
            value={contract}
            onChange={setContract}
            data={(contracts?.results ?? []).map((row) => ({
              value: String(row.id),
              label: `${row.number} — ${row.customer_name}`,
            }))}
            comboboxProps={{ hideDetached: false }}
          />
          {!contract && (
            <RecordPicker
              kind="customers"
              label={label('customer')}
              value={customer}
              onChange={setCustomer}
              error={error('customer')}
              required
            />
          )}
          {textInput('project_text')}
          {textInput('address')}
          {textInput('plot_number')}
          {TEMPLATE_FIELDS[template].map(textInput)}
          <Select
            label={label('required')}
            value={required}
            allowDeselect={false}
            onChange={(value) => setRequired(value ?? '95')}
            data={REQUIRED.map((value) => ({ value: String(value), label: `${String(value)}%` }))}
            comboboxProps={{ hideDetached: false }}
          />
          <Checkbox
            label={label('permit')}
            checked={permit}
            onChange={(event) => setPermit(event.currentTarget.checked)}
          />
          <Checkbox
            label={label('urgent')}
            checked={urgent}
            onChange={(event) => setUrgent(event.currentTarget.checked)}
          />
          <Checkbox
            label={label('trial')}
            checked={trial}
            onChange={(event) => setTrial(event.currentTarget.checked)}
          />
          {textInput('note')}
          {create.error && !Object.keys(errors).length ? (
            <Alert color="clay" variant="light" role="alert">
              {errorMessage(create.error)}
            </Alert>
          ) : null}
          <Group justify="flex-end">
            <Button component={Link} to={COMPACTION_ROUTES.list} variant="default" mih={44}>
              {t('common.cancel')}
            </Button>
            <Button type="submit" mih={44} loading={create.isPending}>
              {label('submit')}
            </Button>
          </Group>
        </Stack>
      </form>
    </div>
  );
}
