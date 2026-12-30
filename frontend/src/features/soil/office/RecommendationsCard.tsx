// «ملخص التوصيات» (D-139 #7): the summary the log approval wrote, its values, and every
// change with its reason. Description and review staff, final approvers and the lab manager
// may change it, each time with a reason, until the final approval freezes it.
import { Badge, SegmentedControl, Text, TextInput, Textarea } from '@mantine/core';
import { Button } from '@mantine/core';
import { useMutation } from '@tanstack/react-query';
import { useState } from 'react';
import { useTranslation } from 'react-i18next';

import type { BaseEnum, SoilProjectDetail, SoilRecommendations } from '@/api/generated/model';
import { soilRecommendationsEdit } from '@/api/generated/soil/soil';
import adminClasses from '@/features/admin/admin.module.css';
import { FormDialog } from '@/features/master/FormDialog';
import { Facts } from '@/features/master/Detail';
import { useCan } from '@/features/master/shared';
import { fieldErrors } from '@/i18n/errors';
import { formatDateTime } from '@/i18n/format';

import { useRefreshSoil } from '../shared';
import classes from './office.module.css';
import { decimal } from './officeShared';

const EDITORS = [
  'lab.soil.describe',
  'lab.soil.review',
  'lab.final_approve',
  'lab.alerts.view_all',
];
type ValueName = 'depth' | 'bearing' | 'fill_cm' | 'gravel_cm' | 'water_depth';
const VALUES: ValueName[] = ['depth', 'bearing', 'fill_cm', 'gravel_cm', 'water_depth'];

function EditDialog({
  project,
  recs,
  onDone,
  onClose,
}: {
  project: number;
  recs: SoilRecommendations;
  onDone: () => void;
  onClose: () => void;
}) {
  const { t } = useTranslation();
  const label = (name: string) => t(`soil.approve.${name}`);
  const [values, setValues] = useState<Record<ValueName, string>>({
    depth: recs.depth,
    bearing: recs.bearing,
    fill_cm: recs.fill_cm,
    gravel_cm: recs.gravel_cm,
    water_depth: recs.water_depth ?? '',
  });
  const [base, setBase] = useState<BaseEnum>(recs.base);
  const [note, setNote] = useState(recs.note);
  const [reason, setReason] = useState('');
  const action = useMutation({
    mutationFn: () =>
      soilRecommendationsEdit(project, {
        depth: decimal(values.depth) ?? values.depth,
        bearing: decimal(values.bearing) ?? values.bearing,
        fill_cm: decimal(values.fill_cm) ?? '0',
        gravel_cm: decimal(values.gravel_cm) ?? '0',
        water_depth: decimal(values.water_depth),
        base,
        note: note.trim(),
        reason: reason.trim(),
      }),
    onSuccess: () => {
      onDone();
      onClose();
    },
  });
  const errors = fieldErrors(action.error);

  return (
    <FormDialog
      title={t('soil.recs.edit')}
      submitLabel={t('soil.recs.editSubmit')}
      pending={action.isPending}
      error={action.error}
      fields={[...VALUES, 'base', 'note', 'reason']}
      onSubmit={() => action.mutate()}
      onClose={onClose}
    >
      {VALUES.map((name) => (
        <TextInput
          key={name}
          label={label(name)}
          dir="ltr"
          inputMode="decimal"
          autoComplete="off"
          value={values[name]}
          error={errors[name]?.join(' ')}
          onChange={(event) => {
            const value = event.currentTarget.value;
            setValues((current) => ({ ...current, [name]: value }));
          }}
        />
      ))}
      <SegmentedControl
        fullWidth
        aria-label={label('base')}
        value={base}
        onChange={(value) => setBase(value)}
        data={[
          { value: 'soil', label: label('soil') },
          { value: 'rock', label: label('rock') },
        ]}
      />
      <Textarea
        label={label('note')}
        autosize
        minRows={1}
        maxLength={500}
        value={note}
        onChange={(event) => setNote(event.currentTarget.value)}
      />
      <Textarea
        label={t('soil.recs.reason')}
        aria-required
        autosize
        minRows={2}
        maxLength={300}
        value={reason}
        error={errors.reason?.join(' ')}
        onChange={(event) => setReason(event.currentTarget.value)}
      />
    </FormDialog>
  );
}

export function RecommendationsCard({
  project,
  recs,
  onChanged,
}: {
  project: SoilProjectDetail;
  recs: SoilRecommendations;
  onChanged: (message: string) => void;
}) {
  const { t } = useTranslation();
  const can = useCan();
  const refresh = useRefreshSoil();
  const [editing, setEditing] = useState(false);
  const label = (name: string) => t(`soil.recs.${name}`);
  const frozen = recs.frozen_at !== null;
  const mayEdit = !frozen && EDITORS.some((code) => can(code));
  const metres = (value: string | null) => (value === null || value === '' ? '' : `${value} m`);

  return (
    <section
      id="soil-recommendations"
      className={adminClasses.section}
      aria-labelledby="soil-recs-title"
    >
      <h3 id="soil-recs-title" className={adminClasses.heading}>
        {label('title')}
      </h3>
      <div className={adminClasses.tags}>
        {frozen ? (
          <Badge color="oxford" variant="filled" tt="none">
            {label('frozen')}
          </Badge>
        ) : (
          <Badge color="sand" variant="light" tt="none">
            {label('open')}
          </Badge>
        )}
        {recs.edited && (
          <Badge color="clay" variant="light" tt="none">
            {label('edited')}
          </Badge>
        )}
      </div>
      <p className={classes.summary}>
        <bdi>{recs.summary}</bdi>
      </p>
      <Facts
        items={[
          { label: t('soil.approve.depth'), value: metres(recs.depth), ltr: true },
          { label: t('soil.approve.bearing'), value: recs.bearing, ltr: true },
          { label: t('soil.approve.fill_cm'), value: recs.fill_cm, ltr: true },
          { label: t('soil.approve.gravel_cm'), value: recs.gravel_cm, ltr: true },
          { label: t('soil.approve.excavation'), value: metres(recs.excavation), ltr: true },
          { label: t('soil.approve.water_depth'), value: metres(recs.water_depth), ltr: true },
          { label: t('soil.approve.waterBelow'), value: metres(recs.water_below), ltr: true },
          { label: label('waterSource'), value: recs.water_source },
          { label: t('soil.approve.base'), value: t(`soil.approve.${recs.base}`) },
          { label: t('soil.approve.note'), value: recs.note },
          {
            label: label('approvedBy'),
            value: `${recs.approved_by_name} · ${formatDateTime(new Date(recs.approved_at))}`,
          },
        ]}
      />
      {recs.engineer_message && (
        <details className={adminClasses.details}>
          <summary>{label('message')}</summary>
          <Text size="sm" style={{ whiteSpace: 'pre-wrap' }}>
            <bdi>{recs.engineer_message}</bdi>
          </Text>
        </details>
      )}
      {mayEdit && (
        <Button mt="sm" mih={44} variant="default" onClick={() => setEditing(true)}>
          {label('edit')}
        </Button>
      )}
      {frozen && (
        <Text size="sm" c="dimmed" mt="xs">
          {label('frozenNote')}
        </Text>
      )}
      {recs.edits.length > 0 && (
        <>
          <Text fw={600} mt="md" mb="xs">
            {label('history')}
          </Text>
          <ol className={classes.rows}>
            {recs.edits.map((edit) => (
              <li key={edit.at} className={classes.row}>
                <div className={classes.rowText}>
                  <Text size="sm" fw={500}>
                    {edit.reason}
                  </Text>
                  <Text size="sm" c="dimmed">
                    {label('before')}: <bdi>{edit.before_text}</bdi>
                  </Text>
                  <Text size="sm">
                    {label('after')}: <bdi>{edit.after_text}</bdi>
                  </Text>
                </div>
                <Text size="xs" c="dimmed">
                  <bdi>{edit.actor_name}</bdi> ·{' '}
                  <bdi dir="ltr">{formatDateTime(new Date(edit.at))}</bdi>
                </Text>
              </li>
            ))}
          </ol>
        </>
      )}
      {editing && (
        <EditDialog
          project={project.id}
          recs={recs}
          onDone={() => {
            void refresh();
            onChanged(label('saved'));
          }}
          onClose={() => setEditing(false)}
        />
      )}
    </section>
  );
}
