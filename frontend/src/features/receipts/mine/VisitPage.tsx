// «تسجيل الاستلام» (old rcvVisit) on the iPad: the four readings N/S/E/W below the chosen
// street's asphalt (and the pit level before the layers, after replacement) with the live
// average and spread, the street, the bottom, a note and the 8 photos. Everything is kept
// on the device as typed and sent through the resend queue with an Idempotency-Key (D-125).
import { Alert, Badge, Button, Select, Text, TextInput, Textarea } from '@mantine/core';
import { IconSend } from '@tabler/icons-react';
import { useCallback, useEffect, useState } from 'react';
import { useTranslation } from 'react-i18next';
import { Link, useNavigate, useParams } from 'react-router';

import type { ReceiptDetail } from '@/api/generated/model';
import adminClasses from '@/features/admin/admin.module.css';
import { QueryPending } from '@/features/admin/QueryPending';
import { loadDraft, saveDraft } from '@/features/offline/draftStore';
import { discard, enqueue, queued } from '@/features/offline/resendQueue';
import { SyncStatusBadge } from '@/features/offline/SyncStatusBadge';
import { codeMessage } from '@/i18n/errors';

import { TrialBadge } from '../Badges';
import classes from '../receipts.module.css';
import { averageAndSpread, BOTTOMS, DIRECTIONS, MAX_SPREAD_M, n2, RECEIPT_ROUTES } from '../shared';
import {
  EMPTY_VISIT,
  takenCount,
  visitProblems,
  visitRequest,
  type VisitDraft,
  type VisitProblem,
} from './visitDraft';
import { VisitPhotos } from './VisitPhotos';
import { draftKey, pendingPhotos, sendNow, useMine, useVisitQueue, visitUrl } from './visitQueue';

/** The server's refusal, in the code's words, with the field details it gives. */
function refusalText(body: unknown): string {
  if (typeof body !== 'object' || body === null) return codeMessage('');
  const { code, fields } = body as { code?: unknown; fields?: unknown };
  const details =
    typeof fields === 'object' && fields !== null
      ? Object.values(fields as Record<string, unknown>)
          .flat()
          .map((item) =>
            typeof item === 'object' && item !== null && 'code' in item
              ? codeMessage(String(item.code))
              : '',
          )
          .filter(Boolean)
      : [];
  return details.length > 0 ? details.join(' ') : codeMessage(typeof code === 'string' ? code : '');
}

function VisitForm({ receipt }: { receipt: ReceiptDetail }) {
  const { t } = useTranslation();
  const navigate = useNavigate();
  const items = useVisitQueue();
  const key = draftKey(receipt.id);
  const [draft, setDraft] = useState<VisitDraft | null>(null);
  const [problems, setProblems] = useState<VisitProblem[]>([]);
  const [message, setMessage] = useState('');
  const [refusal, setRefusal] = useState('');
  const [sending, setSending] = useState(false);
  const label = (name: string, options: Record<string, unknown> = {}) =>
    t(`receipts.visitForm.${name}`, options);
  const repl = receipt.kind === 'repl';

  useEffect(() => {
    let live = true;
    void loadDraft<VisitDraft>(key).then((found) => {
      if (live) setDraft(found?.data ?? EMPTY_VISIT);
    });
    return () => {
      live = false;
    };
  }, [key]);

  const change = useCallback(
    (update: (old: VisitDraft) => VisitDraft) => {
      setDraft((old) => {
        if (!old) return old;
        const next = update(old);
        void saveDraft(key, next);
        return next;
      });
      setProblems([]);
    },
    [key],
  );

  if (!draft) return null;

  const pending = pendingPhotos(items, receipt.id);
  const waiting = items.some((item) => item.url === visitUrl(receipt.id) && !item.error);
  const live = averageAndSpread(DIRECTIONS.map((side) => draft.readings[side]));
  const wide = live !== null && live.spread > MAX_SPREAD_M;
  const readingLabel = repl ? 'after' : 'reading';

  const submit = async () => {
    setRefusal('');
    setMessage('');
    const found = visitProblems(draft, repl, takenCount(receipt.photos, pending));
    setProblems(found);
    if (found.length > 0) return;
    setSending(true);
    try {
      const item = await enqueue({
        url: visitUrl(receipt.id),
        method: 'POST',
        body: visitRequest(draft, repl),
        draftKey: key,
      });
      await sendNow();
      const after = (await queued()).find((each) => each.id === item.id);
      if (after?.error) {
        // Refused (a photo missing on the server, a wrong reading): show why, keep the draft.
        setRefusal(refusalText(after.error.body));
        await discard(after.id);
      } else if (after) {
        setMessage(label('queued'));
      } else {
        void navigate(RECEIPT_ROUTES.mine, {
          state: { message: label('sent', { number: receipt.letter_number }) },
        });
      }
    } finally {
      setSending(false);
    }
  };

  return (
    <>
      <section className={adminClasses.sheet} aria-labelledby="visit-readings">
        <div className={adminClasses.section}>
          <h3 id="visit-readings" className={adminClasses.heading}>
            {label('readings')}
          </h3>
          <p className={classes.summary}>
            {label('required', {
              depth: n2(receipt.depth),
              base: t(`receipts.bases.${receipt.base}`),
            })}
          </p>
          <div className={classes.readings}>
            {repl && (
              <TextInput
                className={classes.reading}
                size="lg"
                label={label('pitLevel')}
                aria-required
                inputMode="decimal"
                dir="ltr"
                disabled={waiting}
                value={draft.pit_level}
                error={problems.includes('pitLevel') ? label('problems.pitLevel') : undefined}
                onChange={(event) => {
                  const { value } = event.currentTarget;
                  change((old) => ({ ...old, pit_level: value }));
                }}
              />
            )}
            {DIRECTIONS.map((side) => (
              <TextInput
                key={side}
                className={classes.reading}
                size="lg"
                label={label(readingLabel, { side: t(`receipts.directions.${side}`) })}
                aria-required
                inputMode="decimal"
                dir="ltr"
                disabled={waiting}
                value={draft.readings[side]}
                onChange={(event) => {
                  const { value } = event.currentTarget;
                  change((old) => ({ ...old, readings: { ...old.readings, [side]: value } }));
                }}
              />
            ))}
          </div>
          <p className={classes.live} data-wide={wide || undefined} role="status">
            {live
              ? label('live', { average: n2(live.average), spread: n2(live.spread) })
              : label('liveWaiting')}
            {wide && ` — ${label('wide')}`}
          </p>
          {problems.includes('readings') && (
            <Text c="clay" size="sm">
              {label(repl ? 'problems.readingsRepl' : 'problems.readings')}
            </Text>
          )}
          <div className={classes.readings}>
            <Select
              size="lg"
              label={label('street')}
              aria-required
              disabled={waiting}
              value={draft.street || null}
              error={problems.includes('street') ? t('errors.required') : undefined}
              data={DIRECTIONS.map((side) => ({
                value: side,
                label: t(`receipts.streets.${side}`),
              }))}
              onChange={(value) => change((old) => ({ ...old, street: value ?? '' }))}
              comboboxProps={{ hideDetached: false }}
            />
            <Select
              size="lg"
              label={label('bottom')}
              aria-required
              disabled={waiting}
              value={draft.bottom || null}
              error={problems.includes('bottom') ? t('errors.required') : undefined}
              data={BOTTOMS.map((value) => ({ value, label: t(`receipts.bottoms.${value}`) }))}
              onChange={(value) => change((old) => ({ ...old, bottom: value ?? '' }))}
              comboboxProps={{ hideDetached: false }}
            />
          </div>
          <Textarea
            mt="sm"
            size="md"
            label={label('note')}
            autosize
            minRows={2}
            disabled={waiting}
            value={draft.note}
            onChange={(event) => {
              const { value } = event.currentTarget;
              change((old) => ({ ...old, note: value }));
            }}
          />
        </div>
      </section>
      <section className={adminClasses.sheet} aria-labelledby="visit-photos">
        <div className={adminClasses.section}>
          <h3 id="visit-photos" className={adminClasses.heading}>
            {label('photos')}
          </h3>
          <VisitPhotos
            receipt={receipt.id}
            photos={receipt.photos}
            pending={pending}
            disabled={waiting}
          />
          {problems.includes('photos') && (
            <Text c="clay" size="sm" mt="xs">
              {label('problems.photos')}
            </Text>
          )}
        </div>
      </section>
      {refusal && (
        <Alert color="clay" variant="light" role="alert" title={label('refused')}>
          {refusal}
        </Alert>
      )}
      <div className={classes.submitBar}>
        <Button
          className={classes.big}
          loading={sending}
          disabled={waiting}
          leftSection={<IconSend size={18} aria-hidden="true" />}
          onClick={() => void submit()}
        >
          {label('submit')}
        </Button>
        {waiting && (
          <Badge color="sand" variant="light" tt="none" size="lg">
            {label('queued')}
          </Badge>
        )}
        <Text role="status" c="green" fw={500}>
          {message}
        </Text>
        <SyncStatusBadge />
      </div>
    </>
  );
}

export function VisitPage() {
  const { t } = useTranslation();
  const id = Number(useParams().id);
  const { list, offline, error } = useMine();
  const receipt = list?.find((item) => item.id === id);

  return (
    <div className={classes.field}>
      <Link to={RECEIPT_ROUTES.mine} className={adminClasses.link}>
        {t('receipts.mine.back')}
      </Link>
      <div className={classes.fieldHead}>
        <h2 className={adminClasses.title}>
          {receipt ? (
            <>
              <bdi dir="ltr">{receipt.letter_number}</bdi> — <bdi>{receipt.client_name}</bdi>
            </>
          ) : (
            t('receipts.visitForm.title')
          )}
        </h2>
        {receipt?.is_trial && <TrialBadge />}
      </div>
      {offline && (
        <Alert color="gray" variant="light">
          {t('receipts.mine.offlineCopy')}
        </Alert>
      )}
      {!list ? (
        <QueryPending error={error} />
      ) : receipt ? (
        <VisitForm key={receipt.id} receipt={receipt} />
      ) : (
        <Alert color="sand" variant="light">
          {t('receipts.visitForm.notMine')}
        </Alert>
      )}
    </div>
  );
}
