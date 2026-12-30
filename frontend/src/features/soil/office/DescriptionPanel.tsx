// «التوصيف» (stage 5, P7-T01, D-139 #8): the engineer describes every layer the driller
// logged. Density or consistency is suggested from the layer's SPT N and fracturing from its
// RQD, with a one-tap "use"; the driller's own type stays shown. A description can be copied
// from another borehole, samples can be requested (the log then waits), and the log is
// approved with its recommendations once nothing is missing. Laid out for an iPad.
import { Alert, Autocomplete, Badge, Button, List, Select, Text, TextInput } from '@mantine/core';
import { useMutation } from '@tanstack/react-query';
import { useState } from 'react';
import { useTranslation } from 'react-i18next';
import { Link } from 'react-router';

import type { SoilDescribedLayer, SoilDescription, SoilProjectDetail } from '@/api/generated/model';
import {
  soilDescriptionCopy,
  soilDescriptionSave,
  soilSamplesArrived,
  soilSamplesRequest,
  useSoilDescriptionRetrieve,
} from '@/api/generated/soil/soil';
import adminClasses from '@/features/admin/admin.module.css';
import { QueryPending } from '@/features/admin/QueryPending';
import { FormDialog } from '@/features/master/FormDialog';
import { useCan } from '@/features/master/shared';
import { errorMessage, fieldErrors } from '@/i18n/errors';

import { COLOURS, MOISTURE, SOIL_TYPES } from '../field/layerOptions';
import { today, useRefreshSoil } from '../shared';
import { LogApproveDialog } from './LogApproveDialog';
import classes from './office.module.css';
import { kindOf, layerGaps, logSheetPath, type LayerValues } from './officeShared';

type Draft = Record<string, LayerValues[]>;

function draftOf(description: SoilDescription): Draft {
  return Object.fromEntries(
    description.boreholes.map((hole) => [
      hole.name,
      hole.layers.map((layer) => ({
        soil_type: layer.soil_type,
        colour: layer.colour,
        moisture: layer.moisture,
        density: layer.density,
        weathering: layer.weathering,
        fracturing: layer.fracturing,
      })),
    ]),
  );
}

function depthText(layer: SoilDescribedLayer, end: string): string {
  return `${layer.depth_from}–${layer.depth_to ?? end} m`;
}

interface LayerProps {
  hole: string;
  number: number;
  layer: SoilDescribedLayer;
  values: LayerValues;
  terms: SoilDescription['terms'];
  editable: boolean;
  onChange: (values: Partial<LayerValues>) => void;
}

function LayerCard({ hole, number, layer, values, terms, editable, onChange }: LayerProps) {
  const { t } = useTranslation();
  const label = (name: string, options: Record<string, unknown> = {}) =>
    t(`soil.describe.${name}`, options);
  const kind = kindOf(values.soil_type);
  const cohesive = layer.cohesive && kind === 'soil';
  const gaps = new Set(layerGaps(values));
  const missing = (name: keyof LayerValues) => (gaps.has(name) ? label('missingField') : undefined);
  const suggestion = kind === 'soil' ? layer.suggested_density : null;
  const fracture = kind === 'rock' ? layer.suggested_fracturing : null;
  const name = label('layerName', { hole, number });

  return (
    <li
      className={classes.layer}
      data-missing={gaps.size > 0 || undefined}
      aria-label={`${name} (${depthText(layer, label('end'))})`}
    >
      <div className={classes.layerHead}>
        <Text fw={600}>{name}</Text>
        <Text size="sm" className="num">
          <bdi dir="ltr">{depthText(layer, label('end'))}</bdi>
        </Text>
        <Badge variant="light" color={gaps.size > 0 ? 'clay' : 'green'} tt="none">
          {gaps.size > 0 ? label('missingCount', { count: gaps.size }) : label('complete')}
        </Badge>
        {layer.n_values.length > 0 && (
          <Text size="sm" c="dimmed">
            SPT N: <bdi dir="ltr">{layer.n_values.join(', ')}</bdi>
          </Text>
        )}
        {layer.rqd && (
          <Text size="sm" c="dimmed">
            RQD: <bdi dir="ltr">{layer.rqd}</bdi>
          </Text>
        )}
      </div>
      {layer.driller_type && (
        <Text size="sm" c="dimmed">
          {label('drillerType')}: <bdi>{layer.driller_type}</bdi>
        </Text>
      )}
      <div className={classes.fields}>
        <Autocomplete
          className={classes.wide}
          label={label('soilType')}
          size="md"
          disabled={!editable}
          data={SOIL_TYPES}
          value={values.soil_type}
          error={missing('soil_type')}
          onChange={(soil_type) => onChange({ soil_type })}
          comboboxProps={{ hideDetached: false }}
        />
        {kind !== 'none' && kind !== 'other' && (
          <Autocomplete
            label={label('colour')}
            size="md"
            disabled={!editable}
            data={COLOURS}
            value={values.colour}
            error={missing('colour')}
            onChange={(colour) => onChange({ colour })}
            comboboxProps={{ hideDetached: false }}
          />
        )}
        {kind === 'soil' && (
          <>
            <Select
              label={cohesive ? label('consistency') : label('density')}
              size="md"
              disabled={!editable}
              clearable
              data={cohesive ? terms.consistency : terms.density}
              value={values.density || null}
              error={missing('density')}
              onChange={(density) => onChange({ density: density ?? '' })}
              comboboxProps={{ hideDetached: false }}
            />
            <Autocomplete
              label={label('moisture')}
              size="md"
              disabled={!editable}
              data={MOISTURE}
              value={values.moisture}
              error={missing('moisture')}
              onChange={(moisture) => onChange({ moisture })}
              comboboxProps={{ hideDetached: false }}
            />
          </>
        )}
        {kind === 'rock' && (
          <>
            <Select
              label={label('weathering')}
              size="md"
              disabled={!editable}
              clearable
              data={terms.weathering}
              value={values.weathering || null}
              error={missing('weathering')}
              onChange={(weathering) => onChange({ weathering: weathering ?? '' })}
              comboboxProps={{ hideDetached: false }}
            />
            <Select
              label={label('fracturing')}
              size="md"
              disabled={!editable}
              clearable
              data={terms.fracturing}
              value={values.fracturing || null}
              error={missing('fracturing')}
              onChange={(fracturing) => onChange({ fracturing: fracturing ?? '' })}
              comboboxProps={{ hideDetached: false }}
            />
          </>
        )}
      </div>
      {suggestion && (
        <div className={classes.suggestion}>
          <Text size="sm">
            {label(cohesive ? 'suggestConsistency' : 'suggestDensity')}:{' '}
            <bdi dir="ltr">{suggestion}</bdi>
          </Text>
          {editable && values.density !== suggestion && (
            <Button
              size="sm"
              mih={44}
              variant="light"
              aria-label={label('useFor', { name })}
              onClick={() => onChange({ density: suggestion })}
            >
              {label('use')}
            </Button>
          )}
        </div>
      )}
      {fracture && (
        <div className={classes.suggestion}>
          {fracture.value ? (
            <>
              <Text size="sm">
                {label('suggestFracturing')}: <bdi dir="ltr">{fracture.value}</bdi>
              </Text>
              {editable && values.fracturing !== fracture.value && (
                <Button
                  size="sm"
                  mih={44}
                  variant="light"
                  aria-label={label('useFor', { name })}
                  onClick={() => onChange({ fracturing: fracture.value ?? '' })}
                >
                  {label('use')}
                </Button>
              )}
            </>
          ) : (
            <Text size="sm">{label('rqdWide', { low: fracture.low, high: fracture.high })}</Text>
          )}
        </div>
      )}
      {layer.english && layer.english !== '—' && (
        <Text className={classes.english}>
          <bdi dir="ltr">{layer.english}</bdi>
        </Text>
      )}
    </li>
  );
}

function CopyDialog({
  project,
  holes,
  onDone,
  onClose,
}: {
  project: number;
  holes: string[];
  onDone: () => void;
  onClose: () => void;
}) {
  const { t } = useTranslation();
  const [from, setFrom] = useState<string | null>(holes[0] ?? null);
  const [to, setTo] = useState<string | null>(holes[1] ?? null);
  const action = useMutation({
    mutationFn: () => soilDescriptionCopy(project, { copy_from: from ?? '', copy_to: to ?? '' }),
    onSuccess: () => {
      onDone();
      onClose();
    },
  });
  const errors = fieldErrors(action.error);
  const label = (name: string) => t(`soil.describe.${name}`);
  const options = holes.map((name) => ({ value: name, label: name }));

  return (
    <FormDialog
      title={label('copy')}
      submitLabel={label('copySubmit')}
      pending={action.isPending}
      error={action.error}
      fields={['copy_from', 'copy_to']}
      onSubmit={() => action.mutate()}
      onClose={onClose}
    >
      <Text size="sm" c="dimmed">
        {label('copyHint')}
      </Text>
      <Select
        label={label('copyFrom')}
        data={options}
        value={from}
        onChange={setFrom}
        error={errors.copy_from?.join(' ')}
        comboboxProps={{ hideDetached: false }}
      />
      <Select
        label={label('copyTo')}
        data={options}
        value={to}
        onChange={setTo}
        error={errors.copy_to?.join(' ')}
        comboboxProps={{ hideDetached: false }}
      />
    </FormDialog>
  );
}

function SamplesDialog({
  project,
  onDone,
  onClose,
}: {
  project: number;
  onDone: () => void;
  onClose: () => void;
}) {
  const { t } = useTranslation();
  const [what, setWhat] = useState('');
  const [due, setDue] = useState(today());
  const action = useMutation({
    mutationFn: () => soilSamplesRequest(project, { what: what.trim(), due }),
    onSuccess: () => {
      onDone();
      onClose();
    },
  });
  const errors = fieldErrors(action.error);
  const label = (name: string) => t(`soil.describe.${name}`);

  return (
    <FormDialog
      title={label('samples')}
      submitLabel={label('samplesSubmit')}
      pending={action.isPending}
      error={action.error}
      fields={['what', 'due']}
      onSubmit={() => action.mutate()}
      onClose={onClose}
    >
      <Text size="sm" c="dimmed">
        {label('samplesHint')}
      </Text>
      <TextInput
        label={label('samplesWhat')}
        aria-required
        autoComplete="off"
        value={what}
        error={errors.what?.join(' ')}
        onChange={(event) => setWhat(event.currentTarget.value)}
        data-autofocus
      />
      <TextInput
        label={label('samplesDue')}
        type="date"
        dir="ltr"
        aria-required
        value={due}
        error={errors.due?.join(' ')}
        onChange={(event) => setDue(event.currentTarget.value)}
      />
    </FormDialog>
  );
}

interface EditorProps {
  project: SoilProjectDetail;
  description: SoilDescription;
  onChanged: (message: string) => void;
}

function DescriptionEditor({ project, description, onChanged }: EditorProps) {
  const { t } = useTranslation();
  const can = useCan();
  const refresh = useRefreshSoil();
  const label = (name: string, options: Record<string, unknown> = {}) =>
    t(`soil.describe.${name}`, options);
  const [draft, setDraft] = useState<Draft>(() => draftOf(description));
  const [base, setBase] = useState(description);
  const [dirty, setDirty] = useState(false);
  const [dialog, setDialog] = useState<'copy' | 'samples' | 'approve' | null>(null);
  // A fresh copy from the server replaces the form, unless something is being typed.
  if (description !== base) {
    setBase(description);
    if (!dirty) setDraft(draftOf(description));
  }

  const status = description.status;
  const atStage = project.stage === 5;
  const describer = can('lab.soil.describe');
  const editable = atStage && describer && (status === 'review' || status === 'samples');
  const holes = description.boreholes.map((hole) => hole.name);
  const gaps = Object.entries(draft).flatMap(([hole, layers]) =>
    layers.flatMap((layer, index) => layerGaps(layer).map((field) => ({ hole, index, field }))),
  );

  const save = useMutation({
    mutationFn: () =>
      soilDescriptionSave(project.id, {
        boreholes: Object.entries(draft).map(([name, layers]) => ({ name, layers })),
      }),
    onSuccess: async () => {
      setDirty(false);
      await refresh();
      onChanged(label('saved'));
    },
  });
  const arrived = useMutation({
    mutationFn: () => soilSamplesArrived(project.id),
    onSuccess: async () => {
      await refresh();
      onChanged(label('arrivedDone'));
    },
  });
  const failed = save.error ?? arrived.error;
  const failedFields = fieldErrors(failed);

  const change = (hole: string, index: number, values: Partial<LayerValues>) => {
    setDirty(true);
    setDraft((current) => ({
      ...current,
      [hole]: (current[hole] ?? []).map((layer, at) =>
        at === index ? { ...layer, ...values } : layer,
      ),
    }));
  };

  return (
    <>
      <Text size="sm" c={status === 'samples' ? 'clay' : 'dimmed'}>
        {status === 'samples'
          ? label('waitingSamples', {
              what: description.samples_request,
              due: description.samples_due ?? '',
            })
          : t(`soil.describe.status.${status}`)}
      </Text>
      <div className={classes.toolbar}>
        <Button component={Link} to={logSheetPath(project.id)} variant="default" mih={44}>
          {label('sheet')}
        </Button>
        {editable && (
          <>
            <Button
              mih={44}
              loading={save.isPending}
              disabled={!dirty}
              onClick={() => save.mutate()}
            >
              {label('save')}
            </Button>
            {holes.length > 1 && (
              <Button mih={44} variant="default" onClick={() => setDialog('copy')}>
                {label('copy')}
              </Button>
            )}
            {status === 'review' && (
              <Button mih={44} variant="default" onClick={() => setDialog('samples')}>
                {label('samples')}
              </Button>
            )}
            {status === 'samples' && (
              <Button
                mih={44}
                variant="default"
                loading={arrived.isPending}
                onClick={() => arrived.mutate()}
              >
                {label('arrived')}
              </Button>
            )}
            {status === 'review' && (
              <Button
                mih={44}
                color="green"
                disabled={dirty || gaps.length > 0}
                onClick={() => setDialog('approve')}
              >
                {label('approve')}
              </Button>
            )}
          </>
        )}
      </div>
      {dirty && (
        <Text size="sm" c="clay" mb="xs">
          {label('unsaved')}
        </Text>
      )}
      {failed ? (
        <Alert color="clay" variant="light" mb="sm" role="alert">
          {failedFields.boreholes?.join(' ') ?? errorMessage(failed)}
        </Alert>
      ) : null}
      {editable && gaps.length > 0 && (
        <Alert color="clay" variant="light" mb="sm" title={label('missingTitle')}>
          <List size="sm">
            {gaps.slice(0, 12).map((gap) => (
              <List.Item key={`${gap.hole}-${String(gap.index)}-${gap.field}`}>
                {label('missingItem', {
                  name: label('layerName', { hole: gap.hole, number: gap.index + 1 }),
                  field: label(`fields.${gap.field}`),
                })}
              </List.Item>
            ))}
          </List>
          {gaps.length > 12 && (
            <Text size="sm">{label('missingMore', { count: gaps.length - 12 })}</Text>
          )}
        </Alert>
      )}
      {description.boreholes.map((hole) => (
        <fieldset key={hole.name} className={classes.hole}>
          <legend>{label('hole', { name: hole.name })}</legend>
          {hole.water_depth && (
            <Text size="sm" c="dimmed" mb="xs">
              {label('water')}: <bdi dir="ltr">{hole.water_depth}</bdi>
            </Text>
          )}
          <ol className={classes.layers}>
            {hole.layers.map((layer, index) => {
              const values = draft[hole.name]?.[index];
              return (
                values && (
                  <LayerCard
                    key={layer.position}
                    hole={hole.name}
                    number={index + 1}
                    layer={layer}
                    values={values}
                    terms={description.terms}
                    editable={editable}
                    onChange={(next) => change(hole.name, index, next)}
                  />
                )
              );
            })}
          </ol>
        </fieldset>
      ))}
      {dialog === 'copy' && (
        <CopyDialog
          project={project.id}
          holes={holes}
          onDone={() => {
            setDirty(false);
            void refresh();
            onChanged(label('copied'));
          }}
          onClose={() => setDialog(null)}
        />
      )}
      {dialog === 'samples' && (
        <SamplesDialog
          project={project.id}
          onDone={() => {
            void refresh();
            onChanged(label('samplesDone'));
          }}
          onClose={() => setDialog(null)}
        />
      )}
      {dialog === 'approve' && (
        <LogApproveDialog
          project={project}
          description={description}
          onDone={() => {
            void refresh();
            onChanged(t('soil.approve.done'));
          }}
          onClose={() => setDialog(null)}
        />
      )}
    </>
  );
}

export function DescriptionPanel({
  project,
  onChanged,
}: {
  project: SoilProjectDetail;
  onChanged: (message: string) => void;
}) {
  const { t } = useTranslation();
  const { data, error } = useSoilDescriptionRetrieve(project.id);

  return (
    <section
      id="soil-description"
      className={adminClasses.section}
      aria-labelledby="soil-description-title"
    >
      <h3 id="soil-description-title" className={adminClasses.heading}>
        {t('soil.describe.title')}
      </h3>
      {data ? (
        <DescriptionEditor project={project} description={data} onChanged={onChanged} />
      ) : (
        <QueryPending error={error} />
      )}
    </section>
  );
}
