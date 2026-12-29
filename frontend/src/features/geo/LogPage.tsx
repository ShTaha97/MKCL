// «سجل الجسة» (GeoSystem look-alike, old `blogView`): borings with their header and layers;
// the Grain Size / USCS and Atterberg helpers fill a layer. Kept in this browser (D-147 #5).
import {
  Button,
  Group,
  Modal,
  NativeSelect,
  Select,
  Table,
  TextInput,
  Textarea,
} from '@mantine/core';
import { IconFileText, IconPlus, IconTrash } from '@tabler/icons-react';
import { useState } from 'react';
import { useTranslation } from 'react-i18next';
import { Link } from 'react-router';

import adminClasses from '@/features/admin/admin.module.css';

import {
  HEADER_FIELDS,
  newBoring,
  newLayer,
  PROJECT_FIELDS,
  SAMPLE_TYPES,
  USCS_OPTIONS,
  type Boring,
  type Layer,
  type LayerField,
} from './boringLog';
import classes from './geo.module.css';
import { GEO_ROUTES, useLocalName } from './paths';
import { NumberField, TrialNotice } from './shared';
import { logStore, useStored } from './storage';
import { num, uscsClassify } from './uscs';
import { UscsVerdict } from './UscsPage';

type Helper = { kind: 'grain' | 'atterberg'; layer: string } | null;

const GRAIN_FIELDS = ['p4', 'p200', 'LL', 'PL', 'Cu', 'Cc'] as const;
type GrainKey = (typeof GRAIN_FIELDS)[number];
const EMPTY_GRAIN: Record<GrainKey, string> = { p4: '', p200: '', LL: '', PL: '', Cu: '', Cc: '' };

/** The layer fields typed as numbers, and their column widths. */
const NUMBER_COLUMNS: { field: LayerField; width: number }[] = [
  { field: 'slen', width: 64 },
  { field: 'blows', width: 80 },
  { field: 'nval', width: 64 },
  { field: 'nm', width: 64 },
  { field: 'll', width: 64 },
  { field: 'pi', width: 64 },
];

function limits(LL: string, PL: string): Partial<Record<LayerField, string>> {
  const ll = num(LL);
  const pl = num(PL);
  return ll !== null && pl !== null ? { ll: String(ll), pi: (ll - pl).toFixed(1) } : {};
}

function GrainDialog({
  onApply,
  onClose,
}: {
  onApply: (values: Partial<Record<LayerField, string>>, name: string) => void;
  onClose: () => void;
}) {
  const { t } = useTranslation();
  const localName = useLocalName();
  const [values, setValues] = useState(EMPTY_GRAIN);
  const ready = values.p4 !== '' && values.p200 !== '';
  const result = uscsClassify(values);
  return (
    <>
      <div className={classes.grid}>
        {GRAIN_FIELDS.map((key) => (
          <NumberField
            key={key}
            label={t(`geo.uscs.${key}`)}
            required={key === 'p4' || key === 'p200'}
            value={values[key]}
            onValue={(value) => setValues((previous) => ({ ...previous, [key]: value }))}
          />
        ))}
      </div>
      {ready && <UscsVerdict result={result} />}
      <Group justify="flex-end" mt="md">
        <Button variant="default" onClick={onClose}>
          {t('common.cancel')}
        </Button>
        <Button
          disabled={!ready || !result.ok}
          onClick={() => {
            if (!result.ok) return;
            onApply(
              { uscs: result.symbol, ...limits(values.LL, values.PL) },
              localName(result.name),
            );
          }}
        >
          {t('geo.log.apply')}
        </Button>
      </Group>
    </>
  );
}

function AtterbergDialog({
  onApply,
  onClose,
}: {
  onApply: (values: Partial<Record<LayerField, string>>) => void;
  onClose: () => void;
}) {
  const { t } = useTranslation();
  const [LL, setLL] = useState('');
  const [PL, setPL] = useState('');
  const values = limits(LL, PL);
  return (
    <>
      <div className={classes.grid}>
        <NumberField label={t('geo.uscs.LL')} required value={LL} onValue={setLL} />
        <NumberField label={t('geo.uscs.PL')} required value={PL} onValue={setPL} />
      </div>
      {values.pi !== undefined && (
        <p className={adminClasses.muted}>{t('geo.uscs.pi', { value: values.pi })}</p>
      )}
      <Group justify="flex-end" mt="md">
        <Button variant="default" onClick={onClose}>
          {t('common.cancel')}
        </Button>
        <Button disabled={values.pi === undefined} onClick={() => onApply(values)}>
          {t('geo.log.apply')}
        </Button>
      </Group>
    </>
  );
}

export function LogPage() {
  const { t } = useTranslation();
  const [book, update] = useStored(logStore);
  const [removing, setRemoving] = useState(false);
  const [helper, setHelper] = useState<Helper>(null);
  const boring = book.items[book.cur] ?? book.items[0];
  if (!boring) return null;

  const change = (next: (current: Boring) => Boring) =>
    update((previous) => ({
      ...previous,
      items: previous.items.map((item, index) => (index === previous.cur ? next(item) : item)),
    }));
  const changeLayer = (key: string, values: Partial<Record<LayerField, string>>) =>
    change((current) => ({
      ...current,
      layers: current.layers.map((layer) => (layer.key === key ? { ...layer, ...values } : layer)),
    }));
  const helperLayer: Layer | undefined = boring.layers.find((layer) => layer.key === helper?.layer);

  return (
    <div className={adminClasses.page}>
      <TrialNotice />
      <section className={adminClasses.sheet}>
        <div className={adminClasses.section}>
          <div className={adminClasses.toolbar}>
            <Select
              label={t('geo.log.boring')}
              allowDeselect={false}
              data={book.items.map((item, index) => ({
                value: String(index),
                label: item.h.boring || `B-${String(index + 1)}`,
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
                  items: [...previous.items, newBoring(previous.items.length + 1)],
                }))
              }
            >
              {t('geo.log.newBoring')}
            </Button>
            {book.items.length > 1 && (
              <Button
                mih={36}
                variant="subtle"
                color="clay"
                leftSection={<IconTrash size={16} />}
                onClick={() => setRemoving(true)}
              >
                {t('geo.log.removeBoring')}
              </Button>
            )}
            <Button
              mih={36}
              className={adminClasses.end}
              component={Link}
              to={GEO_ROUTES.logPrint}
              leftSection={<IconFileText size={16} />}
            >
              {t('geo.log.preview')}
            </Button>
          </div>
        </div>
        <div className={adminClasses.section}>
          <h2 className={adminClasses.heading}>{t('geo.log.header')}</h2>
          <div className={classes.grid}>
            {HEADER_FIELDS.filter((field) => field !== 'notes').map((field) => (
              <TextInput
                key={field}
                label={t(`geo.log.fields.${field}`)}
                value={boring.h[field]}
                onChange={(event) => {
                  const value = event.currentTarget.value;
                  change((current) => ({ ...current, h: { ...current.h, [field]: value } }));
                }}
              />
            ))}
            <NativeSelect
              label={t('geo.log.fields.reject')}
              value={boring.h.reject}
              data={[
                { value: '', label: '—' },
                { value: 'Y', label: t('geo.log.yes') },
                { value: 'N', label: t('geo.log.no') },
              ]}
              onChange={(event) => {
                const value = event.currentTarget.value;
                const reject = value === 'Y' || value === 'N' ? value : '';
                change((current) => ({ ...current, h: { ...current.h, reject } }));
              }}
            />
          </div>
          <Textarea
            mt="sm"
            autosize
            minRows={2}
            label={t('geo.log.fields.notes')}
            value={boring.h.notes}
            onChange={(event) => {
              const value = event.currentTarget.value;
              change((current) => ({ ...current, h: { ...current.h, notes: value } }));
            }}
          />
        </div>
        <div className={adminClasses.section}>
          <h2 className={adminClasses.heading}>{t('geo.log.project')}</h2>
          <div className={classes.grid}>
            {PROJECT_FIELDS.map((field) => (
              <TextInput
                key={field}
                label={t(`geo.log.fields.${field}`)}
                value={boring.p[field]}
                onChange={(event) => {
                  const value = event.currentTarget.value;
                  change((current) => ({ ...current, p: { ...current.p, [field]: value } }));
                }}
              />
            ))}
          </div>
        </div>
      </section>
      <section className={adminClasses.sheet}>
        <div className={adminClasses.section}>
          <h2 className={adminClasses.heading}>{t('geo.log.layers')}</h2>
          <Table.ScrollContainer minWidth={1100}>
            <Table className={classes.layers} withTableBorder>
              <Table.Thead>
                <Table.Tr>
                  {(['depth', 'uscs', 'desc', 'snum', 'stype'] as const).map((field) => (
                    <Table.Th key={field}>{t(`geo.log.cols.${field}`)}</Table.Th>
                  ))}
                  {NUMBER_COLUMNS.map(({ field }) => (
                    <Table.Th key={field}>{t(`geo.log.cols.${field}`)}</Table.Th>
                  ))}
                  <Table.Th>
                    <span className={adminClasses.muted}>{t('geo.log.tools')}</span>
                  </Table.Th>
                </Table.Tr>
              </Table.Thead>
              <Table.Tbody>
                {boring.layers.map((layer, index) => {
                  const row = (field: string) =>
                    t('geo.log.cell', { n: index + 1, field: t(`geo.log.cols.${field}`) });
                  return (
                    <Table.Tr key={layer.key}>
                      <Table.Td w={72}>
                        <NumberField
                          size="xs"
                          aria-label={row('depth')}
                          value={layer.depth}
                          onValue={(value) => changeLayer(layer.key, { depth: value })}
                        />
                      </Table.Td>
                      <Table.Td w={96}>
                        <NativeSelect
                          size="xs"
                          aria-label={row('uscs')}
                          dir="ltr"
                          data={['', ...USCS_OPTIONS]}
                          value={layer.uscs}
                          onChange={(event) =>
                            changeLayer(layer.key, { uscs: event.currentTarget.value })
                          }
                        />
                      </Table.Td>
                      <Table.Td>
                        <Textarea
                          size="xs"
                          autosize
                          minRows={1}
                          aria-label={row('desc')}
                          value={layer.desc}
                          onChange={(event) =>
                            changeLayer(layer.key, { desc: event.currentTarget.value })
                          }
                        />
                      </Table.Td>
                      <Table.Td w={90}>
                        <TextInput
                          size="xs"
                          dir="ltr"
                          aria-label={row('snum')}
                          value={layer.snum}
                          onChange={(event) =>
                            changeLayer(layer.key, { snum: event.currentTarget.value })
                          }
                        />
                      </Table.Td>
                      <Table.Td w={64}>
                        <NativeSelect
                          size="xs"
                          aria-label={row('stype')}
                          dir="ltr"
                          data={['', ...SAMPLE_TYPES]}
                          value={layer.stype}
                          onChange={(event) =>
                            changeLayer(layer.key, { stype: event.currentTarget.value })
                          }
                        />
                      </Table.Td>
                      {NUMBER_COLUMNS.map(({ field, width }) => (
                        <Table.Td key={field} w={width}>
                          <NumberField
                            size="xs"
                            aria-label={row(field)}
                            value={layer[field]}
                            onValue={(value) => changeLayer(layer.key, { [field]: value })}
                          />
                        </Table.Td>
                      ))}
                      <Table.Td>
                        <div className={classes.actions}>
                          <Button
                            size="compact-xs"
                            variant="light"
                            aria-label={t('geo.log.grainFor', { n: index + 1 })}
                            onClick={() => setHelper({ kind: 'grain', layer: layer.key })}
                          >
                            {t('geo.log.grain')}
                          </Button>
                          <Button
                            size="compact-xs"
                            variant="light"
                            aria-label={t('geo.log.atterbergFor', { n: index + 1 })}
                            onClick={() => setHelper({ kind: 'atterberg', layer: layer.key })}
                          >
                            {t('geo.log.atterberg')}
                          </Button>
                          <Button
                            size="compact-xs"
                            variant="subtle"
                            color="clay"
                            aria-label={t('geo.log.removeLayer', { n: index + 1 })}
                            onClick={() =>
                              change((current) => ({
                                ...current,
                                layers: current.layers.filter((item) => item.key !== layer.key),
                              }))
                            }
                          >
                            <IconTrash size={14} />
                          </Button>
                        </div>
                      </Table.Td>
                    </Table.Tr>
                  );
                })}
              </Table.Tbody>
            </Table>
          </Table.ScrollContainer>
          <Button
            mt="sm"
            variant="default"
            leftSection={<IconPlus size={16} />}
            onClick={() =>
              change((current) => ({ ...current, layers: [...current.layers, newLayer()] }))
            }
          >
            {t('geo.log.addLayer')}
          </Button>
        </div>
      </section>

      <Modal
        opened={helper?.kind === 'grain' && helperLayer !== undefined}
        onClose={() => setHelper(null)}
        title={t('geo.log.grainTitle')}
      >
        {helper?.kind === 'grain' && helperLayer && (
          <GrainDialog
            onClose={() => setHelper(null)}
            onApply={(values, name) => {
              changeLayer(helperLayer.key, helperLayer.desc ? values : { ...values, desc: name });
              setHelper(null);
            }}
          />
        )}
      </Modal>
      <Modal
        opened={helper?.kind === 'atterberg' && helperLayer !== undefined}
        onClose={() => setHelper(null)}
        title={t('geo.log.atterbergTitle')}
      >
        {helper?.kind === 'atterberg' && helperLayer && (
          <AtterbergDialog
            onClose={() => setHelper(null)}
            onApply={(values) => {
              changeLayer(helperLayer.key, values);
              setHelper(null);
            }}
          />
        )}
      </Modal>
      <Modal opened={removing} onClose={() => setRemoving(false)} title={t('geo.log.removeBoring')}>
        <p>{t('geo.log.removeConfirm', { name: boring.h.boring })}</p>
        <Group justify="flex-end">
          <Button variant="default" onClick={() => setRemoving(false)}>
            {t('common.cancel')}
          </Button>
          <Button
            color="clay"
            onClick={() => {
              update((previous) => ({
                cur: Math.max(0, previous.cur - 1),
                items: previous.items.filter((_, index) => index !== previous.cur),
              }));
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
