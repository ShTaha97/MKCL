// «توزيع جسات غدًا» (P6-T04, D-130): one column per rig, the waiting list, projects that
// wait for payment, and the change log. Approving the day sends each driller their route;
// it is refused while a stop's plot is not approved or a disabled rig still has stops.
import { Alert, Badge, Button, Group, Select, Switch, Text, TextInput } from '@mantine/core';
import { IconRefresh } from '@tabler/icons-react';
import { useMutation } from '@tanstack/react-query';
import { useState } from 'react';
import { useTranslation } from 'react-i18next';
import { Link } from 'react-router';

import {
  soilDispatchApprove,
  soilLaneOff,
  soilStopsPlace,
  soilStopsRemove,
  useSoilDispatchBoard,
} from '@/api/generated/soil/soil';
import type { SoilBoard } from '@/api/generated/model';
import adminClasses from '@/features/admin/admin.module.css';
import { QueryPending } from '@/features/admin/QueryPending';
import { useCan } from '@/features/master/shared';
import { errorCode, errorMessage } from '@/i18n/errors';
import { formatDateTime } from '@/i18n/format';

import classes from '../soil.module.css';
import {
  projectPath,
  rows,
  SOIL_ROUTES,
  tomorrow,
  useRefreshSoil,
  type BoardChange,
  type BoardLane,
  type BoardStop,
  type UnpaidProject,
} from '../shared';
import { TextDialog } from '../TextDialog';
import { AddStopDialog, EditStopDialog, SwapDialog } from './BoardDialogs';
import { StopCard, type StopDialog } from './StopCard';

function Lane({
  lane,
  lanes,
  editable,
  run,
  onDialog,
  onAdd,
}: {
  lane: BoardLane;
  lanes: BoardLane[];
  editable: boolean;
  run: (action: () => Promise<unknown>) => void;
  onDialog: (stop: BoardStop, dialog: StopDialog) => void;
  onAdd: (lane: BoardLane) => void;
}) {
  const { t } = useTranslation();
  const label = (name: string) => t(`soil.dispatch.${name}`);

  return (
    <section
      className={classes.lane}
      data-off={lane.is_off || undefined}
      aria-label={lane.rig.name}
    >
      <div className={classes.laneHead}>
        <h3 className={classes.laneTitle}>{lane.rig.name}</h3>
        <Badge variant="light" tt="none" className="num">
          {t('soil.dispatch.stopCount', { count: lane.stops.length })}
        </Badge>
        {lane.is_off && (
          <Badge color="gray" variant="filled" tt="none">
            {label('off')}
          </Badge>
        )}
        <Text size="sm" c="dimmed" w="100%">
          {lane.rig.driller_name ? <bdi>{lane.rig.driller_name}</bdi> : label('noDriller')}
        </Text>
        {editable && (
          <Group gap="xs" w="100%" justify="space-between">
            <Switch
              size="md"
              label={label('rigOn')}
              checked={!lane.is_off}
              onChange={(event) => {
                const off = !event.currentTarget.checked;
                run(() => soilLaneOff(lane.id, { off }));
              }}
            />
            {!lane.is_off && (
              <Button variant="subtle" mih={44} onClick={() => onAdd(lane)}>
                {label('add')}
              </Button>
            )}
          </Group>
        )}
      </div>
      {lane.is_off && lane.stops.length > 0 && (
        <Text size="sm" c="clay" px="sm" pt="xs">
          {label('offWithStops')}
        </Text>
      )}
      {lane.stops.length === 0 ? (
        <Text c="dimmed" size="sm" p="sm">
          {label('emptyLane')}
        </Text>
      ) : (
        <ol className={classes.stops}>
          {lane.stops.map((stop, index) => (
            <StopCard
              key={stop.id}
              stop={stop}
              lane={lane}
              lanes={lanes}
              index={index}
              count={lane.stops.length}
              editable={editable}
              run={run}
              onDialog={onDialog}
            />
          ))}
        </ol>
      )}
    </section>
  );
}

function Waiting({
  board,
  editable,
  run,
}: {
  board: SoilBoard;
  editable: boolean;
  run: (action: () => Promise<unknown>) => void;
}) {
  const { t } = useTranslation();
  const waiting = rows<BoardStop>(board.waiting);
  const lanes = rows<BoardLane>(board.lanes).filter((lane) => !lane.is_off);
  const label = (name: string) => t(`soil.dispatch.${name}`);

  return (
    <section className={adminClasses.sheet} aria-labelledby="soil-waiting">
      <div className={adminClasses.section}>
        <h3 id="soil-waiting" className={adminClasses.heading}>
          {label('waiting')}
        </h3>
        {waiting.length === 0 ? (
          <Text c="dimmed">{label('noWaiting')}</Text>
        ) : (
          <ul className={classes.stops}>
            {waiting.map((stop) => (
              <li
                key={stop.id}
                className={classes.stop}
                data-temp={stop.soil_project === null || undefined}
              >
                <div className={classes.stopHead}>
                  <bdi dir="ltr" className="num">
                    {stop.code}
                  </bdi>
                  <Text fw={500}>
                    <bdi>{stop.client}</bdi>
                  </Text>
                  {stop.district && (
                    <Text size="sm" c="dimmed">
                      {stop.district}
                    </Text>
                  )}
                </div>
                {stop.wait_reason && (
                  <Text size="sm" c="dimmed">
                    <bdi>{stop.wait_reason}</bdi>
                  </Text>
                )}
                {editable && lanes.length > 0 && (
                  <div className={classes.stopActions}>
                    <Select
                      aria-label={`${label('place')}: ${stop.code}`}
                      placeholder={label('place')}
                      w={170}
                      size="md"
                      value={null}
                      data={lanes.map((lane) => ({ value: String(lane.id), label: lane.rig.name }))}
                      onChange={(value) => {
                        if (value) run(() => soilStopsPlace(stop.id, { lane: Number(value) }));
                      }}
                      comboboxProps={{ hideDetached: false }}
                    />
                  </div>
                )}
              </li>
            ))}
          </ul>
        )}
      </div>
    </section>
  );
}

function Lists({ board }: { board: SoilBoard }) {
  const { t } = useTranslation();
  const unpaid = rows<UnpaidProject>(board.waiting_payment);
  const changes = rows<BoardChange>(board.changes);
  const label = (name: string) => t(`soil.dispatch.${name}`);

  return (
    <>
      <section className={adminClasses.sheet} aria-labelledby="soil-unpaid">
        <div className={adminClasses.section}>
          <h3 id="soil-unpaid" className={adminClasses.heading}>
            {label('waitingPayment')}
          </h3>
          {unpaid.length === 0 ? (
            <Text c="dimmed">{label('noUnpaid')}</Text>
          ) : (
            <ul className={classes.lines}>
              {unpaid.map((item) => (
                <li key={item.id} className={classes.line} data-level="warn">
                  <Link to={projectPath(item.id)}>
                    <bdi dir="ltr">{item.mg}</bdi>
                  </Link>
                  <bdi>{item.customer_name}</bdi>
                </li>
              ))}
            </ul>
          )}
        </div>
      </section>
      <section className={adminClasses.sheet} aria-labelledby="soil-plots">
        <div className={adminClasses.section}>
          <h3 id="soil-plots" className={adminClasses.heading}>
            {label('unapprovedPlots')}
          </h3>
          {board.unapproved_plots.length === 0 ? (
            <Text c="dimmed">{label('allPlotsApproved')}</Text>
          ) : (
            <Group gap="xs">
              {board.unapproved_plots.map((mg) => (
                <Badge key={mg} color="sand" variant="light" tt="none" className="num">
                  <bdi dir="ltr">{mg}</bdi>
                </Badge>
              ))}
            </Group>
          )}
        </div>
      </section>
      <section className={adminClasses.sheet} aria-labelledby="soil-changes">
        <div className={adminClasses.section}>
          <h3 id="soil-changes" className={adminClasses.heading}>
            {label('changes')}
          </h3>
          {changes.length === 0 ? (
            <Text c="dimmed">{label('noChanges')}</Text>
          ) : (
            <ul className={classes.lines}>
              {changes.map((change, index) => (
                <li key={`${change.at}-${String(index)}`} className={classes.line}>
                  <bdi>{change.text}</bdi>
                  <span className={classes.when}>
                    <bdi>{change.actor_name}</bdi> ·{' '}
                    <bdi dir="ltr">{formatDateTime(new Date(change.at))}</bdi>
                  </span>
                </li>
              ))}
            </ul>
          )}
        </div>
      </section>
    </>
  );
}

export function DispatchPage() {
  const { t } = useTranslation();
  const can = useCan();
  const refresh = useRefreshSoil();
  const [day, setDay] = useState(tomorrow);
  const [dialog, setDialog] = useState<{ stop: BoardStop; kind: StopDialog } | null>(null);
  const [adding, setAdding] = useState<BoardLane | null>(null);
  const [message, setMessage] = useState('');
  const {
    data: board,
    error,
    refetch,
    isFetching,
  } = useSoilDispatchBoard(day, {
    query: { staleTime: 0 },
  });
  const editable = can('lab.soil.dispatch');
  const label = (name: string) => t(`soil.dispatch.${name}`);

  const action = useMutation({
    mutationFn: (run: () => Promise<unknown>) => run(),
    onSuccess: async () => {
      setMessage(label('changed'));
      await refresh();
    },
    onMutate: () => setMessage(''),
  });
  const approve = useMutation({
    mutationFn: () => soilDispatchApprove(day),
    onSuccess: async () => {
      setMessage(label('approvedMessage'));
      await refresh();
    },
    onMutate: () => setMessage(''),
  });
  const run = (fn: () => Promise<unknown>) => {
    approve.reset();
    action.mutate(fn);
  };
  const failed = approve.error ?? action.error;
  const lanes = rows<BoardLane>(board?.lanes);
  const done = () => {
    setMessage(label('changed'));
    void refresh();
  };

  return (
    <div className={classes.boardPage}>
      <div className={adminClasses.toolbar}>
        <TextInput
          type="date"
          label={label('day')}
          value={day}
          dir="ltr"
          onChange={(event) => {
            const { value } = event.currentTarget;
            if (value) setDay(value);
          }}
        />
        <Button
          variant="default"
          mih={44}
          leftSection={<IconRefresh size={18} aria-hidden="true" />}
          loading={isFetching}
          onClick={() => void refetch()}
        >
          {label('refresh')}
        </Button>
        {editable && (
          <Link to={SOIL_ROUTES.rigs} className={adminClasses.link}>
            {label('rigsLink')}
          </Link>
        )}
        <div className={adminClasses.end}>
          {board?.approved_at ? (
            <Badge color="green" variant="light" tt="none" size="lg">
              {t('soil.dispatch.approvedBy', {
                name: board.approved_by_name,
                date: formatDateTime(new Date(board.approved_at)),
              })}
            </Badge>
          ) : (
            board && (
              <Badge color="sand" variant="light" tt="none" size="lg">
                {label('notApproved')}
              </Badge>
            )
          )}
          {editable && board && (
            <Button mih={44} ml="sm" loading={approve.isPending} onClick={() => approve.mutate()}>
              {board.approved_at ? label('reapprove') : label('approve')}
            </Button>
          )}
        </div>
      </div>
      <Text role="status" size="sm" c="green">
        {message}
      </Text>
      {failed ? (
        <Alert color="clay" variant="light" role="alert" title={errorMessage(failed)}>
          {errorCode(failed) === 'dispatch_plots_unapproved' && board && (
            <>
              <Text size="sm">{label('approvePlotsFirst')}</Text>
              <Group gap="xs" mt="xs">
                {board.unapproved_plots.map((mg) => (
                  <Badge key={mg} color="clay" variant="light" tt="none">
                    <bdi dir="ltr">{mg}</bdi>
                  </Badge>
                ))}
              </Group>
            </>
          )}
        </Alert>
      ) : null}
      {!board ? (
        <QueryPending error={error} />
      ) : (
        <>
          {board.approved_at && editable && (
            <p className={adminClasses.notice}>{label('afterApproval')}</p>
          )}
          {lanes.length === 0 ? (
            <div className={adminClasses.sheet}>
              <Text c="dimmed" p="lg">
                {label('noRigs')}
              </Text>
            </div>
          ) : (
            <div className={classes.lanes}>
              {lanes.map((lane) => (
                <Lane
                  key={lane.id}
                  lane={lane}
                  lanes={lanes}
                  editable={editable}
                  run={run}
                  onDialog={(stop, kind) => setDialog({ stop, kind })}
                  onAdd={setAdding}
                />
              ))}
            </div>
          )}
          <div className={classes.side}>
            <Waiting board={board} editable={editable} run={run} />
            <Lists board={board} />
          </div>
        </>
      )}
      {dialog?.kind === 'remove' && (
        <TextDialog
          title={`${label('remove')}: ${dialog.stop.code}`}
          label={label('reason')}
          submitLabel={label('removeSubmit')}
          field="reason"
          required
          run={(reason) => soilStopsRemove(dialog.stop.id, { reason })}
          onDone={done}
          onClose={() => setDialog(null)}
        />
      )}
      {dialog?.kind === 'swap' && board && (
        <SwapDialog
          stop={dialog.stop}
          waiting={rows<BoardStop>(board.waiting)}
          onDone={done}
          onClose={() => setDialog(null)}
        />
      )}
      {dialog?.kind === 'edit' && (
        <EditStopDialog stop={dialog.stop} onDone={done} onClose={() => setDialog(null)} />
      )}
      {adding && <AddStopDialog lane={adding} onDone={done} onClose={() => setAdding(null)} />}
    </div>
  );
}
