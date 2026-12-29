// «طلب دمك» (old dmk detail): the request, its actions by step and right, the points with
// their results and photos, and the log. Payment shows only with `lab.money.view`.
import {
  Alert,
  Button,
  Checkbox,
  Group,
  SegmentedControl,
  Select,
  Table,
  Text,
} from '@mantine/core';
import { useMutation } from '@tanstack/react-query';
import { useState } from 'react';
import { useTranslation } from 'react-i18next';
import { Link, useParams } from 'react-router';

import {
  compactionApprove,
  compactionAssign,
  compactionCheck,
  compactionPayment,
  compactionReturn,
  useCompactionRetrieve,
  useCompactionTechnicians,
} from '@/api/generated/compaction/compaction';
import type { CompactionPaymentRequest, CompactionRequestDetail } from '@/api/generated/model';

type PayStatus = CompactionPaymentRequest['pay_status'];
import adminClasses from '@/features/admin/admin.module.css';
import { QueryPending } from '@/features/admin/QueryPending';
import { useCurrentUser } from '@/features/auth/session';
import { DetailHeader, Facts } from '@/features/master/Detail';
import { useCan } from '@/features/master/shared';
import { TextDialog } from '@/features/soil/TextDialog';
import { errorMessage } from '@/i18n/errors';

import { PassBadge, ResultBadge, StateBadge, TrialBadge } from './Badges';
import {
  contractPath,
  entryPath,
  FINAL,
  MANAGE,
  MONEY,
  photoUrl,
  reportPath,
  useRefreshCompaction,
} from './shared';

function Assign({ row, onDone }: { row: CompactionRequestDetail; onDone: () => void }) {
  const { t } = useTranslation();
  const { data: technicians } = useCompactionTechnicians();
  const [technician, setTechnician] = useState<string | null>(
    row.technician === null ? null : String(row.technician),
  );
  const [urgent, setUrgent] = useState(row.urgent);
  const assign = useMutation({
    mutationFn: () => compactionAssign(row.id, { technician: Number(technician), urgent }),
    onSuccess: onDone,
  });
  return (
    <Group align="flex-end" gap="sm">
      <Select
        label={t('compaction.detail.technician')}
        value={technician}
        onChange={setTechnician}
        data={(technicians ?? []).map((item) => ({ value: String(item.id), label: item.name }))}
        comboboxProps={{ hideDetached: false }}
      />
      <Checkbox
        label={t('compaction.urgent')}
        checked={urgent}
        onChange={(event) => setUrgent(event.currentTarget.checked)}
        mb="xs"
      />
      <Button
        mih={44}
        disabled={!technician}
        loading={assign.isPending}
        onClick={() => assign.mutate()}
      >
        {t('compaction.detail.assign')}
      </Button>
      {assign.error ? (
        <Text c="clay" size="sm" role="alert">
          {errorMessage(assign.error)}
        </Text>
      ) : null}
    </Group>
  );
}

function Payment({ row, onDone }: { row: CompactionRequestDetail; onDone: () => void }) {
  const { t } = useTranslation();
  const pay = useMutation({
    mutationFn: (value: PayStatus) => compactionPayment(row.id, { pay_status: value }),
    onSuccess: onDone,
  });
  if (row.pay_status === null) return null;
  if (row.pay_status === 'contract') return <Text>{t('compaction.pay.contract')}</Text>;
  return (
    <SegmentedControl
      aria-label={t('compaction.detail.pay')}
      value={row.pay_status}
      disabled={pay.isPending}
      onChange={(value) => pay.mutate(value)}
      data={(['unpaid', 'paid'] as const).map((value) => ({
        value,
        label: t(`compaction.pay.${value}`),
      }))}
    />
  );
}

export function DetailPage() {
  const { t } = useTranslation();
  const id = Number(useParams().id);
  const can = useCan();
  const { data: user } = useCurrentUser();
  const refresh = useRefreshCompaction();
  const { data: row, error } = useCompactionRetrieve(id, { query: { staleTime: 0 } });
  const [message, setMessage] = useState('');
  const [returning, setReturning] = useState(false);
  const label = (name: string) => t(`compaction.detail.${name}`);
  const done = (text: string) => async () => {
    setMessage(text);
    await refresh();
  };
  const check = useMutation({
    mutationFn: () => compactionCheck(id),
    onSuccess: done(label('checked')),
  });
  const approve = useMutation({
    mutationFn: () => compactionApprove(id),
    onSuccess: done(label('approvedMessage')),
  });

  if (!row) return <QueryPending error={error} />;
  const manager = can(MANAGE);
  const finalApprover = can(FINAL);
  const mine = row.technician === user?.id;
  const actionError = check.error ?? approve.error;

  return (
    <div className={adminClasses.page}>
      <DetailHeader
        title={row.customer_name}
        code={row.number}
        archived={false}
        message={message}
        actions={
          <>
            {row.state === 'assigned' && mine && (
              <Button component={Link} to={entryPath(row.id)} mih={44}>
                {label('entry')}
              </Button>
            )}
            {row.state === 'review' && manager && (
              <Button
                mih={44}
                color="green"
                loading={check.isPending}
                onClick={() => check.mutate()}
              >
                {label('check')}
              </Button>
            )}
            {row.state === 'decided' && finalApprover && (
              <Button
                mih={44}
                color="green"
                loading={approve.isPending}
                onClick={() => approve.mutate()}
              >
                {label('approve')}
              </Button>
            )}
            {((row.state === 'review' && manager) ||
              (row.state === 'decided' && finalApprover)) && (
              <Button mih={44} variant="default" onClick={() => setReturning(true)}>
                {label('return')}
              </Button>
            )}
            <Button component={Link} to={reportPath(row.id)} mih={44} variant="default">
              {label('report')}
            </Button>
          </>
        }
      >
        <Group gap="xs">
          <StateBadge state={row.state} />
          <ResultBadge result={row.result} />
          {row.is_trial && <TrialBadge />}
        </Group>
      </DetailHeader>
      {actionError ? (
        <Alert color="clay" variant="light" role="alert">
          {errorMessage(actionError)}
        </Alert>
      ) : null}
      {row.return_reason && row.state === 'assigned' && (
        <Alert color="sand" variant="light">
          {label('returnedBecause')}: {row.return_reason}
        </Alert>
      )}
      <Facts
        items={[
          { label: label('template'), value: t(`compaction.templates.${row.template}`) },
          { label: label('project'), value: row.project_text },
          { label: label('address'), value: row.address },
          { label: label('plot'), value: row.plot_number, ltr: true },
          { label: label('required'), value: `${String(row.required)}%`, ltr: true },
          { label: label('technician'), value: row.technician_name },
          {
            label: label('contract'),
            value: row.contract ? (
              <Link to={contractPath(row.contract)} className={adminClasses.link}>
                <bdi dir="ltr">{row.contract_number}</bdi>
              </Link>
            ) : (
              ''
            ),
          },
          { label: label('mdd'), value: row.mdd ?? '', ltr: true },
          { label: label('omc'), value: row.omc ?? '', ltr: true },
          { label: label('layer'), value: String(row.layer_thk), ltr: true },
          { label: label('material'), value: row.material, ltr: true },
          { label: label('location'), value: row.test_location },
          { label: label('date'), value: row.test_date ?? '', ltr: true },
        ]}
      />
      {manager && can(MONEY) && (
        <section aria-label={label('pay')}>
          <Text fw={600}>{label('pay')}</Text>
          <Payment row={row} onDone={() => void done(label('paySaved'))()} />
        </section>
      )}
      {manager && ['paid', 'assigned'].includes(row.state) && (
        <section aria-label={label('assign')}>
          <Assign row={row} onDone={() => void done(label('assigned'))()} />
        </section>
      )}
      {manager && row.state === 'new' && <Text c="dimmed">{label('unpaidHint')}</Text>}

      <section aria-labelledby="points-title" className={adminClasses.sheet}>
        <Text id="points-title" fw={600} p="sm">
          {label('points')}
        </Text>
        {row.points.length === 0 ? (
          <Text c="dimmed" p="sm">
            {label('noPoints')}
          </Text>
        ) : (
          <Table className={adminClasses.table}>
            <Table.Thead>
              <Table.Tr>
                <Table.Th>{t('compaction.entry.label')}</Table.Th>
                <Table.Th>{t('compaction.entry.wc')}</Table.Th>
                <Table.Th>{t('compaction.entry.wet')}</Table.Th>
                <Table.Th>{t('compaction.entry.dry')}</Table.Th>
                <Table.Th>{t('compaction.entry.pct')}</Table.Th>
                <Table.Th>{t('compaction.entry.result')}</Table.Th>
                <Table.Th>{t('compaction.entry.photos')}</Table.Th>
              </Table.Tr>
            </Table.Thead>
            <Table.Tbody>
              {row.points.map((point) => (
                <Table.Tr key={point.id}>
                  <Table.Td data-label={t('compaction.entry.label')}>{point.label}</Table.Td>
                  <Table.Td data-label={t('compaction.entry.wc')} className="num">
                    {point.wc ?? '—'}
                  </Table.Td>
                  <Table.Td data-label={t('compaction.entry.wet')} className="num">
                    {point.wet ?? '—'}
                  </Table.Td>
                  <Table.Td data-label={t('compaction.entry.dry')} className="num">
                    {point.dry ?? '—'}
                  </Table.Td>
                  <Table.Td data-label={t('compaction.entry.pct')} className="num">
                    {point.pct ?? '—'}
                  </Table.Td>
                  <Table.Td data-label={t('compaction.entry.result')}>
                    <PassBadge passed={point.passed} />
                  </Table.Td>
                  <Table.Td data-label={t('compaction.entry.photos')}>
                    <Group gap={4}>
                      {point.photos.map((photo) => (
                        <a
                          key={photo.id}
                          href={photoUrl(row.id, photo.id)}
                          target="_blank"
                          rel="noreferrer"
                        >
                          <img
                            src={photoUrl(row.id, photo.id)}
                            alt={t('compaction.entry.photoOf', { label: point.label })}
                            width={48}
                            height={48}
                            style={{ objectFit: 'cover', borderRadius: 4 }}
                          />
                        </a>
                      ))}
                    </Group>
                  </Table.Td>
                </Table.Tr>
              ))}
            </Table.Tbody>
          </Table>
        )}
      </section>

      <section aria-labelledby="log-title">
        <Text id="log-title" fw={600}>
          {label('log')}
        </Text>
        <ul>
          {row.events.map((event) => (
            <li key={event.id}>
              <Text size="sm">
                <bdi dir="ltr" className="num">
                  {event.at.slice(0, 16).replace('T', ' ')}
                </bdi>{' '}
                — {event.text} — <bdi>{event.actor_name}</bdi>
              </Text>
            </li>
          ))}
        </ul>
      </section>
      {returning && (
        <TextDialog
          title={label('return')}
          label={label('returnReason')}
          submitLabel={label('return')}
          field="reason"
          required
          run={(reason) => compactionReturn(row.id, { reason })}
          onDone={() => void done(label('returned'))()}
          onClose={() => setReturning(false)}
        />
      )}
    </div>
  );
}
