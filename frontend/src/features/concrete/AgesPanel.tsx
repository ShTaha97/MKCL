// The age groups of a pour in the tank: each is extracted on its crush date (or after an
// engineer opens it early with a reason), crushed, then reported.
import { Badge, Button, Text } from '@mantine/core';
import { useMutation } from '@tanstack/react-query';
import { useRef, useState } from 'react';
import { useTranslation } from 'react-i18next';
import { Link } from 'react-router';

import type { ConcreteAge, PourDetail } from '@/api/generated/model';
import { concreteExtract, concreteOpenEarly } from '@/api/generated/concrete/concrete';
import { useCan } from '@/features/master/shared';
import { IDEMPOTENCY_HEADER } from '@/features/offline/resendQueue';
import { errorMessage } from '@/i18n/errors';

import { TextDialog } from '../soil/TextDialog';
import classes from './concrete.module.css';
import { PhotoInput } from './PhotoInput';
import { CRUSH, crushPath, MANAGE, reportPath, STORE, uploadPhotos } from './shared';

export function StatusBadge({ status }: { status: string }) {
  const { t } = useTranslation();
  const color = status === 'done' ? 'green' : status === 'draft' ? 'gray' : 'blue';
  return (
    <Badge color={color} variant="light">
      {t(`concrete.reportStates.${status}`)}
    </Badge>
  );
}

function Age({
  pour,
  age,
  onDone,
}: {
  pour: PourDetail;
  age: ConcreteAge;
  onDone: () => Promise<void>;
}) {
  const { t } = useTranslation();
  const can = useCan();
  const key = useRef(crypto.randomUUID());
  const [early, setEarly] = useState(false);
  const [files, setFiles] = useState<File[]>([]);
  const extract = useMutation({
    mutationFn: async () =>
      concreteExtract(
        pour.id,
        age.age,
        { photos: await uploadPhotos(files) },
        { headers: { [IDEMPOTENCY_HEADER]: key.current } },
      ),
    onSuccess: onDone,
  });
  const specimens = pour.specimens.filter((s) => s.age === age.age);
  const crushed = specimens.filter((s) => s.crushed).length;
  const inTank = pour.state === 'tank';
  const title = t('concrete.ages.title', { age: age.age });

  return (
    <li
      className={classes.card}
      aria-label={title}
      data-late={(age.overdue && !age.extracted_at) || undefined}
    >
      <div className={classes.head}>
        <strong>{title}</strong>
        <StatusBadge status={age.status} />
        {age.number && <bdi dir="ltr">{age.number}</bdi>}
      </div>
      <Text size="sm">
        {t('concrete.ages.crushDate')}: <bdi dir="ltr">{age.crush_date}</bdi> —{' '}
        {t('concrete.ages.crushed', { done: crushed, total: specimens.length })}
      </Text>
      {age.early_at && (
        <Text size="sm" c="orange">
          {t('concrete.ages.early')}: {age.early_reason}
        </Text>
      )}
      {age.note && (
        <Text size="sm" c="red">
          {t('concrete.ages.returned')}: {age.note}
        </Text>
      )}
      {inTank && !age.extracted_at && !age.due && can(MANAGE) && (
        <div>
          <Button variant="default" mih={44} onClick={() => setEarly(true)}>
            {t('concrete.ages.openEarly')}
          </Button>
        </div>
      )}
      {inTank && !age.extracted_at && age.due && can(STORE) && (
        <>
          <PhotoInput label={t('concrete.photos.extract')} files={files} onChange={setFiles} />
          {extract.error ? (
            <Text c="clay" size="sm" role="alert">
              {errorMessage(extract.error)}
            </Text>
          ) : null}
          <div>
            <Button
              mih={44}
              disabled={files.length === 0}
              loading={extract.isPending}
              onClick={() => extract.mutate()}
            >
              {t('concrete.ages.extract')}
            </Button>
          </div>
        </>
      )}
      <div className={classes.head}>
        {inTank && age.extracted_at && age.status === 'draft' && (can(CRUSH) || can(MANAGE)) && (
          <Button component={Link} to={crushPath(pour.id, age.age)} mih={44}>
            {t('concrete.ages.crush')}
          </Button>
        )}
        {crushed > 0 && (
          <Button component={Link} to={reportPath(pour.id, age.age)} variant="default" mih={44}>
            {t('concrete.ages.report')}
          </Button>
        )}
      </div>
      {early && (
        <TextDialog
          title={t('concrete.ages.openEarly')}
          label={t('concrete.ages.earlyReason')}
          submitLabel={t('concrete.ages.openEarly')}
          field="reason"
          required
          run={(reason) => concreteOpenEarly(pour.id, age.age, { reason })}
          onDone={() => void onDone()}
          onClose={() => setEarly(false)}
        />
      )}
    </li>
  );
}

export function AgesPanel({ pour, onDone }: { pour: PourDetail; onDone: () => Promise<void> }) {
  const { t } = useTranslation();
  if (pour.reports.length === 0) return null;
  return (
    <section className={classes.panel} aria-label={t('concrete.ages.heading')}>
      <h3 className={classes.panelTitle}>{t('concrete.ages.heading')}</h3>
      <ul className={classes.cards}>
        {pour.reports.map((age) => (
          <Age key={age.age} pour={pour} age={age} onDone={onDone} />
        ))}
      </ul>
    </section>
  );
}
