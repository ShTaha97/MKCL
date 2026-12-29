// The pour's current step (doc90:170-241): each state shows only its own form, to the
// people holding that stage's code. Photos are uploaded first, then the step is sent with
// their ids and a submission UUID, so a resent step never runs twice.
import { Button, Checkbox, NumberInput, Radio, Select, Text, TextInput } from '@mantine/core';
import { useMutation } from '@tanstack/react-query';
import { useState, type ReactNode } from 'react';
import { useTranslation } from 'react-i18next';
import { Link } from 'react-router';

import type { PourDetail, PourPathEnum } from '@/api/generated/model';
import {
  concreteAssignReceiver,
  concreteCode,
  concreteDeliver,
  concreteDistribute,
  concreteFixNonconformity,
  concreteNonconformity,
  concreteTank,
  useConcretePeople,
} from '@/api/generated/concrete/concrete';
import { useCan } from '@/features/master/shared';
import { IDEMPOTENCY_HEADER } from '@/features/offline/resendQueue';
import { errorMessage, fieldErrors } from '@/i18n/errors';

import { TextDialog } from '../soil/TextDialog';
import classes from './concrete.module.css';
import { PhotoInput } from './PhotoInput';
import { CODE, MANAGE, POUR, pourPath, RECEIVE, STORE, uploadPhotos } from './shared';

interface StepProps {
  pour: PourDetail;
  onDone: () => Promise<void>;
}

/** The request options carrying this form's submission UUID, made once per form. */
function useOnce() {
  const [options] = useState(() => ({
    headers: { [IDEMPOTENCY_HEADER]: crypto.randomUUID() },
  }));
  return options;
}

function Errors({ error }: { error: unknown }) {
  if (!error) return null;
  const fields = Object.values(fieldErrors(error)).flat();
  return (
    <Text c="clay" size="sm" role="alert">
      {fields.length ? fields.join(' ') : errorMessage(error)}
    </Text>
  );
}

function Panel({ title, children }: { title: string; children: ReactNode }) {
  return (
    <section className={classes.panel} aria-label={title}>
      <h3 className={classes.panelTitle}>{title}</h3>
      {children}
    </section>
  );
}

function Distribute({ pour, onDone }: StepProps) {
  const { t } = useTranslation();
  const { data: people } = useConcretePeople({ role: 'pour' });
  const [tech, setTech] = useState<string | null>(null);
  const [when, setWhen] = useState('');
  const [count, setCount] = useState<number | string>(pour.planned_count);
  const send = useMutation({
    mutationFn: () =>
      concreteDistribute(pour.id, {
        technician: Number(tech),
        approved_appointment: when ? new Date(when).toISOString() : null,
        planned_count: Number(count),
      }),
    onSuccess: onDone,
  });
  return (
    <Panel title={t('concrete.steps.distribute')}>
      <div className={classes.grid}>
        <Select
          label={t('concrete.fields.pour_tech')}
          value={tech}
          onChange={setTech}
          data={(people ?? []).map((p) => ({ value: String(p.id), label: p.name }))}
          comboboxProps={{ hideDetached: false }}
        />
        <TextInput
          type="datetime-local"
          dir="ltr"
          label={t('concrete.fields.approved_appointment')}
          value={when}
          onChange={(event) => setWhen(event.currentTarget.value)}
        />
        <NumberInput
          label={t('concrete.fields.planned_count')}
          min={1}
          max={60}
          value={count}
          onChange={setCount}
        />
      </div>
      <Errors error={send.error} />
      <div>
        <Button mih={44} disabled={!tech} loading={send.isPending} onClick={() => send.mutate()}>
          {t('concrete.steps.distributeSubmit')}
        </Button>
      </div>
    </Panel>
  );
}

function AssignReceiver({ pour, onDone }: StepProps) {
  const { t } = useTranslation();
  const { data: people } = useConcretePeople({ role: 'receive' });
  const [receiver, setReceiver] = useState<string | null>(null);
  const send = useMutation({
    mutationFn: () => concreteAssignReceiver(pour.id, { receiver: Number(receiver) }),
    onSuccess: onDone,
  });
  return (
    <Panel title={t('concrete.steps.receiver')}>
      <Select
        label={t('concrete.fields.receiver')}
        value={receiver}
        onChange={setReceiver}
        data={(people ?? []).map((p) => ({ value: String(p.id), label: p.name }))}
        comboboxProps={{ hideDetached: false }}
      />
      <Errors error={send.error} />
      <div>
        <Button
          mih={44}
          disabled={!receiver}
          loading={send.isPending}
          onClick={() => send.mutate()}
        >
          {t('concrete.steps.receiverSubmit')}
        </Button>
      </div>
    </Panel>
  );
}

/** A step that is one photo and a button: delivery to the lab, the tank. */
function PhotoStep({
  title,
  photoLabel,
  submit,
  run,
  onDone,
}: {
  title: string;
  photoLabel: string;
  submit: string;
  run: (photos: string[], options: ReturnType<typeof useOnce>) => Promise<unknown>;
  onDone: () => Promise<void>;
}) {
  const once = useOnce();
  const [files, setFiles] = useState<File[]>([]);
  const send = useMutation({
    mutationFn: async () => run(await uploadPhotos(files), once),
    onSuccess: onDone,
  });
  return (
    <Panel title={title}>
      <PhotoInput label={photoLabel} files={files} onChange={setFiles} />
      <Errors error={send.error} />
      <div>
        <Button
          mih={44}
          disabled={files.length === 0}
          loading={send.isPending}
          onClick={() => send.mutate()}
        >
          {submit}
        </Button>
      </div>
    </Panel>
  );
}

function Coding({ pour, onDone }: StepProps) {
  const { t } = useTranslation();
  const once = useOnce();
  const [count, setCount] = useState<number | string>(pour.cylinders);
  const [path, setPath] = useState<PourPathEnum>('cc');
  const [labels, setLabels] = useState(false);
  const [intact, setIntact] = useState(false);
  const [files, setFiles] = useState<File[]>([]);
  const [nc, setNc] = useState(false);
  const send = useMutation({
    mutationFn: async () =>
      concreteCode(
        pour.id,
        {
          count: Number(count),
          path,
          labels_match: labels,
          intact,
          photos: await uploadPhotos(files),
        },
        once,
      ),
    onSuccess: onDone,
  });
  return (
    <Panel title={t('concrete.steps.code')}>
      <NumberInput
        label={t('concrete.fields.received_count')}
        min={1}
        max={60}
        value={count}
        onChange={setCount}
        maw={200}
      />
      <Radio.Group
        label={t('concrete.fields.path')}
        value={path}
        onChange={(value) => setPath(value)}
      >
        <Radio value="cc" label={t('concrete.paths.cc')} mt="xs" />
        <Radio value="full" label={t('concrete.paths.full')} mt="xs" />
      </Radio.Group>
      <Checkbox
        label={t('concrete.steps.labelsMatch')}
        checked={labels}
        onChange={(event) => setLabels(event.currentTarget.checked)}
      />
      <Checkbox
        label={t('concrete.steps.intact')}
        checked={intact}
        onChange={(event) => setIntact(event.currentTarget.checked)}
      />
      <PhotoInput label={t('concrete.photos.code')} files={files} onChange={setFiles} />
      <Errors error={send.error} />
      <div className={classes.head}>
        <Button
          mih={44}
          disabled={!labels || !intact || files.length === 0}
          loading={send.isPending}
          onClick={() => send.mutate()}
        >
          {t('concrete.steps.codeSubmit')}
        </Button>
        <Button mih={44} variant="default" color="red" onClick={() => setNc(true)}>
          {t('concrete.steps.nc')}
        </Button>
      </div>
      {nc && (
        <TextDialog
          title={t('concrete.steps.nc')}
          label={t('concrete.steps.ncReason')}
          submitLabel={t('concrete.steps.nc')}
          field="reason"
          required
          run={(reason) => concreteNonconformity(pour.id, { reason })}
          onDone={() => void onDone()}
          onClose={() => setNc(false)}
        />
      )}
    </Panel>
  );
}

function Fix({ pour, onDone }: StepProps) {
  const { t } = useTranslation();
  const [open, setOpen] = useState(false);
  return (
    <Panel title={t('concrete.steps.ncTitle')}>
      <Text c="red">{pour.nc_reason}</Text>
      <div>
        <Button mih={44} onClick={() => setOpen(true)}>
          {t('concrete.steps.fix')}
        </Button>
      </div>
      {open && (
        <TextDialog
          title={t('concrete.steps.fix')}
          label={t('concrete.steps.fixDecision')}
          submitLabel={t('concrete.steps.fix')}
          field="decision"
          required
          run={(decision) => concreteFixNonconformity(pour.id, { decision })}
          onDone={() => void onDone()}
          onClose={() => setOpen(false)}
        />
      )}
    </Panel>
  );
}

export function StagePanel({ pour, onDone }: StepProps) {
  const { t } = useTranslation();
  const can = useCan();
  const props = { pour, onDone };
  switch (pour.state) {
    case 'new':
      return can(MANAGE) ? <Distribute {...props} /> : null;
    case 'distributed':
      return can(POUR) ? (
        <Panel title={t('concrete.steps.execute')}>
          <Text size="sm">
            {t('concrete.steps.executeHint', { name: pour.pour_tech_name || '—' })}
          </Text>
          <div>
            <Button component={Link} to={`${pourPath(pour.id)}/execute`} mih={44}>
              {t('concrete.steps.executeOpen')}
            </Button>
          </div>
        </Panel>
      ) : null;
    case 'executed':
      return can(MANAGE) ? <AssignReceiver {...props} /> : null;
    case 'assigned':
      return can(RECEIVE) ? (
        <PhotoStep
          title={t('concrete.steps.deliver')}
          photoLabel={t('concrete.photos.receive')}
          submit={t('concrete.steps.deliverSubmit')}
          run={(photos, options) => concreteDeliver(pour.id, { photos }, options)}
          onDone={onDone}
        />
      ) : null;
    case 'delivered':
      return can(CODE) ? <Coding {...props} /> : null;
    case 'nc':
      return can(CODE) ? <Fix {...props} /> : null;
    case 'coded':
      return can(STORE) ? (
        <PhotoStep
          title={t('concrete.steps.tank')}
          photoLabel={t('concrete.photos.tank')}
          submit={t('concrete.steps.tankSubmit')}
          run={(photos, options) => concreteTank(pour.id, { photos }, options)}
          onDone={onDone}
        />
      ) : null;
    default:
      return null;
  }
}
