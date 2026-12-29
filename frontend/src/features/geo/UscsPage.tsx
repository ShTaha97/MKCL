// «تصنيف USCS التلقائي (ASTM D2487)»: the old classifier, live as the values are typed. Kept
// in memory only, as before.
import { Checkbox } from '@mantine/core';
import { useState } from 'react';
import { useTranslation } from 'react-i18next';

import adminClasses from '@/features/admin/admin.module.css';

import classes from './geo.module.css';
import { useLocalName } from './paths';
import { NumberField, TrialNotice } from './shared';
import { fractions, uscsClassify, type UscsResult } from './uscs';

const FIELDS = [
  { key: 'p4', hint: 'p4Hint' },
  { key: 'p200', hint: 'p200Hint' },
  { key: 'LL', hint: 'llHint' },
  { key: 'PL', hint: 'plHint' },
  { key: 'Cu', hint: 'cleanHint' },
  { key: 'Cc', hint: 'cleanHint' },
] as const;

type Key = (typeof FIELDS)[number]['key'];

/** The big symbol, its name or what is missing, PI and the fractions. */
export function UscsVerdict({
  result,
  fractionsText,
}: {
  result: UscsResult;
  fractionsText?: string | null;
}) {
  const { t } = useTranslation();
  const localName = useLocalName();
  return (
    <div className={classes.result} role="status">
      <p className={classes.symbol} data-ok={result.ok || undefined} dir="ltr">
        {result.ok ? result.symbol : '—'}
      </p>
      <p>{result.ok ? localName(result.name) : t(`geo.uscs.errors.${result.error}`)}</p>
      {result.ok && result.PI !== null && (
        <p className={adminClasses.muted}>{t('geo.uscs.pi', { value: result.PI })}</p>
      )}
      {fractionsText && <p className={adminClasses.muted}>{fractionsText}</p>}
    </div>
  );
}

export function UscsPage() {
  const { t } = useTranslation();
  const [values, setValues] = useState<Record<Key, string>>({
    p4: '',
    p200: '',
    LL: '',
    PL: '',
    Cu: '',
    Cc: '',
  });
  const [organic, setOrganic] = useState(false);
  const result = uscsClassify({ ...values, organic });
  const parts = fractions(values.p4, values.p200);

  return (
    <div className={adminClasses.page}>
      <TrialNotice />
      <section className={adminClasses.sheet}>
        <div className={adminClasses.section}>
          <h2 className={adminClasses.heading}>{t('geo.uscs.title')}</h2>
          <p className={adminClasses.muted}>{t('geo.uscs.intro')}</p>
        </div>
        <div className={adminClasses.section}>
          <div className={classes.grid}>
            {FIELDS.map(({ key, hint }) => (
              <NumberField
                key={key}
                label={t(`geo.uscs.${key}`)}
                placeholder={t(`geo.uscs.${hint}`)}
                value={values[key]}
                onValue={(value) => setValues((previous) => ({ ...previous, [key]: value }))}
              />
            ))}
          </div>
          <Checkbox
            mt="md"
            label={t('geo.uscs.organic')}
            checked={organic}
            onChange={(event) => setOrganic(event.currentTarget.checked)}
          />
        </div>
      </section>
      <section className={adminClasses.sheet} aria-label={t('geo.uscs.result')}>
        <UscsVerdict result={result} fractionsText={parts && t('geo.uscs.fractions', parts)} />
      </section>
      <p className={adminClasses.muted}>{t('geo.uscs.logic')}</p>
    </div>
  );
}
