// «عقد دمك جديد»: per point (monthly invoices: price per point) or per trip (the contract
// value and trips, with «اختبار عينة» and «استلام منسوب» included). A trip contract with a
// sample test creates its linked sample «ضمن العقد» (D-147 #2).
import {
  Alert,
  Button,
  Checkbox,
  Group,
  SegmentedControl,
  Select,
  Stack,
  TextInput,
  Title,
} from '@mantine/core';
import { useMutation } from '@tanstack/react-query';
import { useState, type SyntheticEvent } from 'react';
import { useTranslation } from 'react-i18next';
import { Link, useNavigate } from 'react-router';

import { compactionContractsCreate } from '@/api/generated/compaction/compaction';
import type {
  CompactionContractCreateRequest,
  CompactionContractTypeEnum,
  CompactionSampleTypeEnum,
} from '@/api/generated/model';
import adminClasses from '@/features/admin/admin.module.css';
import { RecordPicker, type PickedRecord } from '@/features/master/RecordPicker';
import { useCan } from '@/features/master/shared';
import { toNumber } from '@/features/receipts/shared';
import { errorMessage, fieldErrors } from '@/i18n/errors';

import { COMPACTION_ROUTES, contractPath, MONEY, useRefreshCompaction } from './shared';

const SAMPLE_TYPES = [
  'subgrade',
  'subbase',
  'abc',
] as const satisfies readonly CompactionSampleTypeEnum[];

function decimal(text: string): string | null {
  const value = toNumber(text);
  return value === null ? null : String(value);
}

export function ContractNewPage() {
  const { t } = useTranslation();
  const can = useCan();
  const navigate = useNavigate();
  const refresh = useRefreshCompaction();
  const [customer, setCustomer] = useState<PickedRecord | null>(null);
  const [ctype, setCtype] = useState<CompactionContractTypeEnum>('point');
  const [projectText, setProjectText] = useState('');
  const [plot, setPlot] = useState('');
  const [pointPrice, setPointPrice] = useState('');
  const [value, setValue] = useState('');
  const [trips, setTrips] = useState('');
  const [paid, setPaid] = useState('');
  const [includesSample, setIncludesSample] = useState(false);
  const [sampleType, setSampleType] = useState<CompactionSampleTypeEnum | null>(null);
  const [includesLevel, setIncludesLevel] = useState(false);
  const [trial, setTrial] = useState(false);
  const money = can(MONEY);
  const label = (name: string) => t(`compaction.contracts.${name}`);
  const trip = ctype === 'trip';

  const create = useMutation({
    mutationFn: () => {
      const body: CompactionContractCreateRequest = {
        customer: customer?.id ?? 0,
        ctype,
        project_text: projectText,
        plot_number: plot,
        is_trial: trial,
        ...(money && !trip && { point_price: decimal(pointPrice) }),
        ...(money && trip && { value: decimal(value) }),
        ...(money && { paid_amount: decimal(paid) }),
        ...(trip && {
          trips: toNumber(trips),
          includes_sample: includesSample,
          includes_level: includesLevel,
        }),
        ...(trip && includesSample && sampleType && { sample_type: sampleType }),
      };
      return compactionContractsCreate(body);
    },
    onSuccess: async (row) => {
      await refresh();
      void navigate(contractPath(row.id));
    },
  });
  const errors = fieldErrors(create.error);
  const error = (name: string) => errors[name]?.join(' ');
  const submit = (event: SyntheticEvent) => {
    event.preventDefault();
    create.mutate();
  };

  return (
    <div className={adminClasses.page}>
      <Title order={2}>{label('newTitle')}</Title>
      <form onSubmit={submit} noValidate>
        <Stack maw={640} gap="md">
          <RecordPicker
            kind="customers"
            label={label('client')}
            value={customer}
            onChange={setCustomer}
            error={error('customer')}
            required
          />
          <SegmentedControl
            aria-label={label('type')}
            value={ctype}
            onChange={(next) => setCtype(next)}
            data={(['point', 'trip'] as const).map((next) => ({
              value: next,
              label: label(`types.${next}`),
            }))}
          />
          <TextInput
            label={label('project')}
            value={projectText}
            onChange={(event) => setProjectText(event.currentTarget.value)}
          />
          <TextInput
            label={label('plot')}
            value={plot}
            onChange={(event) => setPlot(event.currentTarget.value)}
          />
          {money && !trip && (
            <TextInput
              label={label('pointPrice')}
              inputMode="decimal"
              dir="ltr"
              value={pointPrice}
              error={error('point_price')}
              onChange={(event) => setPointPrice(event.currentTarget.value)}
            />
          )}
          {money && trip && (
            <TextInput
              label={label('value')}
              inputMode="decimal"
              dir="ltr"
              value={value}
              error={error('value')}
              onChange={(event) => setValue(event.currentTarget.value)}
            />
          )}
          {trip && (
            <TextInput
              label={label('trips')}
              inputMode="numeric"
              dir="ltr"
              value={trips}
              error={error('trips')}
              onChange={(event) => setTrips(event.currentTarget.value)}
            />
          )}
          {money && (
            <TextInput
              label={label('paid')}
              inputMode="decimal"
              dir="ltr"
              value={paid}
              error={error('paid_amount')}
              onChange={(event) => setPaid(event.currentTarget.value)}
            />
          )}
          {trip && (
            <>
              <Checkbox
                label={label('includesSample')}
                checked={includesSample}
                onChange={(event) => setIncludesSample(event.currentTarget.checked)}
              />
              {includesSample && (
                <Select
                  label={label('sampleType')}
                  value={sampleType}
                  error={error('sample_type')}
                  onChange={(next) => setSampleType(next)}
                  data={SAMPLE_TYPES.map((next) => ({
                    value: next,
                    label: label(`sampleTypes.${next}`),
                  }))}
                  comboboxProps={{ hideDetached: false }}
                />
              )}
              <Checkbox
                label={label('includesLevel')}
                checked={includesLevel}
                onChange={(event) => setIncludesLevel(event.currentTarget.checked)}
              />
            </>
          )}
          <Checkbox
            label={t('compaction.form.trial')}
            checked={trial}
            onChange={(event) => setTrial(event.currentTarget.checked)}
          />
          {create.error && !Object.keys(errors).length ? (
            <Alert color="clay" variant="light" role="alert">
              {errorMessage(create.error)}
            </Alert>
          ) : null}
          <Group justify="flex-end">
            <Button component={Link} to={COMPACTION_ROUTES.contracts} variant="default" mih={44}>
              {t('common.cancel')}
            </Button>
            <Button type="submit" mih={44} loading={create.isPending} disabled={!customer}>
              {label('create')}
            </Button>
          </Group>
        </Stack>
      </form>
    </div>
  );
}
