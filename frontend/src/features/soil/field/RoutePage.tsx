// The driller's route for the day (P6-T05): the rig's stops in order, with the client's
// phone, the way there, «✓ وصلت الموقع» and «توجد مشكلة». Works offline: the last route
// read is kept on the device, and the buttons go through the resend queue (D-125).
import { Alert, Badge, Button, Group, Select, Text, TextInput } from '@mantine/core';
import { IconMapPin, IconPhone, IconRefresh } from '@tabler/icons-react';
import { useEffect, useState } from 'react';
import { useTranslation } from 'react-i18next';
import { Link } from 'react-router';

import type { ReasonEnum, SoilRoute, SoilRouteStop } from '@/api/generated/model';
import { useSoilFieldRoute, useSoilRigsList } from '@/api/generated/soil/soil';
import { QueryPending } from '@/features/admin/QueryPending';
import { FormDialog } from '@/features/master/FormDialog';
import { loadDraft, saveDraft } from '@/features/offline/draftStore';
import { enqueue } from '@/features/offline/resendQueue';
import { SyncStatusBadge } from '@/features/offline/SyncStatusBadge';
import { errorCode } from '@/i18n/errors';

import classes from '../soil.module.css';
import { logPath, today } from '../shared';
import { arrivedUrl, problemUrl, sendNow, useFieldQueue } from './fieldQueue';

const PROBLEMS: ReasonEnum[] = ['owner_absent', 'occupied', 'rig_fault', 'other'];

function routeKey(day: string, rig: string | null): string {
  return `soil-route:${day}:${rig ?? 'mine'}`;
}

function ProblemDialog({ stop, onClose }: { stop: SoilRouteStop; onClose: () => void }) {
  const { t } = useTranslation();
  const [reason, setReason] = useState<ReasonEnum | null>(null);
  const [note, setNote] = useState('');
  const [missing, setMissing] = useState(false);
  const label = (name: string) => t(`soil.field.${name}`);

  return (
    <FormDialog
      title={`${label('problem')}: ${stop.code}`}
      submitLabel={label('problemSubmit')}
      pending={false}
      error={null}
      fields={[]}
      onSubmit={() => {
        if (!reason) {
          setMissing(true);
          return;
        }
        void enqueue({
          url: problemUrl(stop.id),
          method: 'POST',
          body: { reason, note: note.trim() },
        }).then(() => {
          void sendNow();
          onClose();
        });
      }}
      onClose={onClose}
    >
      <Select
        label={label('reason')}
        aria-required
        allowDeselect={false}
        data={PROBLEMS.map((value) => ({ value, label: t(`soil.problems.${value}`) }))}
        value={reason}
        error={missing ? t('errors.required') : undefined}
        onChange={(value) => setReason(value)}
        comboboxProps={{ hideDetached: false }}
      />
      <TextInput
        label={label('problemNote')}
        autoComplete="off"
        value={note}
        onChange={(event) => setNote(event.currentTarget.value)}
      />
    </FormDialog>
  );
}

function StopCard({
  stop,
  index,
  sent,
}: {
  stop: SoilRouteStop;
  index: number;
  sent: Set<string>;
}) {
  const { t } = useTranslation();
  const [problem, setProblem] = useState(false);
  const label = (name: string) => t(`soil.field.${name}`);
  const waitingArrived = sent.has(arrivedUrl(stop.id));
  const waitingProblem = sent.has(problemUrl(stop.id));
  const state = stop.state ?? 'planned';
  const open = state !== 'done' && stop.soil_project !== null;

  return (
    <li
      className={classes.routeStop}
      data-state={state}
      aria-label={`${stop.code} — ${stop.client}`}
    >
      <Group gap="sm" justify="space-between">
        <Group gap="sm">
          <Text fw={700} size="xl" className="num">
            {String(index + 1)}
          </Text>
          <div>
            <Text fw={600} size="lg">
              <bdi>{stop.client}</bdi>
            </Text>
            <Text c="dimmed" className="num">
              <bdi dir="ltr">{stop.code}</bdi>
              {stop.district && ` · ${stop.district}`}
            </Text>
          </div>
        </Group>
        <Group gap="xs">
          {stop.time && (
            <Badge size="lg" variant="outline" tt="none">
              <bdi dir="ltr">{stop.time}</bdi>
            </Badge>
          )}
          {stop.priority === 'urgent' && (
            <Badge size="lg" color="clay" variant="light" tt="none">
              {t('soil.priorities.urgent')}
            </Badge>
          )}
          <Badge
            size="lg"
            color={state === 'problem' ? 'clay' : state === 'planned' ? 'gray' : 'green'}
            variant="light"
            tt="none"
          >
            {t(`soil.stopStates.${state}`)}
          </Badge>
        </Group>
      </Group>
      {stop.note && (
        <Text>
          <bdi>{stop.note}</bdi>
        </Text>
      )}
      {stop.engineer_name && (
        <Text>
          {t('soil.dispatch.engineer')}: <bdi>{stop.engineer_name}</bdi>
          {stop.engineer_check && (
            <>
              {' · '}
              <bdi>{stop.engineer_check}</bdi>
            </>
          )}
        </Text>
      )}
      {stop.problem && (
        <Text c="clay">
          <bdi>{stop.problem}</bdi>
        </Text>
      )}
      <Group gap="sm">
        {stop.mobile && (
          <Button
            component="a"
            href={`tel:${stop.mobile}`}
            variant="default"
            className={classes.big}
            leftSection={<IconPhone size={20} aria-hidden="true" />}
          >
            <bdi dir="ltr">{stop.mobile}</bdi>
          </Button>
        )}
        {stop.navigation_url && (
          <Button
            component="a"
            href={stop.navigation_url}
            target="_blank"
            rel="noreferrer"
            variant="default"
            className={classes.big}
            leftSection={<IconMapPin size={20} aria-hidden="true" />}
          >
            {label('navigate')}
          </Button>
        )}
      </Group>
      {open && (
        <Group gap="sm" grow>
          {state === 'planned' || state === 'problem' ? (
            <Button
              className={classes.big}
              color="green"
              disabled={waitingArrived}
              onClick={() =>
                void enqueue({ url: arrivedUrl(stop.id), method: 'POST', body: {} }).then(() =>
                  sendNow(),
                )
              }
            >
              {waitingArrived ? label('arrivedQueued') : label('arrived')}
            </Button>
          ) : null}
          {state !== 'problem' && (
            <Button
              className={classes.big}
              color="clay"
              variant="light"
              disabled={waitingProblem}
              onClick={() => setProblem(true)}
            >
              {waitingProblem ? label('problemQueued') : label('problem')}
            </Button>
          )}
          {stop.log_id !== null && (
            <Button component={Link} to={logPath(stop.log_id)} className={classes.big}>
              {label('openLog')}
            </Button>
          )}
        </Group>
      )}
      {problem && <ProblemDialog stop={stop} onClose={() => setProblem(false)} />}
    </li>
  );
}

export function RoutePage() {
  const { t } = useTranslation();
  const items = useFieldQueue();
  const [day, setDay] = useState(today);
  const [rig, setRig] = useState<string | null>(null);
  const [kept, setKept] = useState<SoilRoute | null>(null);
  // Any driller may switch rigs, e.g. a relief driller (D-138 c); in-service rigs only.
  const { data: allRigs } = useSoilRigsList();
  const rigs = (allRigs ?? []).filter((item) => item.is_active !== false);
  const { data, error, refetch, isFetching } = useSoilFieldRoute(
    { date: day, ...(rig && { rig: Number(rig) }) },
    { query: { staleTime: 0, retry: false } },
  );
  const key = routeKey(day, rig);
  const label = (name: string) => t(`soil.field.${name}`);

  // The last route read stays on the device for when there is no connection.
  useEffect(() => {
    if (data) void saveDraft(key, data);
  }, [data, key]);
  useEffect(() => {
    let live = true;
    void loadDraft<SoilRoute>(key).then((draft) => {
      if (live) setKept(draft?.data ?? null);
    });
    return () => {
      live = false;
    };
  }, [key]);

  const route = data ?? (errorCode(error) === 'dispatch_not_approved' ? null : kept);
  const sent = new Set(items.filter((item) => !item.error).map((item) => item.url));

  return (
    <div className={classes.field}>
      <div className={classes.fieldHead}>
        <TextInput
          type="date"
          label={label('day')}
          dir="ltr"
          value={day}
          onChange={(event) => {
            const { value } = event.currentTarget;
            if (value) setDay(value);
          }}
        />
        {rigs.length > 0 && (
          <Select
            label={label('rig')}
            placeholder={label('myRig')}
            clearable
            data={rigs.map((item) => ({ value: String(item.id), label: item.name }))}
            value={rig}
            onChange={setRig}
            comboboxProps={{ hideDetached: false }}
          />
        )}
        <Button
          variant="default"
          className={classes.big}
          leftSection={<IconRefresh size={20} aria-hidden="true" />}
          loading={isFetching}
          onClick={() => void refetch()}
        >
          {t('soil.dispatch.refresh')}
        </Button>
        <SyncStatusBadge />
      </div>
      {route?.rig && (
        <Text size="lg" fw={600}>
          {t('soil.field.rigTitle', { rig: route.rig.name })}
        </Text>
      )}
      {errorCode(error) === 'dispatch_not_approved' ? (
        <Alert color="sand" variant="light">
          {label('notApproved')}
        </Alert>
      ) : !route ? (
        <QueryPending error={error} />
      ) : (
        <>
          {!data && (
            <Alert color="gray" variant="light">
              {label('offlineCopy')}
            </Alert>
          )}
          {route.stops.length === 0 ? (
            <Text c="dimmed">{label('noStops')}</Text>
          ) : (
            <ol className={classes.routeStops}>
              {route.stops.map((stop, index) => (
                <StopCard key={stop.id} stop={stop} index={index} sent={sent} />
              ))}
            </ol>
          )}
        </>
      )}
    </div>
  );
}
