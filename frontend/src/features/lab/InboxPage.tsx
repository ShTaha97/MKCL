// Intake inbox (P5-T02, D-011): WhatsApp messages pasted by hand. Claude can suggest the
// request (only when a key is set, D-124); a person checks it, then creates the customer.
// «اعتماد وفتح الملف» turns the message into a soil request (P6).
import {
  Alert,
  Badge,
  Button,
  Checkbox,
  Group,
  SegmentedControl,
  Text,
  TextInput,
  Textarea,
} from '@mantine/core';
import { IconSparkles } from '@tabler/icons-react';
import { useMutation } from '@tanstack/react-query';
import { useState } from 'react';
import { useTranslation } from 'react-i18next';
import { Link } from 'react-router';

import { useAiStatus } from '@/api/generated/ai/ai';
import {
  labInboxCreate,
  useLabInboxCreateCustomer,
  useLabInboxDismiss,
  useLabInboxExtract,
  useLabInboxHandled,
  useLabInboxList,
  useLabInboxPartialUpdate,
  useLabInboxReopen,
} from '@/api/generated/lab/lab';
import type { InboxItem, InboxItemStatusEnum, Suggestion } from '@/api/generated/model';
import adminClasses from '@/features/admin/admin.module.css';
import { QueryPending } from '@/features/admin/QueryPending';
import { FormDialog } from '@/features/master/FormDialog';
import { ProjectForm } from '@/features/soil/ProjectForm';
import { recordPath, useCan } from '@/features/master/shared';
import { IDEMPOTENCY_HEADER } from '@/features/offline/resendQueue';
import { errorMessage, fieldErrors } from '@/i18n/errors';
import { formatDateTime } from '@/i18n/format';

import classes from './lab.module.css';
import { useRefreshLab } from './shared';

const STATUSES: InboxItemStatusEnum[] = ['new', 'handled', 'dismissed'];
const SUGGESTION_FIELDS = [
  'customer_name',
  'mobile',
  'city',
  'district',
  'plan',
  'plot',
  'service',
  'notes',
] as const satisfies readonly (keyof Suggestion)[];

function emptySuggestion(): Suggestion {
  return Object.fromEntries(SUGGESTION_FIELDS.map((name) => [name, ''])) as unknown as Suggestion;
}

function AddDialog({
  onClose,
  onAdded,
}: {
  onClose: () => void;
  onAdded: (item: InboxItem) => void;
}) {
  const { t } = useTranslation();
  const refresh = useRefreshLab();
  // One id per message: a second click or a resend never makes a second item.
  const [key] = useState(() => crypto.randomUUID());
  const [text, setText] = useState('');
  const [senderName, setSenderName] = useState('');
  const [senderPhone, setSenderPhone] = useState('');
  const [trial, setTrial] = useState(false);
  const add = useMutation({
    mutationFn: () =>
      labInboxCreate(
        {
          text: text.trim(),
          sender_name: senderName.trim(),
          sender_phone: senderPhone.trim(),
          is_trial: trial,
        },
        { headers: { [IDEMPOTENCY_HEADER]: key } },
      ),
    onSuccess: async (item) => {
      await refresh();
      onAdded(item);
      onClose();
    },
  });
  const errors = fieldErrors(add.error);
  const label = (name: string) => t(`lab.inbox.${name}`);

  return (
    <FormDialog
      title={label('addTitle')}
      submitLabel={label('addSubmit')}
      pending={add.isPending}
      error={add.error}
      fields={['text', 'sender_name', 'sender_phone']}
      onSubmit={() => add.mutate()}
      onClose={onClose}
    >
      <Textarea
        label={label('text')}
        description={label('textHint')}
        aria-required
        autosize
        minRows={5}
        value={text}
        onChange={(event) => setText(event.currentTarget.value)}
        error={errors.text?.join(' ')}
      />
      <TextInput
        label={label('senderName')}
        autoComplete="off"
        value={senderName}
        onChange={(event) => setSenderName(event.currentTarget.value)}
        error={errors.sender_name?.join(' ')}
      />
      <TextInput
        label={label('senderPhone')}
        dir="ltr"
        inputMode="tel"
        autoComplete="off"
        value={senderPhone}
        onChange={(event) => setSenderPhone(event.currentTarget.value)}
        error={errors.sender_phone?.join(' ')}
      />
      <Checkbox
        label={label('trial')}
        description={label('trialHint')}
        checked={trial}
        onChange={(event) => setTrial(event.currentTarget.checked)}
      />
    </FormDialog>
  );
}

function CustomerDialog({
  item,
  suggestion,
  onClose,
  onDone,
}: {
  item: InboxItem;
  suggestion: Suggestion;
  onClose: () => void;
  onDone: () => void;
}) {
  const { t } = useTranslation();
  const refresh = useRefreshLab();
  const place = [
    suggestion.city,
    suggestion.district,
    suggestion.plan && `${t('lab.inbox.fields.plan')} ${suggestion.plan}`,
    suggestion.plot && `${t('lab.inbox.fields.plot')} ${suggestion.plot}`,
  ]
    .filter(Boolean)
    .join('، ');
  const [name, setName] = useState(suggestion.customer_name || item.sender_name || '');
  const [mobile, setMobile] = useState(suggestion.mobile || item.sender_phone || '');
  const [notes, setNotes] = useState(
    [suggestion.service, place, suggestion.notes].filter(Boolean).join('\n'),
  );
  const create = useLabInboxCreateCustomer({
    mutation: {
      onSuccess: async () => {
        await refresh();
        onDone();
        onClose();
      },
    },
  });
  const errors = fieldErrors(create.error);
  const label = (key: string) => t(`lab.inbox.${key}`);

  return (
    <FormDialog
      title={label('customerTitle')}
      submitLabel={label('customerSubmit')}
      pending={create.isPending}
      error={create.error}
      fields={['name', 'mobile', 'notes']}
      onSubmit={() =>
        create.mutate({
          id: item.id,
          data: { name: name.trim(), mobile: mobile.trim(), notes: notes.trim() },
        })
      }
      onClose={onClose}
    >
      <TextInput
        label={t('lab.inbox.fields.customer_name')}
        aria-required
        autoComplete="off"
        value={name}
        onChange={(event) => setName(event.currentTarget.value)}
        error={errors.name?.join(' ')}
      />
      <TextInput
        label={t('lab.inbox.fields.mobile')}
        dir="ltr"
        inputMode="tel"
        autoComplete="off"
        value={mobile}
        onChange={(event) => setMobile(event.currentTarget.value)}
        error={errors.mobile?.join(' ')}
      />
      <Textarea
        label={t('lab.inbox.fields.notes')}
        autosize
        minRows={2}
        value={notes}
        onChange={(event) => setNotes(event.currentTarget.value)}
        error={errors.notes?.join(' ')}
      />
    </FormDialog>
  );
}

function ItemPanel({ item, onMessage }: { item: InboxItem; onMessage: (text: string) => void }) {
  const { t } = useTranslation();
  const can = useCan();
  const refresh = useRefreshLab();
  const { data: ai } = useAiStatus({ query: { staleTime: 60_000 } });
  const [suggestion, setSuggestion] = useState<Suggestion>(item.suggestion ?? emptySuggestion());
  const [creating, setCreating] = useState(false);
  const [converting, setConverting] = useState(false);
  // A new suggestion from the server (AI, or saved) replaces what is in the form.
  const [shown, setShown] = useState(item.suggestion);
  if (shown !== item.suggestion) {
    setShown(item.suggestion);
    setSuggestion(item.suggestion ?? emptySuggestion());
  }

  const after = (text: string) => ({
    mutation: {
      onSuccess: async () => {
        await refresh();
        onMessage(text);
      },
    },
  });
  const extract = useLabInboxExtract(after(t('lab.inbox.extracted')));
  const save = useLabInboxPartialUpdate(after(t('lab.inbox.saved')));
  const handled = useLabInboxHandled(after(t('lab.inbox.handledMessage')));
  const dismiss = useLabInboxDismiss(after(t('lab.inbox.dismissedMessage')));
  const reopen = useLabInboxReopen(after(t('lab.inbox.reopenedMessage')));
  const failed = [extract, save, handled, dismiss, reopen].find((mutation) => mutation.error);
  const open = item.status === 'new';
  const label = (key: string) => t(`lab.inbox.${key}`);

  return (
    <section className={adminClasses.sheet} aria-label={label('message')}>
      <div className={adminClasses.section}>
        <Group justify="space-between" mb="xs">
          <Text className={classes.meta}>
            {[item.sender_name, item.sender_phone].filter(Boolean).join(' · ') || label('noSender')}
            {' · '}
            {formatDateTime(new Date(item.created_at ?? ''))}
          </Text>
          {item.is_trial && (
            <Badge color="sand" variant="light" tt="none">
              {label('trialBadge')}
            </Badge>
          )}
        </Group>
        <p className={classes.message}>
          <bdi>{item.text}</bdi>
        </p>
      </div>
      {failed?.error ? (
        <div className={adminClasses.section}>
          <Alert color="clay" variant="light">
            {errorMessage(failed.error)}
          </Alert>
        </div>
      ) : null}
      {open && (
        <div className={adminClasses.section}>
          <Group justify="space-between" mb="sm">
            <h2 className={classes.panelTitle}>{label('suggestion')}</h2>
            {ai?.configured && (
              <Button
                variant="light"
                mih={44}
                leftSection={<IconSparkles size={18} aria-hidden="true" />}
                loading={extract.isPending}
                onClick={() => extract.mutate({ id: item.id })}
              >
                {label('extract')}
              </Button>
            )}
          </Group>
          {item.suggested_by_ai && (
            <Text size="sm" c="dimmed" mb="xs">
              {label('aiNote')}
            </Text>
          )}
          <div className={classes.fields}>
            {SUGGESTION_FIELDS.map((name) => (
              <TextInput
                key={name}
                label={t(`lab.inbox.fields.${name}`)}
                dir={name === 'mobile' || name === 'plan' || name === 'plot' ? 'ltr' : undefined}
                autoComplete="off"
                value={suggestion[name]}
                onChange={(event) => {
                  const value = event.currentTarget.value;
                  setSuggestion((current) => ({ ...current, [name]: value }));
                }}
              />
            ))}
          </div>
          <Group mt="md" gap="xs">
            <Button
              variant="default"
              mih={44}
              loading={save.isPending}
              onClick={() => save.mutate({ id: item.id, data: { suggestion } })}
            >
              {label('save')}
            </Button>
            {can('lab.soil.register') && (
              <Button mih={44} onClick={() => setConverting(true)}>
                {label('convert')}
              </Button>
            )}
            {can('master.customer.create') && (
              <Button mih={44} variant="light" onClick={() => setCreating(true)}>
                {label('createCustomer')}
              </Button>
            )}
            <Button
              variant="default"
              mih={44}
              loading={handled.isPending}
              onClick={() => handled.mutate({ id: item.id })}
            >
              {label('markHandled')}
            </Button>
            <Button
              variant="subtle"
              color="clay"
              mih={44}
              loading={dismiss.isPending}
              onClick={() => dismiss.mutate({ id: item.id })}
            >
              {label('dismiss')}
            </Button>
          </Group>
        </div>
      )}
      {item.status === 'handled' && (
        <div className={adminClasses.section}>
          <Text>
            {t('lab.inbox.handledBy', {
              name: item.handled_by?.display_name ?? '',
              date: formatDateTime(new Date(item.handled_at ?? '')),
            })}
          </Text>
          {item.customer && (
            <Text>
              {label('customer')}{' '}
              <Link to={recordPath('customers', item.customer.id)}>
                <bdi>{item.customer.name}</bdi> (<bdi dir="ltr">{item.customer.code}</bdi>)
              </Link>
            </Text>
          )}
        </div>
      )}
      {item.status === 'dismissed' && (
        <div className={adminClasses.section}>
          <Button
            variant="default"
            mih={44}
            loading={reopen.isPending}
            onClick={() => reopen.mutate({ id: item.id })}
          >
            {label('reopen')}
          </Button>
        </div>
      )}
      {converting && (
        <ProjectForm inbox={{ ...item, suggestion }} onClose={() => setConverting(false)} />
      )}
      {creating && (
        <CustomerDialog
          item={item}
          suggestion={suggestion}
          onClose={() => setCreating(false)}
          onDone={() => onMessage(t('lab.inbox.customerCreated'))}
        />
      )}
    </section>
  );
}

export function InboxPage() {
  const { t } = useTranslation();
  const [status, setStatus] = useState<InboxItemStatusEnum>('new');
  const [selected, setSelected] = useState<number | null>(null);
  const [adding, setAdding] = useState(false);
  const [message, setMessage] = useState('');
  const { data, error } = useLabInboxList({ status }, { query: { staleTime: 0 } });
  const items = data?.results ?? [];
  const current = items.find((item) => item.id === selected) ?? items[0];
  const label = (key: string) => t(`lab.inbox.${key}`);

  return (
    <div className={adminClasses.page}>
      <Text c="dimmed">{label('intro')}</Text>
      <div className={adminClasses.toolbar}>
        <SegmentedControl
          className={adminClasses.segments}
          aria-label={label('statusLabel')}
          value={status}
          onChange={(value) => {
            setStatus(value);
            setSelected(null);
          }}
          data={STATUSES.map((value) => ({ value, label: t(`lab.inbox.statuses.${value}`) }))}
        />
        <div className={adminClasses.end}>
          <Button mih={44} onClick={() => setAdding(true)}>
            {label('add')}
          </Button>
        </div>
      </div>
      <Text role="status" size="sm" c="green">
        {message}
      </Text>
      {!data ? (
        <QueryPending error={error} />
      ) : items.length === 0 ? (
        <div className={adminClasses.sheet}>
          <Text c="dimmed" p="lg">
            {t(`lab.inbox.empty.${status}`)}
          </Text>
        </div>
      ) : (
        <div className={classes.inbox}>
          <nav className={adminClasses.sheet} aria-label={label('listLabel')}>
            {items.map((item) => (
              <button
                key={item.id}
                type="button"
                className={classes.item}
                aria-current={item.id === current?.id}
                onClick={() => setSelected(item.id)}
              >
                <Text fw={500} lineClamp={2}>
                  <bdi>{item.text}</bdi>
                </Text>
                <Text className={classes.meta}>
                  {item.sender_name || label('noSender')} ·{' '}
                  {formatDateTime(new Date(item.created_at ?? ''))}
                </Text>
              </button>
            ))}
          </nav>
          {current && <ItemPanel key={current.id} item={current} onMessage={setMessage} />}
        </div>
      )}
      {adding && (
        <AddDialog
          onClose={() => setAdding(false)}
          onAdded={(item) => {
            setStatus('new');
            setSelected(item.id);
            setMessage(label('added'));
          }}
        />
      )}
    </div>
  );
}
