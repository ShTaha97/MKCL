// «عقد دمك»: the contract, its linked sample «ضمن العقد», the level receipt it includes
// (picked here; the receipt's payment becomes «ضمن العقد», D-147 #2) and its requests.
import { Alert, Badge, Button, Group, Select, Stack, Text } from '@mantine/core';
import { useDebouncedValue } from '@mantine/hooks';
import { useMutation } from '@tanstack/react-query';
import { useState } from 'react';
import { useTranslation } from 'react-i18next';
import { Link, useParams } from 'react-router';

import {
  compactionContractsLinkReceipt,
  useCompactionContractsRetrieve,
  useCompactionList,
} from '@/api/generated/compaction/compaction';
import type { CompactionContract } from '@/api/generated/model';
import { useReceiptsList } from '@/api/generated/receipts/receipts';
import adminClasses from '@/features/admin/admin.module.css';
import { QueryPending } from '@/features/admin/QueryPending';
import { DetailHeader, Facts } from '@/features/master/Detail';
import { errorMessage, fieldErrors } from '@/i18n/errors';

import { StateBadge, TrialBadge } from './Badges';
import { COMPACTION_ROUTES, requestPath, useRefreshCompaction } from './shared';

function LinkReceipt({ contract, onDone }: { contract: CompactionContract; onDone: () => void }) {
  const { t } = useTranslation();
  const [search, setSearch] = useState('');
  const [q] = useDebouncedValue(search.trim(), 250);
  const [picked, setPicked] = useState<string | null>(null);
  const { data } = useReceiptsList(q ? { q } : {});
  const link = useMutation({
    mutationFn: () => compactionContractsLinkReceipt(contract.id, { receipt: Number(picked) }),
    onSuccess: onDone,
  });
  const errors = Object.values(fieldErrors(link.error)).flat();
  return (
    <Stack gap="xs">
      <Group align="flex-end" gap="sm">
        <Select
          label={t('compaction.contracts.receiptPick')}
          searchable
          searchValue={search}
          onSearchChange={setSearch}
          filter={({ options }) => options}
          value={picked}
          onChange={setPicked}
          data={(data?.results ?? []).map((row) => ({
            value: String(row.id),
            label: `${row.letter_number} — ${row.client_name}`,
          }))}
          comboboxProps={{ hideDetached: false }}
        />
        <Button mih={44} disabled={!picked} loading={link.isPending} onClick={() => link.mutate()}>
          {t('compaction.contracts.linkReceipt')}
        </Button>
      </Group>
      {link.error ? (
        <Alert color="clay" variant="light" role="alert">
          {errors.length ? errors.join(' ') : errorMessage(link.error)}
        </Alert>
      ) : null}
    </Stack>
  );
}

export function ContractDetailPage() {
  const { t } = useTranslation();
  const id = Number(useParams().id);
  const refresh = useRefreshCompaction();
  const [message, setMessage] = useState('');
  const { data: contract, error } = useCompactionContractsRetrieve(id, { query: { staleTime: 0 } });
  const { data: requests } = useCompactionList({ contract: id });
  const label = (name: string) => t(`compaction.contracts.${name}`);
  if (!contract) return <QueryPending error={error} />;
  const yesNo = (value: boolean) => t(value ? 'compaction.yes' : 'compaction.no');

  return (
    <div className={adminClasses.page}>
      <DetailHeader
        title={contract.customer_name}
        code={contract.number}
        archived={false}
        message={message}
        actions={
          <Button component={Link} to={COMPACTION_ROUTES.new} mih={44} variant="default">
            {t('compaction.list.newRequest')}
          </Button>
        }
      >
        <Group gap="xs">
          <Badge variant="light" tt="none">
            {label(`types.${contract.ctype}`)}
          </Badge>
          {contract.is_trial && <TrialBadge />}
        </Group>
      </DetailHeader>
      <Facts
        items={[
          { label: label('project'), value: contract.project_text },
          { label: label('plot'), value: contract.plot_number, ltr: true },
          ...(contract.ctype === 'point'
            ? [
                { label: label('pointPrice'), value: contract.point_price ?? '', ltr: true },
                { label: label('points'), value: String(contract.points), ltr: true },
              ]
            : [
                { label: label('value'), value: contract.value ?? '', ltr: true },
                { label: label('trips'), value: String(contract.trips ?? ''), ltr: true },
              ]),
          { label: label('total'), value: contract.total ?? '', ltr: true },
          { label: label('paid'), value: contract.paid_amount ?? '', ltr: true },
          { label: label('payLabel'), value: contract.pay_label ?? '' },
          { label: label('includesSample'), value: yesNo(contract.includes_sample) },
          { label: label('sample'), value: contract.sample_code, ltr: true },
          {
            label: label('samplePay'),
            value: contract.sample_code ? t('compaction.pay.contract') : '',
          },
          { label: label('includesLevel'), value: yesNo(contract.includes_level) },
          { label: label('receipt'), value: contract.receipt_number, ltr: true },
        ]}
      />
      {contract.includes_level && !contract.receipt && (
        <LinkReceipt
          contract={contract}
          onDone={() => {
            setMessage(label('linked'));
            void refresh();
          }}
        />
      )}
      <section aria-labelledby="contract-requests">
        <Text id="contract-requests" fw={600}>
          {label('requests')}
        </Text>
        {requests?.results.length ? (
          <ul>
            {requests.results.map((row) => (
              <li key={row.id}>
                <Link to={requestPath(row.id)} className={adminClasses.link}>
                  <bdi dir="ltr">{row.number}</bdi>
                </Link>{' '}
                <StateBadge state={row.state} />
              </li>
            ))}
          </ul>
        ) : (
          <Text c="dimmed">{label('noRequests')}</Text>
        )}
      </section>
    </div>
  );
}
