// One sample (old sampOne): its details, the lab receipt with photos, the tests with
// assignment and result files, extra-test requests, and «صدر» for the engineer.
import {
  Alert,
  Anchor,
  Button,
  FileInput,
  Group,
  SegmentedControl,
  Select,
  Stack,
  Table,
  Text,
  TextInput,
  Title,
} from '@mantine/core';
import { useMutation } from '@tanstack/react-query';
import { useState, type ReactNode } from 'react';
import { useTranslation } from 'react-i18next';
import { Link, useParams } from 'react-router';

import type { SampleDetail, SampleTest } from '@/api/generated/model';
import {
  samplesAssign,
  samplesExtraDecide,
  samplesExtraRequest,
  samplesIssue,
  samplesReceive,
  samplesResult,
  useSamplesCatalogue,
  useSamplesRetrieve,
  useSamplesTesters,
} from '@/api/generated/samples/samples';
import adminClasses from '@/features/admin/admin.module.css';
import { QueryPending } from '@/features/admin/QueryPending';
import { errorMessage } from '@/i18n/errors';
import { uploadFile } from '@/lib/upload';

import { SampleStateBadge, SampleTrialBadge } from './Badges';
import classes from './samples.module.css';
import { minPhotos, photoUrl, resultUrl, SAMPLE_ROUTES, useRefreshSamples } from './shared';

const RECEIVED = ['in_lab', 'testing', 'checking'];

export function DetailPage() {
  const { t } = useTranslation();
  const id = Number(useParams().id);
  const { data: sample, error } = useSamplesRetrieve(id, { query: { staleTime: 0 } });
  if (!sample) return <QueryPending error={error} />;
  const label = (name: string) => t(`samples.detail.${name}`);
  const rows: [string, ReactNode][] = [
    [label('client'), <bdi key="c">{sample.customer_name}</bdi>],
    [label('type'), t(`samples.types.${sample.sample_type}`)],
    [label('project'), sample.project_text],
    [label('material'), sample.material],
    [label('quantity'), sample.quantity],
    [label('delivery'), t(`samples.deliveries.${sample.delivery}`)],
    [label('department'), sample.department],
    [label('requestNo'), sample.request_no],
    [label('reportNo'), sample.report_no],
    [label('receivedOn'), sample.received_on ?? '—'],
    [label('disposeOn'), sample.dispose_on],
  ];
  return (
    <div className={classes.page}>
      <Link to={SAMPLE_ROUTES.list} className={adminClasses.link}>
        {t('samples.back')}
      </Link>
      <div className={adminClasses.sheet}>
        <Stack p="lg" gap="md">
          <Group gap="sm">
            <Title order={2}>
              <span dir="ltr" className="num" data-testid="sample-code">
                {sample.code}
              </span>
            </Title>
            <SampleStateBadge state={sample.state} />
            {sample.is_trial && <SampleTrialBadge />}
          </Group>
          <div className={classes.grid}>
            {rows.map(([name, value]) => (
              <div key={name}>
                <Text size="sm" c="dimmed">
                  {name}
                </Text>
                <Text>{value || '—'}</Text>
              </div>
            ))}
          </div>
        </Stack>
      </div>
      {sample.state === 'new' ? <ReceivePanel sample={sample} /> : <Photos sample={sample} />}
      <TestsPanel sample={sample} />
      {RECEIVED.includes(sample.state) && <ExtraPanel sample={sample} />}
      {sample.can_approve && sample.state === 'checking' && <IssuePanel sample={sample} />}
    </div>
  );
}

function useAction<T>(run: (value: T) => Promise<unknown>) {
  const refresh = useRefreshSamples();
  return useMutation({ mutationFn: run, onSuccess: refresh });
}

function Failure({ error }: { error: unknown }) {
  if (!error) return null;
  return (
    <Alert color="clay" variant="light">
      {errorMessage(error)}
    </Alert>
  );
}

function ReceivePanel({ sample }: { sample: SampleDetail }) {
  const { t } = useTranslation();
  const [mode, setMode] = useState<'client' | 'tech'>('client');
  const [photos, setPhotos] = useState<File[]>([]);
  const needed = minPhotos(mode);
  const receive = useAction(async () => {
    const ids: string[] = [];
    for (const photo of photos) ids.push(await uploadFile(photo, { kind: 'image' }));
    return samplesReceive(sample.id, { mode, photos: ids });
  });
  const label = (name: string) => t(`samples.receive.${name}`);
  return (
    <section className={adminClasses.sheet} aria-labelledby="sample-receive">
      <Stack p="lg" gap="sm">
        <Title order={3} id="sample-receive">
          {label('title')}
        </Title>
        <SegmentedControl
          aria-label={label('mode')}
          value={mode}
          onChange={(value) => setMode(value === 'tech' ? 'tech' : 'client')}
          data={(['client', 'tech'] as const).map((value) => ({
            value,
            label: t(`samples.modes.${value}`),
          }))}
        />
        <FileInput
          label={label('photos')}
          description={t('samples.receive.needed', { count: needed })}
          accept="image/*"
          multiple
          clearable
          value={photos}
          onChange={setPhotos}
        />
        <Failure error={receive.error} />
        <Group>
          <Button
            mih={44}
            loading={receive.isPending}
            disabled={photos.length < needed}
            onClick={() => receive.mutate(undefined)}
          >
            {label('confirm')}
          </Button>
        </Group>
      </Stack>
    </section>
  );
}

function Photos({ sample }: { sample: SampleDetail }) {
  const { t } = useTranslation();
  if (sample.photos.length === 0) return null;
  return (
    <section className={adminClasses.sheet} aria-label={t('samples.receive.photosTitle')}>
      <Stack p="lg" gap="sm">
        <Text fw={600}>
          {t('samples.receive.photosTitle')} —{' '}
          {t(`samples.modes.${sample.received_mode || 'client'}`)} — {sample.received_by_name}
        </Text>
        <div className={classes.photos}>
          {sample.photos.map((photo, index) => (
            <a key={photo.id} href={photoUrl(sample.id, photo.id)} target="_blank" rel="noreferrer">
              <img
                src={photoUrl(sample.id, photo.id)}
                alt={t('samples.receive.photoAlt', { n: index + 1 })}
                loading="lazy"
              />
            </a>
          ))}
        </div>
      </Stack>
    </section>
  );
}

function TestsPanel({ sample }: { sample: SampleDetail }) {
  const { t } = useTranslation();
  const label = (name: string) => t(`samples.tests.${name}`);
  const testers = useSamplesTesters({ query: { enabled: sample.can_approve } });
  const received = RECEIVED.includes(sample.state);
  return (
    <section className={adminClasses.sheet} aria-labelledby="sample-tests">
      <Stack p="lg" gap="sm">
        <Title order={3} id="sample-tests">
          {label('title')}
        </Title>
        {!received && sample.state === 'new' && <Text c="dimmed">{label('afterReceipt')}</Text>}
        <Table className={adminClasses.table}>
          <Table.Thead>
            <Table.Tr>
              <Table.Th>{label('test')}</Table.Th>
              <Table.Th>{label('standard')}</Table.Th>
              <Table.Th>{label('assignee')}</Table.Th>
              <Table.Th>{label('result')}</Table.Th>
            </Table.Tr>
          </Table.Thead>
          <Table.Tbody>
            {sample.tests.map((test) => (
              <TestRow
                key={test.id}
                sample={sample}
                test={test}
                received={received}
                testers={(testers.data ?? []).map((item) => ({
                  value: String(item.id),
                  label: item.name,
                }))}
              />
            ))}
          </Table.Tbody>
        </Table>
      </Stack>
    </section>
  );
}

function TestRow({
  sample,
  test,
  received,
  testers,
}: {
  sample: SampleDetail;
  test: SampleTest;
  received: boolean;
  testers: { value: string; label: string }[];
}) {
  const { t } = useTranslation();
  const label = (name: string) => t(`samples.tests.${name}`);
  const assign = useAction((assignee: number) => samplesAssign(sample.id, test.id, { assignee }));
  const upload = useAction(async (file: File) => {
    const kind =
      file.type === 'application/pdf' ? 'pdf' : file.type.startsWith('image/') ? 'image' : 'xlsx';
    const stored = await uploadFile(file, { kind });
    return samplesResult(sample.id, test.id, { file: stored });
  });
  return (
    <Table.Tr>
      <Table.Td data-label={label('test')} className={adminClasses.primary}>
        {test.name}
        {test.added && (
          <Text size="xs" c="dimmed">
            {label('added')}: {test.reason}
          </Text>
        )}
      </Table.Td>
      <Table.Td data-label={label('standard')}>
        <span dir="ltr">{test.standard}</span>
      </Table.Td>
      <Table.Td data-label={label('assignee')}>
        {sample.can_approve && received && !test.done ? (
          <Select
            aria-label={`${label('assign')} ${test.name}`}
            placeholder={label('assign')}
            value={test.assignee === null ? null : String(test.assignee)}
            onChange={(value) => {
              if (value) assign.mutate(Number(value));
            }}
            data={testers}
            searchable
            comboboxProps={{ hideDetached: false }}
          />
        ) : (
          <bdi>{test.assignee_name || '—'}</bdi>
        )}
        <Failure error={assign.error} />
      </Table.Td>
      <Table.Td data-label={label('result')}>
        {test.done ? (
          <Anchor href={resultUrl(sample.id, test.id)} target="_blank" rel="noreferrer">
            {test.result_name || label('file')}
          </Anchor>
        ) : received ? (
          <FileInput
            aria-label={`${label('upload')} ${test.name}`}
            placeholder={label('upload')}
            accept="application/pdf,image/*,.xlsx"
            disabled={upload.isPending}
            onChange={(file) => {
              if (file) upload.mutate(file);
            }}
          />
        ) : (
          '—'
        )}
        <Failure error={upload.error} />
      </Table.Td>
    </Table.Tr>
  );
}

function ExtraPanel({ sample }: { sample: SampleDetail }) {
  const { t } = useTranslation();
  const label = (name: string) => t(`samples.extra.${name}`);
  const [key, setKey] = useState<string | null>(null);
  const [reason, setReason] = useState('');
  const request = useAction(() =>
    samplesExtraRequest(sample.id, { key: key ?? '', reason: reason.trim() }),
  );
  const decide = useAction(({ eid, approve }: { eid: number; approve: boolean }) =>
    samplesExtraDecide(sample.id, eid, { approve }),
  );
  const catalogue = useSamplesCatalogue();
  const names = new Map((catalogue.data?.tests ?? []).map((item) => [item.key, item.name]));
  const pending = sample.extra_requests.filter((item) => item.state === 'pending');
  return (
    <section className={adminClasses.sheet} aria-labelledby="sample-extra">
      <Stack p="lg" gap="sm">
        <Title order={3} id="sample-extra">
          {label('title')}
        </Title>
        {pending.map((item) => (
          <Group key={item.id} gap="sm">
            <Text>
              {item.name} — {item.reason} ({item.requested_by_name})
            </Text>
            {sample.can_approve && (
              <>
                <Button size="xs" onClick={() => decide.mutate({ eid: item.id, approve: true })}>
                  {label('approve')}
                </Button>
                <Button
                  size="xs"
                  variant="outline"
                  color="clay"
                  onClick={() => decide.mutate({ eid: item.id, approve: false })}
                >
                  {label('reject')}
                </Button>
              </>
            )}
          </Group>
        ))}
        <Failure error={decide.error} />
        {sample.extra_choices.length > 0 && (
          <Group align="flex-end">
            <Select
              label={label('test')}
              value={key}
              onChange={setKey}
              data={sample.extra_choices.map((value) => ({
                value,
                label: names.get(value) ?? value,
              }))}
              comboboxProps={{ hideDetached: false }}
            />
            <TextInput
              label={label('reason')}
              value={reason}
              onChange={(event) => setReason(event.currentTarget.value)}
            />
            <Button
              mih={36}
              disabled={!key || reason.trim() === ''}
              loading={request.isPending}
              onClick={() => request.mutate(undefined)}
            >
              {label('request')}
            </Button>
          </Group>
        )}
        <Failure error={request.error} />
      </Stack>
    </section>
  );
}

function IssuePanel({ sample }: { sample: SampleDetail }) {
  const { t } = useTranslation();
  const issue = useAction(() => samplesIssue(sample.id));
  return (
    <section className={adminClasses.sheet}>
      <Stack p="lg" gap="sm">
        <Text>{t('samples.issue.hint')}</Text>
        <Failure error={issue.error} />
        <Group>
          <Button
            mih={44}
            color="green"
            loading={issue.isPending}
            onClick={() => issue.mutate(undefined)}
          >
            {t('samples.issue.confirm')}
          </Button>
        </Group>
      </Stack>
    </section>
  );
}
