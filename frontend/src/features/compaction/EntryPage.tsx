// «إدخال نتائج الدمك» (old dmkEntry, iPad): the record (MDD, OMC, layer, material, place)
// and the points, each with water content, wet density and 1 to 3 photos. Dry density, the
// percentage and PASS/FAIL show as the technician types. «إرسال للتشييك» stays off until
// the entry is saved and complete; the server checks again and a resend is harmless.
import {
  Alert,
  Badge,
  Button,
  FileButton,
  Group,
  Select,
  SimpleGrid,
  Stack,
  Text,
  TextInput,
  Title,
} from '@mantine/core';
import { IconCamera, IconPlus, IconTrash } from '@tabler/icons-react';
import { useMutation } from '@tanstack/react-query';
import { useMemo, useState } from 'react';
import { useTranslation } from 'react-i18next';
import { Link, useParams } from 'react-router';

import {
  compactionEntry,
  compactionPhotosCreate,
  compactionPhotosDelete,
  compactionPointsCreate,
  compactionPointsDelete,
  compactionSend,
  useCompactionRetrieve,
} from '@/api/generated/compaction/compaction';
import type { CompactionMaterialEnum, CompactionRequestDetail } from '@/api/generated/model';
import adminClasses from '@/features/admin/admin.module.css';
import { QueryPending } from '@/features/admin/QueryPending';
import { errorMessage } from '@/i18n/errors';
import { uploadFile } from '@/lib/upload';

import { PassBadge } from './Badges';
import {
  livePoint,
  MATERIALS,
  MAX_PHOTOS,
  photoUrl,
  requestPath,
  useRefreshCompaction,
} from './shared';

interface PointDraft {
  id: number;
  label: string;
  wc: string;
  wet: string;
}

interface Draft {
  mdd: string;
  omc: string;
  layer_thk: string;
  material: CompactionMaterialEnum;
  test_location: string;
  points: PointDraft[];
}

function draftOf(row: CompactionRequestDetail): Draft {
  return {
    mdd: row.mdd ?? '',
    omc: row.omc ?? '',
    layer_thk: String(row.layer_thk),
    material: row.material,
    test_location: row.test_location,
    points: row.points.map((point) => ({
      id: point.id,
      label: point.label,
      wc: point.wc ?? '',
      wet: point.wet ?? '',
    })),
  };
}

function orNull(text: string): string | null {
  const value = text.trim();
  return value === '' ? null : value;
}

function Form({ row }: { row: CompactionRequestDetail }) {
  const { t } = useTranslation();
  const refresh = useRefreshCompaction();
  const initial = useMemo(() => draftOf(row), [row]);
  const [draft, setDraft] = useState<Draft>(initial);
  const [message, setMessage] = useState('');
  const dirty = JSON.stringify(draft) !== JSON.stringify(initial);
  const label = (name: string) => t(`compaction.entry.${name}`);

  const save = async () => {
    if (!dirty) return;
    const saved = await compactionEntry(row.id, {
      mdd: orNull(draft.mdd),
      omc: orNull(draft.omc),
      layer_thk: Number(draft.layer_thk) || row.layer_thk,
      material: draft.material,
      test_location: draft.test_location,
      points: draft.points.map((point) => ({
        id: point.id,
        label: point.label,
        wc: orNull(point.wc),
        wet: orNull(point.wet),
      })),
    });
    // The server's copy (its rounding) becomes the draft, so it is clean again.
    setDraft(draftOf(saved));
  };
  const act = useMutation({
    mutationFn: async (run: () => Promise<unknown>) => {
      await save();
      await run();
    },
    onSuccess: () => refresh(),
  });
  const send = useMutation({
    mutationFn: () =>
      compactionSend(row.id, { headers: { 'Idempotency-Key': crypto.randomUUID() } }),
    onSuccess: async () => {
      setMessage(label('sent'));
      await refresh();
    },
  });

  const setPoint = (id: number, patch: Partial<PointDraft>) =>
    setDraft((old) => ({
      ...old,
      points: old.points.map((point) => (point.id === id ? { ...point, ...patch } : point)),
    }));
  const missing = row.missing;
  const error = act.error ?? send.error;

  if (row.state !== 'assigned') {
    return (
      <Stack>
        <Text role="status" c="green" fw={500}>
          {message || t(`compaction.states.${row.state}`)}
        </Text>
        <Button component={Link} to={requestPath(row.id)} mih={48} variant="default">
          {label('back')}
        </Button>
      </Stack>
    );
  }

  return (
    <Stack gap="lg">
      <section aria-labelledby="record-title">
        <Title order={3} id="record-title">
          {label('record')}
        </Title>
        <SimpleGrid cols={{ base: 1, sm: 2 }}>
          <TextInput
            label={label('mdd')}
            inputMode="decimal"
            dir="ltr"
            size="lg"
            value={draft.mdd}
            onChange={(event) => setDraft({ ...draft, mdd: event.currentTarget.value })}
          />
          <TextInput
            label={label('omc')}
            inputMode="decimal"
            dir="ltr"
            size="lg"
            value={draft.omc}
            onChange={(event) => setDraft({ ...draft, omc: event.currentTarget.value })}
          />
          <TextInput
            label={label('layer')}
            inputMode="numeric"
            dir="ltr"
            size="lg"
            value={draft.layer_thk}
            onChange={(event) => setDraft({ ...draft, layer_thk: event.currentTarget.value })}
          />
          <Select
            label={label('material')}
            size="lg"
            allowDeselect={false}
            value={draft.material}
            onChange={(value) => setDraft({ ...draft, material: value ?? 'Subgrade' })}
            data={MATERIALS.map((value) => ({ value, label: value }))}
            comboboxProps={{ hideDetached: false }}
          />
          <TextInput
            label={label('location')}
            size="lg"
            value={draft.test_location}
            onChange={(event) => setDraft({ ...draft, test_location: event.currentTarget.value })}
          />
        </SimpleGrid>
      </section>

      <section aria-labelledby="points-title">
        <Title order={3} id="points-title">
          {label('points')}
        </Title>
        <Stack gap="md">
          {draft.points.map((point, index) => {
            const saved = row.points.find((item) => item.id === point.id);
            const live = livePoint(point.wet, point.wc, draft.mdd, row.required);
            const photos = saved?.photos ?? [];
            const name = point.label || String(index + 1);
            return (
              <div
                key={point.id}
                className={adminClasses.sheet}
                style={{ padding: 12 }}
                role="group"
                aria-label={t('compaction.entry.pointN', { n: name })}
              >
                <SimpleGrid cols={{ base: 1, sm: 3 }}>
                  <TextInput
                    label={label('label')}
                    size="lg"
                    value={point.label}
                    onChange={(event) => setPoint(point.id, { label: event.currentTarget.value })}
                  />
                  <TextInput
                    label={label('wc')}
                    inputMode="decimal"
                    dir="ltr"
                    size="lg"
                    value={point.wc}
                    onChange={(event) => setPoint(point.id, { wc: event.currentTarget.value })}
                  />
                  <TextInput
                    label={label('wet')}
                    inputMode="decimal"
                    dir="ltr"
                    size="lg"
                    value={point.wet}
                    onChange={(event) => setPoint(point.id, { wet: event.currentTarget.value })}
                  />
                </SimpleGrid>
                <Group mt="sm" gap="md">
                  <Text>
                    {label('dry')}:{' '}
                    <bdi dir="ltr" className="num">
                      {live.dry === null ? '—' : live.dry.toFixed(3)}
                    </bdi>
                  </Text>
                  <Text>
                    {label('pct')}:{' '}
                    <bdi dir="ltr" className="num">
                      {live.pct === null ? '—' : `${live.pct.toFixed(1)}%`}
                    </bdi>
                  </Text>
                  <PassBadge passed={live.passed} />
                </Group>
                <Group mt="sm" gap="sm">
                  {photos.map((photo) => (
                    <Group key={photo.id} gap={4}>
                      <img
                        src={photoUrl(row.id, photo.id)}
                        alt={t('compaction.entry.photoOf', { label: name })}
                        width={64}
                        height={64}
                        style={{ objectFit: 'cover', borderRadius: 4 }}
                      />
                      <Button
                        variant="subtle"
                        color="clay"
                        mih={48}
                        aria-label={label('removePhoto')}
                        onClick={() => act.mutate(() => compactionPhotosDelete(row.id, photo.id))}
                      >
                        <IconTrash size={20} aria-hidden="true" />
                      </Button>
                    </Group>
                  ))}
                  <FileButton
                    accept="image/*"
                    capture="environment"
                    disabled={photos.length >= MAX_PHOTOS}
                    onChange={(file) => {
                      if (!file) return;
                      act.mutate(async () => {
                        const stored = await uploadFile(file, { kind: 'image' });
                        await compactionPhotosCreate(row.id, point.id, { file: stored });
                      });
                    }}
                  >
                    {(props) => (
                      <Button
                        {...props}
                        mih={48}
                        variant="light"
                        leftSection={<IconCamera size={20} aria-hidden="true" />}
                        aria-label={`${label('addPhoto')} ${name}`}
                      >
                        {label('addPhoto')} ({photos.length}/{MAX_PHOTOS})
                      </Button>
                    )}
                  </FileButton>
                  <Button
                    variant="subtle"
                    color="clay"
                    mih={48}
                    onClick={() => act.mutate(() => compactionPointsDelete(row.id, point.id))}
                  >
                    {label('removePoint')}
                  </Button>
                </Group>
              </div>
            );
          })}
          <Button
            mih={48}
            variant="default"
            leftSection={<IconPlus size={20} aria-hidden="true" />}
            loading={act.isPending}
            onClick={() => act.mutate(() => compactionPointsCreate(row.id))}
          >
            {label('addPoint')}
          </Button>
        </Stack>
      </section>

      {missing.length > 0 && !dirty && (
        <Alert color="sand" variant="light">
          <Text fw={600}>{label('missingTitle')}</Text>
          <Group gap="xs" mt={4}>
            {missing.map((code) => (
              <Badge key={code} color="sand" variant="light" tt="none">
                {label(`missing.${code}`)}
              </Badge>
            ))}
          </Group>
        </Alert>
      )}
      {error ? (
        <Alert color="clay" variant="light" role="alert">
          {errorMessage(error)}
        </Alert>
      ) : null}
      <Text role="status" c="green" fw={500}>
        {message}
      </Text>
      <Group justify="flex-end">
        <Button
          mih={48}
          variant="default"
          disabled={!dirty}
          loading={act.isPending}
          onClick={() =>
            act.mutate(() => {
              setMessage(label('saved'));
              return Promise.resolve();
            })
          }
        >
          {label('save')}
        </Button>
        <Button
          mih={48}
          color="green"
          disabled={dirty || missing.length > 0}
          loading={send.isPending}
          onClick={() => send.mutate()}
        >
          {label('send')}
        </Button>
      </Group>
    </Stack>
  );
}

export function EntryPage() {
  const { t } = useTranslation();
  const id = Number(useParams().id);
  const { data, error } = useCompactionRetrieve(id, { query: { staleTime: 0 } });

  return (
    <div className={adminClasses.page}>
      <Group justify="space-between">
        <Title order={2}>
          {t('compaction.entry.title')}{' '}
          {data && (
            <bdi dir="ltr" className="num">
              {data.number}
            </bdi>
          )}
        </Title>
        <Link to={requestPath(id)} className={adminClasses.link}>
          {t('compaction.entry.back')}
        </Link>
      </Group>
      {data ? (
        <>
          <Text c="dimmed">
            <bdi>{data.customer_name}</bdi> — {t('compaction.detail.required')} {data.required}%
          </Text>
          {data.return_reason && data.state === 'assigned' && (
            <Alert color="sand" variant="light">
              {t('compaction.detail.returnedBecause')}: {data.return_reason}
            </Alert>
          )}
          {/* A point added or removed starts a fresh draft; a photo or a save does not. */}
          <Form key={data.points.map((point) => point.id).join(',')} row={data} />
        </>
      ) : (
        <QueryPending error={error} />
      )}
    </div>
  );
}
