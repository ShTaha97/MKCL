// The plot (P6-T03): link or register it from the plan and plot number, approve its
// boundary «اعتماد الحدود», or send it back for correction with a reason. A site the
// driller put on hold is resolved here and goes back to dispatch.
import { Alert, Badge, Button, Group, Text } from '@mantine/core';
import { useMutation } from '@tanstack/react-query';
import { useState } from 'react';
import { useTranslation } from 'react-i18next';

import type { SoilProjectDetail } from '@/api/generated/model';
import {
  soilHoldResolve,
  soilPlotApprove,
  soilPlotLink,
  soilPlotReturn,
} from '@/api/generated/soil/soil';
import adminClasses from '@/features/admin/admin.module.css';
import { RecordLink } from '@/features/master/Detail';
import { recordPath, useCan } from '@/features/master/shared';
import { errorMessage } from '@/i18n/errors';

import { TextDialog } from '../TextDialog';

interface PlotPanelProps {
  project: SoilProjectDetail;
  onChanged: (message: string) => void;
}

export function PlotPanel({ project, onChanged }: PlotPanelProps) {
  const { t } = useTranslation();
  const can = useCan();
  const [dialog, setDialog] = useState<'return' | 'hold' | null>(null);
  const plot = project.plot_info;
  const label = (name: string) => t(`soil.plot.${name}`);

  const link = useMutation({
    mutationFn: () => soilPlotLink(project.id),
    onSuccess: () => onChanged(label('linked')),
  });
  const approve = useMutation({
    mutationFn: () => soilPlotApprove(project.id),
    onSuccess: () => onChanged(label('approvedMessage')),
  });
  const failed = link.error ?? approve.error;
  const mayLink = can('lab.soil.register') && can('master.plot.edit');
  const mayApprove = can('master.plot.approve');
  // The driller's hold shows in the log lines; the server refuses when there is none.
  const mayResolve = can('lab.soil.dispatch') && project.stage === 4 && project.has_log;

  return (
    <section className={adminClasses.section} aria-labelledby="soil-plot">
      <h3 id="soil-plot" className={adminClasses.heading}>
        {label('title')}
      </h3>
      {plot ? (
        <Group gap="sm">
          <RecordLink to={recordPath('plots', plot.id)}>{`${plot.key} · ${plot.city}`}</RecordLink>
          <Badge color={plot.approved ? 'green' : 'sand'} variant="light" tt="none">
            {plot.approved ? label('approved') : label('notApproved')}
          </Badge>
        </Group>
      ) : (
        <Text c="dimmed">{label('none')}</Text>
      )}
      <Group gap="sm" mt="sm">
        {mayLink && (!plot || !plot.approved) && (
          <Button variant="default" mih={44} loading={link.isPending} onClick={() => link.mutate()}>
            {plot ? label('relink') : label('link')}
          </Button>
        )}
        {mayApprove && plot && !plot.approved && (
          <>
            <Button mih={44} loading={approve.isPending} onClick={() => approve.mutate()}>
              {label('approve')}
            </Button>
            <Button variant="default" color="clay" mih={44} onClick={() => setDialog('return')}>
              {label('return')}
            </Button>
          </>
        )}
        {mayResolve && (
          <Button variant="light" color="sand" mih={44} onClick={() => setDialog('hold')}>
            {t('soil.hold.resolve')}
          </Button>
        )}
      </Group>
      {failed ? (
        <Alert color="clay" variant="light" mt="sm">
          {errorMessage(failed)}
        </Alert>
      ) : null}
      {dialog === 'return' && (
        <TextDialog
          title={label('return')}
          label={label('returnReason')}
          submitLabel={label('returnSubmit')}
          field="reason"
          required
          run={(reason) => soilPlotReturn(project.id, { reason })}
          onDone={() => onChanged(label('returned'))}
          onClose={() => setDialog(null)}
        />
      )}
      {dialog === 'hold' && (
        <TextDialog
          title={t('soil.hold.resolve')}
          label={t('soil.hold.note')}
          description={t('soil.hold.noteHint')}
          submitLabel={t('soil.hold.submit')}
          field="note"
          run={(note) => soilHoldResolve(project.id, note ? { note } : {})}
          onDone={() => onChanged(t('soil.hold.resolved'))}
          onClose={() => setDialog(null)}
        />
      )}
    </section>
  );
}
