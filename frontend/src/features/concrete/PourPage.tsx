// «الصبّة»: the request, the current step, the age groups, the specimens, the batches and
// every stage photo.
import { Badge, Table, Text } from '@mantine/core';
import { useTranslation } from 'react-i18next';
import { useParams } from 'react-router';

import type { PourDetail } from '@/api/generated/model';
import { useConcretePoursRetrieve } from '@/api/generated/concrete/concrete';
import adminClasses from '@/features/admin/admin.module.css';
import { QueryPending } from '@/features/admin/QueryPending';

import { AgesPanel } from './AgesPanel';
import classes from './concrete.module.css';
import { LOAD_FIELDS, useRefreshConcrete } from './shared';
import { StagePanel } from './StagePanel';

const FACTS = [
  'customer_name',
  'project_text',
  'pour_location',
  'strength',
  'cement_type',
  'cement_content',
  'batching_plant',
  'consultant',
  'pour_tech_name',
  'receiver_name',
  'cast_date',
  'code',
] as const satisfies readonly (keyof PourDetail)[];

function Facts({ pour }: { pour: PourDetail }) {
  const { t } = useTranslation();
  return (
    <dl className={classes.facts}>
      {FACTS.map((name) => (
        <div key={name}>
          <dt>{t(`concrete.fields.${name}`)}</dt>
          <dd>
            <bdi>{pour[name] || '—'}</bdi>
          </dd>
        </div>
      ))}
    </dl>
  );
}

function Specimens({ pour }: { pour: PourDetail }) {
  const { t } = useTranslation();
  if (pour.specimens.length === 0) return null;
  return (
    <section className={classes.panel} aria-label={t('concrete.specimens.heading')}>
      <h3 className={classes.panelTitle}>{t('concrete.specimens.heading')}</h3>
      <Table className={adminClasses.table}>
        <Table.Thead>
          <Table.Tr>
            <Table.Th>{t('concrete.specimens.code')}</Table.Th>
            <Table.Th>{t('concrete.specimens.age')}</Table.Th>
            <Table.Th>{t('concrete.specimens.crushDate')}</Table.Th>
            <Table.Th>{t('concrete.specimens.state')}</Table.Th>
            <Table.Th>MPa</Table.Th>
          </Table.Tr>
        </Table.Thead>
        <Table.Tbody>
          {pour.specimens.map((s) => (
            <Table.Tr key={s.id}>
              <Table.Td>
                <bdi dir="ltr">{s.code}</bdi>
              </Table.Td>
              <Table.Td>{t('concrete.days', { count: s.age })}</Table.Td>
              <Table.Td>
                <bdi dir="ltr">{s.crush_date}</bdi>
              </Table.Td>
              <Table.Td>
                {t(
                  `concrete.specimens.${
                    s.crushed
                      ? 'crushed'
                      : s.extracted
                        ? 'extracted'
                        : s.in_tank
                          ? 'inTank'
                          : 'coded'
                  }`,
                )}
              </Table.Td>
              <Table.Td>
                <bdi dir="ltr">{s.mpa ?? '—'}</bdi>
              </Table.Td>
            </Table.Tr>
          ))}
        </Table.Tbody>
      </Table>
    </section>
  );
}

function Loads({ pour }: { pour: PourDetail }) {
  const { t } = useTranslation();
  if (pour.loads.length === 0) return null;
  return (
    <section className={classes.panel} aria-label={t('concrete.loads.heading')}>
      <h3 className={classes.panelTitle}>{t('concrete.loads.heading')}</h3>
      <div className={adminClasses.sheet}>
        <Table className={adminClasses.table}>
          <Table.Thead>
            <Table.Tr>
              {LOAD_FIELDS.map((name) => (
                <Table.Th key={name}>{t(`concrete.loads.${name}`)}</Table.Th>
              ))}
            </Table.Tr>
          </Table.Thead>
          <Table.Tbody>
            {pour.loads.map((load, index) => (
              <Table.Tr key={index}>
                {LOAD_FIELDS.map((name) => (
                  <Table.Td key={name}>
                    <bdi dir="ltr">{load[name] || '—'}</bdi>
                  </Table.Td>
                ))}
              </Table.Tr>
            ))}
          </Table.Tbody>
        </Table>
      </div>
    </section>
  );
}

function Photos({ pour }: { pour: PourDetail }) {
  const { t } = useTranslation();
  if (pour.photos.length === 0) return null;
  return (
    <section className={classes.panel} aria-label={t('concrete.photos.heading')}>
      <h3 className={classes.panelTitle}>{t('concrete.photos.heading')}</h3>
      <ul className={classes.photos}>
        {pour.photos.map((photo) => (
          <li key={photo.id}>
            <a href={photo.url} target="_blank" rel="noreferrer">
              <img src={photo.url} alt={t(`concrete.photoStages.${photo.stage}`)} loading="lazy" />
            </a>
            <Text size="xs" c="dimmed">
              {t(`concrete.photoStages.${photo.stage}`)}
              {photo.age ? ` — ${t('concrete.days', { count: photo.age })}` : ''}
            </Text>
          </li>
        ))}
      </ul>
    </section>
  );
}

export function PourPage() {
  const { t } = useTranslation();
  const id = Number(useParams().id);
  const refresh = useRefreshConcrete();
  const { data: pour, error } = useConcretePoursRetrieve(id, { query: { staleTime: 0 } });
  if (!pour) return <QueryPending error={error} />;
  const onDone = () => refresh();

  return (
    <div className={classes.page}>
      <div className={classes.head}>
        <h2 className={classes.title}>
          <bdi dir="ltr">{pour.ref}</bdi>
        </h2>
        <Badge size="lg" variant="light" data-testid="pour-state">
          {t(`concrete.states.${pour.state}`)}
        </Badge>
        {pour.is_trial && (
          <Badge color="gray" variant="light">
            {t('concrete.trial')}
          </Badge>
        )}
      </div>
      <Facts pour={pour} />
      <StagePanel pour={pour} onDone={onDone} />
      <AgesPanel pour={pour} onDone={onDone} />
      <Specimens pour={pour} />
      <Loads pour={pour} />
      <Photos pour={pour} />
    </div>
  );
}
