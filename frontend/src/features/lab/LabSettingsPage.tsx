// Lab settings (P5-T05): the lab stamp (spec §14: 60 pt, first page, bottom-left), letters
// and level-receipt rules (P8 uses them), plus uploaded templates (Excel or PDF, ≤ 20 MB).
import {
  Alert,
  Button,
  FileButton,
  Group,
  NumberInput,
  Select,
  Switch,
  Table,
  Text,
  TextInput,
} from '@mantine/core';
import { useMutation } from '@tanstack/react-query';
import { useState } from 'react';
import { useTranslation } from 'react-i18next';

import {
  labTemplatesCreate,
  useLabSettingsRetrieve,
  useLabSettingsUpdate,
  useLabTemplatesDestroy,
  useLabTemplatesList,
} from '@/api/generated/lab/lab';
import type { SettingSpec } from '@/api/generated/model';
import adminClasses from '@/features/admin/admin.module.css';
import { QueryPending } from '@/features/admin/QueryPending';
import { useCan } from '@/features/master/shared';
import { errorMessage, fieldErrors } from '@/i18n/errors';
import { formatDateTime, formatNumber } from '@/i18n/format';
import { uploadFile } from '@/lib/upload';

import classes from './lab.module.css';
import { useRefreshLab } from './shared';

const GROUPS = ['stamp', 'letters', 'receipts'] as const;
type Value = string | number | boolean;

function SettingInput({
  spec,
  value,
  disabled,
  error,
  onChange,
}: {
  spec: SettingSpec;
  value: Value;
  disabled: boolean;
  error: string | undefined;
  onChange: (value: Value) => void;
}) {
  const { t } = useTranslation();
  const label = t(`lab.settings.keys.${spec.key}`);
  if (spec.kind === 'bool') {
    return (
      <Switch
        label={label}
        checked={value === true}
        disabled={disabled}
        error={error}
        onChange={(event) => onChange(event.currentTarget.checked)}
      />
    );
  }
  if (spec.kind === 'choice') {
    return (
      <Select
        label={label}
        disabled={disabled}
        allowDeselect={false}
        // The box never scrolls away from its list; detection only hides it in tests.
        comboboxProps={{ hideDetached: false }}
        data={spec.choices.map((choice) => ({
          value: choice,
          label: t(`lab.settings.choices.${choice}`),
        }))}
        value={String(value)}
        error={error}
        onChange={(next) => onChange(next ?? String(value))}
      />
    );
  }
  if (spec.kind === 'text') {
    return (
      <TextInput
        label={label}
        disabled={disabled}
        value={String(value)}
        error={error}
        onChange={(event) => onChange(event.currentTarget.value)}
      />
    );
  }
  return (
    <NumberInput
      label={label}
      disabled={disabled}
      dir="ltr"
      min={spec.minimum ?? undefined}
      max={spec.maximum ?? undefined}
      step={spec.kind === 'int' ? 1 : 0.01}
      decimalScale={spec.kind === 'int' ? 0 : 3}
      value={Number(value)}
      error={error}
      onChange={(next) => onChange(typeof next === 'number' ? next : Number(next))}
    />
  );
}

function SettingsForm({ specs }: { specs: SettingSpec[] }) {
  const { t } = useTranslation();
  const can = useCan();
  const editable = can('lab.settings.manage');
  const refresh = useRefreshLab();
  const [values, setValues] = useState<Record<string, Value>>(() =>
    Object.fromEntries(specs.map((spec) => [spec.key, spec.value as Value])),
  );
  const [message, setMessage] = useState('');
  const update = useLabSettingsUpdate({
    mutation: {
      onSuccess: async () => {
        await refresh();
        setMessage(t('lab.settings.saved'));
      },
    },
  });
  const errors = fieldErrors(update.error);
  const changed = Object.fromEntries(
    specs
      .filter((spec) => values[spec.key] !== spec.value)
      .map((spec) => [spec.key, values[spec.key]]),
  );

  return (
    <form
      className={adminClasses.sheet}
      onSubmit={(event) => {
        event.preventDefault();
        setMessage('');
        update.mutate({ data: { values: changed } });
      }}
    >
      {GROUPS.map((group) => (
        <fieldset
          key={group}
          className={`${adminClasses.section ?? ''} ${adminClasses.fieldset ?? ''}`}
        >
          <legend>{t(`lab.settings.groups.${group}`)}</legend>
          <div className={classes.fields}>
            {specs
              .filter((spec) => spec.group === group)
              .map((spec) => (
                <SettingInput
                  key={spec.key}
                  spec={spec}
                  value={values[spec.key] ?? ''}
                  disabled={!editable}
                  error={errors[spec.key]?.join(' ')}
                  onChange={(value) => setValues((current) => ({ ...current, [spec.key]: value }))}
                />
              ))}
          </div>
        </fieldset>
      ))}
      {editable && (
        <div className={adminClasses.section}>
          {update.error && Object.keys(errors).length === 0 ? (
            <Alert color="clay" variant="light" mb="sm">
              {errorMessage(update.error)}
            </Alert>
          ) : null}
          <Group>
            <Button
              type="submit"
              mih={44}
              loading={update.isPending}
              disabled={Object.keys(changed).length === 0}
            >
              {t('lab.settings.save')}
            </Button>
            <Text role="status" size="sm" c="green">
              {message}
            </Text>
          </Group>
        </div>
      )}
    </form>
  );
}

function Templates() {
  const { t } = useTranslation();
  const refresh = useRefreshLab();
  const { data, error } = useLabTemplatesList({ query: { staleTime: 0 } });
  const [name, setName] = useState('');
  const [progress, setProgress] = useState<[number, number] | null>(null);
  const [message, setMessage] = useState('');
  const add = useMutation({
    mutationFn: async (file: File) => {
      const kind = file.name.toLowerCase().endsWith('.pdf') ? 'pdf' : 'xlsx';
      const id = await uploadFile(file, {
        kind,
        onProgress: (sent, total) => setProgress([sent, total]),
      });
      return labTemplatesCreate({ name: name.trim() || file.name, file: id });
    },
    onSettled: () => setProgress(null),
    onSuccess: async () => {
      setName('');
      await refresh();
      setMessage(t('lab.templates.added'));
    },
  });
  const remove = useLabTemplatesDestroy({
    mutation: {
      onSuccess: async () => {
        await refresh();
        setMessage(t('lab.templates.deleted'));
      },
    },
  });
  const label = (key: string) => t(`lab.templates.${key}`);

  return (
    <section className={adminClasses.sheet} aria-label={label('title')}>
      <div className={adminClasses.section}>
        <h2 className={classes.panelTitle}>{label('title')}</h2>
        <Text size="sm" c="dimmed" mb="sm">
          {label('intro')}
        </Text>
        <Group align="flex-end">
          <TextInput
            label={label('name')}
            autoComplete="off"
            value={name}
            onChange={(event) => setName(event.currentTarget.value)}
          />
          <FileButton
            accept=".xlsx,.pdf,application/pdf,application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
            onChange={(file) => file && add.mutate(file)}
          >
            {(props) => (
              <Button {...props} mih={44} loading={add.isPending}>
                {label('upload')}
              </Button>
            )}
          </FileButton>
        </Group>
        <Text role="status" size="sm" c={add.error || remove.error ? 'clay' : 'green'} mt="xs">
          {add.error || remove.error
            ? errorMessage(add.error ?? remove.error)
            : progress
              ? t('lab.templates.progress', { sent: progress[0], total: progress[1] })
              : message}
        </Text>
      </div>
      {!data ? (
        <div className={adminClasses.section}>
          <QueryPending error={error} />
        </div>
      ) : data.length === 0 ? (
        <Text c="dimmed" p="md">
          {label('empty')}
        </Text>
      ) : (
        <Table className={adminClasses.table}>
          <Table.Thead>
            <Table.Tr>
              {['name', 'file', 'size', 'added', 'actions'].map((key) => (
                <Table.Th key={key}>{label(`columns.${key}`)}</Table.Th>
              ))}
            </Table.Tr>
          </Table.Thead>
          <Table.Tbody>
            {data.map((template) => (
              <Table.Tr key={template.id}>
                <Table.Td data-label={label('columns.name')}>
                  <bdi>{template.name}</bdi>
                </Table.Td>
                <Table.Td data-label={label('columns.file')}>
                  <a href={`/api/v1/lab/templates/${String(template.id)}/download/`}>
                    <bdi>{template.file_name}</bdi>
                  </a>
                </Table.Td>
                <Table.Td data-label={label('columns.size')} className="num">
                  {formatNumber(Math.ceil(template.size / 1024))} KB
                </Table.Td>
                <Table.Td data-label={label('columns.added')}>
                  {formatDateTime(new Date(template.created_at ?? ''))}
                </Table.Td>
                <Table.Td data-label={label('columns.actions')}>
                  <Button
                    variant="subtle"
                    color="clay"
                    mih={44}
                    loading={remove.isPending}
                    onClick={() => remove.mutate({ id: template.id })}
                  >
                    {label('delete')}
                  </Button>
                </Table.Td>
              </Table.Tr>
            ))}
          </Table.Tbody>
        </Table>
      )}
    </section>
  );
}

export function LabSettingsPage() {
  const { t } = useTranslation();
  const can = useCan();
  const { data, error } = useLabSettingsRetrieve({ query: { staleTime: 0 } });

  return (
    <div className={adminClasses.page}>
      <Text c="dimmed">{t('lab.settings.intro')}</Text>
      {data ? <SettingsForm specs={data} /> : <QueryPending error={error} />}
      {can('lab.settings.manage') && <Templates />}
    </div>
  );
}
