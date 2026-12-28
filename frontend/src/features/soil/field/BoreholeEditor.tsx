// One borehole: location (GPS), groundwater, layers (with RQD for rock) and SPT readings.
// Inputs are large for an iPad; every change is saved on the device as typed.
import {
  ActionIcon,
  Autocomplete,
  Button,
  Checkbox,
  Group,
  Select,
  SimpleGrid,
  Text,
  TextInput,
} from '@mantine/core';
import { IconCurrentLocation, IconPlus, IconTrash } from '@tabler/icons-react';
import { useState } from 'react';
import { useTranslation } from 'react-i18next';

import type { SoilBorehole } from '@/api/generated/model';

import classes from '../soil.module.css';
import {
  emptyLayer,
  emptySpt,
  nValue,
  type BoreholeDraft,
  type LayerDraft,
  type SptDraft,
} from './logDraft';

/** Common descriptions; any other text may be typed (the gate reads the words). */
const SOIL_TYPES = [
  'ردم — Fill',
  'رمل — Sand',
  'رمل طيني — Clayey Sand',
  'رمل طميي — Silty Sand',
  'طين — Clay',
  'طمي — Silt',
  'حصى — Gravel',
  'صخر بازلت — Basalt Rock',
  'صخر جرانيت — Granite Rock',
  'أخرى (Other)',
];
const COLOURS = ['بني', 'بني فاتح', 'بني غامق', 'رمادي', 'أسود', 'أصفر', 'أحمر', 'أبيض'];
const MOISTURE = ['جاف', 'رطب قليلًا', 'رطب', 'مشبع'];
const SKIPS = ['ref', 'bld', 'col', 'oth'] as const;
const STEP = 1.5;

interface BoreholeEditorProps {
  hole: BoreholeDraft;
  /** The server's copy, for the UTM it worked out. */
  saved: SoilBorehole | undefined;
  disabled: boolean;
  onChange: (hole: BoreholeDraft) => void;
}

function useGps(onFix: (lat: string, lng: string, accuracy: string) => void) {
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);
  const locate = () => {
    if (!('geolocation' in navigator)) {
      setError('unavailable');
      return;
    }
    setBusy(true);
    setError('');
    navigator.geolocation.getCurrentPosition(
      (position) => {
        setBusy(false);
        onFix(
          position.coords.latitude.toFixed(7),
          position.coords.longitude.toFixed(7),
          position.coords.accuracy.toFixed(1),
        );
      },
      () => {
        setBusy(false);
        setError('failed');
      },
      { enableHighAccuracy: true, timeout: 20_000 },
    );
  };
  return { locate, busy, error };
}

export function BoreholeEditor({ hole, saved, disabled, onChange }: BoreholeEditorProps) {
  const { t } = useTranslation();
  const label = (name: string) => t(`soil.log.${name}`);
  const set = (patch: Partial<BoreholeDraft>) => onChange({ ...hole, ...patch });
  const gps = useGps((lat, lng, accuracy) =>
    set({ lat, lng, gps_accuracy: accuracy, gps_source: 'gps' }),
  );
  const setLayer = (index: number, patch: Partial<LayerDraft>) =>
    set({
      layers: hole.layers.map((layer, at) => (at === index ? { ...layer, ...patch } : layer)),
    });
  const setSpt = (index: number, patch: Partial<SptDraft>) =>
    set({
      spt: hole.spt.map((reading, at) => (at === index ? { ...reading, ...patch } : reading)),
    });
  const lastTo = hole.layers.at(-1)?.depth_to ?? '';
  const lastSpt = Number(hole.spt.at(-1)?.depth_from || 0);
  const name = hole.name;

  const text = (
    value: string,
    title: string,
    onValue: (next: string) => void,
    extra: { ltr?: boolean; numeric?: boolean } = {},
  ) => (
    <TextInput
      label={title}
      size="md"
      dir={extra.ltr || extra.numeric ? 'ltr' : undefined}
      inputMode={extra.numeric ? 'decimal' : undefined}
      autoComplete="off"
      disabled={disabled}
      value={value}
      onChange={(event) => onValue(event.currentTarget.value)}
    />
  );

  return (
    <div className={classes.borehole}>
      <h4 className={classes.laneTitle}>{t('soil.log.boreholeTitle', { name })}</h4>
      <SimpleGrid cols={{ base: 1, sm: 2, md: 4 }} spacing="sm" mt="xs">
        {text(hole.lat, label('lat'), (lat) => set({ lat, gps_source: 'manual' }), {
          numeric: true,
        })}
        {text(hole.lng, label('lng'), (lng) => set({ lng, gps_source: 'manual' }), {
          numeric: true,
        })}
        <Button
          variant="light"
          className={classes.big}
          mt={26}
          disabled={disabled}
          loading={gps.busy}
          leftSection={<IconCurrentLocation size={20} aria-hidden="true" />}
          aria-label={`${label('gps')}: ${name}`}
          onClick={gps.locate}
        >
          {label('gps')}
        </Button>
        <Text size="sm" c="dimmed" mt={26}>
          {hole.gps_accuracy && t('soil.log.accuracy', { value: hole.gps_accuracy })}
          {saved?.easting != null && saved.northing != null && (
            <>
              {' '}
              <bdi
                dir="ltr"
                className="num"
              >{`E ${String(saved.easting)} · N ${String(saved.northing)}`}</bdi>
            </>
          )}
        </Text>
      </SimpleGrid>
      {gps.error && (
        <Text c="clay" size="sm">
          {label(gps.error === 'unavailable' ? 'gpsUnavailable' : 'gpsFailed')}
        </Text>
      )}
      <SimpleGrid cols={{ base: 1, sm: 2, md: 4 }} spacing="sm" mt="xs">
        {text(hole.water_depth, label('waterDepth'), (water_depth) => set({ water_depth }), {
          numeric: true,
        })}
        {text(hole.ground_level, label('boreholeLevel'), (ground_level) => set({ ground_level }))}
        {text(hole.outside_reason, label('outsideReason'), (outside_reason) =>
          set({ outside_reason }),
        )}
        <Checkbox
          mt={30}
          size="md"
          label={label('waterRemeasure')}
          disabled={disabled}
          checked={hole.water_remeasure}
          onChange={(event) => set({ water_remeasure: event.currentTarget.checked })}
        />
      </SimpleGrid>

      <Group justify="space-between" mt="md">
        <Text fw={600}>{label('layers')}</Text>
      </Group>
      {hole.layers.map((layer, index) => (
        <fieldset
          key={index}
          className={classes.layer}
          aria-label={t('soil.log.layerTitle', { name, number: index + 1 })}
        >
          {text(layer.depth_from, label('from'), (depth_from) => setLayer(index, { depth_from }), {
            numeric: true,
          })}
          <TextInput
            label={label('to')}
            description={label('toHint')}
            size="md"
            dir="ltr"
            inputMode="decimal"
            autoComplete="off"
            disabled={disabled}
            value={layer.depth_to}
            onChange={(event) => setLayer(index, { depth_to: event.currentTarget.value })}
          />
          <Autocomplete
            className={classes.wide}
            label={label('soilType')}
            size="md"
            disabled={disabled}
            data={SOIL_TYPES}
            value={layer.soil_type}
            onChange={(soil_type) => setLayer(index, { soil_type })}
            comboboxProps={{ hideDetached: false }}
          />
          <Autocomplete
            label={label('colour')}
            size="md"
            disabled={disabled}
            data={COLOURS}
            value={layer.colour}
            onChange={(colour) => setLayer(index, { colour })}
            comboboxProps={{ hideDetached: false }}
          />
          <Autocomplete
            label={label('moisture')}
            size="md"
            disabled={disabled}
            data={MOISTURE}
            value={layer.moisture}
            onChange={(moisture) => setLayer(index, { moisture })}
            comboboxProps={{ hideDetached: false }}
          />
          {text(layer.boulders, label('boulders'), (boulders) => setLayer(index, { boulders }))}
          {text(
            layer.boulders_percent,
            label('bouldersPercent'),
            (boulders_percent) => setLayer(index, { boulders_percent }),
            { numeric: true },
          )}
          {text(layer.rqd, label('rqd'), (rqd) => setLayer(index, { rqd }), { ltr: true })}
          {text(
            layer.core_recovery,
            label('coreRecovery'),
            (core_recovery) => setLayer(index, { core_recovery }),
            { ltr: true },
          )}
          <div className={classes.wide}>
            {text(layer.note, label('layerNote'), (note) => setLayer(index, { note }))}
          </div>
          {hole.layers.length > 1 && (
            <ActionIcon
              variant="subtle"
              color="clay"
              size={44}
              disabled={disabled}
              aria-label={t('soil.log.removeLayer', { name, number: index + 1 })}
              onClick={() => set({ layers: hole.layers.filter((_, at) => at !== index) })}
            >
              <IconTrash size={20} aria-hidden="true" />
            </ActionIcon>
          )}
        </fieldset>
      ))}
      <Button
        mt="xs"
        variant="default"
        className={classes.big}
        disabled={disabled}
        leftSection={<IconPlus size={18} aria-hidden="true" />}
        onClick={() => set({ layers: [...hole.layers, emptyLayer(lastTo)] })}
      >
        {t('soil.log.addLayer', { name })}
      </Button>

      <Text fw={600} mt="md">
        {label('spt')}
      </Text>
      {hole.spt.map((reading, index) => {
        const n = nValue(reading);
        return (
          <fieldset
            key={index}
            className={classes.layer}
            aria-label={t('soil.log.sptTitle', { name, number: index + 1 })}
          >
            {text(
              reading.depth_from,
              label('from'),
              (depth_from) => setSpt(index, { depth_from }),
              { numeric: true },
            )}
            {text(reading.depth_to, label('to'), (depth_to) => setSpt(index, { depth_to }), {
              numeric: true,
            })}
            {text(reading.n1, 'N1', (n1) => setSpt(index, { n1 }), { numeric: true })}
            {text(reading.n2, 'N2', (n2) => setSpt(index, { n2 }), { numeric: true })}
            {text(reading.n3, 'N3', (n3) => setSpt(index, { n3 }), { numeric: true })}
            <Text mt={30} fw={600} className="num" aria-live="polite">
              N = {n === null ? '—' : String(n)}
            </Text>
            <Select
              label={label('skip')}
              size="md"
              clearable
              disabled={disabled}
              data={SKIPS.map((value) => ({ value, label: t(`soil.skips.${value}`) }))}
              value={reading.skip || null}
              onChange={(skip) => setSpt(index, { skip: skip ?? '' })}
              comboboxProps={{ hideDetached: false }}
            />
            {reading.skip === 'ref' && (
              <>
                {text(
                  reading.skip_blows,
                  label('skipBlows'),
                  (skip_blows) => setSpt(index, { skip_blows }),
                  { numeric: true },
                )}
                {text(reading.skip_cm, label('skipCm'), (skip_cm) => setSpt(index, { skip_cm }), {
                  numeric: true,
                })}
              </>
            )}
            {reading.skip === 'oth' &&
              text(reading.skip_text, label('skipText'), (skip_text) =>
                setSpt(index, { skip_text }),
              )}
            <ActionIcon
              variant="subtle"
              color="clay"
              size={44}
              disabled={disabled}
              aria-label={t('soil.log.removeSpt', { name, number: index + 1 })}
              onClick={() => set({ spt: hole.spt.filter((_, at) => at !== index) })}
            >
              <IconTrash size={20} aria-hidden="true" />
            </ActionIcon>
          </fieldset>
        );
      })}
      <Button
        mt="xs"
        variant="default"
        className={classes.big}
        disabled={disabled}
        leftSection={<IconPlus size={18} aria-hidden="true" />}
        onClick={() => {
          const from = hole.spt.length === 0 ? STEP : lastSpt + STEP;
          set({ spt: [...hole.spt, emptySpt(String(Math.round(from * 100) / 100))] });
        }}
      >
        {t('soil.log.addSpt', { name })}
      </Button>
    </div>
  );
}
