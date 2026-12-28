// One plot: its register entry, approval (D-092), owner chain (D-087) and projects.
import { Badge, Button, Group, Stack, Text } from '@mantine/core';
import { useMutation } from '@tanstack/react-query';
import { useState } from 'react';
import { useTranslation } from 'react-i18next';
import { Link, useNavigate, useParams } from 'react-router';

import {
  masterPlotsApprove,
  masterPlotsArchive,
  masterPlotsDestroy,
  masterPlotsRestore,
  useMasterPlotsRetrieve,
} from '@/api/generated/master/master';
import type { Plot } from '@/api/generated/model';
import classes from '@/features/admin/admin.module.css';
import { AdminDialog } from '@/features/admin/AdminDialog';
import { Confirm } from '@/features/admin/AccountActions';
import { QueryPending } from '@/features/admin/QueryPending';
import { DetailHeader, Facts, LinkedProjects, RecordLink } from '@/features/master/Detail';
import { OwnerDialog } from '@/features/master/plots/OwnerDialog';
import { PlotForm } from '@/features/master/plots/PlotForm';
import { ApprovalBadge } from '@/features/master/plots/PlotsPage';
import { RecordActions } from '@/features/master/RecordActions';
import { recordPath, ROUTES, useCan, useRefreshMaster } from '@/features/master/shared';
import { formatDate, formatNumber } from '@/i18n/format';

type Open = 'edit' | 'owner' | 'approve' | null;

function ApproveDialog({
  plot,
  onClose,
  onDone,
}: {
  plot: Plot;
  onClose: () => void;
  onDone: () => void;
}) {
  const { t } = useTranslation();
  const refresh = useRefreshMaster();
  const approve = useMutation({
    mutationFn: () => masterPlotsApprove(plot.id),
    onSuccess: async () => {
      await refresh();
      onDone();
      onClose();
    },
  });

  return (
    <AdminDialog title={t('master.plots.approve')} locked={approve.isPending} onClose={onClose}>
      <Confirm
        text={t('master.plots.approveText')}
        pending={approve.isPending}
        error={approve.error}
        onCancel={onClose}
        onConfirm={() => approve.mutate()}
      />
    </AdminDialog>
  );
}

function Owners({ plot }: { plot: Plot }) {
  const { t } = useTranslation();

  if (plot.owners.length === 0) return <Text c="dimmed">{t('master.plots.noOwners')}</Text>;

  return (
    <Stack gap={4}>
      {plot.owners.map((owner, index) => (
        <Group key={`${owner.name}-${String(index)}`} gap="sm" mih={44}>
          <bdi>{owner.name}</bdi>
          <Badge color={owner.is_current ? 'green' : 'gray'} variant="light" tt="none">
            {t(owner.is_current ? 'master.plots.currentOwner' : 'master.plots.previousOwner')}
          </Badge>
          {owner.customer && (
            <RecordLink to={recordPath('customers', owner.customer.id)}>
              {`${owner.customer.name} (${owner.customer.code})`}
            </RecordLink>
          )}
          {owner.since && (
            <Text size="sm" c="dimmed" className="num">
              {t('master.plots.since')} <bdi dir="ltr">{owner.since}</bdi>
            </Text>
          )}
        </Group>
      ))}
    </Stack>
  );
}

function PlotSheet({ plot }: { plot: Plot }) {
  const { t } = useTranslation();
  const can = useCan();
  const navigate = useNavigate();
  const [message, setMessage] = useState('');
  const [open, setOpen] = useState<Open>(null);
  const label = (name: string) => t(`master.plots.${name}`);
  const editable = can('master.plot.edit');
  // Blank on records registered without one.
  const idType: string = plot.id_type;
  const show = (which: Open) => () => {
    setMessage('');
    setOpen(which);
  };
  const close = () => setOpen(null);

  return (
    <div className={classes.sheet}>
      <DetailHeader
        title={`${label('plan')} ${plot.plan} · ${label('plotNumber')} ${plot.plot_number}`}
        code={plot.key}
        archived={plot.is_archived}
        message={message}
        actions={
          editable && (
            <>
              <Button mih={44} onClick={show('edit')}>
                {t('master.edit')}
              </Button>
              <RecordActions
                archived={plot.is_archived}
                run={{
                  archive: () => masterPlotsArchive(plot.id),
                  restore: () => masterPlotsRestore(plot.id),
                  delete: () => masterPlotsDestroy(plot.id),
                }}
                onDeleted={() => void navigate(ROUTES.plots)}
                onDone={setMessage}
              />
            </>
          )
        }
      >
        <Facts
          items={[
            { label: label('city'), value: plot.city },
            { label: label('district'), value: plot.district },
            { label: label('idType'), value: idType && label(`idTypes.${idType}`) },
            { label: label('deedNumber'), value: plot.deed_number, ltr: true },
            { label: label('deedDate'), value: plot.deed_date, ltr: true },
            {
              label: label('area'),
              value: plot.area_m2 && formatNumber(Number(plot.area_m2)),
              ltr: true,
            },
            {
              label: `${label('lat')} / ${label('lng')}`,
              value: plot.lat && plot.lng ? `${plot.lat}, ${plot.lng}` : '',
              ltr: true,
            },
          ]}
        />
      </DetailHeader>

      <section className={classes.section}>
        <h3 className={classes.heading}>{label('approval')}</h3>
        <Group gap="sm">
          <ApprovalBadge plot={plot} />
          {plot.approved_at && plot.approved_by && (
            <Text size="sm">
              {t('master.plots.approvedBy', {
                name: plot.approved_by.display_name,
                date: formatDate(new Date(plot.approved_at)),
              })}
            </Text>
          )}
          {!plot.approved_at && !plot.is_archived && can('master.plot.approve') && (
            <Button mih={44} onClick={show('approve')}>
              {label('approve')}
            </Button>
          )}
        </Group>
      </section>

      <section className={classes.section}>
        <Group justify="space-between" align="center">
          <h3 className={classes.heading}>{label('owners')}</h3>
          {editable && !plot.is_archived && (
            <Button variant="default" mih={44} onClick={show('owner')}>
              {label('setOwner')}
            </Button>
          )}
        </Group>
        <Owners plot={plot} />
      </section>

      <LinkedProjects filter={{ plot: plot.id }} />

      {open === 'edit' && (
        <PlotForm plot={plot} onClose={close} onSaved={() => setMessage(t('master.saved'))} />
      )}
      {open === 'owner' && (
        <OwnerDialog plot={plot} onClose={close} onSaved={() => setMessage(label('ownerDone'))} />
      )}
      {open === 'approve' && (
        <ApproveDialog
          plot={plot}
          onClose={close}
          onDone={() => setMessage(label('approvedDone'))}
        />
      )}
    </div>
  );
}

export function PlotPage() {
  const { t } = useTranslation();
  const id = Number(useParams().id);
  const { data, error } = useMasterPlotsRetrieve(id);

  return (
    <div className={classes.page}>
      <Link to={ROUTES.plots} className={classes.link}>
        {t('master.plots.back')}
      </Link>
      {data ? <PlotSheet key={data.id} plot={data} /> : <QueryPending error={error} />}
    </div>
  );
}
