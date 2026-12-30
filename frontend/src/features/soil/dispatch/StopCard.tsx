// One stop on a lane: its project, time and note, and the dispatcher's buttons (D-130:
// move up/down, to another rig, swap, remove with a reason, edit; no drag-and-drop).
import { ActionIcon, Badge, Button, Select, Text, Tooltip } from '@mantine/core';
import { IconArrowDown, IconArrowUp } from '@tabler/icons-react';
import { useTranslation } from 'react-i18next';
import { Link } from 'react-router';

import { soilStopsMove } from '@/api/generated/soil/soil';

import classes from '../soil.module.css';
import { projectPath, type BoardLane, type BoardStop } from '../shared';

export type StopDialog = 'remove' | 'swap' | 'edit';

interface StopCardProps {
  stop: BoardStop;
  lane: BoardLane;
  lanes: BoardLane[];
  index: number;
  count: number;
  /** The person may change the board. */
  editable: boolean;
  run: (action: () => Promise<unknown>) => void;
  onDialog: (stop: BoardStop, dialog: StopDialog) => void;
}

export function StopCard({
  stop,
  lane,
  lanes,
  index,
  count,
  editable,
  run,
  onDialog,
}: StopCardProps) {
  const { t } = useTranslation();
  const label = (name: string) => t(`soil.dispatch.${name}`);
  const planned = stop.state === 'planned';
  const others = lanes.filter((other) => other.id !== lane.id && !other.is_off);
  const name = `${stop.code} — ${stop.client}`;

  return (
    <li
      className={classes.stop}
      data-urgent={stop.priority === 'urgent' || undefined}
      data-temp={stop.soil_project === null || undefined}
      aria-label={name}
    >
      <div className={classes.stopHead}>
        <Text fw={600} className="num">
          {String(index + 1)}.
        </Text>
        {stop.soil_project ? (
          <Link to={projectPath(stop.soil_project)}>
            <bdi dir="ltr" className="num">
              {stop.code}
            </bdi>
          </Link>
        ) : (
          <bdi dir="ltr" className="num">
            {stop.code}
          </bdi>
        )}
        <Text fw={500}>
          <bdi>{stop.client}</bdi>
        </Text>
        {stop.time && (
          <Badge variant="outline" tt="none" className="num">
            <bdi dir="ltr">{stop.time}</bdi>
          </Badge>
        )}
        {stop.priority === 'urgent' && (
          <Badge color="clay" variant="light" tt="none">
            {t('soil.priorities.urgent')}
          </Badge>
        )}
        {stop.plot_approved === false && (
          <Badge color="sand" variant="light" tt="none">
            {label('plotUnapproved')}
          </Badge>
        )}
        {!planned && (
          <Badge color={stop.state === 'problem' ? 'clay' : 'green'} variant="light" tt="none">
            {t(`soil.stopStates.${stop.state}`)}
          </Badge>
        )}
      </div>
      {(stop.district || stop.note) && (
        <Text size="sm" c="dimmed">
          {[stop.district, stop.note].filter(Boolean).join(' · ')}
        </Text>
      )}
      {stop.engineer_name && (
        <Text size="sm">
          {label('engineer')}: <bdi>{stop.engineer_name}</bdi>
          {stop.engineer_check && (
            <>
              {' · '}
              <bdi>{stop.engineer_check}</bdi>
            </>
          )}
        </Text>
      )}
      {stop.problem && (
        <Text size="sm" c="clay">
          <bdi>{stop.problem}</bdi>
        </Text>
      )}
      {editable && planned && (
        <div className={classes.stopActions}>
          <Tooltip label={label('up')}>
            <ActionIcon
              variant="default"
              size={44}
              aria-label={`${label('up')}: ${name}`}
              disabled={index === 0}
              onClick={() =>
                run(() => soilStopsMove(stop.id, { lane: lane.id, position: index - 1 }))
              }
            >
              <IconArrowUp size={18} aria-hidden="true" />
            </ActionIcon>
          </Tooltip>
          <Tooltip label={label('down')}>
            <ActionIcon
              variant="default"
              size={44}
              aria-label={`${label('down')}: ${name}`}
              disabled={index === count - 1}
              onClick={() =>
                run(() => soilStopsMove(stop.id, { lane: lane.id, position: index + 1 }))
              }
            >
              <IconArrowDown size={18} aria-hidden="true" />
            </ActionIcon>
          </Tooltip>
          {others.length > 0 && (
            <Select
              aria-label={`${label('moveTo')}: ${name}`}
              placeholder={label('moveTo')}
              w={150}
              size="md"
              value={null}
              data={others.map((other) => ({ value: String(other.id), label: other.rig.name }))}
              onChange={(value) => {
                if (value) run(() => soilStopsMove(stop.id, { lane: Number(value) }));
              }}
              comboboxProps={{ hideDetached: false }}
            />
          )}
          <Button
            variant="default"
            mih={44}
            onClick={() => onDialog(stop, 'edit')}
            aria-label={`${label('edit')}: ${name}`}
          >
            {label('edit')}
          </Button>
          <Button
            variant="default"
            mih={44}
            onClick={() => onDialog(stop, 'swap')}
            aria-label={`${label('swap')}: ${name}`}
          >
            {label('swap')}
          </Button>
          <Button
            variant="subtle"
            color="clay"
            mih={44}
            onClick={() => onDialog(stop, 'remove')}
            aria-label={`${label('remove')}: ${name}`}
          >
            {label('remove')}
          </Button>
        </div>
      )}
    </li>
  );
}
