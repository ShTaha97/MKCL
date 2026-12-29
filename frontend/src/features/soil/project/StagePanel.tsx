// The 10-stage bar (D-127) with the moves this person may make now. Going back always
// asks for the reason; every move says which stage it expects, so two people never move
// the same project twice. From the log on (stages 5–9) a project moves forward only by
// its real action (D-139 #2), so the bar names that action and links to its panel; the
// report's own send-backs (8→7, 9→8) live on the report panel, with their counter.
import { Button, Group, Text } from '@mantine/core';
import { IconCheck } from '@tabler/icons-react';
import { useMutation } from '@tanstack/react-query';
import { useState } from 'react';
import { useTranslation } from 'react-i18next';

import type { SoilProjectDetail, SoilStageEnum } from '@/api/generated/model';
import { soilProjectsDeliver, soilProjectsStage } from '@/api/generated/soil/soil';
import adminClasses from '@/features/admin/admin.module.css';
import { useCan } from '@/features/master/shared';
import { errorMessage } from '@/i18n/errors';
import { formatDateTime } from '@/i18n/format';

import classes from '../soil.module.css';
import { rows, STAGES, type StageMove, type StageStamp } from '../shared';
import { TextDialog } from '../TextDialog';

/** Send-backs that the report panel offers itself. */
const OWN_PANEL = new Set(['8-7', '9-8']);

/** Where each office stage's real action is done. */
const NEXT_PANEL: Partial<Record<number, string>> = {
  5: '#soil-description',
  6: '#soil-settlement',
  7: '#soil-report',
  8: '#soil-report',
  9: '#soil-report',
};

interface StagePanelProps {
  project: SoilProjectDetail;
  onChanged: (message: string) => void;
}

export function StagePanel({ project, onChanged }: StagePanelProps) {
  const { t } = useTranslation();
  const can = useCan();
  const [asking, setAsking] = useState<StageMove | null>(null);
  const stage = project.stage ?? 1;
  const moves = rows<StageMove>(project.moves).filter(
    (item) => !OWN_PANEL.has(`${String(stage)}-${String(item.to)}`),
  );
  const stamps = new Map(rows<StageStamp>(project.stamps).map((stamp) => [stamp.stage, stamp]));
  const delivered = Boolean(project.delivered_at);

  const move = useMutation({
    mutationFn: ({ to, note }: { to: number; note?: string }) =>
      soilProjectsStage(project.id, {
        to: to as SoilStageEnum,
        expected: stage,
        ...(note && { note }),
      }),
    onSuccess: () => onChanged(t('soil.project.moved')),
  });
  const deliver = useMutation({
    mutationFn: () => soilProjectsDeliver(project.id),
    onSuccess: () => onChanged(t('soil.project.deliveredMessage')),
  });
  const failed = move.error ?? deliver.error;

  return (
    <section className={adminClasses.section} aria-labelledby="soil-stages">
      <h3 id="soil-stages" className={adminClasses.heading}>
        {t('soil.project.stages')}
      </h3>
      <ol className={classes.stages}>
        {STAGES.map((value) => {
          const state =
            value < stage || (delivered && value === stage)
              ? 'done'
              : value === stage
                ? 'current'
                : 'later';
          const stamp = stamps.get(value);
          return (
            <li
              key={value}
              className={classes.stage}
              data-state={state}
              aria-current={state === 'current' ? 'step' : undefined}
            >
              <span className={classes.stageNumber} aria-hidden="true">
                {state === 'done' ? <IconCheck size={14} /> : value}
              </span>
              <span className={classes.stageName}>{t(`soil.stages.${String(value)}`)}</span>
              {stamp && (
                <span className={classes.stageStamp}>
                  <bdi>{stamp.by}</bdi> · <bdi dir="ltr">{formatDateTime(new Date(stamp.at))}</bdi>
                </span>
              )}
            </li>
          );
        })}
      </ol>
      {(moves.length > 0 || (stage === 10 && !delivered && can('lab.soil.deliver'))) && (
        <Group gap="sm" mt="sm">
          {moves.map((item) => (
            <Button
              key={`${String(item.to)}-${item.action}`}
              mih={44}
              variant={item.to < stage ? 'default' : 'filled'}
              color={item.to < stage ? 'clay' : undefined}
              loading={move.isPending && move.variables.to === item.to}
              onClick={() => {
                if (item.needs_note) setAsking(item);
                else move.mutate({ to: item.to });
              }}
            >
              {t(`soil.actions.${item.action}`, { defaultValue: item.action })}
            </Button>
          ))}
          {stage === 10 && !delivered && can('lab.soil.deliver') && (
            <Button
              mih={44}
              color="green"
              loading={deliver.isPending}
              onClick={() => deliver.mutate()}
            >
              {t('soil.project.deliver')}
            </Button>
          )}
        </Group>
      )}
      {NEXT_PANEL[stage] && !delivered && (
        <Group gap="sm" mt="sm" className={classes.next}>
          <Text size="sm">
            <strong>{t('soil.next.label')}:</strong> {t(`soil.next.${String(stage)}`)}
          </Text>
          <Button component="a" href={NEXT_PANEL[stage]} size="sm" mih={44} variant="light">
            {t('soil.next.go')}
          </Button>
        </Group>
      )}
      {stage === 2 && project.is_big && (
        <Text size="sm" c="dimmed" mt="xs">
          {t('soil.project.bigNote')}
        </Text>
      )}
      {failed ? (
        <Text role="alert" c="clay" mt="sm">
          {errorMessage(failed)}
        </Text>
      ) : null}
      {asking && (
        <TextDialog
          title={t(`soil.actions.${asking.action}`, { defaultValue: asking.action })}
          label={t('soil.project.returnReason')}
          submitLabel={t('soil.project.returnSubmit')}
          field="note"
          required
          run={(note) =>
            soilProjectsStage(project.id, {
              to: asking.to as SoilStageEnum,
              expected: stage,
              note,
            })
          }
          onDone={() => onChanged(t('soil.project.moved'))}
          onClose={() => setAsking(null)}
        />
      )}
    </section>
  );
}
