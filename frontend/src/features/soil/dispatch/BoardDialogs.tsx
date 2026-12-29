// The board's dialogs: swap a stop for a waiting project, edit a stop's time, note and
// accompanying engineer, and add a temporary appointment «+ إضافة موعد».
import { Select, TextInput, Textarea } from '@mantine/core';
import { useMutation } from '@tanstack/react-query';
import { useState } from 'react';
import { useTranslation } from 'react-i18next';

import {
  soilStopsAdd,
  soilStopsPartialUpdate,
  soilStopsSwap,
  useSoilEngineersList,
} from '@/api/generated/soil/soil';
import { FormDialog } from '@/features/master/FormDialog';
import { fieldErrors } from '@/i18n/errors';

import type { BoardLane, BoardStop } from '../shared';

interface DialogProps {
  onDone: () => void;
  onClose: () => void;
}

function useDialogAction(run: () => Promise<unknown>, { onDone, onClose }: DialogProps) {
  return useMutation({
    mutationFn: run,
    onSuccess: () => {
      onDone();
      onClose();
    },
  });
}

export function SwapDialog({
  stop,
  waiting,
  ...props
}: DialogProps & { stop: BoardStop; waiting: BoardStop[] }) {
  const { t } = useTranslation();
  const [project, setProject] = useState<string | null>(null);
  const [reason, setReason] = useState('');
  const action = useDialogAction(
    () => soilStopsSwap(stop.id, { soil_project: Number(project), reason: reason.trim() }),
    props,
  );
  const errors = fieldErrors(action.error);
  const label = (name: string) => t(`soil.dispatch.${name}`);
  const choices = waiting.filter((item) => item.soil_project !== null);

  return (
    <FormDialog
      title={`${label('swap')}: ${stop.code}`}
      submitLabel={label('swapSubmit')}
      pending={action.isPending}
      error={action.error}
      fields={['soil_project', 'reason']}
      onSubmit={() => action.mutate()}
      onClose={props.onClose}
    >
      <Select
        label={label('swapWith')}
        description={choices.length === 0 ? label('noWaiting') : undefined}
        aria-required
        data={choices.map((item) => ({
          value: String(item.soil_project),
          label: `${item.code} — ${item.client}`,
        }))}
        value={project}
        onChange={setProject}
        error={errors.soil_project?.join(' ')}
        comboboxProps={{ hideDetached: false }}
      />
      <Textarea
        label={label('reason')}
        aria-required
        autosize
        minRows={2}
        value={reason}
        error={errors.reason?.join(' ')}
        onChange={(event) => setReason(event.currentTarget.value)}
      />
    </FormDialog>
  );
}

// A choice of its own, since the clear button is hidden from screen readers and keyboards.
const NO_ENGINEER = 'none';

/** The people a stop's accompanying engineer is chosen from: the describe and review
 * holders (D-140 #1). The engineer already chosen stays shown if no longer listed. */
function useEngineerOptions(stop: BoardStop) {
  const { data } = useSoilEngineersList({ query: { staleTime: 5 * 60_000 } });
  const options = (data ?? []).map((person) => ({ value: String(person.id), label: person.name }));
  if (stop.engineer !== null && !options.some((item) => item.value === String(stop.engineer))) {
    options.push({ value: String(stop.engineer), label: stop.engineer_name });
  }
  return options;
}

export function EditStopDialog({ stop, ...props }: DialogProps & { stop: BoardStop }) {
  const { t } = useTranslation();
  const [time, setTime] = useState(stop.time);
  const [note, setNote] = useState(stop.note);
  const [engineer, setEngineer] = useState<string | null>(
    stop.engineer === null ? null : String(stop.engineer),
  );
  const [check, setCheck] = useState(stop.engineer_check);
  const options = useEngineerOptions(stop);
  const action = useDialogAction(
    () =>
      soilStopsPartialUpdate(stop.id, {
        time: time.trim(),
        note: note.trim(),
        engineer: engineer === null ? null : Number(engineer),
        engineer_check: engineer === null ? '' : check.trim(),
      }),
    props,
  );
  const errors = fieldErrors(action.error);
  const label = (name: string) => t(`soil.dispatch.${name}`);

  return (
    <FormDialog
      title={`${label('edit')}: ${stop.code}`}
      submitLabel={t('master.save')}
      pending={action.isPending}
      error={action.error}
      fields={['time', 'note', 'engineer', 'engineer_check']}
      onSubmit={() => action.mutate()}
      onClose={props.onClose}
    >
      <TextInput
        label={label('time')}
        description={label('timeHint')}
        dir="ltr"
        autoComplete="off"
        value={time}
        error={errors.time?.join(' ')}
        onChange={(event) => setTime(event.currentTarget.value)}
      />
      <Textarea
        label={label('note')}
        autosize
        minRows={2}
        value={note}
        error={errors.note?.join(' ')}
        onChange={(event) => setNote(event.currentTarget.value)}
      />
      <Select
        label={label('engineer')}
        description={label('engineerHint')}
        placeholder={label('noEngineer')}
        searchable
        clearable
        nothingFoundMessage={t('master.pickerEmpty')}
        data={[{ value: NO_ENGINEER, label: label('noEngineer') }, ...options]}
        value={engineer}
        onChange={(value) => setEngineer(value === NO_ENGINEER ? null : value)}
        error={errors.engineer?.join(' ')}
        comboboxProps={{ hideDetached: false }}
      />
      {engineer !== null && (
        <TextInput
          label={label('engineerCheck')}
          description={label('engineerCheckHint')}
          autoComplete="off"
          value={check}
          error={errors.engineer_check?.join(' ')}
          onChange={(event) => setCheck(event.currentTarget.value)}
        />
      )}
    </FormDialog>
  );
}

export function AddStopDialog({ lane, ...props }: DialogProps & { lane: BoardLane }) {
  const { t } = useTranslation();
  const [name, setName] = useState('');
  const [district, setDistrict] = useState('');
  const [time, setTime] = useState('');
  const [note, setNote] = useState('');
  const action = useDialogAction(
    () =>
      soilStopsAdd(lane.id, {
        temp_name: name.trim(),
        district: district.trim(),
        time: time.trim(),
        note: note.trim(),
      }),
    props,
  );
  const errors = fieldErrors(action.error);
  const label = (key: string) => t(`soil.dispatch.${key}`);

  return (
    <FormDialog
      title={`${label('add')}: ${lane.rig.name}`}
      submitLabel={label('addSubmit')}
      pending={action.isPending}
      error={action.error}
      fields={['temp_name', 'district', 'time', 'note']}
      onSubmit={() => action.mutate()}
      onClose={props.onClose}
    >
      <TextInput
        label={label('tempName')}
        description={label('tempHint')}
        aria-required
        autoComplete="off"
        value={name}
        error={errors.temp_name?.join(' ')}
        onChange={(event) => setName(event.currentTarget.value)}
      />
      <TextInput
        label={t('soil.form.district')}
        autoComplete="off"
        value={district}
        error={errors.district?.join(' ')}
        onChange={(event) => setDistrict(event.currentTarget.value)}
      />
      <TextInput
        label={label('time')}
        dir="ltr"
        autoComplete="off"
        value={time}
        error={errors.time?.join(' ')}
        onChange={(event) => setTime(event.currentTarget.value)}
      />
      <Textarea
        label={label('note')}
        autosize
        minRows={2}
        value={note}
        error={errors.note?.join(' ')}
        onChange={(event) => setNote(event.currentTarget.value)}
      />
    </FormDialog>
  );
}
