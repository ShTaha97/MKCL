// «الاعتماد النهائي — الدمك» (old dmk final list, `lab.final_approve`): one card per checked
// request with its result; approval issues the report, a return needs a reason.
import { Button, Group, Stack, Text } from '@mantine/core';
import { useMutation } from '@tanstack/react-query';
import { useState } from 'react';
import { useTranslation } from 'react-i18next';
import { Link } from 'react-router';

import {
  compactionApprove,
  compactionReturn,
  useCompactionFinal,
} from '@/api/generated/compaction/compaction';
import type { CompactionRequest } from '@/api/generated/model';
import adminClasses from '@/features/admin/admin.module.css';
import { QueryPending } from '@/features/admin/QueryPending';
import { TextDialog } from '@/features/soil/TextDialog';
import { errorMessage } from '@/i18n/errors';

import { ResultBadge, TrialBadge } from './Badges';
import { reportPath, requestPath, useRefreshCompaction } from './shared';

function Card({
  row,
  onDone,
  onReturn,
}: {
  row: CompactionRequest;
  onDone: (message: string) => void;
  onReturn: (row: CompactionRequest) => void;
}) {
  const { t } = useTranslation();
  const approve = useMutation({
    mutationFn: () => compactionApprove(row.id),
    onSuccess: () => onDone(t('compaction.final.approved', { number: row.number })),
  });
  return (
    <li className={adminClasses.sheet} style={{ padding: 16 }}>
      <Stack gap={6}>
        <Group gap="xs">
          <Link to={requestPath(row.id)} className={adminClasses.link}>
            <bdi dir="ltr">{row.number}</bdi>
          </Link>
          <ResultBadge result={row.result} />
          {row.is_trial && <TrialBadge />}
        </Group>
        <Text>
          <bdi>{row.customer_name}</bdi> — {row.project_text || row.address || '—'}
        </Text>
        <Text size="sm" c="dimmed">
          {t('compaction.detail.technician')}: <bdi>{row.technician_name}</bdi>
        </Text>
        {approve.error ? (
          <Text c="clay" size="sm" role="alert">
            {errorMessage(approve.error)}
          </Text>
        ) : null}
        <Group gap="sm">
          <Button
            mih={44}
            color="green"
            loading={approve.isPending}
            aria-label={`${t('compaction.final.approve')}: ${row.number}`}
            onClick={() => approve.mutate()}
          >
            {t('compaction.final.approve')}
          </Button>
          <Button mih={44} variant="default" onClick={() => onReturn(row)}>
            {t('compaction.detail.return')}
          </Button>
          <Button component={Link} to={reportPath(row.id)} mih={44} variant="subtle">
            {t('compaction.detail.report')}
          </Button>
        </Group>
      </Stack>
    </li>
  );
}

export function FinalPage() {
  const { t } = useTranslation();
  const refresh = useRefreshCompaction();
  const { data, error } = useCompactionFinal({ query: { staleTime: 0 } });
  const [message, setMessage] = useState('');
  const [returning, setReturning] = useState<CompactionRequest | null>(null);
  const done = (text: string) => {
    setMessage(text);
    void refresh();
  };

  return (
    <div className={adminClasses.page}>
      <Text role="status" c="green" fw={500}>
        {message}
      </Text>
      {!data ? (
        <QueryPending error={error} />
      ) : data.length === 0 ? (
        <Text c="dimmed">{t('compaction.final.empty')}</Text>
      ) : (
        <Stack component="ul" gap="md" p={0} style={{ listStyle: 'none' }}>
          {data.map((row) => (
            <Card key={row.id} row={row} onDone={done} onReturn={setReturning} />
          ))}
        </Stack>
      )}
      {returning && (
        <TextDialog
          title={t('compaction.detail.return')}
          label={t('compaction.detail.returnReason')}
          submitLabel={t('compaction.detail.return')}
          field="reason"
          required
          run={(reason) => compactionReturn(returning.id, { reason })}
          onDone={() => done(t('compaction.detail.returned'))}
          onClose={() => setReturning(null)}
        />
      )}
    </div>
  );
}
