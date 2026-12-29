// «نتائج التكسير» of one age (old crushResults): per specimen the weight, diameter, length,
// load, the fracture type and 3 photos (machine reading, weight, size), with the result line
// computed as you type. Complete specimens are saved even if others are missing; the
// server names the rest. Results lock once the age report is sent (D-147).
import { Button, Select, Text, TextInput } from '@mantine/core';
import { useMutation } from '@tanstack/react-query';
import { useRef, useState } from 'react';
import { useTranslation } from 'react-i18next';
import { Link, useParams } from 'react-router';

import type { ConcreteSpecimen } from '@/api/generated/model';
import { concreteResults, useConcretePoursRetrieve } from '@/api/generated/concrete/concrete';
import { QueryPending } from '@/features/admin/QueryPending';
import { IDEMPOTENCY_HEADER } from '@/features/offline/resendQueue';
import { errorMessage } from '@/i18n/errors';

import { crush } from './calc';
import classes from './concrete.module.css';
import { PhotoInput } from './PhotoInput';
import {
  CRUSH_PHOTOS,
  FRACTURES,
  pourPath,
  reportPath,
  uploadPhotos,
  useRefreshConcrete,
  type CrushPhoto,
} from './shared';

const NUMBERS = ['weight', 'diameter', 'length', 'load'] as const;
type NumberField = (typeof NUMBERS)[number];

interface Row {
  values: Record<NumberField, string>;
  fracture: string | null;
  photos: Record<CrushPhoto, File[]>;
}

function startRow(specimen: ConcreteSpecimen): Row {
  return {
    values: {
      weight: specimen.weight ?? '',
      diameter: specimen.diameter ?? '',
      length: specimen.length ?? '',
      load: specimen.load ?? '',
    },
    fracture: specimen.fracture ? String(specimen.fracture) : null,
    photos: { machine: [], weight: [], size: [] },
  };
}

function SpecimenRow({
  specimen,
  row,
  locked,
  onChange,
}: {
  specimen: ConcreteSpecimen;
  row: Row;
  locked: boolean;
  onChange: (row: Row) => void;
}) {
  const { t } = useTranslation();
  const result = crush(row.values);
  return (
    <fieldset className={classes.load} aria-label={specimen.code}>
      <legend>
        <bdi dir="ltr">{specimen.code}</bdi>
        {specimen.crushed ? ` — ${t('concrete.specimens.crushed')}` : ''}
      </legend>
      <div className={classes.grid}>
        {NUMBERS.map((name) => (
          <TextInput
            key={name}
            size="md"
            dir="ltr"
            inputMode="decimal"
            disabled={locked}
            label={t(`concrete.crush.${name}`)}
            value={row.values[name]}
            onChange={(event) =>
              onChange({ ...row, values: { ...row.values, [name]: event.currentTarget.value } })
            }
          />
        ))}
        <Select
          size="md"
          disabled={locked}
          label={t('concrete.crush.fracture')}
          value={row.fracture}
          onChange={(value) => onChange({ ...row, fracture: value })}
          data={FRACTURES.map((n) => ({
            value: String(n),
            label: t('concrete.crush.type', { n }),
          }))}
          comboboxProps={{ hideDetached: false }}
        />
      </div>
      <Text className={classes.calc} data-testid={`calc-${specimen.sid}`}>
        {result
          ? t('concrete.crush.result', {
              mpa: result.mpa,
              kgf: result.kgf,
              density: result.density,
              area: result.area,
            })
          : t('concrete.crush.noResult')}
      </Text>
      {!locked && (
        <div className={classes.grid}>
          {CRUSH_PHOTOS.map((slot) => (
            <PhotoInput
              key={slot}
              label={t(`concrete.photoStages.${slot}`)}
              files={row.photos[slot]}
              onChange={(files) => onChange({ ...row, photos: { ...row.photos, [slot]: files } })}
            />
          ))}
        </div>
      )}
    </fieldset>
  );
}

function CrushForm({
  id,
  age,
  specimens,
  locked,
}: {
  id: number;
  age: number;
  specimens: ConcreteSpecimen[];
  locked: boolean;
}) {
  const { t } = useTranslation();
  const refresh = useRefreshConcrete();
  const key = useRef(crypto.randomUUID());
  const [rows, setRows] = useState<Record<string, Row>>(() =>
    Object.fromEntries(specimens.map((s) => [s.sid, startRow(s)])),
  );
  const [missing, setMissing] = useState<string[] | null>(null);
  const save = useMutation({
    mutationFn: async () => {
      const body = [];
      for (const specimen of specimens) {
        const row = rows[specimen.sid];
        if (!row) continue;
        const photos: Partial<Record<CrushPhoto, string>> = {};
        for (const slot of CRUSH_PHOTOS) {
          const [id] = await uploadPhotos(row.photos[slot]);
          if (id) photos[slot] = id;
        }
        body.push({
          sid: specimen.sid,
          ...row.values,
          fracture: row.fracture ? Number(row.fracture) : null,
          photos,
        });
      }
      return concreteResults(
        id,
        age,
        { rows: body },
        { headers: { [IDEMPOTENCY_HEADER]: key.current } },
      );
    },
    onSuccess: async (answer) => {
      key.current = crypto.randomUUID();
      setMissing(answer.missing);
      await refresh();
    },
  });

  return (
    <>
      {specimens.map((specimen) => {
        const row = rows[specimen.sid];
        return row ? (
          <SpecimenRow
            key={specimen.sid}
            specimen={specimen}
            row={row}
            locked={locked}
            onChange={(next) => setRows((prev) => ({ ...prev, [specimen.sid]: next }))}
          />
        ) : null;
      })}
      {save.error ? (
        <Text c="clay" role="alert">
          {errorMessage(save.error)}
        </Text>
      ) : null}
      {missing !== null && (
        <Text role="status" c={missing.length ? 'orange' : 'green'}>
          {missing.length
            ? t('concrete.crush.missing', { list: missing.join('، ') })
            : t('concrete.crush.saved')}
        </Text>
      )}
      {!locked && (
        <div className={classes.head}>
          <Button size="lg" mih={52} loading={save.isPending} onClick={() => save.mutate()}>
            {t('concrete.crush.save')}
          </Button>
          <Button component={Link} to={reportPath(id, age)} variant="default" mih={52}>
            {t('concrete.ages.report')}
          </Button>
        </div>
      )}
    </>
  );
}

export function CrushPage() {
  const { t } = useTranslation();
  const params = useParams();
  const id = Number(params.id);
  const age = Number(params.age);
  const { data: pour, error } = useConcretePoursRetrieve(id, { query: { staleTime: 0 } });
  if (!pour) return <QueryPending error={error} />;
  const report = pour.reports.find((r) => r.age === age);
  const specimens = pour.specimens.filter((s) => s.age === age);
  const locked = report?.status !== 'draft';

  return (
    <div className={classes.page}>
      <div className={classes.head}>
        <h2 className={classes.title}>{t('concrete.crush.title', { age })}</h2>
        <Link to={pourPath(id)}>
          <bdi dir="ltr">{pour.ref}</bdi>
        </Link>
        <bdi dir="ltr">{pour.code}</bdi>
      </div>
      {locked && <Text c="orange">{t('concrete.crush.locked')}</Text>}
      {!report?.extracted_at && <Text c="orange">{t('concrete.crush.notExtracted')}</Text>}
      <CrushForm
        key={specimens.map((s) => s.sid).join()}
        id={id}
        age={age}
        specimens={specimens}
        locked={locked}
      />
    </div>
  );
}
