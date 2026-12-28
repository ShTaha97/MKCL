// The site location (P6-T03, D-129): a pasted map link or coordinates, or UTM zone 37N
// easting/northing. Both forms are shown once saved; a point read from a link without
// exact coordinates is marked approximate.
import {
  Alert,
  Anchor,
  Button,
  Group,
  SegmentedControl,
  SimpleGrid,
  Text,
  TextInput,
} from '@mantine/core';
import { useMutation } from '@tanstack/react-query';
import { useState } from 'react';
import { useTranslation } from 'react-i18next';

import type { SoilLocationRequest, SoilPoint, SoilProjectDetail } from '@/api/generated/model';
import { soilGeoConvert, soilProjectsLocation } from '@/api/generated/soil/soil';
import adminClasses from '@/features/admin/admin.module.css';
import { Facts } from '@/features/master/Detail';
import { useCan } from '@/features/master/shared';
import { errorMessage, fieldErrors } from '@/i18n/errors';
import { formatNumber } from '@/i18n/format';

import { toNumber } from '../shared';

type Mode = 'text' | 'utm';

function mapLink(lat: string | number, lng: string | number): string {
  return `https://www.google.com/maps?q=${String(lat)},${String(lng)}`;
}

function utmText(value: number): string {
  return formatNumber(value, { maximumFractionDigits: 2, useGrouping: false });
}

interface LocationPanelProps {
  project: SoilProjectDetail;
  onChanged: (message: string) => void;
}

export function LocationPanel({ project, onChanged }: LocationPanelProps) {
  const { t } = useTranslation();
  const can = useCan();
  const [mode, setMode] = useState<Mode>('text');
  const [text, setText] = useState('');
  const [easting, setEasting] = useState('');
  const [northing, setNorthing] = useState('');
  const [preview, setPreview] = useState<SoilPoint | null>(null);
  const label = (name: string) => t(`soil.location.${name}`);

  const body = (): SoilLocationRequest =>
    mode === 'text'
      ? { location: text.trim() }
      : { easting: toNumber(easting), northing: toNumber(northing) };
  const convert = useMutation({
    mutationFn: () => soilGeoConvert(body()),
    onSuccess: setPreview,
  });
  const save = useMutation({
    mutationFn: () => soilProjectsLocation(project.id, body()),
    onSuccess: () => {
      setPreview(null);
      setText('');
      setEasting('');
      setNorthing('');
      onChanged(label('saved'));
    },
  });
  const error = save.error ?? convert.error;
  const errors = fieldErrors(error);
  const fieldError = (name: string) => errors[name]?.join(' ');
  const elsewhere = Object.entries(errors)
    .filter(([name]) => !['location', 'easting', 'northing', 'lat'].includes(name))
    .flatMap(([, list]) => list);
  const [east, north] = project.utm ?? [];

  return (
    <section className={adminClasses.section} aria-labelledby="soil-location">
      <h3 id="soil-location" className={adminClasses.heading}>
        {label('title')}
      </h3>
      {project.lat && project.lng ? (
        <>
          <Facts
            items={[
              { label: label('latLng'), value: `${project.lat}, ${project.lng}`, ltr: true },
              {
                label: label('utm'),
                value:
                  east !== undefined && north !== undefined
                    ? `E ${utmText(east)} · N ${utmText(north)}`
                    : '',
                ltr: true,
              },
            ]}
          />
          <Group gap="sm" mt="xs">
            <Anchor href={mapLink(project.lat, project.lng)} target="_blank" rel="noreferrer">
              {label('openMap')}
            </Anchor>
          </Group>
          {project.location_approximate && (
            <p className={adminClasses.notice}>{label('approximate')}</p>
          )}
        </>
      ) : (
        <Text c="dimmed">{label('none')}</Text>
      )}
      {can('lab.soil.register') && (
        <div>
          <SegmentedControl
            mt="md"
            className={adminClasses.segments}
            aria-label={label('mode')}
            value={mode}
            onChange={(value) => {
              setMode(value);
              setPreview(null);
            }}
            data={[
              { value: 'text', label: label('modeText') },
              { value: 'utm', label: label('modeUtm') },
            ]}
          />
          {mode === 'text' ? (
            <TextInput
              mt="xs"
              label={label('text')}
              description={label('textHint')}
              dir="ltr"
              autoComplete="off"
              value={text}
              error={fieldError('location') ?? fieldError('lat')}
              onChange={(event) => setText(event.currentTarget.value)}
            />
          ) : (
            <SimpleGrid cols={{ base: 1, sm: 2 }} spacing="sm" mt="xs">
              <TextInput
                label={label('easting')}
                description={label('eastingHint')}
                dir="ltr"
                inputMode="decimal"
                autoComplete="off"
                value={easting}
                error={fieldError('easting')}
                onChange={(event) => setEasting(event.currentTarget.value)}
              />
              <TextInput
                label={label('northing')}
                description={label('northingHint')}
                dir="ltr"
                inputMode="decimal"
                autoComplete="off"
                value={northing}
                error={fieldError('northing')}
                onChange={(event) => setNorthing(event.currentTarget.value)}
              />
            </SimpleGrid>
          )}
          {elsewhere.length > 0 && (
            <Alert color="clay" variant="light" mt="xs">
              {elsewhere.join(' ')}
            </Alert>
          )}
          {error && Object.keys(errors).length === 0 ? (
            <Alert color="clay" variant="light" mt="xs">
              {errorMessage(error)}
            </Alert>
          ) : null}
          {preview && (
            <div className={adminClasses.notice} role="status">
              <Text>
                {label('previewLatLng')}{' '}
                <bdi dir="ltr" className="num">
                  {`${String(preview.lat)}, ${String(preview.lng)}`}
                </bdi>
              </Text>
              <Text>
                {label('previewUtm')}{' '}
                <bdi dir="ltr" className="num">
                  {`E ${utmText(preview.easting)} · N ${utmText(preview.northing)}`}
                </bdi>
              </Text>
              {preview.approximate && <Text c="dimmed">{label('approximate')}</Text>}
            </div>
          )}
          <Group gap="sm" mt="sm">
            <Button
              variant="default"
              mih={44}
              loading={convert.isPending}
              onClick={() => convert.mutate()}
            >
              {label('convert')}
            </Button>
            <Button mih={44} loading={save.isPending} onClick={() => save.mutate()}>
              {label('save')}
            </Button>
          </Group>
        </div>
      )}
    </section>
  );
}
