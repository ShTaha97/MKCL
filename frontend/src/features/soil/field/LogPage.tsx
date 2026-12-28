// The driller's log (P6-T05): the 4 site photos, ground level, boreholes with layers, SPT
// and RQD, and «إرسال للمهندس». Everything is kept on the device as typed and sent by the
// resend queue (D-125). The server's gate lists what is still missing, per borehole.
import { Alert, Badge, Button, Group, List, Text, TextInput, Textarea } from '@mantine/core';
import { IconPlus, IconSend } from '@tabler/icons-react';
import { useCallback, useEffect, useState } from 'react';
import { useTranslation } from 'react-i18next';
import { Link, useParams } from 'react-router';

import type { SoilLog } from '@/api/generated/model';
import { useSoilLogsRetrieve } from '@/api/generated/soil/soil';
import adminClasses from '@/features/admin/admin.module.css';
import { QueryPending } from '@/features/admin/QueryPending';
import { loadDraft, saveDraft } from '@/features/offline/draftStore';
import { discard, enqueue, queued } from '@/features/offline/resendQueue';
import { SyncStatusBadge } from '@/features/offline/SyncStatusBadge';
import i18n from '@/i18n';
import { codeMessage } from '@/i18n/errors';

import classes from '../soil.module.css';
import { rows, SOIL_ROUTES, type MissingItem } from '../shared';
import { BoreholeEditor } from './BoreholeEditor';
import { logUrl, pendingPhotos, sendNow, useFieldQueue } from './fieldQueue';
import {
  boreholesRequest,
  byBorehole,
  draftKey,
  draftProblems,
  emptyBorehole,
  fromLog,
  gateItems,
  type LogDraft,
} from './logDraft';
import { BoreholePhotos, SitePhotos } from './PhotoSlots';

/** The server's own words in Arabic (they carry the depths); the code's text otherwise. */
function itemText(item: MissingItem): string {
  if (i18n.language === 'ar' && item.text) return item.text;
  const base = codeMessage(item.code);
  return item.borehole ? `${base} (${item.borehole})` : base;
}

function refusalText(body: unknown): string {
  const code = typeof body === 'object' && body !== null ? (body as { code?: unknown }).code : '';
  return codeMessage(typeof code === 'string' ? code : '');
}

function MissingList({ items, title }: { items: readonly MissingItem[]; title: string }) {
  const { t } = useTranslation();
  if (items.length === 0) return null;
  return (
    <div>
      <Text fw={600}>{title}</Text>
      {byBorehole(items).map(([borehole, list]) => (
        <div key={borehole || 'site'}>
          <Text size="sm" fw={500} mt="xs">
            {borehole ? t('soil.log.boreholeTitle', { name: borehole }) : t('soil.log.site')}
          </Text>
          <List className={classes.missing} size="sm">
            {list.map((item, index) => (
              <List.Item key={`${item.code}-${String(index)}`}>
                <bdi>{itemText(item)}</bdi>
              </List.Item>
            ))}
          </List>
        </div>
      ))}
    </div>
  );
}

function LogForm({ id, log }: { id: number; log: SoilLog | undefined }) {
  const { t } = useTranslation();
  const items = useFieldQueue();
  const [draft, setDraft] = useState<LogDraft | null>(null);
  const [loaded, setLoaded] = useState(false);
  const [problems, setProblems] = useState<ReturnType<typeof draftProblems>>([]);
  const [gate, setGate] = useState<MissingItem[]>([]);
  const [message, setMessage] = useState('');
  const [submitting, setSubmitting] = useState(false);
  const key = draftKey(id);
  const label = (name: string) => t(`soil.log.${name}`);

  // The device's draft first; the server's copy replaces it unless it holds unsent changes.
  useEffect(() => {
    let live = true;
    void loadDraft<LogDraft>(key).then((found) => {
      if (!live) return;
      if (found) setDraft(found.data);
      setLoaded(true);
    });
    return () => {
      live = false;
    };
  }, [key]);
  const [seen, setSeen] = useState<SoilLog>();
  if (loaded && log && log !== seen) {
    setSeen(log);
    setDraft((old) => (old?.dirty ? old : fromLog(log)));
  }

  const change = useCallback(
    (update: (old: LogDraft) => LogDraft) => {
      setDraft((old) => {
        if (!old) return old;
        const next = { ...update(old), dirty: true };
        void saveDraft(key, next);
        return next;
      });
      setMessage('');
    },
    [key],
  );

  if (!draft) return loaded && !log ? <Alert color="gray">{label('noCopy')}</Alert> : null;

  const open = !log || log.status === 'work';
  const photos = log?.photos ?? [];
  const pending = pendingPhotos(items, id);
  const refused = items.filter(
    (item) =>
      item.error && item.url.startsWith(logUrl(id)) && !pending.some((p) => p.id === item.id),
  );

  const queueSave = async (): Promise<boolean> => {
    const found = draftProblems(draft);
    setProblems(found);
    if (found.length > 0) return false;
    await enqueue({
      url: logUrl(id),
      method: 'PATCH',
      body: { ground_level: draft.ground_level.trim(), notes: draft.notes.trim() },
    });
    await enqueue({ url: logUrl(id, 'boreholes/'), method: 'PUT', body: boreholesRequest(draft) });
    const clean = { ...draft, dirty: false };
    setDraft(clean);
    await saveDraft(key, clean);
    return true;
  };

  const save = async () => {
    setGate([]);
    if (!(await queueSave())) return;
    const result = await sendNow();
    setMessage(result.remaining > 0 ? label('savedOnDevice') : label('saved'));
  };

  const submit = async () => {
    setGate([]);
    setSubmitting(true);
    try {
      if (!(await queueSave())) return;
      const item = await enqueue({
        url: logUrl(id, 'submit/'),
        method: 'POST',
        body: {},
        draftKey: key,
      });
      const result = await sendNow();
      const after = (await queued()).find((found) => found.id === item.id);
      if (after?.error) {
        // The gate refused: show what is missing and take the refusal off the device.
        setGate(gateItems(after.error.body));
        await discard(after.id);
        setMessage('');
      } else {
        setMessage(result.remaining > 0 ? label('submitQueued') : label('submitted'));
      }
    } finally {
      setSubmitting(false);
    }
  };

  const missing = rows<MissingItem>(log?.missing);

  return (
    <>
      {log?.status === 'review' && <Alert color="green">{label('inReview')}</Alert>}
      {log?.status === 'hold' && (
        <Alert color="clay">
          {label('onHold')} <bdi>{log.hold_reason}</bdi>
        </Alert>
      )}
      <section className={adminClasses.sheet} aria-labelledby="log-photos">
        <div className={adminClasses.section}>
          <h3 id="log-photos" className={adminClasses.heading}>
            {label('sitePhotos')}
          </h3>
          <SitePhotos log={id} photos={photos} pending={pending} disabled={!open} />
        </div>
      </section>
      <section className={adminClasses.sheet} aria-labelledby="log-site">
        <div className={adminClasses.section}>
          <h3 id="log-site" className={adminClasses.heading}>
            {label('site')}
          </h3>
          <TextInput
            size="md"
            label={label('groundLevel')}
            description={label('groundLevelHint')}
            disabled={!open}
            value={draft.ground_level}
            onChange={(event) => {
              const { value } = event.currentTarget;
              change((old) => ({ ...old, ground_level: value }));
            }}
          />
          <Textarea
            mt="sm"
            size="md"
            label={label('notes')}
            autosize
            minRows={2}
            disabled={!open}
            value={draft.notes}
            onChange={(event) => {
              const { value } = event.currentTarget;
              change((old) => ({ ...old, notes: value }));
            }}
          />
        </div>
      </section>
      {draft.boreholes.map((hole, index) => (
        <section
          key={index}
          className={adminClasses.sheet}
          aria-label={t('soil.log.boreholeTitle', { name: hole.name })}
        >
          <div className={adminClasses.section}>
            <BoreholeEditor
              hole={hole}
              saved={log?.boreholes.find((found) => found.name === hole.name)}
              disabled={!open}
              onChange={(next) =>
                change((old) => ({
                  ...old,
                  boreholes: old.boreholes.map((item, at) => (at === index ? next : item)),
                }))
              }
            />
            <Text fw={600} mt="md">
              {t('soil.log.boreholePhotos', { name: hole.name })}
            </Text>
            <BoreholePhotos
              log={id}
              borehole={hole.name}
              photos={photos}
              pending={pending}
              disabled={!open}
            />
          </div>
        </section>
      ))}
      {open && (
        <Button
          variant="default"
          className={classes.big}
          leftSection={<IconPlus size={18} aria-hidden="true" />}
          onClick={() =>
            change((old) => ({
              ...old,
              boreholes: [...old.boreholes, emptyBorehole(`B${String(old.boreholes.length + 1)}`)],
            }))
          }
        >
          {label('addBorehole')}
        </Button>
      )}
      {refused.length > 0 && (
        <Alert color="clay" title={label('refusedTitle')}>
          {refused.map((item) => (
            <Group key={item.id} gap="sm" mt="xs">
              <Text size="sm">{refusalText(item.error?.body)}</Text>
              <Button size="xs" variant="default" mih={36} onClick={() => void discard(item.id)}>
                {label('discard')}
              </Button>
            </Group>
          ))}
        </Alert>
      )}
      {(problems.length > 0 || gate.length > 0 || missing.length > 0) && (
        <section className={adminClasses.sheet} aria-label={label('missingTitle')}>
          <div className={adminClasses.section}>
            {problems.length > 0 && (
              <Alert color="clay" mb="sm">
                {problems.map((item, index) => (
                  <Text key={index} size="sm">
                    {t(`soil.log.problems.${item.problem}`, { name: item.borehole })}
                  </Text>
                ))}
              </Alert>
            )}
            {gate.length > 0 ? (
              <Alert color="clay" title={label('gateTitle')}>
                <MissingList items={gate} title="" />
              </Alert>
            ) : (
              open && <MissingList items={missing} title={label('missingTitle')} />
            )}
          </div>
        </section>
      )}
      {open && (
        <div className={classes.submitBar}>
          <Button variant="default" className={classes.big} onClick={() => void save()}>
            {label('save')}
          </Button>
          <Button
            className={classes.big}
            loading={submitting}
            leftSection={<IconSend size={18} aria-hidden="true" />}
            onClick={() => void submit()}
          >
            {label('submit')}
          </Button>
          {draft.dirty && (
            <Badge color="sand" variant="light" tt="none">
              {label('unsaved')}
            </Badge>
          )}
          <Text role="status" c="green" fw={500}>
            {message}
          </Text>
          <SyncStatusBadge />
        </div>
      )}
    </>
  );
}

export function LogPage() {
  const { t } = useTranslation();
  const id = Number(useParams().id);
  const { data: log, error } = useSoilLogsRetrieve(id, { query: { staleTime: 0, retry: false } });

  return (
    <div className={classes.field}>
      <Link to={SOIL_ROUTES.route} className={adminClasses.link}>
        {t('soil.log.back')}
      </Link>
      <div className={classes.fieldHead}>
        <h2 className={adminClasses.title}>
          {log ? (
            <>
              <bdi dir="ltr">{log.mg}</bdi> — <bdi>{log.customer_name}</bdi>
            </>
          ) : (
            t('soil.log.title')
          )}
        </h2>
      </div>
      {error && !log ? <QueryPending error={error} /> : null}
      <LogForm key={id} id={id} log={log} />
    </div>
  );
}
