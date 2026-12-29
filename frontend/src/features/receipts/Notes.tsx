// The notes between the technician and the distributor (old rcvThread). Each note opens a
// task for the other side on the server. A note is sent with its own Idempotency-Key.
import { Button, Group, Text, Textarea } from '@mantine/core';
import { useMutation } from '@tanstack/react-query';
import { useState } from 'react';
import { useTranslation } from 'react-i18next';

import type { ReceiptNote } from '@/api/generated/model';
import { receiptsNotesCreate } from '@/api/generated/receipts/receipts';
import adminClasses from '@/features/admin/admin.module.css';
import { IDEMPOTENCY_HEADER } from '@/features/offline/resendQueue';
import { errorMessage } from '@/i18n/errors';
import { formatDateTime } from '@/i18n/format';

import classes from './receipts.module.css';

export function Notes({
  id,
  notes,
  technician,
  onSent,
}: {
  id: number;
  notes: readonly ReceiptNote[];
  /** The technician writes what they found; others reply or guide. */
  technician: boolean;
  onSent: () => void;
}) {
  const { t } = useTranslation();
  const [text, setText] = useState('');
  const [key, setKey] = useState(() => crypto.randomUUID());
  const label = (name: string) => t(`receipts.notes.${name}`);
  const send = useMutation({
    mutationFn: () =>
      receiptsNotesCreate(id, { text: text.trim() }, { headers: { [IDEMPOTENCY_HEADER]: key } }),
    onSuccess: () => {
      setText('');
      setKey(crypto.randomUUID());
      onSent();
    },
  });

  return (
    <section className={adminClasses.sheet} aria-labelledby={`notes-${String(id)}`}>
      <div className={adminClasses.section}>
        <h3 id={`notes-${String(id)}`} className={adminClasses.heading}>
          {label('title')}
        </h3>
        {notes.length === 0 ? (
          <Text c="dimmed">{label('empty')}</Text>
        ) : (
          <ul className={classes.lines}>
            {notes.map((note) => (
              <li key={note.id} className={classes.line}>
                <bdi>{note.text}</bdi>
                <span className={classes.when}>
                  <bdi>{note.author_name}</bdi> ·{' '}
                  <bdi dir="ltr">{formatDateTime(new Date(note.at))}</bdi>
                </span>
              </li>
            ))}
          </ul>
        )}
        <form
          noValidate
          onSubmit={(event) => {
            event.preventDefault();
            if (text.trim() && !send.isPending) send.mutate();
          }}
        >
          <Textarea
            mt="sm"
            label={label('new')}
            placeholder={technician ? label('techHint') : label('replyHint')}
            autosize
            minRows={2}
            value={text}
            error={send.error ? errorMessage(send.error) : undefined}
            onChange={(event) => setText(event.currentTarget.value)}
          />
          <Group mt="xs">
            <Button type="submit" mih={44} disabled={!text.trim()} loading={send.isPending}>
              {label('send')}
            </Button>
          </Group>
        </form>
      </div>
    </section>
  );
}
