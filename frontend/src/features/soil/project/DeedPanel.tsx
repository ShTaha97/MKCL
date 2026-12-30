// The deed (P6-T03, D-011): upload it, let Claude read it (only with a key, D-124), then a
// person checks the fields and confirms them. Claude's reading is shown as a suggestion,
// clearly marked, and is never used until it is confirmed.
import {
  Alert,
  Anchor,
  Badge,
  Button,
  FileButton,
  Group,
  SimpleGrid,
  Text,
  TextInput,
} from '@mantine/core';
import { IconSparkles } from '@tabler/icons-react';
import { useMutation } from '@tanstack/react-query';
import { useState } from 'react';
import { useTranslation } from 'react-i18next';

import { useAiStatus } from '@/api/generated/ai/ai';
import type { SoilProjectDetail } from '@/api/generated/model';
import { soilDeedAttach, soilDeedConfirm, soilDeedRead } from '@/api/generated/soil/soil';
import adminClasses from '@/features/admin/admin.module.css';
import { useCan } from '@/features/master/shared';
import { errorMessage } from '@/i18n/errors';
import { formatDateTime } from '@/i18n/format';
import { uploadFile } from '@/lib/upload';

import classes from '../soil.module.css';

const DEED_FIELDS = [
  'deed_number',
  'deed_date',
  'owner',
  'city',
  'district',
  'plan',
  'plot',
  'block',
  'area',
  'notes',
] as const;
type DeedField = (typeof DEED_FIELDS)[number];
type DeedValues = Record<DeedField, string>;

const LTR: readonly DeedField[] = ['deed_number', 'deed_date', 'plan', 'plot', 'block', 'area'];

function values(source: unknown): DeedValues | null {
  if (typeof source !== 'object' || source === null) return null;
  const record = source as Record<string, unknown>;
  if (!DEED_FIELDS.some((name) => typeof record[name] === 'string' && record[name] !== '')) {
    return null;
  }
  return Object.fromEntries(
    DEED_FIELDS.map((name) => [name, typeof record[name] === 'string' ? record[name] : '']),
  ) as DeedValues;
}

function empty(): DeedValues {
  return Object.fromEntries(DEED_FIELDS.map((name) => [name, ''])) as DeedValues;
}

interface DeedPanelProps {
  project: SoilProjectDetail;
  onChanged: (message: string) => void;
}

export function DeedPanel({ project, onChanged }: DeedPanelProps) {
  const { t } = useTranslation();
  const can = useCan();
  const { data: ai } = useAiStatus({ query: { staleTime: 60_000 } });
  const reading = values(project.deed_reading);
  const confirmed = values(project.deed_confirmed);
  const [form, setForm] = useState<DeedValues>(() => confirmed ?? reading ?? empty());
  // A new reading from Claude replaces what is in the form.
  const [shown, setShown] = useState(project.deed_reading);
  if (shown !== project.deed_reading) {
    setShown(project.deed_reading);
    if (reading) setForm(reading);
  }
  const mayEdit = can('lab.soil.register');
  const label = (name: string) => t(`soil.deed.${name}`);

  const attach = useMutation({
    mutationFn: async (file: File) => {
      const kind = file.type === 'application/pdf' ? 'pdf' : 'image';
      const id = await uploadFile(file, { kind });
      return soilDeedAttach(project.id, { file: id });
    },
    onSuccess: () => onChanged(label('attached')),
  });
  const read = useMutation({
    mutationFn: () => soilDeedRead(project.id),
    onSuccess: () => onChanged(label('readDone')),
  });
  const confirm = useMutation({
    mutationFn: () => soilDeedConfirm(project.id, { values: form }),
    onSuccess: () => onChanged(label('confirmedMessage')),
  });
  const failed = attach.error ?? read.error ?? confirm.error;
  const hasDeed = Boolean(project.deed_file);

  return (
    <section className={adminClasses.section} aria-labelledby="soil-deed">
      <h3 id="soil-deed" className={adminClasses.heading}>
        {label('title')}
      </h3>
      {hasDeed ? (
        <Group gap="sm">
          <Anchor href={`/api/v1/soil/projects/${String(project.id)}/deed/`} target="_blank">
            {label('open')}
          </Anchor>
          {project.deed_confirmed_at && confirmed && (
            <Badge color="green" variant="light" tt="none">
              {t('soil.deed.confirmedOn', {
                date: formatDateTime(new Date(project.deed_confirmed_at)),
              })}
            </Badge>
          )}
        </Group>
      ) : (
        <Text c="dimmed">{label('none')}</Text>
      )}
      {mayEdit && (
        <Group gap="sm" mt="sm">
          <FileButton
            accept="application/pdf,.pdf,image/jpeg,image/png"
            onChange={(file) => file && attach.mutate(file)}
          >
            {(props) => (
              <Button {...props} variant="default" mih={44} loading={attach.isPending}>
                {hasDeed ? label('replace') : label('upload')}
              </Button>
            )}
          </FileButton>
          {hasDeed && ai?.configured && (
            <Button
              variant="light"
              mih={44}
              leftSection={<IconSparkles size={18} aria-hidden="true" />}
              loading={read.isPending}
              onClick={() => read.mutate()}
            >
              {label('read')}
            </Button>
          )}
        </Group>
      )}
      {failed ? (
        <Alert color="clay" variant="light" mt="sm">
          {errorMessage(failed)}
        </Alert>
      ) : null}
      {hasDeed && (reading || confirmed || mayEdit) && (
        <div className={classes.deed} data-ai={reading && !confirmed ? true : undefined}>
          {reading && (
            <Group gap="xs" mb="xs">
              <Badge
                color="oxford"
                variant="light"
                tt="none"
                leftSection={<IconSparkles size={14} aria-hidden="true" />}
              >
                {label('aiBadge')}
              </Badge>
              <Text size="sm" c="dimmed">
                {label('aiNote')}
              </Text>
            </Group>
          )}
          <SimpleGrid cols={{ base: 1, sm: 2, lg: 3 }} spacing="sm">
            {DEED_FIELDS.map((name) => (
              <TextInput
                key={name}
                label={t(`soil.deed.fields.${name}`)}
                dir={LTR.includes(name) ? 'ltr' : undefined}
                autoComplete="off"
                readOnly={!mayEdit}
                value={form[name]}
                onChange={(event) => {
                  const { value } = event.currentTarget;
                  setForm((old) => ({ ...old, [name]: value }));
                }}
              />
            ))}
          </SimpleGrid>
          {mayEdit && (
            <Button mt="sm" mih={44} loading={confirm.isPending} onClick={() => confirm.mutate()}>
              {label('confirm')}
            </Button>
          )}
        </div>
      )}
    </section>
  );
}
