// «اعتماد اللوج والتوصيات» (5→6, D-139 #8): founding depth D, bearing q, engineered fill and
// gravel (cm), water depth (prefilled from the driller) and the base, with the excavation and
// the water below founding worked out as they are typed. The 6 checks are all required. The
// engineer's pasted WhatsApp message is read by text rules (no AI) and fills the form; what
// it filled is marked as read from the message until someone changes it.
import {
  Alert,
  Badge,
  Button,
  Group,
  SegmentedControl,
  Text,
  TextInput,
  Textarea,
} from '@mantine/core';
import { useMutation } from '@tanstack/react-query';
import { useState } from 'react';
import { useTranslation } from 'react-i18next';

import type { BaseEnum, SoilDescription, SoilProjectDetail } from '@/api/generated/model';
import { soilLogApprove, soilParseMessage } from '@/api/generated/soil/soil';
import { FormDialog } from '@/features/master/FormDialog';
import { errorMessage, fieldErrors } from '@/i18n/errors';

import { toNumber } from '../shared';
import { Checklist } from './Checklist';
import classes from './office.module.css';
import { decimal, excavationOf, waterBelowOf } from './officeShared';

type ValueName = 'depth' | 'bearing' | 'fill_cm' | 'gravel_cm' | 'water_depth';
const VALUES: ValueName[] = ['depth', 'bearing', 'fill_cm', 'gravel_cm', 'water_depth'];

interface Values {
  depth: string;
  bearing: string;
  fill_cm: string;
  gravel_cm: string;
  water_depth: string;
}

export function LogApproveDialog({
  project,
  description,
  onDone,
  onClose,
}: {
  project: SoilProjectDetail;
  description: SoilDescription;
  onDone: () => void;
  onClose: () => void;
}) {
  const { t } = useTranslation();
  const label = (name: string, options: Record<string, unknown> = {}) =>
    t(`soil.approve.${name}`, options);
  const [values, setValues] = useState<Values>({
    depth: '',
    bearing: '',
    fill_cm: '0',
    gravel_cm: '0',
    water_depth: description.water?.depth ?? '',
  });
  const [base, setBase] = useState<BaseEnum>('soil');
  const [note, setNote] = useState('');
  const [checks, setChecks] = useState<boolean[]>([]);
  const [message, setMessage] = useState('');
  const [parsed, setParsed] = useState<Set<string>>(new Set());
  const [readNothing, setReadNothing] = useState(false);

  const set = (name: ValueName, value: string) => {
    setValues((current) => ({ ...current, [name]: value }));
    setParsed((current) => {
      const next = new Set(current);
      next.delete(name);
      return next;
    });
  };

  const read = useMutation({
    mutationFn: () => soilParseMessage(project.id, { message: message.trim() }),
    onSuccess: (found) => {
      const filled = new Set<string>();
      const next = { ...values };
      if (found.depth !== undefined) {
        next.depth = String(found.depth);
        filled.add('depth');
      }
      if (found.bearing !== undefined) {
        next.bearing = String(found.bearing);
        filled.add('bearing');
      }
      if (found.water_depth !== undefined) {
        next.water_depth = String(found.water_depth);
        filled.add('water_depth');
      }
      if (found.kind === 'rock') {
        setBase('rock');
        filled.add('base');
      }
      setValues(next);
      setParsed(filled);
      setReadNothing(filled.size === 0);
    },
  });

  const approve = useMutation({
    mutationFn: () =>
      soilLogApprove(project.id, {
        depth: decimal(values.depth) ?? values.depth.trim(),
        bearing: decimal(values.bearing) ?? values.bearing.trim(),
        fill_cm: decimal(values.fill_cm) ?? '0',
        gravel_cm: decimal(values.gravel_cm) ?? '0',
        water_depth: decimal(values.water_depth),
        base,
        note: note.trim(),
        checks: description.log_checks.map((_, index) => checks[index] ?? false),
        engineer_message: message.trim(),
        expected: 5,
      }),
    onSuccess: () => {
      onDone();
      onClose();
    },
  });
  const errors = fieldErrors(approve.error);
  const excavation = excavationOf(values.depth, values.fill_cm, values.gravel_cm);
  const below = waterBelowOf(values.water_depth, values.depth);
  const water = toNumber(values.water_depth);
  const depth = toNumber(values.depth);
  const above = water !== null && depth !== null && water < depth;
  const mark = (name: string) =>
    parsed.has(name) ? (
      <Badge size="sm" variant="outline" color="oxford" tt="none">
        {label('fromMessage')}
      </Badge>
    ) : undefined;

  return (
    <FormDialog
      title={label('title', { mg: project.mg })}
      submitLabel={label('submit')}
      pending={approve.isPending}
      error={approve.error}
      fields={[...VALUES, 'base', 'note', 'checks', 'engineer_message']}
      onSubmit={() => approve.mutate()}
      onClose={onClose}
    >
      <div className={classes.parsed}>
        <Textarea
          label={label('message')}
          description={label('messageHint')}
          autosize
          minRows={2}
          maxLength={4000}
          value={message}
          error={errors.engineer_message?.join(' ')}
          onChange={(event) => setMessage(event.currentTarget.value)}
        />
        <Group mt="xs" gap="sm">
          <Button
            mih={44}
            variant="light"
            disabled={message.trim() === ''}
            loading={read.isPending}
            onClick={() => read.mutate()}
          >
            {label('read')}
          </Button>
          {parsed.size > 0 && (
            <Text size="sm" role="status">
              {label('readDone', { count: parsed.size })}
            </Text>
          )}
          {readNothing && (
            <Text size="sm" role="status" c="dimmed">
              {label('readNothing')}
            </Text>
          )}
        </Group>
        {read.error ? (
          <Alert color="clay" variant="light" mt="xs">
            {errorMessage(read.error)}
          </Alert>
        ) : null}
      </div>
      {VALUES.map((name) => (
        <TextInput
          key={name}
          label={label(name)}
          description={name === 'water_depth' ? waterHint(description, label) : undefined}
          rightSectionWidth={parsed.has(name) ? 110 : undefined}
          rightSection={mark(name)}
          dir="ltr"
          inputMode="decimal"
          autoComplete="off"
          aria-required={name === 'depth' || name === 'bearing' || undefined}
          value={values[name]}
          error={errors[name]?.join(' ')}
          onChange={(event) => set(name, event.currentTarget.value)}
        />
      ))}
      <div>
        <Group gap="xs" mb={4}>
          <Text size="sm" fw={500}>
            {label('base')}
          </Text>
          {mark('base')}
        </Group>
        <SegmentedControl
          fullWidth
          value={base}
          onChange={(value) => {
            setBase(value);
            setParsed((current) => {
              const next = new Set(current);
              next.delete('base');
              return next;
            });
          }}
          data={[
            { value: 'soil', label: label('soil') },
            { value: 'rock', label: label('rock') },
          ]}
        />
      </div>
      <div className={classes.live} aria-live="polite">
        <Text size="sm">
          {label('excavation')}:{' '}
          <bdi dir="ltr" className="num">
            {excavation === null ? '—' : `${String(excavation)} m`}
          </bdi>
        </Text>
        <Text size="sm">
          {label('waterBelow')}:{' '}
          <bdi dir="ltr" className="num">
            {below === null ? label('noWater') : `${String(below)} m`}
          </bdi>
        </Text>
        {above && (
          <Text size="sm" c="clay">
            {label('waterAbove')}
          </Text>
        )}
      </div>
      <Textarea
        label={label('note')}
        autosize
        minRows={1}
        maxLength={500}
        value={note}
        error={errors.note?.join(' ')}
        onChange={(event) => setNote(event.currentTarget.value)}
      />
      <Checklist
        legend={label('checks')}
        items={description.log_checks}
        checked={checks}
        onChange={setChecks}
        error={errors.checks?.join(' ')}
      />
    </FormDialog>
  );
}

function waterHint(
  description: SoilDescription,
  label: (name: string, options?: Record<string, unknown>) => string,
): string {
  const water = description.water;
  return water
    ? label('waterFrom', { where: water.measured_in, depth: water.depth })
    : label('waterNone');
}
