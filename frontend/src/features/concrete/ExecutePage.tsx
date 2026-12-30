// «تنفيذ الصبّة» for the pour technician on a tablet: one block per batch (truck) with the
// 13 old fields, then the site photos. «إنهاء الصب» sets the cast date to today.
import { Button, Text, TextInput } from '@mantine/core';
import { useMutation } from '@tanstack/react-query';
import { useRef, useState } from 'react';
import { useTranslation } from 'react-i18next';
import { useNavigate, useParams } from 'react-router';

import { concreteExecute, useConcretePoursRetrieve } from '@/api/generated/concrete/concrete';
import { QueryPending } from '@/features/admin/QueryPending';
import { IDEMPOTENCY_HEADER } from '@/features/offline/resendQueue';
import { errorMessage, fieldErrors } from '@/i18n/errors';

import classes from './concrete.module.css';
import { PhotoInput } from './PhotoInput';
import {
  emptyLoad,
  LOAD_FIELDS,
  pourPath,
  uploadPhotos,
  useRefreshConcrete,
  type LoadField,
  type LoadRow,
} from './shared';

const NUMERIC: ReadonlySet<LoadField> = new Set([
  'qty',
  'ambient_temp',
  'concrete_temp',
  'slump',
  'air',
  'unit_weight',
  'cylinders',
]);
const TIMES: ReadonlySet<LoadField> = new Set(['dispatch', 'arrival', 'start', 'end']);

export function ExecutePage() {
  const { t } = useTranslation();
  const id = Number(useParams().id);
  const navigate = useNavigate();
  const refresh = useRefreshConcrete();
  const key = useRef(crypto.randomUUID());
  const { data: pour, error } = useConcretePoursRetrieve(id);
  const [loads, setLoads] = useState<LoadRow[]>(() => [emptyLoad()]);
  const [files, setFiles] = useState<File[]>([]);
  const finish = useMutation({
    mutationFn: async () =>
      concreteExecute(
        id,
        { loads, photos: await uploadPhotos(files) },
        { headers: { [IDEMPOTENCY_HEADER]: key.current } },
      ),
    onSuccess: async () => {
      await refresh();
      await navigate(pourPath(id));
    },
  });
  if (!pour) return <QueryPending error={error} />;
  const set = (index: number, name: LoadField, value: string) =>
    setLoads((rows) => rows.map((row, i) => (i === index ? { ...row, [name]: value } : row)));
  const problems = Object.values(fieldErrors(finish.error)).flat();

  return (
    <div className={classes.page}>
      <div className={classes.head}>
        <h2 className={classes.title}>{t('concrete.steps.execute')}</h2>
        <bdi dir="ltr">{pour.ref}</bdi>
        <Text c="dimmed">
          {pour.project_text} — {pour.pour_location}
        </Text>
      </div>
      {loads.map((row, index) => (
        <fieldset key={index} className={classes.load}>
          <legend>{t('concrete.loads.batch', { n: index + 1 })}</legend>
          <div className={classes.grid}>
            {LOAD_FIELDS.map((name) => (
              <TextInput
                key={name}
                size="md"
                label={t(`concrete.loads.${name}`)}
                dir="ltr"
                inputMode={NUMERIC.has(name) ? 'decimal' : undefined}
                type={TIMES.has(name) ? 'time' : 'text'}
                value={row[name]}
                onChange={(event) => set(index, name, event.currentTarget.value)}
              />
            ))}
          </div>
        </fieldset>
      ))}
      <div>
        <Button
          variant="default"
          mih={44}
          onClick={() => setLoads((rows) => [...rows, emptyLoad()])}
        >
          {t('concrete.loads.add')}
        </Button>
      </div>
      <PhotoInput label={t('concrete.photos.site')} files={files} onChange={setFiles} multiple />
      {finish.error ? (
        <Text c="clay" role="alert">
          {problems.length ? problems.join(' ') : errorMessage(finish.error)}
        </Text>
      ) : null}
      <div>
        <Button
          size="lg"
          mih={52}
          disabled={files.length === 0}
          loading={finish.isPending}
          onClick={() => finish.mutate()}
        >
          {t('concrete.steps.executeSubmit')}
        </Button>
      </div>
    </div>
  );
}
