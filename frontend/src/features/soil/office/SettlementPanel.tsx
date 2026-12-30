// «حسابات الهبوط» on the soil project (P7-T02, D-128, D-133): the calculation set the log
// approval made from the recommendations (found by its MG reference). Its inputs, the
// footings with their results and case, the English workbook header, one workbook per
// footing, and the manually uploaded files (rock has no workbook: its file is uploaded).
// Reading needs `lab.soil.view`; every change needs `lab.soil.calculate`.
import {
  Alert,
  Badge,
  Button,
  FileButton,
  Group,
  Select,
  Text,
  TextInput,
  VisuallyHidden,
} from '@mantine/core';
import { useMutation, useQueryClient, type Query } from '@tanstack/react-query';
import { useCallback, useState } from 'react';
import { useTranslation } from 'react-i18next';

import type {
  CalculationSet,
  Footing,
  FootingKindEnum,
  ModeEnum,
  SoilProjectDetail,
} from '@/api/generated/model';
import {
  settlementFilesCreate,
  settlementFilesDestroy,
  settlementFootingsCreate,
  settlementFootingsDestroy,
  settlementFootingsUpdate,
  settlementSetsPartialUpdate,
  useSettlementSetsList,
  useSettlementSetsRetrieve,
} from '@/api/generated/settlement/settlement';
import adminClasses from '@/features/admin/admin.module.css';
import { AdminDialog } from '@/features/admin/AdminDialog';
import { QueryPending } from '@/features/admin/QueryPending';
import { Facts } from '@/features/master/Detail';
import { FormDialog } from '@/features/master/FormDialog';
import { useCan } from '@/features/master/shared';
import { errorMessage, fieldErrors } from '@/i18n/errors';
import { formatDateTime } from '@/i18n/format';
import { uploadFile } from '@/lib/upload';

import { toNumber } from '../shared';
import classes from './office.module.css';
import { hasArabic, setFileUrl, workbookUrl } from './officeShared';

const KINDS: FootingKindEnum[] = ['spread', 'rigid', 'mat', 'rock'];
const SOIL_INPUTS = ['bearing', 'es', 'depth', 'thickness', 'water_depth'] as const;
const ROCK_INPUTS = ['rock_cd', 'rock_q', 'rock_v', 'rock_j', 'rock_mr', 'rock_qun'] as const;
type InputName = (typeof SOIL_INPUTS)[number] | (typeof ROCK_INPUTS)[number];
const HEADER = ['header_project', 'header_district', 'header_client', 'header_date'] as const;
type HeaderName = (typeof HEADER)[number];

function isCalcQuery(query: Query): boolean {
  const [first] = query.queryKey;
  return (
    typeof first === 'string' &&
    (first.startsWith('/api/v1/settlement/') || first.startsWith('/api/v1/soil/'))
  );
}

/** The set and the project's `calculation_ready` change together. */
function useRefreshCalc(): () => Promise<void> {
  const client = useQueryClient();
  return useCallback(() => client.invalidateQueries({ predicate: isCalcQuery }), [client]);
}

function shown(value: number | null | undefined): string {
  return value === null || value === undefined ? '' : String(value);
}

function InputsDialog({
  set,
  onDone,
  onClose,
}: {
  set: CalculationSet;
  onDone: () => void;
  onClose: () => void;
}) {
  const { t } = useTranslation();
  const label = (name: string) => t(`soil.calc.${name}`);
  const [kind, setKind] = useState<FootingKindEnum>(set.kind);
  const [mode, setMode] = useState<ModeEnum>(set.mode);
  const [values, setValues] = useState<Record<InputName, string>>({
    bearing: shown(set.bearing),
    es: shown(set.es),
    depth: shown(set.depth),
    thickness: shown(set.thickness),
    water_depth: shown(set.water_depth),
    rock_cd: shown(set.rock_cd),
    rock_q: shown(set.rock_q),
    rock_v: shown(set.rock_v),
    rock_j: shown(set.rock_j),
    rock_mr: shown(set.rock_mr),
    rock_qun: shown(set.rock_qun),
  });
  const names: readonly InputName[] =
    kind === 'rock' ? [...SOIL_INPUTS, ...ROCK_INPUTS] : SOIL_INPUTS;
  const action = useMutation({
    mutationFn: () => {
      const body: Record<string, unknown> = { kind, mode };
      for (const name of names) {
        const value = toNumber(values[name]);
        // Rock's own parameters have defaults and cannot be empty; the rest may be.
        if (value !== null || !name.startsWith('rock_') || name === 'rock_cd') body[name] = value;
      }
      return settlementSetsPartialUpdate(set.id, body);
    },
    onSuccess: () => {
      onDone();
      onClose();
    },
  });
  const errors = fieldErrors(action.error);

  return (
    <FormDialog
      title={label('editInputs')}
      submitLabel={t('master.save')}
      pending={action.isPending}
      error={action.error}
      fields={['kind', 'mode', ...names]}
      onSubmit={() => action.mutate()}
      onClose={onClose}
    >
      <Select
        label={label('kind')}
        data={KINDS.map((value) => ({ value, label: label(`kinds.${value}`) }))}
        value={kind}
        allowDeselect={false}
        onChange={(value) => setKind(value ?? 'spread')}
        error={errors.kind?.join(' ')}
        comboboxProps={{ hideDetached: false }}
      />
      <Select
        label={label('mode')}
        data={(['auto', 'manual'] as const).map((value) => ({
          value,
          label: label(`modes.${value}`),
        }))}
        value={mode}
        allowDeselect={false}
        onChange={(value) => setMode(value ?? 'auto')}
        error={errors.mode?.join(' ')}
        comboboxProps={{ hideDetached: false }}
      />
      {names.map((name) => (
        <TextInput
          key={name}
          label={label(`inputs.${name}`)}
          dir="ltr"
          inputMode="decimal"
          autoComplete="off"
          value={values[name]}
          error={errors[name]?.join(' ')}
          onChange={(event) => {
            const value = event.currentTarget.value;
            setValues((current) => ({ ...current, [name]: value }));
          }}
        />
      ))}
    </FormDialog>
  );
}

function HeaderDialog({
  set,
  onDone,
  onClose,
}: {
  set: CalculationSet;
  onDone: () => void;
  onClose: () => void;
}) {
  const { t } = useTranslation();
  const label = (name: string) => t(`soil.calc.${name}`);
  const [values, setValues] = useState<Record<HeaderName, string>>({
    header_project: set.header_project,
    header_district: set.header_district,
    header_client: set.header_client,
    header_date: set.header_date,
  });
  const [tried, setTried] = useState(false);
  const arabic = HEADER.filter((name) => hasArabic(values[name]));
  const action = useMutation({
    mutationFn: () =>
      settlementSetsPartialUpdate(set.id, {
        header_project: values.header_project.trim(),
        header_district: values.header_district.trim(),
        header_client: values.header_client.trim(),
        ...(values.header_date && { header_date: values.header_date }),
      }),
    onSuccess: () => {
      onDone();
      onClose();
    },
  });
  const errors = fieldErrors(action.error);
  const error = (name: HeaderName) =>
    tried && arabic.includes(name) ? label('englishOnly') : errors[name]?.join(' ');

  return (
    <FormDialog
      title={label('editHeader')}
      submitLabel={t('master.save')}
      pending={action.isPending}
      error={action.error}
      fields={HEADER}
      onSubmit={() => {
        setTried(true);
        if (arabic.length === 0) action.mutate();
      }}
      onClose={onClose}
    >
      <Text size="sm" c="dimmed">
        {label('headerHint')}
      </Text>
      {HEADER.map((name) => (
        <TextInput
          key={name}
          label={label(`header.${name}`)}
          type={name === 'header_date' ? 'date' : 'text'}
          dir="ltr"
          lang="en"
          autoComplete="off"
          value={values[name]}
          error={error(name)}
          onChange={(event) => {
            const value = event.currentTarget.value;
            setValues((current) => ({ ...current, [name]: value }));
          }}
        />
      ))}
    </FormDialog>
  );
}

function FootingDialog({
  set,
  footing,
  onDone,
  onClose,
}: {
  set: CalculationSet;
  footing: Footing | null;
  onDone: () => void;
  onClose: () => void;
}) {
  const { t } = useTranslation();
  const label = (name: string) => t(`soil.calc.${name}`);
  const [width, setWidth] = useState(footing ? String(footing.width) : '');
  const [length, setLength] = useState(footing ? String(footing.length) : '');
  const action = useMutation({
    mutationFn: () => {
      const size = { width: toNumber(width) ?? Number.NaN, length: toNumber(length) ?? Number.NaN };
      return footing
        ? settlementFootingsUpdate(set.id, footing.id, size)
        : settlementFootingsCreate(set.id, size);
    },
    onSuccess: () => {
      onDone();
      onClose();
    },
  });
  const errors = fieldErrors(action.error);

  return (
    <FormDialog
      title={footing ? label('editFooting') : label('addFooting')}
      submitLabel={footing ? t('master.save') : label('addSubmit')}
      pending={action.isPending}
      error={action.error}
      fields={['width', 'length']}
      onSubmit={() => action.mutate()}
      onClose={onClose}
    >
      <TextInput
        label={label('width')}
        dir="ltr"
        inputMode="decimal"
        aria-required
        autoComplete="off"
        value={width}
        error={errors.width?.join(' ')}
        onChange={(event) => setWidth(event.currentTarget.value)}
        data-autofocus
      />
      <TextInput
        label={label('length')}
        dir="ltr"
        inputMode="decimal"
        aria-required
        autoComplete="off"
        value={length}
        error={errors.length?.join(' ')}
        onChange={(event) => setLength(event.currentTarget.value)}
      />
    </FormDialog>
  );
}

function ResultCell({ footing, rock }: { footing: Footing; rock: boolean }) {
  const { t } = useTranslation();
  if (footing.settlement === null) {
    const code = footing.error_code || footing.result.error;
    return (
      <Text size="sm" c="clay">
        {t(`soil.calc.resultErrors.${code}`, { defaultValue: t('soil.calc.resultErrors.other') })}
      </Text>
    );
  }
  const { result } = footing;
  return (
    <>
      <Text size="sm" fw={600} className="num">
        <bdi dir="ltr">{footing.settlement.toFixed(2)} mm</bdi>
      </Text>
      {rock ? (
        <Text size="xs" c="dimmed" className="num">
          <bdi dir="ltr">
            Em {shown(result.em)} MPa · L/B {shown(result.ratio)} · Cd {shown(result.cd)}
          </bdi>
        </Text>
      ) : (
        <Text size="xs" c="dimmed" className="num">
          <bdi dir="ltr">
            q0 {shown(result.q0)} kPa · H {shown(result.thickness)} m
            {result.water_factor ? ` · Cw ${String(result.water_factor)}` : ''}
          </bdi>
        </Text>
      )}
    </>
  );
}

function SetView({ set, onChanged }: { set: CalculationSet; onChanged: (m: string) => void }) {
  const { t } = useTranslation();
  const can = useCan();
  const refresh = useRefreshCalc();
  const label = (name: string, options: Record<string, unknown> = {}) =>
    t(`soil.calc.${name}`, options);
  const [dialog, setDialog] = useState<'inputs' | 'header' | 'footing' | null>(null);
  const [editing, setEditing] = useState<Footing | null>(null);
  const [removing, setRemoving] = useState<{ kind: 'footing' | 'file'; id: number } | null>(null);
  const [progress, setProgress] = useState<[number, number] | null>(null);
  const calculator = can('lab.soil.calculate');
  const rock = set.kind === 'rock';
  const done = (message: string) => {
    void refresh();
    onChanged(message);
  };

  const upload = useMutation({
    mutationFn: async (file: File) => {
      const id = await uploadFile(file, {
        kind: 'xlsx',
        onProgress: (sent, total) => setProgress([sent, total]),
      });
      return settlementFilesCreate(set.id, { file: id });
    },
    onSettled: () => setProgress(null),
    onSuccess: () => done(label('uploaded')),
  });
  const remove = useMutation({
    mutationFn: (target: { kind: 'footing' | 'file'; id: number }) =>
      target.kind === 'footing'
        ? settlementFootingsDestroy(set.id, target.id)
        : settlementFilesDestroy(set.id, target.id),
    onSuccess: () => {
      setRemoving(null);
      done(label('removed'));
    },
  });
  const inputs = rock ? [...SOIL_INPUTS, ...ROCK_INPUTS] : SOIL_INPUTS;
  const download = set.mode === 'auto' && set.header_english && !rock;

  return (
    <>
      <div className={adminClasses.tags}>
        <Badge variant="light" color="oxford" tt="none">
          {label(`kinds.${set.kind}`)}
        </Badge>
        <Badge variant="light" color="gray" tt="none">
          {label('case')}: <bdi dir="ltr">{set.case}</bdi>
        </Badge>
        <Badge variant="light" color="gray" tt="none">
          {label(`modes.${set.mode}`)}
        </Badge>
      </div>
      <Facts
        items={inputs.map((name) => ({
          label: label(`inputs.${name}`),
          value: shown(set[name]),
          ltr: true,
        }))}
      />
      <Text fw={600} mt="md">
        {label('headerTitle')}
      </Text>
      <Facts
        items={HEADER.map((name) => ({
          label: label(`header.${name}`),
          value: set[name],
          ltr: true,
        }))}
      />
      {!set.header_english && (
        <Alert color="clay" variant="light" mt="xs">
          {label('headerArabic')}
        </Alert>
      )}
      {calculator && (
        <Group gap="sm" mt="sm">
          <Button mih={44} variant="default" onClick={() => setDialog('inputs')}>
            {label('editInputs')}
          </Button>
          <Button mih={44} variant="default" onClick={() => setDialog('header')}>
            {label('editHeader')}
          </Button>
        </Group>
      )}

      <Text fw={600} mt="md" mb="xs">
        {label('footings')}
      </Text>
      {set.footings.length === 0 ? (
        <Text size="sm" c="dimmed">
          {label('noFootings')}
        </Text>
      ) : (
        <div className={classes.tableWrap}>
          <table className={classes.table}>
            <thead>
              <tr>
                <th>{label('size')}</th>
                <th>{label('result')}</th>
                <th>{label('case')}</th>
                <th>
                  <VisuallyHidden>{label('actions')}</VisuallyHidden>
                </th>
              </tr>
            </thead>
            <tbody>
              {set.footings.map((footing) => {
                const size = `${String(footing.width)} × ${String(footing.length)} m`;
                return (
                  <tr key={footing.id}>
                    <td className="num">
                      <bdi dir="ltr">{size}</bdi>
                    </td>
                    <td>
                      <ResultCell footing={footing} rock={rock} />
                    </td>
                    <td>
                      <bdi dir="ltr">{footing.result.case ?? set.case}</bdi>
                    </td>
                    <td>
                      <Group gap="xs" justify="flex-end" wrap="nowrap">
                        {download && footing.file_name && footing.settlement !== null && (
                          <Button
                            component="a"
                            href={workbookUrl(set.id, footing.id)}
                            size="sm"
                            mih={44}
                            variant="default"
                            aria-label={label('workbookFor', { size })}
                          >
                            {label('workbook')}
                          </Button>
                        )}
                        {calculator && (
                          <>
                            <Button
                              size="sm"
                              mih={44}
                              variant="default"
                              aria-label={label('editFor', { size })}
                              onClick={() => {
                                setEditing(footing);
                                setDialog('footing');
                              }}
                            >
                              {t('master.edit')}
                            </Button>
                            <Button
                              size="sm"
                              mih={44}
                              variant="default"
                              color="clay"
                              aria-label={label('removeFor', { size })}
                              onClick={() => setRemoving({ kind: 'footing', id: footing.id })}
                            >
                              {label('remove')}
                            </Button>
                          </>
                        )}
                      </Group>
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      )}
      {!download && !rock && set.footings.length > 0 && (
        <Text size="sm" c="dimmed" mt="xs">
          {set.mode === 'manual' ? label('manualNoWorkbook') : label('headerFirst')}
        </Text>
      )}
      {rock && (
        <Text size="sm" c="dimmed" mt="xs">
          {label('rockNote')}
        </Text>
      )}
      {calculator && (
        <Button
          mt="sm"
          mih={44}
          onClick={() => {
            setEditing(null);
            setDialog('footing');
          }}
        >
          {label('addFooting')}
        </Button>
      )}

      <Text fw={600} mt="md" mb="xs">
        {label('files')}
      </Text>
      {set.files.length === 0 ? (
        <Text size="sm" c="dimmed">
          {label('noFiles')}
        </Text>
      ) : (
        <ul className={classes.rows}>
          {set.files.map((file) => (
            <li key={file.id} className={classes.row}>
              <div className={classes.rowText}>
                <Text size="sm">
                  <bdi>{file.name}</bdi>
                </Text>
                <Text size="xs" c="dimmed">
                  <bdi dir="ltr">{formatDateTime(new Date(file.uploaded_at))}</bdi>
                </Text>
              </div>
              <Group gap="xs">
                <Button
                  component="a"
                  href={setFileUrl(set.id, file.id)}
                  size="sm"
                  mih={44}
                  variant="default"
                >
                  {label('download')}
                </Button>
                {calculator && (
                  <Button
                    size="sm"
                    mih={44}
                    variant="default"
                    color="clay"
                    aria-label={label('removeFile', { name: file.name })}
                    onClick={() => setRemoving({ kind: 'file', id: file.id })}
                  >
                    {label('remove')}
                  </Button>
                )}
              </Group>
            </li>
          ))}
        </ul>
      )}
      {calculator && (
        <Group mt="sm" gap="sm">
          <FileButton
            accept=".xlsx,application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
            onChange={(file) => {
              if (file) upload.mutate(file);
            }}
          >
            {(props) => (
              <Button {...props} mih={44} variant="default" loading={upload.isPending}>
                {label('upload')}
              </Button>
            )}
          </FileButton>
          {progress && (
            <Text size="sm" c="dimmed" className="num">
              {t('barcode.actions.progress', { sent: progress[0], total: progress[1] })}
            </Text>
          )}
        </Group>
      )}
      {upload.error ? (
        <Alert color="clay" variant="light" mt="xs">
          {fieldErrors(upload.error).file?.join(' ') ?? errorMessage(upload.error)}
        </Alert>
      ) : null}

      {dialog === 'inputs' && (
        <InputsDialog
          set={set}
          onDone={() => done(label('saved'))}
          onClose={() => setDialog(null)}
        />
      )}
      {dialog === 'header' && (
        <HeaderDialog
          set={set}
          onDone={() => done(label('saved'))}
          onClose={() => setDialog(null)}
        />
      )}
      {dialog === 'footing' && (
        <FootingDialog
          set={set}
          footing={editing}
          onDone={() => done(label('saved'))}
          onClose={() => setDialog(null)}
        />
      )}
      {removing && (
        <AdminDialog
          title={label(removing.kind === 'file' ? 'removeFileTitle' : 'removeFootingTitle')}
          locked={remove.isPending}
          onClose={() => setRemoving(null)}
        >
          {remove.error ? (
            <Alert color="clay" variant="light" mb="sm">
              {errorMessage(remove.error)}
            </Alert>
          ) : null}
          <Group justify="flex-end">
            <Button variant="default" mih={44} onClick={() => setRemoving(null)}>
              {t('common.cancel')}
            </Button>
            <Button
              color="clay"
              mih={44}
              loading={remove.isPending}
              onClick={() => remove.mutate(removing)}
            >
              {label('remove')}
            </Button>
          </Group>
        </AdminDialog>
      )}
    </>
  );
}

function SetLoader({ id, onChanged }: { id: number; onChanged: (m: string) => void }) {
  const { data, error } = useSettlementSetsRetrieve(id);
  return data ? <SetView set={data} onChanged={onChanged} /> : <QueryPending error={error} />;
}

export function SettlementPanel({
  project,
  onChanged,
}: {
  project: SoilProjectDetail;
  onChanged: (message: string) => void;
}) {
  const { t } = useTranslation();
  const { data, error } = useSettlementSetsList({ reference: project.mg });
  const first = data?.results[0];

  return (
    <section
      id="soil-settlement"
      className={adminClasses.section}
      aria-labelledby="soil-calc-title"
    >
      <h3 id="soil-calc-title" className={adminClasses.heading}>
        {t('soil.calc.title')}
      </h3>
      <Text size="sm" c={project.calculation_ready ? 'green' : 'clay'} mb="xs">
        {project.calculation_ready ? t('soil.calc.ready') : t('soil.calc.notReady')}
      </Text>
      {data === undefined ? (
        <QueryPending error={error} />
      ) : first ? (
        <SetLoader id={first.id} onChanged={onChanged} />
      ) : (
        <Text size="sm" c="dimmed">
          {t('soil.calc.noSet')}
        </Text>
      )}
    </section>
  );
}
