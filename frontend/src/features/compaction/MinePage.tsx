// «مهامي — الدمك» (old dmk technician tasks): the tests assigned to me, urgent first.
import { Badge, Button, Stack, Text } from '@mantine/core';
import { useTranslation } from 'react-i18next';
import { Link } from 'react-router';

import { useCompactionMine } from '@/api/generated/compaction/compaction';
import adminClasses from '@/features/admin/admin.module.css';
import { QueryPending } from '@/features/admin/QueryPending';

import { TrialBadge } from './Badges';
import { entryPath } from './shared';

export function MinePage() {
  const { t } = useTranslation();
  const { data, error } = useCompactionMine({ query: { staleTime: 0 } });
  if (!data) return <QueryPending error={error} />;

  return (
    <div className={adminClasses.page}>
      {data.length === 0 ? (
        <Text c="dimmed">{t('compaction.mine.empty')}</Text>
      ) : (
        <Stack component="ul" gap="md" p={0} style={{ listStyle: 'none' }}>
          {data.map((row) => (
            <li key={row.id} className={adminClasses.sheet} style={{ padding: 16 }}>
              <Stack gap={6}>
                <Text fw={600}>
                  <bdi dir="ltr">{row.number}</bdi> — <bdi>{row.customer_name}</bdi>{' '}
                  {row.urgent && (
                    <Badge color="clay" variant="light" tt="none">
                      {t('compaction.urgent')}
                    </Badge>
                  )}{' '}
                  {row.is_trial && <TrialBadge />}
                </Text>
                <Text c="dimmed">
                  {row.project_text || row.address || '—'} — {t('compaction.detail.required')}{' '}
                  {row.required}%
                </Text>
                {row.return_reason && (
                  <Text c="clay" size="sm">
                    {t('compaction.detail.returnedBecause')}: {row.return_reason}
                  </Text>
                )}
                <Button component={Link} to={entryPath(row.id)} mih={48} w="fit-content">
                  {t('compaction.mine.open')}
                </Button>
              </Stack>
            </li>
          ))}
        </Stack>
      )}
    </div>
  );
}
