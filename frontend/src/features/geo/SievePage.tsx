// «اختبار المناخل والتدرّج»: % passing per sieve → D10/D30/D60, Cu, Cc, the fractions, USCS
// and the grading curve. Samples stay in this browser (D-147 #5).
import { Button, Group, Modal, Select, Table, TextInput } from '@mantine/core';
import { IconPlus, IconReportAnalytics, IconTrash } from '@tabler/icons-react';
import { useState } from 'react';
import { useTranslation } from 'react-i18next';
import { Link } from 'react-router';

import adminClasses from '@/features/admin/admin.module.css';

import classes from './geo.module.css';
import { GradingChart } from './GradingChart';
import { GEO_ROUTES, useLocalName } from './paths';
import { NumberField, TrialNotice } from './shared';
import { fixed, sieveCalc, SIEVE_SET, type SieveResult } from './sieve';
import { newSample, SAMPLE_FIELDS, sieveStore, useStored, type SieveSample } from './storage';

const NUMERIC = new Set(['depth', 'll', 'pl']);

function sampleName(sample: SieveSample, index: number): string {
  const id = sample.id || `S-${String(index + 1)}`;
  return sample.snum ? `${id} / ${sample.snum}` : id;
}

function percent(value: number | null): string {
  return value === null ? '—' : `${value.toFixed(1)}%`;
}

function mm(value: number | null): string {
  return value === null ? '—' : `${value.toFixed(3)} mm`;
}

function Results({ result }: { result: SieveResult }) {
  const { t } = useTranslation();
  const localName = useLocalName();
  const rows: [string, string][] = [
    ['D10', mm(result.D10)],
    ['D30', mm(result.D30)],
    ['D60', mm(result.D60)],
    ['Cu', fixed(result.Cu, 2)],
    ['Cc', fixed(result.Cc, 2)],
    [t('geo.sieve.gravel'), percent(result.gravel)],
    [t('geo.sieve.sand'), percent(result.sand)],
    [t('geo.sieve.fines'), percent(result.fines)],
  ];
  return (
    <Table className={classes.results} withTableBorder withColumnBorders>
      <Table.Tbody>
        {rows.map(([name, value]) => (
          <Table.Tr key={name}>
            <Table.Th scope="row">{name}</Table.Th>
            <Table.Td dir="ltr" className="num">
              {value}
            </Table.Td>
          </Table.Tr>
        ))}
        <Table.Tr>
          <Table.Th scope="row">{t('geo.sieve.uscs')}</Table.Th>
          <Table.Td>
            {result.uscs ? (
              <>
                <b dir="ltr">{result.uscs.symbol}</b> — {localName(result.uscs.name)}
              </>
            ) : (
              '—'
            )}
          </Table.Td>
        </Table.Tr>
      </Table.Tbody>
    </Table>
  );
}

export function SievePage() {
  const { t } = useTranslation();
  const [book, update] = useStored(sieveStore);
  const [removing, setRemoving] = useState(false);
  const sample = book.items[book.cur] ?? book.items[0];
  if (!sample) return null;
  const result = sieveCalc(sample);

  const change = (next: Partial<SieveSample>) =>
    update((previous) => ({
      ...previous,
      items: previous.items.map((item, index) =>
        index === previous.cur ? { ...item, ...next } : item,
      ),
    }));

  return (
    <div className={adminClasses.page}>
      <TrialNotice />
      <section className={adminClasses.sheet}>
        <div className={adminClasses.section}>
          <div className={adminClasses.toolbar}>
            <Select
              label={t('geo.sieve.sample')}
              allowDeselect={false}
              data={book.items.map((item, index) => ({
                value: String(index),
                label: sampleName(item, index),
              }))}
              value={String(book.cur)}
              onChange={(value) => update((previous) => ({ ...previous, cur: Number(value ?? 0) }))}
            />
            <Button
              mih={36}
              variant="default"
              leftSection={<IconPlus size={16} />}
              onClick={() =>
                update((previous) => ({
                  cur: previous.items.length,
                  items: [...previous.items, newSample(previous.items.length + 1)],
                }))
              }
            >
              {t('geo.sieve.newSample')}
            </Button>
            {book.items.length > 1 && (
              <Button
                mih={36}
                variant="subtle"
                color="clay"
                leftSection={<IconTrash size={16} />}
                onClick={() => setRemoving(true)}
              >
                {t('geo.sieve.removeSample')}
              </Button>
            )}
            <Button
              mih={36}
              className={adminClasses.end}
              component={Link}
              to={GEO_ROUTES.sievePrint}
              leftSection={<IconReportAnalytics size={16} />}
            >
              {t('geo.sieve.report')}
            </Button>
          </div>
        </div>
        <div className={adminClasses.section}>
          <h2 className={adminClasses.heading}>{t('geo.sieve.data')}</h2>
          <div className={classes.grid}>
            {SAMPLE_FIELDS.map((field) =>
              NUMERIC.has(field) ? (
                <NumberField
                  key={field}
                  label={t(`geo.sieve.fields.${field}`)}
                  value={sample[field]}
                  onValue={(value) => change({ [field]: value })}
                />
              ) : (
                <TextInput
                  key={field}
                  label={t(`geo.sieve.fields.${field}`)}
                  value={sample[field]}
                  onChange={(event) => change({ [field]: event.currentTarget.value })}
                />
              ),
            )}
          </div>
        </div>
      </section>
      <div className={classes.split}>
        <section className={adminClasses.sheet}>
          <div className={adminClasses.section}>
            <h2 className={adminClasses.heading}>{t('geo.sieve.passing')}</h2>
            <Table className={classes.passing} withTableBorder withColumnBorders>
              <Table.Thead>
                <Table.Tr>
                  <Table.Th>{t('geo.sieve.sieveCol')}</Table.Th>
                  <Table.Th>mm</Table.Th>
                  <Table.Th>{t('geo.sieve.passCol')}</Table.Th>
                </Table.Tr>
              </Table.Thead>
              <Table.Tbody>
                {SIEVE_SET.map((sieve) => (
                  <Table.Tr key={sieve.mm}>
                    <Table.Td dir="ltr">{sieve.label}</Table.Td>
                    <Table.Td dir="ltr" className="num">
                      {sieve.mm}
                    </Table.Td>
                    <Table.Td>
                      <NumberField
                        size="xs"
                        aria-label={t('geo.sieve.passFor', { sieve: sieve.label })}
                        value={sample.pass[String(sieve.mm)] ?? ''}
                        onValue={(value) =>
                          change({ pass: { ...sample.pass, [String(sieve.mm)]: value } })
                        }
                      />
                    </Table.Td>
                  </Table.Tr>
                ))}
              </Table.Tbody>
            </Table>
          </div>
        </section>
        <div className={adminClasses.page}>
          <section className={adminClasses.sheet}>
            <div className={adminClasses.section}>
              <h2 className={adminClasses.heading}>{t('geo.sieve.chart')}</h2>
              <GradingChart pass={sample.pass} label={t('geo.sieve.chart')} />
            </div>
          </section>
          <section className={adminClasses.sheet}>
            <div className={adminClasses.section}>
              <h2 className={adminClasses.heading}>{t('geo.sieve.results')}</h2>
              <Results result={result} />
            </div>
          </section>
        </div>
      </div>
      <Modal
        opened={removing}
        onClose={() => setRemoving(false)}
        title={t('geo.sieve.removeSample')}
      >
        <p>{t('geo.sieve.removeConfirm', { name: sampleName(sample, book.cur) })}</p>
        <Group justify="flex-end">
          <Button variant="default" onClick={() => setRemoving(false)}>
            {t('common.cancel')}
          </Button>
          <Button
            color="clay"
            onClick={() => {
              update((previous) => {
                const items = previous.items.filter((_, index) => index !== previous.cur);
                return { cur: Math.max(0, previous.cur - 1), items };
              });
              setRemoving(false);
            }}
          >
            {t('common.confirm')}
          </Button>
        </Group>
      </Modal>
    </div>
  );
}
